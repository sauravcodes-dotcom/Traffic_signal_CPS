"""Tests for the four-approach CTM prototype (traffic_cps/complex_intersection.py)."""
import numpy as np
import pytest

from traffic_cps.complex_intersection import (
    APPROACHES, DemandSpec, FixedTimeSplit, FourApproachIntersection,
    GeneralizedMaxPressure, degree_of_saturation, monitor4, rollout4, served_mask)
from traffic_cps.core import CTMIntersection, Phase, TrafficConfig
from traffic_cps.evaluation import rollout
from traffic_cps.policies import FixedTime, MaxPressure


# 1. initialization ---------------------------------------------------------------
def test_four_approach_initialization():
    cfg = TrafficConfig()
    env = FourApproachIntersection(cfg)
    obs = env.reset(seed=3)
    assert env.density.shape == (4, cfg.n_cells) and np.all(env.density == 0)
    assert env.source_queue.shape == (4,) and np.all(env.source_queue == 0)
    assert env.signal.phase == Phase.A_GREEN and env.green_group == 0
    assert obs.shape == (env.observation_dim,) == (4 * cfg.n_cells + 15,)
    assert len(APPROACHES) == 4
    # default random demand: four independent rates in the original range
    r = env.demand_rate()
    assert r.shape == (4,) and env.demand.profile == "variable"
    base = np.asarray(env.demand.base)
    assert np.all((base >= 0.18) & (base <= 0.29)) and len(set(base)) == 4
    env.reset(seed=0, start_group=1)
    assert env.green_group == 1
    with pytest.raises(ValueError):
        env.reset(initial_density=np.zeros((2, cfg.n_cells)))
    with pytest.raises(ValueError):
        env.reset(initial_density=np.full((4, cfg.n_cells), cfg.jam_density * 1.01))
    with pytest.raises(ValueError):
        env.reset(initial_queue=[1, 2, 3])
    with pytest.raises(ValueError):
        TrafficConfig(dx=10, dt=1)  # CFL guard is inherited


def test_served_mask_groups():
    assert served_mask(0).tolist() == [True, True, False, False]
    assert served_mask(1).tolist() == [False, False, True, True]
    assert not served_mask(None).any()


# 2. demand handling ----------------------------------------------------------------
def test_demand_profiles():
    c = DemandSpec(base=(0.1, 0.2, 0.3, 0.05))
    assert np.allclose(c.rate(0), [0.1, 0.2, 0.3, 0.05]) and np.allclose(c.rate(999), c.rate(0))
    v = DemandSpec(base=(0.2,) * 4, profile="variable")
    assert np.allclose(v.rate(0), [0.285, 0.285, 0.115, 0.115])     # NS high block
    assert np.allclose(v.rate(61), [0.13, 0.13, 0.27, 0.27])        # EW high block
    w = DemandSpec(base=(0.2,) * 4, profile="wave")
    assert w.rate(10)[0] == w.rate(10)[1] and w.rate(10)[2] == w.rate(10)[3]
    tab = np.array([[0.1, 0.0, 0.2, 0.3], [0.0, 0.1, 0.0, 0.0]])
    t = DemandSpec(profile="table", table=tab)
    assert np.allclose(t.rate(0), tab[0]) and np.allclose(t.rate(1.0), tab[1])
    assert np.allclose(t.rate(50), tab[1])   # last row held
    for bad in [dict(base=(0.1, 0.1)), dict(base=(-0.1, 0, 0, 0)), dict(profile="nope"),
                dict(profile="table", table=np.ones((3, 2))),
                dict(profile="table", table=-np.ones((3, 4))),
                dict(profile="constant", table=np.ones((3, 4)))]:
        with pytest.raises(ValueError):
            DemandSpec(**bad)


def test_deterministic_table_arrivals_enter_each_approach():
    cfg = TrafficConfig(stochastic_arrivals=False, horizon=30)
    tab = np.zeros((30, 4))
    tab[:, 2] = 0.3       # only East has demand
    env = FourApproachIntersection(cfg)
    env.reset(demand=DemandSpec(profile="table", table=tab))
    for _ in range(30):
        env.step(0)
    assert np.allclose(env.cumulative_arrivals, [0, 0, 9.0, 0])
    assert env.road_vehicle_count[[0, 1, 3]].sum() == 0
    assert env.cumulative_departures[2] == 0          # East is red for the whole run
    with pytest.raises(ValueError):
        env.step(0, arrivals=[1, 2])


