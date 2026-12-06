"""Tests for the NGSIM Lankershim preprocessing pipeline on the SYNTHETIC fixture."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from traffic_cps.complex_intersection import DemandSpec, FixedTimeSplit, rollout4
from traffic_cps.core import TrafficConfig
from traffic_cps.ngsim import (
    LankershimConfig, clean_trajectories, coverage_report, extract_crossings,
    infer_through_lanes, run_pipeline, segment_trips, two_approach_projection)
from traffic_cps.ngsim_synthetic import T0_MS, SyntheticVehicle, default_fixture, make_records

ROOT = Path(__file__).resolve().parents[1]
DT_TOL = 0.11          # one 0.1 s frame (zone entry is the first record inside the zone)


@pytest.fixture(scope="module")
def result():
    return run_pipeline(clean_trajectories(default_fixture()), LankershimConfig())


def secs(ms):
    return (np.asarray(ms, dtype=float) - T0_MS) / 1000.0


def test_clean_normalises_columns_and_drops_duplicates():
    raw = default_fixture()
    dup = pd.concat([raw, raw.iloc[:5]], ignore_index=True)
    df = clean_trajectories(dup)
    assert len(df) == len(raw)
    assert "vehicle_id" in df.columns and df["global_time"].dtype == np.int64
    with pytest.raises(KeyError):
        clean_trajectories(raw.drop(columns=["Int_ID"]))


def test_trip_segmentation_splits_reused_vehicle_ids():
    df = segment_trips(clean_trajectories(default_fixture()))
    assert df.groupby("vehicle_id")["trip"].nunique()[1] == 2   # ID 1 reused later
    assert df["trip"].nunique() == 9


def test_crossings_approach_movement_and_times(result):
    c = result["crossings"].set_index("trip")
    n = c[c["approach"] == "N"].sort_values("entry_ms")
    assert sorted(n["movement"]) == [1, 1, 1, 2]
    thru = n[n["movement"] == 1]
    assert np.allclose(secs(thru["entry_ms"]), [20, 25, 30], atol=DT_TOL)
    assert np.allclose(secs(thru["ref_cross_ms"]), [5, 10, 15], atol=DT_TOL)
    assert not n[n["movement"] == 2]["included"].any()          # left turn excluded
    # direction code -> approach naming (SB = N, NB = S, WB = E, EB = W)
    assert set(zip(c["direction"], c["approach"])) == {(4, "N"), (2, "S"), (3, "E"), (1, "W")}


def test_censoring_flags_short_upstream_coverage(result):
    c = result["crossings"]
    s = c[c["approach"] == "S"].sort_values("first_obs_ms")
    assert s["censored"].tolist() == [False, True]
    assert np.isnan(s["ref_cross_ms"].iloc[1])
    cov = result["metadata"]["coverage"]
    assert cov["N"]["uncensored_fraction"] == 1.0 and cov["N"]["demand_source"] == "reference"
    assert cov["S"]["uncensored_fraction"] == 0.5 and cov["S"]["demand_source"] == "departures"
    assert cov["_excluded"] == {"approach=N,movement=2": 1}


def test_per_second_counts_and_conservation(result):
    ps = result["per_second"]
    c = result["crossings"]
    inc = c[c["included"]]
    for a in "NSEW":
        g = ps[ps["approach"] == a]
        ga = inc[inc["approach"] == a]
        assert g["departures"].sum() == len(ga)
        assert g["arrivals_ref"].sum() == (~ga["censored"]).sum()
        assert g["censored_departures"].sum() == ga["censored"].sum()
        assert np.allclose(np.diff(g["t_s"]), 1.0)
    n = ps[ps["approach"] == "N"].set_index("t_s")
    assert n.loc[[5.0, 10.0, 15.0], "arrivals_ref"].tolist() == [1, 1, 1]
    assert n.loc[[20.0, 25.0, 30.0], "departures"].tolist() == [1, 1, 1]


def test_queue_speed_and_position_measurements(result):
    s = result["per_second"].query("approach == 'S'").set_index("t_s")
    # S vehicle 20 decelerates instantly and holds 7.5 m before the zone from 21.25 s to 40 s
    assert s.loc[21.0, "n_queued"] == 0 and s.loc[21.0, "mean_speed_mps"] == pytest.approx(10.0)
    for t in (22.0, 30.0, 39.0):
        assert s.loc[t, "n_queued"] == 1 and s.loc[t, "mean_speed_mps"] == 0.0
        assert s.loc[t, "queue_extent_m"] == pytest.approx(7.5, abs=10 * DT_TOL)
    assert s.loc[41.0, "n_on_approach"] == 0 and np.isnan(s.loc[41.0, "mean_speed_mps"])


def test_lane_inference_and_cells(result):
    assert result["metadata"]["lanes_inferred"]["N"] == 2       # lanes 1 and 2; bay 11 excluded
    cells = result["cells"]
    assert cells["cell"].between(0, 9).all()
    # a vehicle at 7.5-8 m from the stop line sits in the last cell (index 9)
    s = cells[(cells["approach"] == "S") & (cells["t_s"] == 30.0)]
    assert s["cell"].tolist() == [9]
    assert s["density_veh_per_m_lane"].iloc[0] == pytest.approx(1 / 15.0)


def test_lane_override_and_demand_per_lane():
    cfg = LankershimConfig(through_lanes={"N": 3})
    res = run_pipeline(clean_trajectories(default_fixture()), cfg)
    assert res["metadata"]["lanes_used"]["N"] == 3
    raw = res["demand_raw"]
    assert raw["N"].sum() == pytest.approx(3 / 3)           # 3 vehicles over 3 lanes
    assert set(raw.columns) == {"t_s", "N", "S", "E", "W"}
    sm = res["demand_smoothed"]
    assert sm[list("NSEW")].min().min() >= 0


def test_forced_demand_source_and_validation():
    cfg = LankershimConfig(demand_source={"S": "reference"})
    res = run_pipeline(clean_trajectories(default_fixture()), cfg)
    assert res["metadata"]["coverage"]["S"]["demand_source"] == "reference"
    assert res["demand_raw"]["S"].sum() == pytest.approx(1.0)  # censored trip missing
    with pytest.raises(ValueError):
        LankershimConfig(demand_source={"S": "guess"}).validate()
    with pytest.raises(ValueError):
        LankershimConfig(direction_to_approach={"1": "N", "2": "N"}).validate()


def test_no_crossings_raises():
    df = clean_trajectories(make_records([SyntheticVehicle(1, "N", 0.0, 200.0)]))
    with pytest.raises(ValueError):
        run_pipeline(df, LankershimConfig(intersection_id=3))


def test_config_file_loads():
    cfg = LankershimConfig.from_json(ROOT / "data/config/lankershim_int2.json")
    assert cfg.intersection_id == 2 and cfg.movements == (1,)
    assert cfg.direction_to_approach["4"] == "N"


def test_demand_table_drives_four_approach_model(result):
    """Deterministic replay of the observed per-lane counts conserves vehicles."""
    tab = result["demand_raw"][list("NSEW")].to_numpy()
    cfg = TrafficConfig(horizon=len(tab), stochastic_arrivals=False)
    rec, _ = rollout4(FixedTimeSplit(20), cfg, demand=DemandSpec(profile="table", table=tab))
    assert rec["arrival_vehicles"] == pytest.approx(tab.sum())
    assert abs(rec["cumulative_mass_error"]) < 1e-9
    proj = two_approach_projection(result["demand_smoothed"])
    assert (proj["A_NS"] >= result["demand_smoothed"]["N"]).all()


def test_cli_synthetic(tmp_path):
    out = tmp_path / "syn"
    r = subprocess.run([sys.executable, str(ROOT / "scripts/prepare_ngsim_lankershim.py"),
                        "--synthetic", "--output", str(out)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    meta = json.loads((out / "metadata.json").read_text())
    assert meta["source"].startswith("SYNTHETIC")
    for f in ("crossings.csv", "per_second.csv", "cells.csv", "demand_raw.csv",
              "demand_smoothed.csv", "two_approach_projection.csv"):
        assert (out / f).exists()
