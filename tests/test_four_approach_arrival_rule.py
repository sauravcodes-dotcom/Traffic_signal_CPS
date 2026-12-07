"""Tests for four independent arrival curves and the four-arm CTM reference."""
import numpy as np
import pytest

from traffic_cps.arrival_rule import plan_costs
from traffic_cps.complex_intersection import DemandSpec, FourApproachIntersection
from traffic_cps.core import CTMIntersection, TrafficConfig
from traffic_cps.four_approach_arrival_rule import (
    FourApproachArrivalRule,
    FourApproachCTMPlanner,
    exhaustive_plan_costs,
    first_switch_delays,
    four_arrival_curves,
    optimal_plan_values,
    simulate_four_ctm,
    simulate_point_queues,
)
from traffic_cps.planner import CTMPlanner, _patterns, schedule_actions


def _place(cfg, vehicles, cells_upstream=0, density=None):
    density = cfg.jam_density if density is None else density
    rho = np.zeros(cfg.n_cells)
    cell = cfg.n_cells - 1 - cells_upstream
    remaining = float(vehicles)
    while remaining > 1e-12:
        if cell < 0:
            raise ValueError("placement exceeds road")
        put = min(remaining, density * cfg.dx)
        rho[cell] = put / cfg.dx
        remaining -= put
        cell -= 1
    return rho


def _env4(cfg, queues=(0, 0, 0, 0), rates=(0, 0, 0, 0), elapsed=8, group=0):
    env = FourApproachIntersection(cfg)
    env.reset(demand=DemandSpec(base=tuple(rates)), initial_queue=queues, start_group=group)
    env.signal.elapsed = elapsed
    return env


def test_four_arrival_curves_retain_independent_approaches():
    cfg = TrafficConfig(stochastic_arrivals=False)
    env = _env4(cfg, rates=(0.1, 0.2, 0.3, 0.4))
    env.density[:] = [_place(cfg, n) for n in (1, 2, 3, 4)]
    env.density[0] += _place(cfg, 1, 3, cfg.critical_density)
    curves = four_arrival_curves(env, 30)
    assert curves.shape == (4, 30)
    assert curves[:, 0].tolist() == pytest.approx([1, 2, 3, 4])
    assert curves[0, 3] == pytest.approx(cfg.critical_density * cfg.dx)
    assert len({tuple(row) for row in curves}) == 4


def test_point_queue_service_is_per_approach_without_capacity_transfer():
    cfg = TrafficConfig(stochastic_arrivals=False)
    curves = np.zeros((4, 1)); curves[:, 0] = [2, 0, 2, 2]
    cost_ns = simulate_point_queues(curves, np.array([[0]], dtype=np.int8), cfg, 0)[0]
    # N receives only mu; S's unused capacity cannot serve N. E/W remain unserved.
    assert cost_ns == pytest.approx((2 - cfg.saturation_rate) + 2 + 2)
    cost_ew = simulate_point_queues(curves, np.array([[1]], dtype=np.int8), cfg, 0)[0]
    assert cost_ew == pytest.approx(2 + 2 * (2 - cfg.saturation_rate))


def test_exhaustive_symmetric_reduction_is_exactly_twice_historical_adb():
    cfg = TrafficConfig(stochastic_arrivals=False)
    rng = np.random.default_rng(4)
    horizon = 45
    a, b = rng.uniform(0, 0.4, size=(2, horizon))
    four = np.vstack([a, a, b, b])
    reduced = exhaustive_plan_costs(four, cfg, elapsed=8, current_group=0)
    original = plan_costs(a, b, cfg, elapsed=8, horizon=horizon)
    assert np.allclose(reduced, 2 * original, atol=1e-10, rtol=0)


def test_optimized_continuation_records_exhaustive_counterexample():
    """Future asymmetric work makes generalized exhaustive continuation suboptimal."""
    cfg = TrafficConfig(stochastic_arrivals=False)
    horizon = 50
    curves = np.zeros((4, horizon))
    curves[:, 0] = [0, 5, 15, 5]
    curves[0, 33] = 10
    curves[2, 8] = 12
    curves[2, 23] = 3
    curves[2, 32] = 4
    exhaustive = exhaustive_plan_costs(curves, cfg, 8, 0)
    optimal = optimal_plan_values(curves, cfg, 8, 0, grid=1)
    ex_gap = exhaustive[0] - exhaustive[1:].min()
    keep, switch = optimal.q_values()
    assert ex_gap > 0                         # exhaustive construction keeps first
    assert switch - keep < 0                  # optimized continuation switches first
    assert optimal.costs.min() < exhaustive.min() - 10


