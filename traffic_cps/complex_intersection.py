"""Four-approach (North/South/East/West) CTM intersection prototype (Dec 2026 extension).

Scope
-----
This module is an *independent, additive* prototype. It does not change the original
two-approach model in ``traffic_cps.core``. It asks whether the same physical and
formal machinery carries over when four approaches compete for the intersection:

* four one-lane approaches N, S, E, W, each with its own finite-volume road, its own
  exogenous demand and its own virtual (unbounded) upstream source queue;
* two non-conflicting through phases: NS (N and S green together) and EW;
* no turning movements, no pedestrians, no lane changes, no downstream junctions and
  no interaction between opposing through movements (they do not conflict).

What is reused unchanged
------------------------
* ``TrafficConfig``: the physical parameters and their validation (CFL, positive
  parameters, saturation <= fundamental-diagram capacity, legal phase durations).
* ``SignalController``: the timed automaton. Its "A" phases are interpreted as the NS
  phase group and its "B" phases as the EW group. Minimum/maximum green, yellow and
  all-red clearance, and the legal-action mask are therefore *identical* to the
  two-approach model, and conflicting greens are structurally impossible.
* The Godunov/CTM flux rules: sending ``min(C, v_f rho)``, receiving
  ``min(C, w (rho_jam - rho))``, admission from the source queue limited by the first
  cell's receiving flow, stop-line discharge ``min(send, s)`` only while the approach's
  phase group is green. The update is evaluated in the same order as
  ``CTMIntersection.step``, vectorised over the four approaches.

Units: seconds, meters, vehicles; densities veh/m/lane; rates veh/s.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .core import Phase, SignalController, TrafficConfig

APPROACHES = ("N", "S", "E", "W")
N_APPROACH = 4
# Phase group index used by SignalController.green_approach: 0 = "A" = NS, 1 = "B" = EW.
PHASE_GROUPS = {0: (0, 1), 1: (2, 3)}
GROUP_NAMES = {0: "NS", 1: "EW"}
APPROACH_GROUP = np.array([0, 0, 1, 1])


def served_mask(group):
    """Boolean mask over (N, S, E, W) of approaches that may discharge for a served group."""
    mask = np.zeros(N_APPROACH, dtype=bool)
    if group is not None:
        mask[list(PHASE_GROUPS[group])] = True
    return mask


@dataclass(frozen=True)
class DemandSpec:
    """Exogenous demand for the four approaches.

    profile:
      * ``"constant"``: ``base`` rates for all time;
      * ``"variable"``: 60 s high/low blocks shifting demand between the NS and EW
        groups (the four-approach analogue of the original "variable" profile; the
        same +0.085 / -0.07 veh/s biases are applied to each approach of a group);
      * ``"wave"``: sinusoidal modulation, period 2*pi*38 s, with phase offsets that
        are equal within a group and shifted by 2.3 rad between groups;
      * ``"table"``: an explicit per-second rate table ``table`` of shape (T, 4),
        e.g. a demand profile derived from observed traffic (see
        ``scripts/prepare_ngsim_lankershim.py``). After the last row the last row is
        held (documented, explicit).
    """
    base: tuple = (0.22, 0.22, 0.22, 0.22)
    profile: str = "constant"
    table: np.ndarray | None = None

    def __post_init__(self):
        if self.profile not in ("constant", "variable", "wave", "table"):
            raise ValueError(f"Unknown demand profile {self.profile!r}")
        b = np.asarray(self.base, dtype=float)
        if b.shape != (N_APPROACH,) or np.min(b) < 0 or not np.all(np.isfinite(b)):
            raise ValueError("base demand must be four nonnegative finite rates (N, S, E, W)")
        if self.profile == "table":
            tab = np.asarray(self.table, dtype=float)
            if tab.ndim != 2 or tab.shape[1] != N_APPROACH or tab.shape[0] < 1:
                raise ValueError("table demand must have shape (T, 4)")
            if np.min(tab) < 0 or not np.all(np.isfinite(tab)):
                raise ValueError("table demand must be nonnegative and finite")
        elif self.table is not None:
            raise ValueError("table given for a non-table profile")

    def rate(self, t_seconds):
        b = np.asarray(self.base, dtype=float)
        if self.profile == "constant":
            return b.copy()
        if self.profile == "table":
            tab = np.asarray(self.table, dtype=float)
            return tab[min(int(t_seconds), tab.shape[0] - 1)].copy()
        if self.profile == "wave":
            offset = np.where(APPROACH_GROUP == 0, 0.0, 2.3)
            return np.maximum(0.03, b * (1.0 + 0.50 * np.sin(t_seconds / 38.0 + offset)))
        bias = 0.085 if int(t_seconds // 60) % 2 == 0 else -0.07
        sign = np.where(APPROACH_GROUP == 0, 1.0, -1.0)
        return np.maximum(0.04, b + sign * bias)


class FourApproachIntersection:
    """Four one-lane approaches, two non-conflicting phase groups, conservative CTM."""

    def __init__(self, cfg: TrafficConfig | None = None):
        self.cfg = cfg or TrafficConfig()
        self.reset(0)

    # ---------------------------------------------------------------- episode set-up
    def reset(self, seed=0, demand: DemandSpec | None = None, initial_density=None,
              initial_queue=None, start_group=0):
        """Start an episode.

        ``demand=None`` draws each approach's base rate uniformly from [0.18, 0.29]
        veh/s (the original range) with a ``"variable"`` profile, from ``seed``.
        ``start_group`` 0 starts in NS green, 1 in EW green (elapsed 0 in both cases).
        """
        self.rng = np.random.default_rng(seed)
        self.t = 0
        n = self.cfg.n_cells
        self.density = np.zeros((N_APPROACH, n), dtype=np.float64)
        if initial_density is not None:
            arr = np.array(initial_density, dtype=float)
            if arr.shape != self.density.shape or np.min(arr) < 0 or np.max(arr) > self.cfg.jam_density:
                raise ValueError("Invalid initial density: need shape (4, n_cells) in [0, rho_jam]")
            self.density[...] = arr
        self.source_queue = np.zeros(N_APPROACH, dtype=np.float64)
        if initial_queue is not None:
            q = np.array(initial_queue, dtype=float)
            if q.shape != (N_APPROACH,) or np.min(q) < 0:
                raise ValueError("Invalid initial source queue: need four nonnegative values")
            self.source_queue[...] = q
        if demand is None:
            demand = DemandSpec(base=tuple(self.rng.uniform(0.18, 0.29, size=N_APPROACH)),
                                profile="variable")
        self.demand = demand
        self.signal = SignalController(self.cfg)
        if start_group not in (0, 1):
            raise ValueError("start_group must be 0 (NS) or 1 (EW)")
        if start_group == 1:
            self.signal.phase = self.signal.last_served = Phase.B_GREEN
        self.initial_vehicles = self.total_vehicle_count
        self.cumulative_arrivals = np.zeros(N_APPROACH)
        self.cumulative_departures = np.zeros(N_APPROACH)
        self.total_vehicle_seconds = 0.0
        self.history = []
        return self.observation()

    # ---------------------------------------------------------------- physics helpers
    def demand_rate(self, t=None):
        """Exogenous mean arrival rate (veh/s) at step ``t`` (default: now)."""
        return self.demand.rate((self.t if t is None else t) * self.cfg.dt)

    def receive(self, rho):
        return np.minimum(self.cfg.capacity, self.cfg.wave_speed * (self.cfg.jam_density - rho))

    def send(self, rho):
        return np.minimum(self.cfg.capacity, self.cfg.free_speed * rho)

    @property
    def road_vehicle_count(self):
        return self.density.sum(axis=1) * self.cfg.dx

    @property
    def total_vehicle_count(self):
        return float(np.sum(self.road_vehicle_count + self.source_queue))

    @property
    def congested_vehicle_count(self):
        """Per-approach vehicles above critical density plus the source queue (as in core)."""
        return (np.maximum(self.density - self.cfg.critical_density, 0).sum(axis=1)
                * self.cfg.dx + self.source_queue)

    @property
    def green_group(self):
        return self.signal.green_approach

    def observation(self):
        """Candidate RL observation (not used for training in this prototype).

        4 x n_cells normalised densities, 4 normalised source queues, 4 normalised
        visible rates, 6-way phase one-hot and the normalised phase clock:
        4 n + 15 features (55 for the reference 10-cell roads).
        """
        cfg = self.cfg
        return np.concatenate([
            (self.density / cfg.jam_density).ravel(),
            np.clip(self.source_queue / cfg.boundary_queue_limit, 0., 3.),
            self.demand_rate() / cfg.saturation_rate,
            np.eye(6)[int(self.signal.phase)],
            [self.signal.elapsed / cfg.green_max],
        ]).astype(np.float32)

    @property
    def observation_dim(self):
        return N_APPROACH * self.cfg.n_cells + 15

    # ---------------------------------------------------------------- dynamics
    def step(self, action: int, arrivals=None):
        """Advance one interval ``dt``.

        ``arrivals`` (optional, length 4) overrides the exogenous arrivals this step;
        by default they are Poisson(rate * dt) draws, or rate * dt when
        ``cfg.stochastic_arrivals`` is False. Returns (obs, cost, truncated, info);
        cost is the pre-step occupancy in vehicle-seconds.
        """
        cfg = self.cfg
        before = self.total_vehicle_count
        phase_before, clock_before = self.signal.phase, self.signal.elapsed
        legal_before = self.signal.legal_actions().copy()
        rate = self.demand_rate()
        if arrivals is None:
            arrivals = (self.rng.poisson(rate * cfg.dt).astype(float)
                        if cfg.stochastic_arrivals else rate * cfg.dt)
        else:
            arrivals = np.asarray(arrivals, dtype=float)
            if arrivals.shape != (N_APPROACH,) or np.min(arrivals) < 0:
                raise ValueError("arrivals must be four nonnegative values")
        group, active_phase = self.signal.step(action)
        green = served_mask(group)

        n = cfg.n_cells
        flow = np.zeros((N_APPROACH, n + 1))
        send, recv = self.send(self.density), self.receive(self.density)
        available = (self.source_queue + arrivals) / cfg.dt
        flow[:, 0] = np.minimum(available, recv[:, 0])
        flow[:, 1:n] = np.minimum(send[:, :-1], recv[:, 1:])
        flow[:, n] = np.where(green, np.minimum(send[:, -1], cfg.saturation_rate), 0.0)

        self.source_queue += arrivals - flow[:, 0] * cfg.dt
        self.density += cfg.dt / cfg.dx * (flow[:, :-1] - flow[:, 1:])
        if (self.source_queue.min() < -1e-8 or self.density.min() < -1e-8
                or self.density.max() > cfg.jam_density + 1e-8):
            raise RuntimeError("CTM nonnegativity/jam invariant violated")
        self.density = np.clip(self.density, 0., cfg.jam_density)
        self.source_queue = np.maximum(0., self.source_queue)
        departures = flow[:, n] * cfg.dt
        self.cumulative_arrivals += arrivals
        self.cumulative_departures += departures
        self.t += 1
        self.total_vehicle_seconds += before * cfg.dt
        after = self.total_vehicle_count
        mass_error = after - (before + arrivals.sum() - departures.sum())
        if abs(mass_error) > 1e-7:
            raise RuntimeError(f"Vehicle conservation violated: {mass_error}")
        info = {
            "t": self.t * cfg.dt, "action": int(action),
            "phase": int(active_phase), "phase_before": int(phase_before),
            "clock_before": int(clock_before), "legal_actions_before": legal_before,
            "green_group": -1 if group is None else int(group),
            "served": green.copy(),
            "arrivals": arrivals.copy(), "departures": departures.copy(),
            "rates": rate.copy(),
            "density": self.density.copy(),
            "road_count": self.road_vehicle_count.copy(),
            "source_queue": self.source_queue.copy(),
            "congested_count": self.congested_vehicle_count.copy(),
            "vehicle_seconds": before * cfg.dt,
            "total_vehicle_count": after, "mass_error": float(mass_error),
        }
        self.history.append(info)
        truncated = self.t >= cfg.horizon
        return self.observation(), float(before * cfg.dt), truncated, info

    def clone(self):
        return copy.deepcopy(self)


# =================================================================== policies
class FixedTimeSplit:
    """Fixed-time control with (possibly different) NS and EW green durations.

    Requests the switch as soon as it is legal and the current green has lasted its
    planned duration. A planned green longer than ``green_max`` is cut at ``green_max``
    (the automaton forbids keeping). With equal splits <= ``green_max`` it is the
    original ``FixedTime`` policy.
    """

    def __init__(self, green_ns=22, green_ew=None):
        self.green = (int(green_ns), int(green_ns if green_ew is None else green_ew))

    def act(self, env):
        legal = env.signal.legal_actions()
        g = env.signal.green_approach
        if g is None:
            return 0
        if not legal[0]:          # forced switch at green_max (planned green > g_max)
            return 1
        return int(legal[1] and env.signal.elapsed >= self.green[g])


class GeneralizedMaxPressure:
    """Max-pressure-style baseline for two phase groups, subject to the automaton.

    Movement pressure is the approach's congested mass plus its source queue (the same
    quantity the two-approach ``MaxPressure`` uses; downstream pressure is zero because
    every approach discharges to an uncongested sink). Phase pressure aggregates the
    movements it serves:

    * ``aggregate="sum"`` (default): the standard max-pressure phase weight, the sum of
      the served movements' pressures (with unit saturation rate per lane);
    * ``aggregate="max"``: the critical (largest) movement of the phase, a
      critical-lane variant.

    Switch iff legal and P(other) > P(current) + margin. This is an engineering
    adaptation with clearance losses and min/max green, not the max-pressure stability
    theorem. With symmetric pairs, ``aggregate="sum"`` and ``margin = 2 m`` reproduce
    the two-approach ``MaxPressure(m)`` decisions exactly.
    """

    def __init__(self, margin=4.0, aggregate="sum"):
        if aggregate not in ("sum", "max"):
            raise ValueError("aggregate must be 'sum' or 'max'")
        self.margin, self.aggregate = float(margin), aggregate

    def pressures(self, env):
        q = env.congested_vehicle_count
        f = np.sum if self.aggregate == "sum" else np.max
        return np.array([f(q[list(PHASE_GROUPS[g])]) for g in (0, 1)])

    def act(self, env):
        legal = env.signal.legal_actions()
        if not legal[1]:
            return 0
        if not legal[0]:
            return 1
        p = self.pressures(env)
        cur = env.signal.green_approach
        return int(p[1 - cur] > p[cur] + self.margin)


# =================================================================== evaluation
def _runs(seq):
    """Run-length encode a sequence: list of (value, length)."""
    out = []
    for v in seq:
        if out and out[-1][0] == v:
            out[-1][1] += 1
        else:
            out.append([v, 1])
    return [(v, n) for v, n in out]


def monitor4(trace, cfg: TrafficConfig, service_window=50, min_congestion=2.0,
             initial_elapsed=0):
    """Finite-trace monitors computed independently from the logged trace.

    * ``conflicting_green_violations``: steps in which an NS and an EW approach both
      discharge or are both marked served (checked from the per-approach served mask
      and from actual departures, not from the phase variable).
    * ``signal_action_violations``: logged actions that were not legal.
    * ``min_green_violations`` / ``max_green_violations``: completed green intervals
      shorter than g_min or longer than g_max, from run lengths of the served group.
      The first interval also counts ``initial_elapsed`` steps before the trace; the
      last, truncated interval is only checked against g_max.
    * ``clearance_violations``: completed non-green intervals between greens whose
      length differs from yellow + all-red, or a green followed by the *same* group.
    * capacity: G(Q_limit - Q_i >= 0) for every approach; robustness is the minimum
      margin and ``queue_capacity_violation_steps`` counts steps with any violation.
    * service: G(congested_i > c -> F_[0,W] green_i) per approach (time to receive a
      green, not a guarantee of discharge), as in ``evaluation.monitor``.
    """
    if not trace:
        raise ValueError("Empty trace")
    served = np.array([r["served"] for r in trace], dtype=bool)
    dep = np.array([r["departures"] for r in trace], dtype=float)
    groups = [r["green_group"] for r in trace]
    queues = np.array([r["source_queue"] for r in trace], dtype=float)
    congested = np.array([r["congested_count"] for r in trace], dtype=float)
    mass = np.array([abs(r["mass_error"]) for r in trace], dtype=float)

    ns, ew = served[:, :2].any(axis=1), served[:, 2:].any(axis=1)
    dep_ns, dep_ew = (dep[:, :2] > 1e-12).any(axis=1), (dep[:, 2:] > 1e-12).any(axis=1)
    conflicts = int(np.sum(ns & ew) + np.sum(dep_ns & dep_ew & ~(ns & ew)))
    # Discharge only from served approaches
    unserved_discharge = int(np.sum((dep > 1e-12) & ~served))
    illegal = sum(int(not r["legal_actions_before"][r["action"]]) for r in trace)

    runs = _runs(groups)
    min_v = max_v = clear_v = 0
    for i, (g, length) in enumerate(runs):
        if g == -1:
            if 0 < i < len(runs) - 1:
                if length != cfg.yellow + cfg.all_red:
                    clear_v += 1
                if runs[i - 1][0] == runs[i + 1][0]:
                    clear_v += 1
            continue
        total = length + (initial_elapsed if i == 0 else 0)
        if total > cfg.green_max:
            max_v += 1
        if i < len(runs) - 1 and total < cfg.green_min:
            min_v += 1
    green_durations = [n + (initial_elapsed if i == 0 else 0)
                       for i, (g, n) in enumerate(runs) if g != -1]

    margin = cfg.boundary_queue_limit - queues
    nlook = int(round(service_window / cfg.dt))
    service_violations = antecedents = 0
    for i in range(len(trace) - nlook):
        for a in range(N_APPROACH):
            if congested[i, a] > min_congestion:
                antecedents += 1
                if not served[i:i + nlook + 1, a].any():
                    service_violations += 1
    return {
        "conflicting_green_violations": conflicts,
        "unserved_discharge_violations": unserved_discharge,
        "signal_action_violations": int(illegal),
        "min_green_violations": int(min_v),
        "max_green_violations": int(max_v),
        "clearance_violations": int(clear_v),
        "signal_safety_sat": conflicts == 0 and unserved_discharge == 0 and illegal == 0
                             and min_v == 0 and max_v == 0 and clear_v == 0,
        "min_green_duration": int(min(green_durations)) if green_durations else 0,
        "max_green_duration": int(max(green_durations)) if green_durations else 0,
        "queue_capacity_sat": bool(np.min(margin) >= -1e-9),
        "queue_capacity_violation_steps": int(np.sum((margin < -1e-9).any(axis=1))),
        "queue_capacity_robustness_vehicles": float(np.min(margin)),
        "service_window_sat": service_violations == 0,
        "service_window_violations": int(service_violations),
        "service_window_antecedents": int(antecedents),
        "max_mass_balance_residual": float(np.max(mass)),
    }


def rollout4(policy, cfg: TrafficConfig, seed=0, demand: DemandSpec | None = None, **reset_kw):
    """Simulate one episode and return (metrics dict, trace)."""
    env = FourApproachIntersection(cfg)
    env.reset(seed=seed, demand=demand, **reset_kw)
    trace = []
    while env.t < cfg.horizon:
        _, _, _, info = env.step(policy.act(env))
        trace.append(info)
    mon = monitor4(trace, cfg)
    dens = np.array([r["density"] for r in trace])
    q = np.array([r["source_queue"] for r in trace])
    cong = np.array([r["congested_count"] for r in trace])
    occ = np.array([r["road_count"] + r["source_queue"] for r in trace])
    end_error = (env.total_vehicle_count - env.initial_vehicles
                 - env.cumulative_arrivals.sum() + env.cumulative_departures.sum())
    rec = {
        "seed": seed, "profile": env.demand.profile,
        "total_vehicle_seconds": env.total_vehicle_seconds,
        "mean_vehicles_in_system": env.total_vehicle_seconds / (cfg.horizon * cfg.dt),
        "throughput_vehicles": float(env.cumulative_departures.sum()),
        "arrival_vehicles": float(env.cumulative_arrivals.sum()),
        "end_vehicles": env.total_vehicle_count,
        "switches": int(sum(r["phase_before"] in (Phase.A_GREEN, Phase.B_GREEN)
                            and r["action"] == 1 for r in trace)),
        "cumulative_mass_error": float(end_error),
    }
    for i, name in enumerate(APPROACHES):
        rec[f"mean_density_{name}"] = float(dens[:, i].mean())
        rec[f"max_density_{name}"] = float(dens[:, i].max())
        rec[f"mean_occupancy_{name}"] = float(occ[:, i].mean())
        rec[f"max_source_queue_{name}"] = float(q[:, i].max())
        rec[f"max_congested_{name}"] = float(cong[:, i].max())
        rec[f"throughput_{name}"] = float(env.cumulative_departures[i])
        rec[f"arrivals_{name}"] = float(env.cumulative_arrivals[i])
    rec.update(mon)
    return rec, trace


def evaluate4(policies: dict, cfg: TrafficConfig, scenarios: dict, seeds):
    """Evaluate every policy on every (scenario, seed) with identical arrival streams.

    ``scenarios`` maps a name to a ``DemandSpec`` (or None for the random default).
    Arrival draws depend only on (seed, demand), never on the policy, so all policies
    see the same stream for each (scenario, seed).
    """
    rows = []
    for sname, spec in scenarios.items():
        for seed in seeds:
            for pname, pol in policies.items():
                rec, _ = rollout4(pol, cfg, seed=seed, demand=spec)
                rec.update(policy=pname, scenario=sname)
                rows.append(rec)
    return pd.DataFrame(rows)


def degree_of_saturation(rates, cfg: TrafficConfig):
    """Critical flow ratio Y = sum over phase groups of max_i(lambda_i)/s, and the
    cycle-feasibility bound (1 - Y) * C >= lost time per cycle for a given cycle C.

    Two approaches in the same group discharge in parallel, so only the larger demand
    of each group consumes green time. Y >= 1 means no signal timing can serve the
    demand even without clearance losses.
    """
    r = np.asarray(rates, dtype=float)
    y = np.array([r[list(PHASE_GROUPS[g])].max() for g in (0, 1)]) / cfg.saturation_rate
    return float(y.sum()), y
