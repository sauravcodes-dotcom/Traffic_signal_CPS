#!/usr/bin/env python3
"""Compact, committable summary of processed NGSIM outputs (per-minute table + figure).

    python scripts/summarize_ngsim.py --processed data/processed/lankershim_int2 \
        --output outputs/extension/ngsim_lankershim_int2

Writes per_minute.csv (per approach and minute: counts used as demand, departures,
mean vehicles on the approach, mean queued vehicles, mean speed), metadata.json (copied)
and fig_ngsim_demand.png. Derived from NGSIM data (CC BY-SA 3.0, US DOT/FHWA).
"""
from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

APPROACHES = ("N", "S", "E", "W")
COLORS = {"N": "#257de0", "S": "#f47230", "E": "#00b894", "W": "#f2a600"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--processed", required=True)
    ap.add_argument("--output", required=True)
    a = ap.parse_args()
    src, out = Path(a.processed), Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads((src / "metadata.json").read_text())
    ps = pd.read_csv(src / "per_second.csv")
    ps["minute"] = (ps["t_s"] // 60).astype(int)
    rows = []
    for (a_, m), g in ps.groupby(["approach", "minute"]):
        source = meta["coverage"][a_]["demand_source"]
        col = "arrivals_ref" if source == "reference" else "departures"
        rows.append(dict(approach=a_, minute=m, seconds=len(g), demand_source=source,
                         demand_count=int(g[col].sum()), departures=int(g["departures"].sum()),
                         mean_on_approach=g["n_on_approach"].mean(),
                         mean_queued=g["n_queued"].mean(),
                         mean_speed_mps=g["mean_speed_mps"].mean()))
    pm = pd.DataFrame(rows).sort_values(["approach", "minute"])
    pm.to_csv(out / "per_minute.csv", index=False, float_format="%.4f")
    meta["derived_from"] = "NGSIM (US DOT/FHWA), CC BY-SA 3.0; see data/README.md"
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ink = "#191919"
    lanes = meta["lanes_used"]
    fig, axes = plt.subplots(1, 2, figsize=(11, 3.6))
    for a_ in APPROACHES:
        g = pm[pm["approach"] == a_]
        full = g["seconds"] == 60
        rate = g["demand_count"] / (g["seconds"] * max(1, lanes.get(a_) or 1))
        lab = f"{a_} ({meta['coverage'][a_]['demand_source']}, {lanes.get(a_)} lane{'s' if lanes.get(a_) != 1 else ''})"
        axes[0].plot(g["minute"][full], rate[full], color=COLORS[a_], lw=1.8, marker="o", ms=3, label=lab)
        axes[1].plot(g["minute"][full], g["mean_queued"][full], color=COLORS[a_], lw=1.8, label=a_)
    axes[0].set_ylabel("through demand (veh/s per lane)", color=ink)
    axes[1].set_ylabel("mean queued vehicles (< 5 mph)", color=ink)
    for ax in axes:
        ax.set_xlabel("minute from start of record (08:28 PDT)", color=ink)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(color="#eeeeee", lw=0.6)
    axes[0].legend(frameon=False, fontsize=8)
    axes[1].legend(frameon=False, fontsize=8)
    fig.suptitle("NGSIM Lankershim Int_ID 2, through movements, 1-minute means "
                 "(E/W are discharge counts: lower bounds on demand)",
                 fontsize=10, color=ink, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(out / "fig_ngsim_demand.png", dpi=150)
    print(pm.groupby("approach")[["demand_count", "departures"]].sum())
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
