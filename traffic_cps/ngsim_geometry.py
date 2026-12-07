"""Evidence validation and geometry diagnostics for NGSIM Lankershim.

This module is deliberately separate from :mod:`traffic_cps.ngsim`.  It audits the
site interpretation and the existing processed outputs; it does not change the
production demand or density transformation.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

from .ngsim import (
    APPROACHES,
    DEFAULT_DIRECTION_TO_APPROACH,
    FT,
    LankershimConfig,
    cell_densities,
    extract_crossings,
    infer_through_lanes,
    segment_trips,
    time_window,
)

EVIDENCE_CLASSES = {
    "primary_document",
    "raw_dataset_measurement",
    "secondary_source",
    "inference",
    "unresolved",
}
CONFIDENCE_LEVELS = {"high", "moderate", "low", "not_established"}
TIMING_STATUSES = {
    "primary_documented",
    "raw_measured",
    "secondary_reported",
    "inferred",
    "unresolved",
}


def sha256_file(path: str | Path) -> str:
    """Return the lowercase SHA-256 digest of *path*."""
    h = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def classify_lane_id(lane_id: int) -> str:
    """Classify a Lankershim lane identifier using the site metadata namespace.

    The official metadata says ordinary lanes are numbered from the left, left-turn
    bays start at 11, right-turn bays start at 31, and the special mid-block
    left-turn bay is 101.  Values outside the resulting namespaces stay unknown.
    """
    lane_id = int(lane_id)
    if lane_id == 0:
        return "intersection_or_unclassified"
    if 1 <= lane_id <= 10:
        return "regular"
    if 11 <= lane_id <= 30:
        return "left_turn_bay"
    if 31 <= lane_id <= 100:
        return "right_turn_bay"
    if lane_id == 101:
        return "special_left_turn_bay"
    return "unknown"


def load_evidence_index(path: str | Path, register_path: str | Path | None = None) -> dict:
    """Load and validate the compact claim index, optionally against the register."""
    data = json.loads(Path(path).read_text())
    if data.get("schema_version") != 1 or not isinstance(data.get("claims"), list):
        raise ValueError("evidence index must have schema_version=1 and a claims list")
    ids: dict[str, dict] = {}
    for claim in data["claims"]:
        required = {"id", "evidence_class", "confidence", "source", "locator", "register_anchor"}
        missing = sorted(required - set(claim))
        if missing:
            raise ValueError(f"evidence claim missing fields {missing}")
        claim_id = claim["id"]
        if claim_id in ids:
            raise ValueError(f"duplicate evidence id {claim_id}")
        if claim["evidence_class"] not in EVIDENCE_CLASSES:
            raise ValueError(f"{claim_id}: invalid evidence_class")
        if claim["confidence"] not in CONFIDENCE_LEVELS:
            raise ValueError(f"{claim_id}: invalid confidence")
        expected_anchor = "#" + claim_id.lower()
        if claim["register_anchor"] != expected_anchor:
            raise ValueError(f"{claim_id}: register_anchor must be {expected_anchor}")
        ids[claim_id] = claim
    if register_path is not None:
        register = Path(register_path).read_text()
        for claim_id in ids:
            if f"### {claim_id}" not in register:
                raise ValueError(f"{claim_id}: missing heading in evidence register")
    return ids


def _validate_evidence_value(name: str, obj: dict, evidence: dict[str, dict]) -> None:
    required = {"value", "status", "evidence_ids", "uncertainty"}
    if not isinstance(obj, dict) or required - set(obj):
        raise ValueError(f"{name}: expected value/status/evidence_ids/uncertainty")
    status = obj["status"]
    if status not in TIMING_STATUSES:
        raise ValueError(f"{name}: invalid status {status}")
    ids = obj["evidence_ids"]
    if not isinstance(ids, list) or any(i not in evidence for i in ids):
        raise ValueError(f"{name}: evidence_ids must resolve in the evidence index")
    if status == "unresolved":
        if obj["value"] is not None:
            raise ValueError(f"{name}: unresolved values must be null")
    elif not ids:
        raise ValueError(f"{name}: {status} values require evidence_ids")
    if status in {"primary_documented", "raw_measured", "secondary_reported"} and obj["value"] is None:
        raise ValueError(f"{name}: {status} values may not be null")
    if not isinstance(obj["uncertainty"], str) or not obj["uncertainty"].strip():
        raise ValueError(f"{name}: uncertainty must be a nonempty string")


def validate_timing_config(config: dict, evidence: dict[str, dict]) -> None:
    """Validate the uncertainty-preserving Lankershim timing configuration."""
    if config.get("schema_version") != 1:
        raise ValueError("timing config schema_version must be 1")
    if config.get("intersection_id") != 2:
        raise ValueError("timing config must identify Lankershim intersection 2")
    for section in ("nominal_controller", "actual_operation"):
        if not isinstance(config.get(section), dict) or not config[section]:
            raise ValueError(f"timing config missing {section}")
        for name, obj in config[section].items():
            _validate_evidence_value(f"{section}.{name}", obj, evidence)
    cycle = config["nominal_controller"].get("cycle_length_s", {}).get("value")
    if cycle is not None and (not isinstance(cycle, (int, float)) or not np.isfinite(cycle) or cycle <= 0):
        raise ValueError("cycle_length_s must be a positive finite number")
    clock = config["actual_operation"].get("signal_clock_minus_video_clock_s", {}).get("value")
    if clock is not None and (not isinstance(clock, (int, float)) or not np.isfinite(clock)):
        raise ValueError("clock alignment must be finite")
    missing = config.get("missing_primary_artifacts")
    if not isinstance(missing, list) or not all(isinstance(x, str) and x for x in missing):
        raise ValueError("missing_primary_artifacts must be a nonempty string list")


def load_site_config(path: str | Path, evidence: dict[str, dict]) -> tuple[dict, LankershimConfig]:
    """Load both the raw site JSON and the production dataclass view."""
    raw = json.loads(Path(path).read_text())
    geo = raw.get("_geometry_evidence")
    if not isinstance(geo, dict) or set(geo.get("approaches", {})) != set(APPROACHES):
        raise ValueError("site config must include _geometry_evidence for N/S/E/W")
    for evidence_id in geo.get("direction_mapping_evidence_ids", []):
        if evidence_id not in evidence:
            raise ValueError(f"unknown direction mapping evidence id {evidence_id}")
    for approach, item in geo["approaches"].items():
        _validate_evidence_value(f"geometry.{approach}", {
            "value": item.get("documented_through_lanes"),
            "status": item.get("status"),
            "evidence_ids": item.get("evidence_ids"),
            "uncertainty": item.get("uncertainty"),
        }, evidence)
        value = item.get("documented_through_lanes")
        if value is not None and (not isinstance(value, int) or value <= 0):
            raise ValueError(f"geometry.{approach}: lane count must be a positive integer")
    cfg = LankershimConfig.from_json(path)
    if cfg.direction_to_approach != DEFAULT_DIRECTION_TO_APPROACH:
        raise ValueError("direction mapping differs from the documented project mapping")
    return raw, cfg


def lane_usage_table(
    approach_records: pd.DataFrame,
    inferred_lanes: dict,
    configured_lanes: dict,
    geometry_evidence: dict,
) -> pd.DataFrame:
    """Summarize raw lane use and compare measured/inferred/documented counts."""
    rows = []
    for approach in APPROACHES:
        g = approach_records[approach_records["approach"] == approach]
        total_records = len(g)
        total_trips = g["trip"].nunique()
        item = geometry_evidence["approaches"][approach]
        documented = item["documented_through_lanes"]
        inferred = inferred_lanes.get(approach)
        configured = configured_lanes.get(approach)
        if documented is None:
            geometry_status = "unresolved"
        elif configured is not None:
            geometry_status = "pass" if int(configured) == documented else "configured_conflict"
        else:
            geometry_status = "pass" if inferred == documented else "inference_conflict"
        for lane_id, lane in g.groupby("lane_id", sort=True):
            rows.append({
                "approach": approach,
                "lane_id": int(lane_id),
                "lane_class": classify_lane_id(lane_id),
                "records": int(len(lane)),
                "record_share": float(len(lane) / total_records) if total_records else 0.0,
                "unique_trips": int(lane["trip"].nunique()),
                "trip_share": float(lane["trip"].nunique() / total_trips) if total_trips else 0.0,
                "documented_through_lanes": documented,
                "inferred_through_lanes": inferred,
                "configured_through_lanes": configured,
                "geometry_status": geometry_status,
                "evidence_ids": ";".join(item["evidence_ids"]),
            })
    return pd.DataFrame(rows)


def _snapshot_records(
    approach_records: pd.DataFrame,
    crossings: pd.DataFrame,
    cfg: LankershimConfig,
    distance_offset_m: float = 0.0,
) -> pd.DataFrame:
    t0, t1 = time_window(crossings, cfg)
    binms = int(round(cfg.bin_s * 1000))
    snap = approach_records[(approach_records["global_time"] - t0) % binms == 0].copy()
    snap = snap[(snap["global_time"] >= t0) & (snap["global_time"] < t1)]
    snap["effective_dist_m"] = snap["dist_m"] + float(distance_offset_m)
    snap = snap[(snap["effective_dist_m"] >= 0.0) &
                (snap["effective_dist_m"] < cfg.n_cells * cfg.dx_m)]
    snap["cell"] = (cfg.n_cells - 1 -
                    np.floor(snap["effective_dist_m"] / cfg.dx_m).astype(int))
    snap["lane_class"] = snap["lane_id"].map(classify_lane_id)
    snap["t_s"] = (snap["global_time"] - t0) / 1000.0
    snap["distance_to_boundary_m"] = np.minimum(
        np.mod(snap["dist_m"], cfg.dx_m),
        cfg.dx_m - np.mod(snap["dist_m"], cfg.dx_m),
    )
    return snap


def _cell_groups(snap: pd.DataFrame, approach: str) -> pd.DataFrame:
    groups = []
    for (time_ms, cell), g in snap[snap["approach"] == approach].groupby(
            ["global_time", "cell"], sort=True):
        counts = Counter(int(v) for v in g["lane_id"])
        classes = g["lane_class"].value_counts()
        groups.append({
            "global_time_ms": int(time_ms),
            "t_s": float(g["t_s"].iloc[0]),
            "cell": int(cell),
            "vehicles": int(len(g)),
            "trip_set": frozenset(int(v) for v in g["trip"]),
            "lane_counts": dict(sorted(counts.items())),
            "lane_signature": ";".join(f"{k}:{v}" for k, v in sorted(counts.items())),
            "lanes_present": int(len(counts)),
            "max_vehicles_one_lane": int(max(counts.values())),
            "regular_vehicles": int(classes.get("regular", 0)),
            "turn_bay_vehicles": int(classes.get("left_turn_bay", 0) +
                                     classes.get("right_turn_bay", 0) +
                                     classes.get("special_left_turn_bay", 0)),
            "unknown_lane_vehicles": int(classes.get("unknown", 0) +
                                          classes.get("intersection_or_unclassified", 0)),
            "min_boundary_distance_m": float(g["distance_to_boundary_m"].min()),
        })
    return pd.DataFrame(groups)


def _violation_runs(violations: pd.DataFrame, binms: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    if violations.empty:
        return pd.DataFrame(), violations.copy()
    enriched = violations.sort_values(["cell", "global_time_ms"]).copy()
    run_ids = []
    run_id = -1
    prior_cell = prior_time = None
    for row in enriched.itertuples():
        if row.cell != prior_cell or prior_time is None or row.global_time_ms - prior_time != binms:
            run_id += 1
        run_ids.append(run_id)
        prior_cell, prior_time = row.cell, row.global_time_ms
    enriched["run_id"] = run_ids
    enriched["persisting_from_previous"] = 0
    enriched["persisting_to_next"] = 0
    for _, group in enriched.groupby("run_id", sort=True):
        ordered = group.sort_values("global_time_ms")
        indexes = list(ordered.index)
        sets = list(ordered["trip_set"])
        for i, index in enumerate(indexes):
            if i:
                enriched.loc[index, "persisting_from_previous"] = len(sets[i] & sets[i - 1])
            if i + 1 < len(sets):
                enriched.loc[index, "persisting_to_next"] = len(sets[i] & sets[i + 1])
    rows = []
    for rid, g in enriched.groupby("run_id", sort=True):
        g = g.sort_values("global_time_ms")
        jaccards, persists = [], []
        sets = list(g["trip_set"])
        for left, right in zip(sets[:-1], sets[1:]):
            union = len(left | right)
            jaccards.append(len(left & right) / union if union else 1.0)
            persists.append(len(left & right))
        rows.append({
            "run_id": int(rid),
            "cell": int(g["cell"].iloc[0]),
            "start_t_s": float(g["t_s"].iloc[0]),
            "end_t_s": float(g["t_s"].iloc[-1]),
            "snapshots": int(len(g)),
            "duration_s": float((g["global_time_ms"].iloc[-1] -
                                  g["global_time_ms"].iloc[0]) / 1000.0 + binms / 1000.0),
            "max_vehicles": int(g["vehicles"].max()),
            "max_density_veh_per_m_lane": float(g["density_current"].max()),
            "mean_adjacent_jaccard": float(np.mean(jaccards)) if jaccards else np.nan,
            "min_adjacent_jaccard": float(np.min(jaccards)) if jaccards else np.nan,
            "mean_persisting_vehicles": float(np.mean(persists)) if persists else np.nan,
            "min_persisting_vehicles": int(np.min(persists)) if persists else 0,
            "max_persisting_vehicles": int(np.max(persists)) if persists else 0,
            "adjacent_pairs": int(len(jaccards)),
            "stable_pair_fraction_jaccard_ge_0_5":
                float(np.mean(np.asarray(jaccards) >= 0.5)) if jaccards else np.nan,
        })
    return pd.DataFrame(rows), enriched


def _spacing_summary(snap: pd.DataFrame, violation_keys: set[tuple[int, int]], cfg: LankershimConfig) -> pd.DataFrame:
    pairs = []
    south = snap[snap["approach"] == "S"]
    for (time_ms, cell, lane_id), g in south.groupby(["global_time", "cell", "lane_id"], sort=True):
        if (int(time_ms), int(cell)) not in violation_keys or len(g) < 2:
            continue
        g = g.sort_values("dist_m")
        distance = g["dist_m"].to_numpy()
        speed = g["speed_mps"].to_numpy()
        for i, spacing in enumerate(np.diff(distance)):
            pairs.append({
                "lane_id": int(lane_id),
                "lane_class": classify_lane_id(lane_id),
                "both_queued": bool(speed[i] < cfg.queue_speed_mps and speed[i + 1] < cfg.queue_speed_mps),
                "front_center_spacing_m": float(spacing),
            })
    if not pairs:
        return pd.DataFrame(columns=["lane_id", "lane_class", "both_queued", "pairs",
                                     "min_m", "p10_m", "median_m", "p90_m", "max_m"])
    p = pd.DataFrame(pairs)
    rows = []
    for keys, g in p.groupby(["lane_id", "lane_class", "both_queued"], sort=True):
        values = g["front_center_spacing_m"].to_numpy()
        rows.append({
            "lane_id": int(keys[0]),
            "lane_class": keys[1],
            "both_queued": bool(keys[2]),
            "pairs": int(len(values)),
            "min_m": float(np.min(values)),
            "p10_m": float(np.quantile(values, 0.10)),
            "median_m": float(np.median(values)),
            "p90_m": float(np.quantile(values, 0.90)),
            "max_m": float(np.max(values)),
        })
    return pd.DataFrame(rows)


def _representative_snapshots(violations: pd.DataFrame, runs: pd.DataFrame) -> pd.DataFrame:
    if violations.empty:
        return pd.DataFrame()
    choices: list[tuple[str, pd.Series]] = []
    for occupancy in (7, 8, 9):
        g = violations[violations["vehicles"] == occupancy].sort_values(["t_s", "cell"])
        if not g.empty:
            choices.append((f"first_occupancy_{occupancy}", g.iloc[0]))
    max_occ = int(violations["vehicles"].max())
    choices.append(("first_maximum_occupancy", violations[violations["vehicles"] == max_occ]
                    .sort_values(["t_s", "cell"]).iloc[0]))
    if not runs.empty:
        longest = runs.sort_values(["snapshots", "start_t_s"], ascending=[False, True]).iloc[0]
        choices.append(("start_of_longest_run", violations[
            violations["run_id"] == int(longest["run_id"])
        ].sort_values("t_s").iloc[0]))
    choices.append(("highest_turn_bay_contribution", violations.sort_values(
        ["turn_bay_vehicles", "t_s"], ascending=[False, True]).iloc[0]))
    choices.append(("closest_to_cell_boundary", violations.sort_values(
        ["min_boundary_distance_m", "t_s"], ascending=[True, True]).iloc[0]))
    merged: dict[tuple[int, int], dict] = {}
    run_ordinals = {}
    for run_id, group in violations.groupby("run_id", sort=True):
        trips = sorted(set().union(*group["trip_set"].tolist()))
        run_ordinals[int(run_id)] = {trip: i + 1 for i, trip in enumerate(trips)}
    for reason, row in choices:
        key = (int(row["global_time_ms"]), int(row["cell"]))
        if key not in merged:
            merged[key] = {
                "selection_reasons": [],
                "t_s": float(row["t_s"]),
                "global_time_ms": int(row["global_time_ms"]),
                "cell": int(row["cell"]),
                "vehicles": int(row["vehicles"]),
                "density_current": float(row["density_current"]),
                "density_documented": float(row["density_documented"]),
                "lane_signature": row["lane_signature"],
                "lanes_present": int(row["lanes_present"]),
                "max_vehicles_one_lane": int(row["max_vehicles_one_lane"]),
                "turn_bay_vehicles": int(row["turn_bay_vehicles"]),
                "min_boundary_distance_m": float(row["min_boundary_distance_m"]),
                "run_id": int(row["run_id"]),
                "persisting_from_previous": int(row["persisting_from_previous"]),
                "persisting_to_next": int(row["persisting_to_next"]),
                "vehicle_ordinals": ";".join(
                    str(run_ordinals[int(row["run_id"])][trip])
                    for trip in sorted(row["trip_set"])),
            }
        merged[key]["selection_reasons"].append(reason)
    rows = []
    for item in merged.values():
        item["selection_reasons"] = ";".join(item["selection_reasons"])
        rows.append(item)
    return pd.DataFrame(rows).sort_values(["t_s", "cell"]).reset_index(drop=True)


def _common_reference_sensitivity(
    trajectories: pd.DataFrame,
    records: pd.DataFrame,
    crossings: pd.DataFrame,
    cfg: LankershimConfig,
    lanes: int,
    jam_density: float,
) -> dict:
    """Recompute South distances from one median zone-entry coordinate."""
    entries = crossings[(crossings["included"]) & (crossings["approach"] == "S")]
    if entries.empty:
        return {"available": False, "reason": "no included South crossings"}
    entry_x = float(entries["entry_x_m"].median())
    entry_y = float(entries["entry_y_m"].median())
    positions = trajectories[["trip", "global_time", "global_x", "global_y"]]
    merged = records[records["approach"] == "S"].merge(
        positions, on=["trip", "global_time"], how="left", validate="one_to_one")
    if merged[["global_x", "global_y"]].isna().any().any():
        return {"available": False, "reason": "trajectory coordinates did not join uniquely"}
    common = np.hypot(merged["global_x"] * FT - entry_x, merged["global_y"] * FT - entry_y)
    difference = common - merged["dist_m"]
    adjusted = records.copy()
    mask = adjusted["approach"] == "S"
    adjusted.loc[mask, "dist_m"] = common.to_numpy()
    snap = _snapshot_records(adjusted, crossings, cfg)
    groups = _cell_groups(snap, "S")
    density = groups["vehicles"] / (cfg.dx_m * lanes)
    return {
        "available": True,
        "reference": "median South zone-entry coordinate",
        "entry_x_m": entry_x,
        "entry_y_m": entry_y,
        "nonempty_snapshots": int(len(groups)),
        "violations": int((density > jam_density + 1e-12).sum()),
        "max_density": float(density.max()) if len(density) else 0.0,
        "median_absolute_distance_change_m": float(np.median(np.abs(difference))),
        "p95_absolute_distance_change_m": float(np.quantile(np.abs(difference), 0.95)),
    }


def _count_violations_with_offset(
    approach_records: pd.DataFrame,
    crossings: pd.DataFrame,
    cfg: LankershimConfig,
    lanes: int,
    jam_density: float,
    offset_m: float,
) -> dict:
    snap = _snapshot_records(approach_records, crossings, cfg, offset_m)
    groups = _cell_groups(snap, "S")
    groups["density"] = groups["vehicles"] / (cfg.dx_m * lanes)
    return {
        "offset_m": float(offset_m),
        "nonempty_snapshots": int(len(groups)),
        "violations": int((groups["density"] > jam_density + 1e-12).sum()),
        "max_density": float(groups["density"].max()) if len(groups) else 0.0,
    }


def analyze_geometry(
    trajectories: pd.DataFrame,
    cfg: LankershimConfig,
    raw_site_config: dict,
    processed_cells: pd.DataFrame | None = None,
    processed_metadata: dict | None = None,
    jam_density: float = 0.15,
) -> dict:
    """Run the independent geometry and South-cell diagnostic.

    ``trajectories`` must be cleaned using :func:`traffic_cps.ngsim.load_trajectories`
    or :func:`traffic_cps.ngsim.clean_trajectories`.  Real data are optional for unit
    tests; no files are written by this function.
    """
    df = trajectories if "trip" in trajectories else segment_trips(trajectories, cfg.max_gap_s)
    crossings, records = extract_crossings(df, cfg)
    if crossings.empty:
        raise ValueError(f"No trips enter intersection {cfg.intersection_id}")
    inferred = infer_through_lanes(records)
    if processed_metadata is not None:
        lanes_used = {a: int(processed_metadata["lanes_used"].get(a) or 0) for a in APPROACHES}
    else:
        lanes_used = {a: int(cfg.through_lanes.get(a) or inferred.get(a) or 0) for a in APPROACHES}
    geometry = raw_site_config["_geometry_evidence"]
    lane_usage = lane_usage_table(records, inferred, cfg.through_lanes, geometry)

    if processed_cells is not None:
        recalculated = cell_densities(records, crossings, cfg, lanes_used)
        keys = ["t_s", "global_time_ms", "approach", "cell", "vehicles", "density_veh_per_m_lane"]
        left = processed_cells[keys].sort_values(keys[:-1]).reset_index(drop=True)
        right = recalculated[keys].sort_values(keys[:-1]).reset_index(drop=True)
        try:
            pd.testing.assert_frame_equal(left, right, check_dtype=False, atol=1e-12, rtol=0)
        except AssertionError as exc:
            raise ValueError("processed cells do not match an independent pipeline replay") from exc

    snap = _snapshot_records(records, crossings, cfg)
    groups = _cell_groups(snap, "S")
    current_lanes = lanes_used["S"]
    documented_lanes = geometry["approaches"]["S"]["documented_through_lanes"]
    if not current_lanes or not documented_lanes:
        raise ValueError("South current and documented lane counts are required for the diagnostic")
    groups["density_current"] = groups["vehicles"] / (cfg.dx_m * current_lanes)
    groups["density_documented"] = groups["vehicles"] / (cfg.dx_m * documented_lanes)
    groups["density_regular_only_current"] = groups["regular_vehicles"] / (cfg.dx_m * current_lanes)
    groups["density_regular_only_documented"] = (
        groups["regular_vehicles"] / (cfg.dx_m * documented_lanes))
    groups["violates_current"] = groups["density_current"] > jam_density + 1e-12
    groups["violates_documented"] = groups["density_documented"] > jam_density + 1e-12
    violations = groups[groups["violates_current"]].copy()
    runs, violations = _violation_runs(violations, int(round(cfg.bin_s * 1000)))

    by_cell = (groups.groupby(["cell", "vehicles"], as_index=False)
               .agg(snapshot_count=("global_time_ms", "size"),
                    current_violation_count=("violates_current", "sum"),
                    documented_violation_count=("violates_documented", "sum"),
                    density_current=("density_current", "first"),
                    density_documented=("density_documented", "first")))
    composition = (violations.groupby(
        ["cell", "vehicles", "lane_signature", "lanes_present", "max_vehicles_one_lane",
         "regular_vehicles", "turn_bay_vehicles", "unknown_lane_vehicles"], as_index=False)
        .agg(snapshot_count=("global_time_ms", "size"),
             first_t_s=("t_s", "min"), last_t_s=("t_s", "max"),
             minimum_boundary_distance_m=("min_boundary_distance_m", "min")))
    violation_keys = set(zip(violations["global_time_ms"].astype(int), violations["cell"].astype(int)))
    spacing = _spacing_summary(snap, violation_keys, cfg)
    representatives = _representative_snapshots(violations, runs)

    offset_results = [
        _count_violations_with_offset(records, crossings, cfg, current_lanes, jam_density, offset)
        for offset in (-1.2192, 0.0, 1.2192, cfg.dx_m / 2.0)
    ]
    common_reference = _common_reference_sensitivity(
        df, records, crossings, cfg, current_lanes, jam_density)
    occupancy = groups["vehicles"].value_counts().sort_index()
    run_pairs = int(runs["adjacent_pairs"].sum()) if not runs.empty else 0
    stable_pairs = 0
    if not runs.empty:
        stable_pairs = int(round(float((runs["stable_pair_fraction_jaccard_ge_0_5"]
                                        * runs["adjacent_pairs"]).fillna(0).sum())))
    summary = {
        "intersection_id": cfg.intersection_id,
        "jam_density_veh_per_m_lane": float(jam_density),
        "cell_length_m": float(cfg.dx_m),
        "south": {
            "current_lanes_used": int(current_lanes),
            "documented_through_lanes": int(documented_lanes),
            "nonempty_cell_snapshots": int(len(groups)),
            "current_divisor_violations": int(groups["violates_current"].sum()),
            "documented_divisor_violations": int(groups["violates_documented"].sum()),
            "maximum_vehicles": int(groups["vehicles"].max()),
            "maximum_density_current": float(groups["density_current"].max()),
            "maximum_density_documented": float(groups["density_documented"].max()),
            "occupancy_counts": {str(int(k)): int(v) for k, v in occupancy.items()},
            "violation_runs": int(len(runs)),
            "longest_violation_run_snapshots": int(runs["snapshots"].max()) if len(runs) else 0,
            "adjacent_violation_pairs": run_pairs,
            "stable_adjacent_pairs_jaccard_ge_0_5": stable_pairs,
            "violating_snapshots_with_turn_bay_vehicle":
                int((violations["turn_bay_vehicles"] > 0).sum()),
            "violating_snapshots_with_unknown_lane_vehicle":
                int((violations["unknown_lane_vehicles"] > 0).sum()),
            "regular_only_current_divisor_violations":
                int((groups["density_regular_only_current"] > jam_density + 1e-12).sum()),
            "regular_only_documented_divisor_violations":
                int((groups["density_regular_only_documented"] > jam_density + 1e-12).sum()),
            "boundary_offset_sensitivity": offset_results,
            "common_zone_entry_reference_sensitivity": common_reference,
            "vehicle_length_available": False,
            "spacing_limitation": (
                "The supplied reduced-column CSV omits v_length and v_class; spacing is front-center "
                "distance in the per-vehicle zone-entry projection, not a net bumper gap."
            ),
        },
        "lane_inference": {
            "inferred": {a: int(v) for a, v in inferred.items()},
            "configured": {a: int(v) for a, v in cfg.through_lanes.items()},
            "documented": {a: geometry["approaches"][a]["documented_through_lanes"]
                           for a in APPROACHES},
        },
        "interpretation": (
            "The current five-percent record-share rule omits map-supported South lane 4. "
            "A four-lane sensitivity removes above-jam classifications without clipping "
            "observations or changing jam density, but the published raster does not resolve "
            "lane 4's full longitudinal availability. Historical pipeline outputs are retained."
        ),
    }
    return {
        "summary": summary,
        "lane_usage": lane_usage,
        "density_by_cell": by_cell,
        "density_violation_runs": runs,
        "density_lane_composition": composition,
        "representative_snapshots": representatives,
        "spacing_summary": spacing,
    }


def diagnostic_readme(summary: dict) -> str:
    """Create a concise, deterministic README for the compact diagnostic outputs."""
    south = summary["south"]
    return f"""# NGSIM Lankershim geometry diagnostic

