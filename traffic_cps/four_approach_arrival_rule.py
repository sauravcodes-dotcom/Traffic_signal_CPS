"""Four-approach arrival-curve switching and deterministic CTM reference.

The reduced model retains independent N/S/E/W point queues.  A green phase serves
both approaches in its group simultaneously, but each approach has its own saturation
constraint; unused service is never shared.  The default rule minimizes over every
legal reduced schedule.  A generalized exhaustive continuation is retained only as a
diagnostic and as the exact symmetric reduction of the historical two-approach ADB.
"""
from __future__ import annotations

from dataclasses import dataclass
from time import perf_counter

import numpy as np

from .arrival_rule import VIEWS, arrival_curve
from .planner import _patterns


def _views4(view) -> tuple[str, str, str, str]:
    views = (view,) * 4 if isinstance(view, str) else tuple(view)
    if len(views) != 4 or any(v not in VIEWS for v in views):
        raise ValueError(f"view must be one of {VIEWS} or four such values")
    return views


def four_arrival_curves(env, horizon: int, view="full") -> np.ndarray:
    """Return stop-line arrival mass with shape ``(4, horizon)`` in N/S/E/W order."""
    horizon = int(horizon)
    if horizon <= 0:
        raise ValueError("horizon must be positive")
    views = _views4(view)
    rate = np.asarray(env.demand_rate(), dtype=float)
    return np.array([
        arrival_curve(env.density[i], env.source_queue[i], rate[i], env.cfg, horizon, views[i])
        for i in range(4)
    ])


def _validate_curves(curves, horizon=None) -> np.ndarray:
    arr = np.asarray(curves, dtype=float)
    if arr.ndim != 2 or arr.shape[0] != 4 or arr.shape[1] < 1:
        raise ValueError("curves must have shape (4, horizon)")
    if horizon is not None and arr.shape[1] != int(horizon):
        raise ValueError("curve horizon mismatch")
    if not np.isfinite(arr).all() or np.any(arr < 0):
        raise ValueError("arrival curves must be finite and nonnegative")
    return arr


def first_switch_delays(patterns: np.ndarray) -> np.ndarray:
    """Number of initially served steps before the first clearance in each pattern."""
    patterns = np.asarray(patterns)
    if patterns.ndim != 2:
        raise ValueError("patterns must be two-dimensional")
    switched = patterns < 0
    first = np.argmax(switched, axis=1)
    return np.where(switched.any(axis=1), first, patterns.shape[1]).astype(int)


def simulate_point_queues(curves, patterns, cfg, current_group: int) -> np.ndarray:
    """Post-service total queueing cost for each relative served-group schedule."""
    arrivals = _validate_curves(curves)
    patterns = np.asarray(patterns, dtype=np.int8)
    if patterns.ndim != 2 or patterns.shape[1] != arrivals.shape[1]:
        raise ValueError("patterns must have shape (schedules, horizon)")
    if current_group not in (0, 1):
        raise ValueError("current_group must be 0 (NS) or 1 (EW)")
    schedules, horizon = patterns.shape
    queue = np.zeros((schedules, 4), dtype=float)
    cost = np.zeros(schedules, dtype=float)
    mu = cfg.saturation_rate * cfg.dt
    group_of = np.array([0, 0, 1, 1])
    for k in range(horizon):
        queue += arrivals[:, k]
        relative = patterns[:, k]
        actual = np.where(relative < 0, -1,
                          np.where(relative == 0, current_group, 1 - current_group))
        served = actual[:, None] == group_of[None, :]
        queue -= np.where(served, np.minimum(queue, mu), 0.0)
        cost += queue.sum(axis=1) * cfg.dt
    return cost


@dataclass(frozen=True)
class PlanValues:
    """Minimum reduced costs indexed by the first-switch delay."""

    delays: np.ndarray
    costs: np.ndarray
    schedule_indices: np.ndarray
    schedule_count: int

    def q_values(self) -> tuple[float | None, float | None]:
        switch = self.costs[self.delays == 0]
        keep = self.costs[self.delays > 0]
        return ((float(keep.min()) if len(keep) else None),
                (float(switch.min()) if len(switch) else None))


