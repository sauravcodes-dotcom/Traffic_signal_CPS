#!/usr/bin/env python3
"""Convert NGSIM Lankershim Boulevard trajectories into CTM-compatible demand profiles.

Raw data are NOT in Git. Get them first (see data/README.md), e.g.

    python scripts/prepare_ngsim_lankershim.py --print-download-command
    python scripts/prepare_ngsim_lankershim.py --download data/raw/ngsim_lankershim.csv

then

    python scripts/prepare_ngsim_lankershim.py \
        --input data/raw/ngsim_lankershim.csv \
        --config data/config/lankershim_int2.json \
        --output data/processed/lankershim_int2

Without real data, ``--synthetic`` runs the identical pipeline on the schema-faithful
synthetic fixture (``traffic_cps/ngsim_synthetic.py``) and writes a clearly labelled
SYNTHETIC example.

Outputs in --output:
  crossings.csv         one row per trip entering the intersection (approach, movement,
                        entry time, virtual-detector time, censoring flag)
  per_second.csv        per approach and second: arrivals_ref, departures,
                        censored_departures, n_on_approach, mean_speed_mps, n_queued,
                        queue_extent_m
  cells.csv             CTM-cell densities (veh/m/lane) at each second snapshot
  demand_raw.csv        t_s,N,S,E,W in veh/s/lane (exact per-second counts)
  demand_smoothed.csv   centred moving average of demand_raw
  two_approach_projection.csv  lossy NS/EW projection (critical lane), exploratory only
  metadata.json         configuration, window, lane counts, coverage and sources

Use the demand tables with the four-approach model:
  python scripts/four_approach_experiment.py --demand-csv <output>/demand_smoothed.csv
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from traffic_cps.ngsim import (  # noqa: E402
    LankershimConfig, clean_trajectories, load_trajectories, run_pipeline,
    two_approach_projection)

SODA = "https://data.transportation.gov/resource/8ect-6jqj.csv"
PORTAL = "https://data.transportation.gov/d/8ect-6jqj"


def soda_url(limit, offset, location="lankershim"):
    q = {"$where": f"location='{location}'", "$order": ":id", "$limit": str(limit),
         "$offset": str(offset)}
    return SODA + "?" + urllib.parse.urlencode(q)


def download(dest, page=500_000, location="lankershim"):
    """Page through the public Socrata API (no key needed; ~1.6 M Lankershim rows)."""
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    offset, total = 0, 0
    with open(dest, "w", encoding="utf-8") as fh:
        while True:
            url = soda_url(page, offset, location)
            print(f"GET offset={offset} ...", flush=True)
            with urllib.request.urlopen(url, timeout=600) as r:
                text = r.read().decode("utf-8")
            lines = text.splitlines(keepends=True)
            if offset == 0:
                fh.writelines(lines)
                n = len(lines) - 1
            else:
                fh.writelines(lines[1:])
                n = len(lines) - 1
            total += n
            if n < page:
                break
            offset += page
            time.sleep(1)
    print(f"Wrote {total} rows to {dest}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    src = ap.add_mutually_exclusive_group()
    src.add_argument("--input", help="NGSIM trajectory CSV (portal export or SODA download)")
    src.add_argument("--synthetic", action="store_true", help="use the synthetic fixture")
    src.add_argument("--download", metavar="DEST", help="download Lankershim rows to DEST and exit")
    src.add_argument("--print-download-command", action="store_true")
    ap.add_argument("--config", default=str(ROOT / "data/config/lankershim_int2.json"))
    ap.add_argument("--output", default=None)
    a = ap.parse_args()

    if a.print_download_command:
        print(f'curl -L -o data/raw/ngsim_lankershim_part0.csv "{soda_url(2_000_000, 0)}"')
        print(f"# or export the filtered table (Location = lankershim) from {PORTAL}")
        return
    if a.download:
        download(a.download)
        return
    if not (a.input or a.synthetic):
        ap.error("give --input, --synthetic, --download or --print-download-command")

    cfg = LankershimConfig.from_json(a.config)
    if a.synthetic:
        from traffic_cps.ngsim_synthetic import default_fixture
        df = clean_trajectories(default_fixture())
        out = Path(a.output or ROOT / "data/examples/synthetic_int2")
    else:
        df = load_trajectories(a.input, location=cfg.location)
        out = Path(a.output or ROOT / f"data/processed/lankershim_int{cfg.intersection_id}")
    res = run_pipeline(df, cfg)
    out.mkdir(parents=True, exist_ok=True)
    res["crossings"].to_csv(out / "crossings.csv", index=False)
    res["per_second"].to_csv(out / "per_second.csv", index=False)
    res["cells"].to_csv(out / "cells.csv", index=False)
    res["demand_raw"].to_csv(out / "demand_raw.csv", index=False)
    res["demand_smoothed"].to_csv(out / "demand_smoothed.csv", index=False)
    two_approach_projection(res["demand_smoothed"], "max").to_csv(
        out / "two_approach_projection.csv", index=False)
    meta = res["metadata"]
    meta["source"] = ("SYNTHETIC fixture (traffic_cps/ngsim_synthetic.py), NOT NGSIM data"
                      if a.synthetic else str(a.input))
    cfg_path = Path(a.config).resolve()
    meta["config_file"] = str(cfg_path.relative_to(ROOT)) if cfg_path.is_relative_to(ROOT) else str(cfg_path)
    (out / "metadata.json").write_text(json.dumps(meta, indent=2, default=str))
    print(json.dumps({k: meta[k] for k in ("source", "duration_s", "n_trips", "n_crossings",
                                           "lanes_used", "mean_rates_veh_per_s_lane")}, indent=2))
    for ap_name in ("N", "S", "E", "W"):
        c = meta["coverage"][ap_name]
        print(f"{ap_name}: {c['included_crossings']} crossings, uncensored "
              f"{c['uncensored_fraction']:.2f}, demand source {c['demand_source']}")
    print(f"Saved to {out}")


if __name__ == "__main__":
    main()
