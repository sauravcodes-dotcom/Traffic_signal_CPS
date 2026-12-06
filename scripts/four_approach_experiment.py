#!/usr/bin/env python3
"""Small reproducible experiment for the four-approach CTM prototype (Dec 2026 extension).

Steps (all on the local CPU, about one minute):

1. Equivalence check against the original two-approach model: with N=S and E=W demand
   and deterministic arrivals, the four-approach model must be exactly two copies of
   ``CTMIntersection`` (identical phase trace, 2x vehicle-seconds). Also reports the
   same comparison with independent Poisson arrivals, where it is *not* expected to
   hold (two independent lanes per phase group).
2. Baseline tuning on validation seeds 1101-1106 (as in the original study): one
   setting per policy family, chosen by mean vehicle-seconds over all scenarios except
   the overloaded stress case and the observed-demand scenarios.
3. Held-out evaluation on seeds 2101-2112 for every scenario, identical arrival
   streams for every policy.
4. Optional: ``--demand-csv`` adds an "observed" scenario from a per-second, per-lane
   demand table (columns ``t_s,N,S,E,W`` in veh/s, e.g. produced by
   ``scripts/prepare_ngsim_lankershim.py``) together with a synthetic constant-rate
   scenario that has the same mean rates, so observed and synthetic demand can be
   compared on the same policies.

Writes to ``--output`` (default outputs/extension/four_approach/):
  equivalence.csv, validation.csv, episode_metrics.csv, summary.csv, config.json,
  fig_cost_by_scenario.png, fig_queues_asym_within.png
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from traffic_cps.complex_intersection import (  # noqa: E402
    APPROACHES, DemandSpec, FixedTimeSplit, GeneralizedMaxPressure, degree_of_saturation,
    rollout4)
from traffic_cps.core import TrafficConfig  # noqa: E402
from traffic_cps.evaluation import rollout  # noqa: E402
from traffic_cps.policies import FixedTime, MaxPressure  # noqa: E402

VALIDATION_SEEDS = list(range(1101, 1107))
TEST_SEEDS = list(range(2101, 2113))

# Rates are veh/s per (one-lane) approach, order N, S, E, W.
SCENARIOS = {
    "sym_constant": DemandSpec(base=(0.20, 0.20, 0.20, 0.20)),
    "asym_groups": DemandSpec(base=(0.27, 0.27, 0.13, 0.13)),
    "asym_within": DemandSpec(base=(0.30, 0.08, 0.19, 0.19)),
    "variable": None,          # random per-seed base rates in [0.18, 0.29], 60 s blocks
    "wave": "random-wave",     # random per-seed base rates, sinusoidal profile
    "congested": DemandSpec(base=(0.27, 0.25, 0.26, 0.24)),
    "overloaded": DemandSpec(base=(0.40, 0.40, 0.40, 0.40)),   # Y > 1: deliberate counterexample
}
# The overloaded case is a stress counterexample (as stress_test.py in the original
# study); it is excluded from baseline tuning so it does not dominate the selection.
STRESS_ONLY = {"overloaded"}
FIXED = [12, 16, 20, 24, 30, 36]
MP_SUM = [0, 2, 4, 6, 10, 16, 24]
MP_MAX = [0, 1, 2, 3, 5, 8, 12]


def scenario_spec(spec, seed):
    """Resolve a scenario entry for one seed (random base rates drawn from the seed)."""
    if spec == "random-wave":
        base = np.random.default_rng(seed).uniform(0.18, 0.29, size=4)
        return DemandSpec(base=tuple(base), profile="wave")
    return spec


def evaluate(policies, cfg, scenarios, seeds):
    rows = []
    for sname, spec in scenarios.items():
        for seed in seeds:
            for pname, pol in policies.items():
                rec, _ = rollout4(pol, cfg, seed=seed, demand=scenario_spec(spec, seed))
                rec.update(policy=pname, scenario=sname)
                rows.append(rec)
    return pd.DataFrame(rows)


def load_demand_table(path):
    df = pd.read_csv(path)
    missing = [c for c in ["t_s", *APPROACHES] if c not in df.columns]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    df = df.sort_values("t_s")
    t = df["t_s"].to_numpy()
    if not np.allclose(np.diff(t), 1.0):
        raise ValueError("demand table must be on a contiguous 1 s grid")
    return df[list(APPROACHES)].to_numpy(dtype=float)


def equivalence(cfg_base):
    rows = []
    lam = np.array([0.23, 0.26])
    pairs = {"fixed g=22": (FixedTime(22), FixedTimeSplit(22)),
             "pressure m=2 vs sum m=4": (MaxPressure(2.0), GeneralizedMaxPressure(4.0, "sum"))}
    for stochastic in (False, True):
        cfg = TrafficConfig(**{**asdict(cfg_base), "stochastic_arrivals": stochastic})
        for profile in ("constant", "variable", "wave"):
            for seeds in ([0] if not stochastic else TEST_SEEDS):
                for name, (p2, p4) in pairs.items():
                    r2, t2 = rollout(p2, cfg, seed=seeds, profile=profile, demand=lam)
                    spec = DemandSpec(base=(lam[0], lam[0], lam[1], lam[1]), profile=profile)
                    r4, t4 = rollout4(p4, cfg, seed=seeds, demand=spec)
                    rows.append(dict(
                        arrivals="poisson" if stochastic else "deterministic",
                        profile=profile, seed=seeds, policy=name,
                        two_approach_vs=r2["total_vehicle_seconds"],
                        four_approach_vs=r4["total_vehicle_seconds"],
                        ratio_four_over_two=r4["total_vehicle_seconds"] / r2["total_vehicle_seconds"],
                        identical_phase_trace=[r["phase"] for r in t2] == [r["phase"] for r in t4],
                        two_switches=r2["switches"], four_switches=r4["switches"]))
    return pd.DataFrame(rows)


def summarise(df):
    agg = dict(
        mean_vehicle_seconds=("total_vehicle_seconds", "mean"),
        std_vehicle_seconds=("total_vehicle_seconds", "std"),
        mean_throughput=("throughput_vehicles", "mean"),
        mean_end_vehicles=("end_vehicles", "mean"),
        mean_switches=("switches", "mean"),
        signal_safety_sat_rate=("signal_safety_sat", "mean"),
        queue_capacity_sat_rate=("queue_capacity_sat", "mean"),
        mean_queue_violation_steps=("queue_capacity_violation_steps", "mean"),
        service_window_sat_rate=("service_window_sat", "mean"),
        max_mass_error=("max_mass_balance_residual", "max"),
        n=("seed", "count"))
    for a in APPROACHES:
        agg[f"mean_max_source_queue_{a}"] = (f"max_source_queue_{a}", "mean")
        agg[f"mean_density_{a}"] = (f"mean_density_{a}", "mean")
    return df.groupby(["scenario", "policy"], sort=False).agg(**agg).reset_index()


def figures(out, test, cfg, policies):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    colors = ["#257de0", "#f47230", "#00b894", "#f2a600"]
    ink, ink2 = "#191919", "#666666"

    # Fig 1: mean vehicle-seconds per scenario and policy, with per-seed SD.
    s = test.groupby(["scenario", "policy"], sort=False)["total_vehicle_seconds"].agg(["mean", "std"])
    scen = list(dict.fromkeys(test["scenario"]))
    pols = list(dict.fromkeys(test["policy"]))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    w = 0.8 / len(pols)
    for i, p in enumerate(pols):
        m = [s.loc[(sc, p), "mean"] for sc in scen]
        e = [s.loc[(sc, p), "std"] for sc in scen]
        x = np.arange(len(scen)) + (i - (len(pols) - 1) / 2) * w
        ax.bar(x, m, w * 0.92, yerr=e, color=colors[i], label=p,
               error_kw=dict(ecolor=ink2, lw=0.8, capsize=2))
    ax.set_xticks(np.arange(len(scen)), scen, color=ink)
    ax.set_ylabel("vehicle-seconds per 300 s episode", color=ink)
    ax.set_title(f"Four-approach prototype: held-out cost (mean ± SD over {len(TEST_SEEDS)} seeds)",
                 color=ink, fontsize=11, loc="left")
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e6e6e6", lw=0.6)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, fontsize=9)
    fig.tight_layout()
    fig.savefig(out / "fig_cost_by_scenario.png", dpi=150)
    plt.close(fig)

    # Fig 2: per-approach occupancy for the within-group asymmetric case, one seed.
    seed = TEST_SEEDS[0]
    names = list(policies)
    fig, axes = plt.subplots(1, len(names), figsize=(11, 3.4), sharey=True)
    for ax, name in zip(axes, names):
        _, tr = rollout4(policies[name], cfg, seed=seed, demand=SCENARIOS["asym_within"])
        occ = np.array([r["road_count"] + r["source_queue"] for r in tr])
        t = np.arange(1, len(tr) + 1)
        for i, a in enumerate(APPROACHES):
            ax.plot(t, occ[:, i], color=colors[i], lw=1.6, label=a)
        ax.set_title(name, fontsize=10, color=ink, loc="left")
        ax.set_xlabel("time (s)", color=ink)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(color="#eeeeee", lw=0.6)
    axes[0].set_ylabel("vehicles on road + source queue", color=ink)
    axes[-1].legend(frameon=False, fontsize=9, title="approach", loc="upper left",
                    bbox_to_anchor=(1.01, 1.0))
    fig.suptitle(f"Within-group asymmetric demand (N 0.30, S 0.08, E/W 0.19 veh/s), seed {seed}",
                 fontsize=10, color=ink, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_queues_asym_within.png", dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--output", default=str(ROOT / "outputs/extension/four_approach"))
    ap.add_argument("--horizon", type=int, default=300)
    ap.add_argument("--demand-csv", default=None,
                    help="per-second per-lane demand table (t_s,N,S,E,W) for an observed scenario")
    ap.add_argument("--no-figures", action="store_true")
    a = ap.parse_args()
    out = Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    cfg = TrafficConfig(horizon=a.horizon)
    scenarios = dict(SCENARIOS)
    observed_note = None
    if a.demand_csv:
        tab = load_demand_table(a.demand_csv)
        scenarios["observed_table"] = DemandSpec(profile="table", table=tab)
        scenarios["observed_mean_constant"] = DemandSpec(base=tuple(tab[:a.horizon].mean(axis=0)))
        observed_note = dict(path=str(a.demand_csv), rows=int(tab.shape[0]),
                             mean_rates=tab[:a.horizon].mean(axis=0).round(4).tolist())

    eq = equivalence(cfg)
    eq.to_csv(out / "equivalence.csv", index=False)
    det = eq[eq.arrivals == "deterministic"]
    print(f"Deterministic equivalence: identical traces {det.identical_phase_trace.all()}, "
          f"ratio range {det.ratio_four_over_two.min():.12f}-{det.ratio_four_over_two.max():.12f}")
    sto = eq[eq.arrivals == "poisson"].groupby(["policy", "profile"]).ratio_four_over_two.mean()
    print("Poisson arrivals, mean ratio four/two:\n" + sto.round(4).to_string())

    candidates = {**{f"Fixed-time g={g}": FixedTimeSplit(g) for g in FIXED},
                  **{f"Pressure-sum m={m}": GeneralizedMaxPressure(m, "sum") for m in MP_SUM},
                  **{f"Pressure-max m={m}": GeneralizedMaxPressure(m, "max") for m in MP_MAX}}
    # Observed-demand scenarios are evaluated with the settings tuned on synthetic
    # demand only (a single observed day cannot be split into validation and test).
    tuning = {k: v for k, v in scenarios.items()
              if k not in STRESS_ONLY and not k.startswith("observed")}
    val = evaluate(candidates, cfg, tuning, VALIDATION_SEEDS)
    score = val.groupby("policy")["total_vehicle_seconds"].mean().sort_values()
    score.rename("mean_vehicle_seconds").to_csv(out / "validation.csv")
    pick = {fam: next(n for n in score.index if n.startswith(fam))
            for fam in ("Fixed-time", "Pressure-sum", "Pressure-max")}
    print("Validation-selected:", pick)
    policies = {pick[f]: candidates[pick[f]] for f in pick}

    test = evaluate(policies, cfg, scenarios, TEST_SEEDS)
    test.to_csv(out / "episode_metrics.csv", index=False)
    summ = summarise(test)
    summ.to_csv(out / "summary.csv", index=False)
    pd.set_option("display.width", 200)
    print(summ[["scenario", "policy", "mean_vehicle_seconds", "std_vehicle_seconds",
                "mean_throughput", "mean_switches", "signal_safety_sat_rate",
                "queue_capacity_sat_rate", "service_window_sat_rate", "max_mass_error"]]
          .to_string(index=False, float_format=lambda x: f"{x:,.3f}"))

    sat = {k: degree_of_saturation(v.base, cfg)[0] for k, v in scenarios.items()
           if isinstance(v, DemandSpec) and v.profile == "constant"}
    (out / "config.json").write_text(json.dumps(dict(
        traffic_config=asdict(cfg), validation_seeds=VALIDATION_SEEDS, test_seeds=TEST_SEEDS,
        scenarios={k: (None if v is None else v if isinstance(v, str) else
                       dict(profile=v.profile, base=list(map(float, v.base))))
                   for k, v in scenarios.items()},
        critical_flow_ratio_Y=sat,
        candidates=list(candidates), selected=pick, tuning_scenarios=list(tuning), observed=observed_note,
        note=("Validation selects one setting per policy family across all scenarios; "
              "held-out seeds are disjoint. Arrival streams depend only on (seed, demand).")),
        indent=2, default=str))
    if not a.no_figures:
        figures(out, test, cfg, policies)
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