These compact tables were generated from the locally supplied FHWA NGSIM Lankershim
trajectory CSV. The raw CSV and full processed tables are not committed.

## Result

The existing pipeline result is reproduced before sensitivity analysis. It contains
{south['nonempty_cell_snapshots']:,} nonempty South cell snapshots and
{south['current_divisor_violations']:,} values above 0.15 veh/m/lane using the current
{south['current_lanes_used']}-lane divisor. The published lane map supports
{south['documented_through_lanes']} ordinary northbound lanes. With that divisor the
maximum observed occupancy has density {south['maximum_density_documented']:.6f}
veh/m/lane and {south['documented_divisor_violations']} snapshots exceed 0.15.
The raster does not establish lane 4's full longitudinal availability, so this is a
sensitivity result rather than a production geometry correction.

No observation was clipped and the CTM jam density was not changed. The historical
pipeline outputs remain unchanged. See `docs/ngsim_evidence_register.md` for claim
provenance and uncertainty.

## Reproduce

```bash
python scripts/validate_ngsim_geometry.py \\
  --input ~/data/ngsim_lankershim/raw/ngsim_lankershim.csv \\
  --config data/config/lankershim_int2.json \\
  --processed data/processed/lankershim_int2 \\
  --output outputs/extension/ngsim_geometry
```

The supplied reduced-column CSV omits vehicle length and class. `spacing_summary.csv`
therefore reports front-center longitudinal spacing only, not net bumper gaps.

## License and attribution

Source: U.S. Department of Transportation Federal Highway Administration (2016),
*Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data*, ITS
DataHub dataset `8ect-6jqj`, DOI 10.21949/1504477. Accessed 2026-12-06. The portal
lists CC BY-SA 3.0; these derived tables are distributed under the same terms.
"""