def test_first_switch_delays_include_switch_now_and_no_switch():
    cfg = TrafficConfig()
    patterns = _patterns(8, 20, cfg.green_min, cfg.green_max,
                         cfg.yellow + cfg.all_red, 1)
    delays = first_switch_delays(patterns)
    assert 0 in delays and 20 in delays
    assert np.all(delays >= 0)


def test_vectorized_four_ctm_matches_direct_environment_schedule():
    cfg = TrafficConfig(horizon=40, stochastic_arrivals=False)
    env = _env4(cfg, queues=(1, 0, 2, 1), rates=(0.1, 0.2, 0.15, 0.05), elapsed=8)
    env.density[0] = _place(cfg, 3, 2, cfg.critical_density)
    env.density[2] = _place(cfg, 4, 0)
    patterns = _patterns(8, 30, cfg.green_min, cfg.green_max,
                         cfg.yellow + cfg.all_red, 2)
    pattern = patterns[len(patterns) // 2]
    rates = np.repeat(env.demand_rate()[None, :], 30, axis=0)
    reference = simulate_four_ctm(env.density, env.source_queue,
                                  pattern[None, :], rates, cfg, 0)[0]
    for action, rate in zip(schedule_actions(pattern), rates):
        env.step(action, arrivals=rate * cfg.dt)
    assert env.total_vehicle_seconds == pytest.approx(reference, abs=1e-9)


def test_four_ctm_planner_reduces_to_two_identical_copies():
    cfg = TrafficConfig(horizon=40, stochastic_arrivals=False)
    rho_a = _place(cfg, 3, 4, cfg.critical_density)
    rho_b = _place(cfg, 6, 0)
    env2 = CTMIntersection(cfg)
    env2.reset(seed=0, demand=[0.1, 0.2], profile="constant")
    env2.density[:] = [rho_a, rho_b]
    env2.source_queue[:] = [1, 2]
    env2.signal.elapsed = 8
    env4 = _env4(cfg, queues=(1, 1, 2, 2), rates=(0.1, 0.1, 0.2, 0.2), elapsed=8)
    env4.density[:] = [rho_a, rho_a, rho_b, rho_b]
    q2 = CTMPlanner(horizon=30, grid=1).q_values(env2)
    q4 = FourApproachCTMPlanner(horizon=30, grid=1).q_values(env4)
    assert q4 == pytest.approx(tuple(2 * value for value in q2), abs=1e-8)


def test_rule_handles_within_phase_asymmetry_and_empty_partner():
    cfg = TrafficConfig(stochastic_arrivals=False)
    loaded_red = _env4(cfg, elapsed=8)
    loaded_red.density[:] = [_place(cfg, n) for n in (1, 0, 12, 12)]
    loaded_green = _env4(cfg, elapsed=8)
    loaded_green.density[:] = [_place(cfg, n) for n in (12, 0, 1, 1)]
    rule = FourApproachArrivalRule(horizon=40, grid=1)
    assert rule.act(loaded_red) == 1
    assert rule.act(loaded_green) == 0


def test_rule_respects_legal_actions_through_closed_loop():
    cfg = TrafficConfig(horizon=180, stochastic_arrivals=False)
    env = FourApproachIntersection(cfg)
    env.reset(demand=DemandSpec(base=(0.28, 0.05, 0.19, 0.11), profile="variable"))
    rule = FourApproachArrivalRule(horizon=35, grid=2)
    for _ in range(cfg.horizon):
        action = rule.act(env)
        assert env.signal.legal_actions()[action]
        env.step(action)


def test_invalid_views_continuations_and_shapes_are_rejected():
    cfg = TrafficConfig()
    with pytest.raises(ValueError):
        FourApproachArrivalRule(view=("full", "full"))
    with pytest.raises(ValueError):
        FourApproachArrivalRule(continuation="invented")
    with pytest.raises(ValueError):
        FourApproachArrivalRule(horizon=0)
    with pytest.raises(ValueError):
        FourApproachCTMPlanner(grid=0)
    with pytest.raises(ValueError):
        optimal_plan_values(np.zeros((4, 4)), cfg, 8, 0, grid=0)
    with pytest.raises(ValueError):
        simulate_point_queues(np.zeros((2, 4)), np.zeros((1, 4)), cfg, 0)
    with pytest.raises(ValueError):
        simulate_four_ctm(np.zeros((4, cfg.n_cells)), np.zeros(4),
                          np.zeros((1, 3)), np.zeros((2, 4)), cfg, 0)