def optimal_plan_values(curves, cfg, elapsed: int, current_group: int,
                        horizon: int | None = None, grid: int = 1) -> PlanValues:
    """Minimize four-queue cost for each legal first-switch time."""
    arrivals = _validate_curves(curves, horizon)
    horizon = arrivals.shape[1]
    if int(grid) <= 0:
        raise ValueError("grid must be positive")
    patterns = _patterns(int(elapsed), horizon, cfg.green_min, cfg.green_max,
                         cfg.yellow + cfg.all_red, int(grid))
    costs = simulate_point_queues(arrivals, patterns, cfg, current_group)
    delay = first_switch_delays(patterns)
    unique = np.unique(delay)
    indices = np.array([np.flatnonzero(delay == d)[np.argmin(costs[delay == d])]
                        for d in unique], dtype=int)
    return PlanValues(unique, costs[indices], indices, int(len(patterns)))


def exhaustive_plan_costs(curves, cfg, elapsed: int, current_group: int,
                          horizon: int | None = None, eps: float = 1e-9) -> np.ndarray:
    """Generalized exhaustive-continuation costs for first-switch delays ``c``.

    Candidate ``c`` keeps the initial group for ``c`` steps and then clears.  Later
    phases end only when both served queues are empty and the other group has work
    after minimum green, or at maximum green.  This is a diagnostic, not an
    optimality assertion.
    """
    arrivals = _validate_curves(curves, horizon)
    horizon = arrivals.shape[1]
    if current_group not in (0, 1):
        raise ValueError("current_group must be 0 or 1")
    cmax = max(0, cfg.green_max - int(elapsed))
    delays = np.arange(cmax + 1)
    plans = len(delays)
    queue = np.zeros((plans, 4), dtype=float)
    group = np.full(plans, current_group, dtype=int)
    first = delays > 0
    clear = ~first
    clock = np.zeros(plans, dtype=int)
    cost = np.zeros(plans)
    group_of = np.array([0, 0, 1, 1])
    mu = cfg.saturation_rate * cfg.dt
    lost = cfg.yellow + cfg.all_red
    for k in range(horizon):
        end_first = first & (k >= delays)
        first[end_first], clear[end_first], clock[end_first] = False, True, 0
        done = clear & (clock >= lost)
        clear[done], group[done], clock[done] = False, 1 - group[done], 0
        served_members = group[:, None] == group_of[None, :]
        own_empty = np.all(np.where(served_members, queue, 0.0) <= eps, axis=1)
        other_has_work = np.any(np.where(~served_members, queue, 0.0) > eps, axis=1)
        end = (~clear & ~first & (((clock >= cfg.green_min) & own_empty & other_has_work)
                                  | (clock >= cfg.green_max)))
        clear[end], clock[end] = True, 0
        queue += arrivals[:, k]
        served_members = group[:, None] == group_of[None, :]
        queue -= np.where((~clear)[:, None] & served_members,
                          np.minimum(queue, mu), 0.0)
        cost += queue.sum(axis=1) * cfg.dt
        clock += 1
    return cost


def simulate_four_ctm(rho0, q0, relative_patterns, rates, cfg, current_group: int) -> np.ndarray:
    """Exact deterministic four-approach CTM cost for relative legal schedules."""
    patterns = np.asarray(relative_patterns, dtype=np.int8)
    rates = np.asarray(rates, dtype=float)
    rho0 = np.asarray(rho0, dtype=float)
    q0 = np.asarray(q0, dtype=float)
    if patterns.ndim != 2 or rates.shape != (patterns.shape[1], 4):
        raise ValueError("rates must have shape (horizon, 4)")
    if rho0.shape != (4, cfg.n_cells) or q0.shape != (4,):
        raise ValueError("rho0/q0 must have shapes (4,n_cells)/(4,)")
    if (not np.isfinite(rates).all() or not np.isfinite(rho0).all()
            or not np.isfinite(q0).all() or np.any(rates < 0) or np.any(rho0 < 0)
            or np.any(rho0 > cfg.jam_density)
            or np.any(q0 < 0)):
        raise ValueError("CTM state and rates must be physically nonnegative/admissible")
    schedules, horizon = patterns.shape
    rho = np.repeat(rho0[None], schedules, axis=0)
    queue = np.repeat(q0[None], schedules, axis=0)
    cost = np.zeros(schedules)
    group_of = np.array([0, 0, 1, 1])
    dt, dx = cfg.dt, cfg.dx
    for k in range(horizon):
        cost += (rho.sum(axis=(1, 2)) * dx + queue.sum(axis=1)) * dt
        arrivals = rates[k] * dt
        send = np.minimum(cfg.capacity, cfg.free_speed * rho)
        receive = np.minimum(cfg.capacity, cfg.wave_speed * (cfg.jam_density - rho))
        f_in = np.minimum((queue + arrivals[None, :]) / dt, receive[:, :, 0])
        f_internal = np.minimum(send[:, :, :-1], receive[:, :, 1:])
        relative = patterns[:, k]
        actual = np.where(relative < 0, -1,
                          np.where(relative == 0, current_group, 1 - current_group))
        served = actual[:, None] == group_of[None, :]
        f_out = np.minimum(send[:, :, -1], cfg.saturation_rate) * served
        flux = np.concatenate([f_in[:, :, None], f_internal, f_out[:, :, None]], axis=2)
        queue = np.maximum(0.0, queue + arrivals[None, :] - f_in * dt)
        rho = np.clip(rho + dt / dx * (flux[:, :, :-1] - flux[:, :, 1:]),
                      0.0, cfg.jam_density)
    return cost