# 3./4. mass conservation and density bounds ----------------------------------------
@pytest.mark.parametrize("profile", ["variable", "wave"])
def test_mass_conservation_and_density_bounds(profile):
    cfg = TrafficConfig(horizon=400)
    spec = DemandSpec(base=(0.32, 0.12, 0.27, 0.22), profile=profile)
    rec, trace = rollout4(GeneralizedMaxPressure(4.0), cfg, seed=11, demand=spec,
                          initial_density=np.full((4, cfg.n_cells), 0.05))
    assert rec["max_mass_balance_residual"] < 1e-9
    assert abs(rec["cumulative_mass_error"]) < 1e-8
    d = np.array([r["density"] for r in trace])
    q = np.array([r["source_queue"] for r in trace])
    assert d.min() >= 0 and d.max() <= cfg.jam_density
    assert q.min() >= 0


def test_jam_boundary_holds_vehicles_in_source_queue():
    cfg = TrafficConfig(horizon=200, stochastic_arrivals=False)
    env = FourApproachIntersection(cfg)
    env.reset(demand=DemandSpec(base=(0.4, 0.4, 0.4, 0.4)),
              initial_density=np.full((4, cfg.n_cells), cfg.jam_density))
    for _ in range(60):       # 40 s NS green then forced switch; EW stays jammed for a while
        env.step(env.signal.legal_actions()[0] == 0 and 1 or 0)
    assert env.source_queue[2:].min() > 0       # EW inlets blocked -> source queue grows
    assert env.density.max() <= cfg.jam_density + 1e-12


# 5./6./7. signal transitions, conflicts, min/max green -----------------------------
def test_phase_transitions_and_no_conflicting_green():
    cfg = TrafficConfig(green_min=4, green_max=9, yellow=2, all_red=2, horizon=200)
    env = FourApproachIntersection(cfg)
    env.reset(seed=1, demand=DemandSpec(base=(0.2,) * 4))
    with pytest.raises(ValueError):
        env.step(1)                                 # min green guard
    seen = []
    for _ in range(cfg.horizon):
        legal = env.signal.legal_actions()
        a = 1 if legal[1] and env.signal.elapsed >= 5 else 0
        _, _, _, info = env.step(a)
        seen.append(info["green_group"])
        served = info["served"]
        assert not (served[:2].any() and served[2:].any())
        assert np.all(info["departures"][~served] == 0)
    # sequence NS green -> 4 clearance steps -> EW green -> ...
    runs = []
    for g in seen:
        if runs and runs[-1][0] == g:
            runs[-1][1] += 1
        else:
            runs.append([g, 1])
    order = [g for g, _ in runs]
    assert order[:5] == [0, -1, 1, -1, 0]
    assert all(n == cfg.yellow + cfg.all_red for g, n in runs[1:-1] if g == -1)


@pytest.mark.parametrize("policy", [FixedTimeSplit(8, 40), FixedTimeSplit(60, 60),
                                    GeneralizedMaxPressure(0.0), GeneralizedMaxPressure(3, "max")])
def test_min_max_green_and_signal_safety_monitor(policy):
    cfg = TrafficConfig(horizon=300)
    rec, trace = rollout4(policy, cfg, seed=5,
                          demand=DemandSpec(base=(0.3, 0.1, 0.25, 0.2), profile="variable"))
    assert rec["signal_safety_sat"], rec
    assert rec["conflicting_green_violations"] == 0
    assert rec["min_green_duration"] >= cfg.green_min or rec["switches"] == 0
    assert rec["max_green_duration"] <= cfg.green_max


def test_monitor_detects_injected_violations():
    cfg = TrafficConfig(horizon=120)
    _, trace = rollout4(FixedTimeSplit(20), cfg, seed=2, demand=DemandSpec())
    bad = [dict(r) for r in trace]
    k = 3
    bad[k]["served"] = np.array([True, True, True, False])        # conflicting green
    bad[k + 1]["departures"] = np.array([0., 0., 0.3, 0.])         # discharge while red
    bad[k + 2]["action"] = 1                                       # illegal (min green)
    m = monitor4(bad, cfg)
    assert m["conflicting_green_violations"] >= 1
    assert m["unserved_discharge_violations"] >= 1
    assert m["signal_action_violations"] >= 1
    assert not m["signal_safety_sat"]
    # a too-short green interval and a wrong clearance length
    groups = [0] * 5 + [-1] * 5 + [1] * 12 + [-1] * 3 + [0] * 10
    fake = [dict(trace[i], green_group=g) for i, g in enumerate(groups)]
    m = monitor4(fake, cfg)
    assert m["min_green_violations"] == 1 and m["clearance_violations"] == 1


