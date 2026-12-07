#!/usr/bin/env python3
"""Validate Lankershim geometry and diagnose South CTM-cell density exceedances."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from traffic_cps.ngsim import load_trajectories  # noqa: E402
from traffic_cps.ngsim_geometry import (  # noqa: E402
    analyze_geometry,
    diagnostic_readme,
    load_evidence_index,
    load_site_config,
    sha256_file,
    validate_timing_config,
)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--input", required=True, help="raw Lankershim trajectory CSV")
    ap.add_argument("--config", default=str(ROOT / "data/config/lankershim_int2.json"))
    ap.add_argument("--processed", required=True, help="processed Lankershim output directory")
    ap.add_argument("--output", default=str(ROOT / "outputs/extension/ngsim_geometry"))
    ap.add_argument("--evidence-index", default=str(ROOT / "data/config/ngsim_evidence_index.json"))
    ap.add_argument("--evidence-register", default=str(ROOT / "docs/ngsim_evidence_register.md"))
    ap.add_argument("--timing-config", default=str(ROOT / "data/config/lankershim_signal_timing.json"))
    ap.add_argument("--jam-density", type=float, default=0.15)
    args = ap.parse_args()

    raw_path = Path(args.input)
    processed = Path(args.processed)
    config_path = Path(args.config)
    output = Path(args.output)
    required = [processed / "cells.csv", processed / "metadata.json"]
    missing = [str(p) for p in [raw_path, config_path, *required] if not p.exists()]
    if missing:
        ap.error("missing required input(s): " + ", ".join(missing))

    evidence = load_evidence_index(args.evidence_index, args.evidence_register)
    raw_config, cfg = load_site_config(config_path, evidence)
    timing = json.loads(Path(args.timing_config).read_text())
    validate_timing_config(timing, evidence)

    trajectories = load_trajectories(raw_path, location=cfg.location)
    cells = pd.read_csv(processed / "cells.csv")
    metadata = json.loads((processed / "metadata.json").read_text())
    result = analyze_geometry(
        trajectories,
        cfg,
        raw_config,
        processed_cells=cells,
        processed_metadata=metadata,
        jam_density=args.jam_density,
    )
    result["summary"]["inputs"] = {
        "raw_csv_sha256": sha256_file(raw_path),
        "processed_cells_sha256": sha256_file(processed / "cells.csv"),
        "processed_metadata_sha256": sha256_file(processed / "metadata.json"),
        "site_config_sha256": sha256_file(config_path),
        "timing_config_sha256": sha256_file(args.timing_config),
        "evidence_index_sha256": sha256_file(args.evidence_index),
        "evidence_register_sha256": sha256_file(args.evidence_register),
    }
    result["summary"]["evidence_ids"] = [
        "GEOM-LANES-N-001",
        "GEOM-LANES-S-001",
        "LANE-ID-001",
        "DATA-LANE-S-001",
        "DENS-S-001",
        "DENS-S-MECH-001",
    ]

    output.mkdir(parents=True, exist_ok=True)
    (output / "summary.json").write_text(json.dumps(result["summary"], indent=2) + "\n")
    for name in (
        "lane_usage",
        "density_by_cell",
        "density_violation_runs",
        "density_lane_composition",
        "representative_snapshots",
        "spacing_summary",
    ):
        result[name].to_csv(output / f"{name}.csv", index=False)
    (output / "README.md").write_text(diagnostic_readme(result["summary"]))

    south = result["summary"]["south"]
    print(json.dumps({
        "output": str(output),
        "south_nonempty_cell_snapshots": south["nonempty_cell_snapshots"],
        "current_divisor_violations": south["current_divisor_violations"],
        "documented_divisor_violations": south["documented_divisor_violations"],
        "maximum_vehicles": south["maximum_vehicles"],
    }, indent=2))


if __name__ == "__main__":
    main()
