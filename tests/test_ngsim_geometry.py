"""Tests for evidence, timing, geometry, and density diagnostics."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from traffic_cps.ngsim import LankershimConfig, clean_trajectories, run_pipeline
from traffic_cps.ngsim_geometry import (
    analyze_geometry,
    classify_lane_id,
    load_evidence_index,
    load_site_config,
    validate_timing_config,
)
from traffic_cps.ngsim_synthetic import SyntheticVehicle, default_fixture, make_records

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / "data/config/ngsim_evidence_index.json"
REGISTER = ROOT / "docs/ngsim_evidence_register.md"
SITE_CONFIG = ROOT / "data/config/lankershim_int2.json"
TIMING = ROOT / "data/config/lankershim_signal_timing.json"


@pytest.fixture(scope="module")
def evidence():
    return load_evidence_index(INDEX, REGISTER)


def test_lane_id_classification_uses_lankershim_namespace():
    expected = {
        -1: "unknown",
        0: "intersection_or_unclassified",
        1: "regular",
        10: "regular",
        11: "left_turn_bay",
        30: "left_turn_bay",
        31: "right_turn_bay",
        100: "right_turn_bay",
        101: "special_left_turn_bay",
        102: "unknown",
    }
    assert {value: classify_lane_id(value) for value in expected} == expected


def test_evidence_index_resolves_register_and_rejects_duplicates(evidence, tmp_path):
    assert evidence["GEOM-INT-001"]["evidence_class"] == "primary_document"
    assert evidence["SIGNAL-CYCLE-001"]["evidence_class"] == "secondary_source"
    raw = json.loads(INDEX.read_text())
    raw["claims"].append(dict(raw["claims"][0]))
    bad = tmp_path / "bad_index.json"
    bad.write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="duplicate evidence id"):
        load_evidence_index(bad)


def test_timing_schema_preserves_unknowns_and_source_status(evidence):
    timing = json.loads(TIMING.read_text())
    validate_timing_config(timing, evidence)
    nominal = timing["nominal_controller"]
    assert nominal["cycle_length_s"]["value"] == 100
    assert nominal["cycle_length_s"]["status"] == "secondary_reported"
    assert nominal["coordination"]["value"] is None
    assert nominal["phase_sequence"]["status"] == "unresolved"
    assert timing["actual_operation"]["signal_clock_minus_video_clock_s"]["value"] == 28


def test_timing_schema_rejects_fabricated_or_unreferenced_values(evidence):
    timing = json.loads(TIMING.read_text())
    timing["nominal_controller"]["yellow_intervals_s"]["value"] = 3
    with pytest.raises(ValueError, match="unresolved values must be null"):
        validate_timing_config(timing, evidence)
    timing = json.loads(TIMING.read_text())
    timing["nominal_controller"]["cycle_length_s"]["evidence_ids"] = []
    with pytest.raises(ValueError, match="require evidence_ids"):
        validate_timing_config(timing, evidence)


def test_site_geometry_is_additive_and_reports_lane_conflict(evidence):
    raw, cfg = load_site_config(SITE_CONFIG, evidence)
    assert cfg.through_lanes == {}
    assert raw["_geometry_evidence"]["approaches"]["N"]["documented_through_lanes"] == 3
    assert raw["_geometry_evidence"]["approaches"]["S"]["documented_through_lanes"] == 4
    assert raw["_geometry_evidence"]["approaches"]["E"]["documented_through_lanes"] is None


def _queued_south_fixture():
    vehicles = []
    lane_ids = [1, 1, 2, 2, 3, 4, 11]
    for i, (lane_id, stop) in enumerate(zip(lane_ids, [1, 3, 5, 7, 9, 11, 13])):
        vehicles.append(SyntheticVehicle(
            100 + i,
            "S",
            0.0,
            20.0,
            speed_mps=10.0,
            movement=1,
            lane_id=lane_id,
            stop_at_m=float(stop),
            stop_until_s=20.0,
        ))
    return clean_trajectories(make_records(vehicles))


def test_density_diagnostic_tracks_persistence_lanes_and_turn_bay(evidence):
    raw_config, cfg = load_site_config(SITE_CONFIG, evidence)
    metadata = {"lanes_used": {"N": 3, "S": 3, "E": 1, "W": 2}}
    result = analyze_geometry(
        _queued_south_fixture(), cfg, raw_config, processed_metadata=metadata, jam_density=0.15)
    south = result["summary"]["south"]
    assert south["current_divisor_violations"] > 0
    assert south["documented_divisor_violations"] == 0
    assert south["longest_violation_run_snapshots"] > 1
    assert south["stable_adjacent_pairs_jaccard_ge_0_5"] > 0
    assert south["violating_snapshots_with_turn_bay_vehicle"] > 0
    assert south["regular_only_current_divisor_violations"] < south["current_divisor_violations"]
    assert south["common_zone_entry_reference_sensitivity"]["available"]
    assert not result["density_violation_runs"].empty
    assert not result["representative_snapshots"].empty
    assert result["representative_snapshots"]["vehicle_ordinals"].str.len().min() > 0
    assert (result["lane_usage"].query("approach == 'S' and lane_id == 11")["lane_class"]
            == "left_turn_bay").all()


def test_cli_runs_on_synthetic_fixture(tmp_path):
    raw_csv = tmp_path / "synthetic.csv"
    processed = tmp_path / "processed"
    output = tmp_path / "diagnostic"
    fixture = default_fixture()
    fixture.to_csv(raw_csv, index=False)
    result = run_pipeline(clean_trajectories(fixture), LankershimConfig.from_json(SITE_CONFIG))
    processed.mkdir()
    result["cells"].to_csv(processed / "cells.csv", index=False)
    (processed / "metadata.json").write_text(json.dumps(result["metadata"]))
    run = subprocess.run([
        sys.executable,
        str(ROOT / "scripts/validate_ngsim_geometry.py"),
        "--input", str(raw_csv),
        "--config", str(SITE_CONFIG),
        "--processed", str(processed),
        "--output", str(output),
    ], capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    summary = json.loads((output / "summary.json").read_text())
    assert summary["intersection_id"] == 2
    for name in (
        "lane_usage.csv",
        "density_by_cell.csv",
        "density_violation_runs.csv",
        "density_lane_composition.csv",
        "representative_snapshots.csv",
        "spacing_summary.csv",
        "README.md",
    ):
        assert (output / name).exists()


def test_existing_synthetic_pipeline_result_is_unchanged():
    result = run_pipeline(clean_trajectories(default_fixture()), LankershimConfig())
    assert result["metadata"]["lanes_inferred"] == {"E": 1, "N": 2, "S": 1, "W": 1}
    assert result["metadata"]["n_crossings"] == 9
    assert result["demand_raw"][list("NSEW")].sum().to_dict() == pytest.approx(
        {"N": 1.5, "S": 2.0, "E": 2.0, "W": 1.0})