def test_queue_capacity_violation_is_reported():
    cfg = TrafficConfig(horizon=300, stochastic_arrivals=False)
    rec, _ = rollout4(FixedTimeSplit(24), cfg, demand=DemandSpec(base=(0.45, 0.2, 0.45, 0.2)))
    assert not rec["queue_capacity_sat"] and rec["queue_capacity_violation_steps"] > 0
    assert rec["signal_safety_sat"]


# 8. reproducibility -----------------------------------------------------------------
def test_reproducible_under_fixed_seed():
    cfg = TrafficConfig(horizon=150)
    r1, t1 = rollout4(GeneralizedMaxPressure(4), cfg, seed=77)
    r2, t2 = rollout4(GeneralizedMaxPressure(4), cfg, seed=77)
    r3, _ = rollout4(GeneralizedMaxPressure(4), cfg, seed=78)
    assert r1 == r2
    assert all(np.array_equal(a["arrivals"], b["arrivals"]) for a, b in zip(t1, t2))
    assert r1["total_vehicle_seconds"] != r3["total_vehicle_seconds"]
    # the arrival stream does not depend on the policy
    _, tf = rollout4(FixedTimeSplit(30), cfg, seed=77)
    assert all(np.array_equal(a["arrivals"], b["arrivals"]) for a, b in zip(t1, tf))


# 9. symmetric / asymmetric demand ---------------------------------------------------
def test_symmetric_demand_gives_symmetric_states():
    cfg = TrafficConfig(horizon=300, stochastic_arrivals=False)
    rec, trace = rollout4(GeneralizedMaxPressure(4), cfg,
                          demand=DemandSpec(base=(0.2, 0.2, 0.2, 0.2)))
    d = np.array([r["density"] for r in trace])
    assert np.allclose(d[:, 0], d[:, 1]) and np.allclose(d[:, 2], d[:, 3])
    assert rec["throughput_N"] == pytest.approx(rec["throughput_S"])
    assert rec["throughput_E"] == pytest.approx(rec["throughput_W"])


def test_asymmetric_demand_favours_loaded_group():
    cfg = TrafficConfig(horizon=600, stochastic_arrivals=False)
    spec = DemandSpec(base=(0.30, 0.30, 0.10, 0.10))
    rec, trace = rollout4(GeneralizedMaxPressure(4), cfg, demand=spec)
    groups = np.array([r["green_group"] for r in trace])
    assert np.sum(groups == 0) > np.sum(groups == 1)
    # within-group asymmetry: the critical approach drives the max aggregation
    spec2 = DemandSpec(base=(0.40, 0.02, 0.15, 0.15))
    p_sum = GeneralizedMaxPressure(0, "sum")
    p_max = GeneralizedMaxPressure(0, "max")
    env = FourApproachIntersection(cfg)
    env.reset(demand=spec2, initial_queue=[10, 0, 4, 4])
    assert p_sum.pressures(env).tolist() == [10, 8]
    assert p_max.pressures(env).tolist() == [10, 4]


def test_degree_of_saturation():
    cfg = TrafficConfig()
    y, per = degree_of_saturation([0.28, 0.14, 0.14, 0.28], cfg)
    assert per.tolist() == pytest.approx([0.5, 0.5]) and y == pytest.approx(1.0)


# comparison with the two-approach model --------------------------------------------
@pytest.mark.parametrize("policies", [(FixedTime(22), FixedTimeSplit(22)),
                                      (MaxPressure(2.0), GeneralizedMaxPressure(4.0, "sum")),
                                      (MaxPressure(3.0), GeneralizedMaxPressure(3.0, "max"))])
@pytest.mark.parametrize("profile", ["constant", "variable", "wave"])
def test_symmetric_pairs_reproduce_two_approach_model(policies, profile):
    """N=S=A and E=W=B with deterministic arrivals is exactly two copies of the original."""
    two_pol, four_pol = policies
    cfg = TrafficConfig(horizon=300, stochastic_arrivals=False)
    lam = np.array([0.23, 0.26])
    rec2, tr2 = rollout(two_pol, cfg, seed=0, profile=profile, demand=lam)
    spec = DemandSpec(base=(lam[0], lam[0], lam[1], lam[1]), profile=profile)
    rec4, tr4 = rollout4(four_pol, cfg, seed=0, demand=spec)
    assert [r["phase"] for r in tr2] == [r["phase"] for r in tr4]
    assert rec4["total_vehicle_seconds"] == pytest.approx(2 * rec2["total_vehicle_seconds"], rel=1e-12)
    assert rec4["throughput_vehicles"] == pytest.approx(2 * rec2["throughput_vehicles"], rel=1e-12)
    assert rec4["switches"] == rec2["switches"]
