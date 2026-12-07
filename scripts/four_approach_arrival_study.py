#!/usr/bin/env python3
"""Compact deterministic study of four-approach arrival-curve switching."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from time import perf_counter

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from traffic_cps.arrival_rule import plan_costs  # noqa: E402
from traffic_cps.complex_intersection import DemandSpec, FourApproachIntersection  # noqa: E402
from traffic_cps.core import TrafficConfig  # noqa: E402
from traffic_cps.four_approach_arrival_rule import (  # noqa: E402
    FourApproachArrivalRule,
    FourApproachCTMPlanner,
    exhaustive_plan_costs,
    optimal_plan_values,
)


HORIZON = 40
GRID = 1
TIE_TOL = 1.0


def place_queued(cfg, vehicles):
    rho = np.zeros(cfg.n_cells)
    remaining = float(vehicles)
    for cell in range(cfg.n_cells - 1, -1, -1):
        put = min(remaining, cfg.jam_density * cfg.dx)
        rho[cell] = put / cfg.dx
        remaining -= put
        if remaining <= 1e-12:
            return rho
    raise ValueError("queued mass exceeds road storage")


def add_platoon(rho, cfg, mass, tau):
    if mass <= 0:
        return
    if tau == 0:
        rho[:] += place_queued(cfg, mass)
        return
    cell = cfg.n_cells - 1 - int(tau)
    if cell < 0 or mass > cfg.critical_density * cfg.dx + 1e-12:
        raise ValueError("free-flow platoon must fit one physical cell")
    rho[cell] += mass / cfg.dx


def build_cases(cfg):
    cases = []

    # Pairwise-symmetric reductions: identical N/S and E/W states.
    for age in (8, 20, 39):
        for red_mass in (2.0, 5.0, 8.0):
            for tau in (0, 3, 6, 8):
                rho = np.zeros((4, cfg.n_cells))
                for i in (0, 1):
                    add_platoon(rho[i], cfg, 0.5, tau)
                rho[2] = place_queued(cfg, red_mass)
                rho[3] = place_queued(cfg, red_mass)
                cases.append(dict(
                    case_id=f"sym_a{age}_r{red_mass:g}_t{tau}", family="symmetric",
                    age=age, group=0, density=rho, source=np.zeros(4), rates=np.zeros(4),
                    detail=f"paired 0.5-vehicle green platoons at tau={tau}; red={red_mass:g}"))

    # Within-phase asymmetry and independently emptying partners.
    asymmetric = [
        ((1, 0, 8, 8), (0, 0, 0, 0), 8),
        ((8, 0, 1, 1), (0, 0, 0, 0), 8),
        ((1, 6, 8, 0), (0, 0, 0, 0), 8),
        ((6, 1, 0, 8), (0, 0, 0, 0), 20),
        ((4, 10, 2, 12), (0, 0, 0, 0), 8),
        ((10, 2, 12, 4), (0, 0, 0, 0), 20),
        ((0, 5, 15, 5), (0, 0, 0, 0), 39),
        ((5, 0, 5, 15), (0, 0, 0, 0), 8),
        ((2, 7, 6, 1), (0.05, 0.25, 0.12, 0.02), 8),
        ((7, 2, 1, 6), (0.25, 0.05, 0.02, 0.12), 20),
    ]
    for j, (mass, rates, age) in enumerate(asymmetric):
        rho = np.array([place_queued(cfg, n) for n in mass])
        cases.append(dict(
            case_id=f"asym_{j:02d}", family="within_phase_asymmetry", age=age,
            group=0, density=rho, source=np.zeros(4), rates=np.asarray(rates, float),
            detail=f"queued={mass}; rates={rates}"))

    # Different within-group stop-line arrival times, including mirrored EW green.
    timing = [
        (2, 7, (3, 6), 8, 0),
        (7, 2, (3, 6), 8, 0),
        (1, 8, (6, 3), 20, 0),
        (8, 1, (6, 3), 39, 0),
        (2, 6, (4, 7), 8, 1),
        (6, 2, (7, 4), 20, 1),
    ]
    for j, (tau0, tau1, red, age, group) in enumerate(timing):
        rho = np.zeros((4, cfg.n_cells))
        current = (0, 1) if group == 0 else (2, 3)
        other = (2, 3) if group == 0 else (0, 1)
        add_platoon(rho[current[0]], cfg, 0.5, tau0)
        add_platoon(rho[current[1]], cfg, 0.5, tau1)
        rho[other[0]] = place_queued(cfg, red[0])
        rho[other[1]] = place_queued(cfg, red[1])
        cases.append(dict(
            case_id=f"timing_{j:02d}", family="different_arrival_times", age=age,
            group=group, density=rho, source=np.zeros(4), rates=np.zeros(4),
            detail=f"current taus=({tau0},{tau1}); other queues={red}"))
    return cases


def strict_action(gap):
    return int(gap < -1e-9)


def evaluate_case(case, cfg):
    env = FourApproachIntersection(cfg)
    env.reset(demand=DemandSpec(base=tuple(case["rates"])),
              initial_density=case["density"], initial_queue=case["source"],
              start_group=case["group"])
    env.signal.elapsed = case["age"]

    rule = FourApproachArrivalRule(horizon=HORIZON, grid=GRID, continuation="optimal")
    start = perf_counter(); values = rule.plan_values(env); ac_runtime = perf_counter() - start
    ac_keep, ac_switch = values.q_values()
    ac_gap = ac_switch - ac_keep
    best_delay = int(values.delays[np.argmin(values.costs)])

    curves = rule.curves(env)
    start = perf_counter()
    exhaustive = exhaustive_plan_costs(curves, cfg, case["age"], case["group"], HORIZON)
    exhaustive_runtime = perf_counter() - start
    ex_keep, ex_switch = float(exhaustive[1:].min()), float(exhaustive[0])
    ex_gap = ex_switch - ex_keep

    planner = FourApproachCTMPlanner(horizon=HORIZON, grid=GRID)
    start = perf_counter(); ctm_keep, ctm_switch = planner.q_values(env); ctm_runtime = perf_counter() - start
    ctm_gap = ctm_switch - ctm_keep
    ac_action, ctm_action = strict_action(ac_gap), strict_action(ctm_gap)
    regret = abs(ctm_gap) if ac_action != ctm_action else 0.0

    symmetry_error = np.nan
    if case["family"] == "symmetric":
        old = plan_costs(curves[0], curves[2], cfg, case["age"], HORIZON)
        symmetry_error = float(np.max(np.abs(exhaustive - 2 * old)))

    return {
        "case_id": case["case_id"], "family": case["family"], "detail": case["detail"],
        "green_group": case["group"], "green_age_s": case["age"],
        "ac_keep_veh_s": ac_keep, "ac_switch_veh_s": ac_switch,
        "ac_gap_veh_s": ac_gap, "ac_action": ac_action, "ac_best_first_switch_delay_s": best_delay,
        "exhaustive_keep_veh_s": ex_keep, "exhaustive_switch_veh_s": ex_switch,
        "exhaustive_gap_veh_s": ex_gap, "exhaustive_action": strict_action(ex_gap),
        "ctm_keep_veh_s": ctm_keep, "ctm_switch_veh_s": ctm_switch,
        "ctm_gap_veh_s": ctm_gap, "ctm_action": ctm_action,
        "ctm_near_tie": abs(ctm_gap) <= TIE_TOL,
        "action_agreement": ac_action == ctm_action,
        "ctm_regret_veh_s": regret,
        "gap_error_veh_s": ac_gap - ctm_gap,
        "optimized_vs_exhaustive_action_agreement": ac_action == strict_action(ex_gap),
        "optimized_saving_vs_exhaustive_veh_s": float(exhaustive.min() - values.costs.min()),
        "symmetric_exhaustive_reduction_max_error": symmetry_error,
        "schedule_count": values.schedule_count,
        "ac_runtime_ms": 1000 * ac_runtime,
        "exhaustive_runtime_ms": 1000 * exhaustive_runtime,
        "ctm_runtime_ms": 1000 * ctm_runtime,
    }


def counterexample(cfg):
    curves = np.zeros((4, 50))
    curves[:, 0] = [0, 5, 15, 5]
    curves[0, 33] = 10
    curves[2, 8] = 12
    curves[2, 23] = 3
    curves[2, 32] = 4
    ex = exhaustive_plan_costs(curves, cfg, 8, 0)
    opt = optimal_plan_values(curves, cfg, 8, 0, grid=1)
    ok, os = opt.q_values()
    return {
        "description": "prespecified arrival-curve counterexample with independently timed within-group work",
        "initial_arrivals_N_S_E_W": curves[:, 0].tolist(),
        "later_arrivals": {"N@33": 10, "E@8": 12, "E@23": 3, "E@32": 4},
        "exhaustive_gap_veh_s": float(ex[0] - ex[1:].min()),
        "optimized_gap_veh_s": float(os - ok),
        "exhaustive_action": strict_action(ex[0] - ex[1:].min()),
        "optimized_action": strict_action(os - ok),
        "optimized_cost_saving_veh_s": float(ex.min() - opt.costs.min()),
    }


def summarize(table, cfg):
    decided = table[~table.ctm_near_tie]
    disagreements = table[table.ac_action != table.ctm_action]
    return {
        "schema_version": 1,
        "configuration": {
            "horizon_s": HORIZON, "schedule_grid_s": GRID, "tie_tolerance_veh_s": TIE_TOL,
            "green_min_s": cfg.green_min, "green_max_s": cfg.green_max,
            "clearance_s": cfg.yellow + cfg.all_red, "saturation_veh_per_s_per_approach": cfg.saturation_rate,
            "forecast": "current deterministic rate held constant",
        },
        "panel": {
            "cases": int(len(table)), "decided_cases": int(len(decided)),
            "near_ties": int(table.ctm_near_tie.sum()),
            "action_agreement_all": float(table.action_agreement.mean()),
            "action_agreement_outside_ties": float(decided.action_agreement.mean()) if len(decided) else None,
            "disagreements": int(len(disagreements)),
            "mean_ctm_regret_veh_s": float(table.ctm_regret_veh_s.mean()),
            "max_ctm_regret_veh_s": float(table.ctm_regret_veh_s.max()),
            "gap_mae_veh_s": float(table.gap_error_veh_s.abs().mean()),
            "gap_max_abs_error_veh_s": float(table.gap_error_veh_s.abs().max()),
            "optimized_vs_exhaustive_action_disagreements":
                int((~table.optimized_vs_exhaustive_action_agreement).sum()),
            "max_optimized_saving_vs_exhaustive_veh_s":
                float(table.optimized_saving_vs_exhaustive_veh_s.max()),
            "symmetric_exhaustive_reduction_max_error":
                float(table.symmetric_exhaustive_reduction_max_error.dropna().max()),
        },
        "runtime_ms": {
            "arrival_curve_median": float(table.ac_runtime_ms.median()),
            "arrival_curve_max": float(table.ac_runtime_ms.max()),
            "ctm_median": float(table.ctm_runtime_ms.median()),
            "ctm_max": float(table.ctm_runtime_ms.max()),
        },
        "exhaustive_counterexample": counterexample(cfg),
        "limitations": [
            "Arrival curves use the free-flow point-queue projection and do not model spillback or schedule-dependent admission.",
            "Reduced gap magnitudes and CTM gaps use different occupancy conventions; action, regret, and boundary behavior are primary.",
            "This compact constructed panel is a mechanism test, not a prevalence estimate.",
        ],
    }


def readme(summary):
    p = summary["panel"]
    return f"""# Four-approach arrival-curve study