class FourApproachCTMPlanner:
    """Deterministic finite-horizon schedule enumerator for the four-arm CTM."""

    def __init__(self, horizon=60, grid=1, forecast="current"):
        if forecast not in ("current", "profile"):
            raise ValueError("forecast must be 'current' or 'profile'")
        self.horizon = int(horizon)
        self.grid = int(grid)
        if self.horizon <= 0 or self.grid <= 0:
            raise ValueError("horizon and grid must be positive")
        self.forecast = forecast

    def rates(self, env):
        if self.forecast == "current":
            return np.repeat(env.demand_rate()[None, :], self.horizon, axis=0)
        return np.array([env.demand_rate(env.t + k) for k in range(self.horizon)])

    def q_values(self, env, rates=None):
        group = env.signal.green_approach
        if group is None:
            raise ValueError("planner decisions are defined only during green")
        patterns = _patterns(env.signal.elapsed, self.horizon, env.cfg.green_min,
                             env.cfg.green_max, env.cfg.yellow + env.cfg.all_red, self.grid)
        lam = self.rates(env) if rates is None else np.asarray(rates, dtype=float)
        costs = simulate_four_ctm(env.density, env.source_queue, patterns, lam, env.cfg, group)
        switched = patterns[:, 0] < 0
        legal = env.signal.legal_actions()
        keep = float(costs[~switched].min()) if legal[0] and (~switched).any() else None
        switch = float(costs[switched].min()) if legal[1] and switched.any() else None
        return keep, switch

    def act(self, env):
        legal = env.signal.legal_actions()
        if not legal[1]:
            return 0
        if not legal[0]:
            return 1
        keep, switch = self.q_values(env)
        return int(switch < keep - 1e-9)


class FourApproachArrivalRule:
    """Four-curve switching rule with optimized or exhaustive reduced continuation."""

    def __init__(self, view="full", horizon=60, grid=1, continuation="optimal"):
        if continuation not in ("optimal", "exhaustive"):
            raise ValueError("continuation must be 'optimal' or 'exhaustive'")
        self.views = _views4(view)
        self.view = view
        self.horizon = int(horizon)
        self.grid = int(grid)
        if self.horizon <= 0 or self.grid <= 0:
            raise ValueError("horizon and grid must be positive")
        self.continuation = continuation

    def curves(self, env):
        return four_arrival_curves(env, self.horizon, self.views)

    def plan_values(self, env) -> PlanValues:
        curves = self.curves(env)
        group = env.signal.green_approach
        if group is None:
            raise ValueError("rule decisions are defined only during green")
        if self.continuation == "optimal":
            return optimal_plan_values(curves, env.cfg, env.signal.elapsed, group,
                                       self.horizon, self.grid)
        costs = exhaustive_plan_costs(curves, env.cfg, env.signal.elapsed, group, self.horizon)
        delays = np.arange(len(costs))
        return PlanValues(delays, costs, np.arange(len(costs)), len(costs))

    def q_values(self, env):
        return self.plan_values(env).q_values()

    def timed_q_values(self, env):
        start = perf_counter()
        keep, switch = self.q_values(env)
        return keep, switch, perf_counter() - start

    def act(self, env):
        legal = env.signal.legal_actions()
        if not legal[1]:
            return 0
        if not legal[0]:
            return 1
        keep, switch = self.q_values(env)
        return int(switch < keep - 1e-9)


__all__ = [
    "FourApproachArrivalRule",
    "FourApproachCTMPlanner",
    "PlanValues",
    "exhaustive_plan_costs",
    "first_switch_delays",
    "four_arrival_curves",
    "optimal_plan_values",
    "simulate_four_ctm",
    "simulate_point_queues",
]