This directory contains a deterministic, prespecified comparison of four independent
arrival curves with an exact finite-horizon four-approach CTM schedule enumerator.
No DQN was trained and no historical output was modified.

There are {p['cases']} cases, including pairwise-symmetric reductions, within-phase
asymmetry, empty partners, different arrival times, and legal green ages. The reduced
rule agrees with CTM on {p['action_agreement_all']:.1%} of all cases and
{p['action_agreement_outside_ties']:.1%} outside the predeclared 1 vehicle-second tie
band. Maximum CTM first-action regret is {p['max_ctm_regret_veh_s']:.3f} vehicle-s.

`summary.json` records the continuation counterexample, metrics, conventions, runtime,
and limitations. `cases.csv` contains both action costs, signed switch-minus-keep gaps,
regret, first-switch delay, schedule count, and runtime for every state.

Reproduce from the repository root:

```bash
python scripts/four_approach_arrival_study.py --output \
  outputs/extension/four_approach_arrival
```
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(ROOT / "outputs/extension/four_approach_arrival"))
    args = parser.parse_args()
    output = Path(args.output)
    cfg = TrafficConfig(n_cells=10, horizon=HORIZON, stochastic_arrivals=False)
    cases = build_cases(cfg)
    table = pd.DataFrame([evaluate_case(case, cfg) for case in cases])
    summary = summarize(table, cfg)
    output.mkdir(parents=True, exist_ok=True)
    table.to_csv(output / "cases.csv", index=False)
    (output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    (output / "README.md").write_text(readme(summary))
    print(json.dumps(summary["panel"], indent=2))
    print(json.dumps(summary["exhaustive_counterexample"], indent=2))


if __name__ == "__main__":
    main()
