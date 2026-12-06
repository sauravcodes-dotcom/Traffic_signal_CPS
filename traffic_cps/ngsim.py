"""Preprocessing of NGSIM Lankershim Boulevard trajectories into approach-level demand.

Pipeline (each step is a function so it can be tested on a synthetic fixture):

    raw 0.1 s trajectory records                         ``load_trajectories``
    -> trips (vehicle id + contiguous time)              ``segment_trips``
    -> approach crossings at one intersection            ``extract_crossings``
       (approach = travel direction before entering the intersection zone,
        movement = NGSIM Movement code inside it)
    -> per-second approach measurements                  ``aggregate_per_second``
    -> model demand tables (t_s, N, S, E, W) in veh/s/lane ``demand_tables``

Only fields documented in the official NGSIM data dictionary are used
(https://data.transportation.gov/api/views/8ect-6jqj/columns.json):
Vehicle_ID, Global_Time (ms since epoch), Global_X/Global_Y (ft, State Plane NAD83
coordinates per the dictionary; only differences are used), v_Vel (ft/s), Lane_ID, Int_ID (1 southernmost
... 4 northernmost, 0 = not in an intersection), Section_ID, Direction (1 EB, 2 NB,
3 WB, 4 SB), Movement (1 through, 2 left, 3 right), Location.

Explicit modelling choices (all configurable, all recorded in the output metadata):

* The "stop line" is approximated by the first trajectory record of a trip inside
  the intersection zone ``Int_ID == k`` (the zone boundary NGSIM used to label
  records). It is *not* a surveyed stop-line position.
* Distance to the stop line is the straight-line (Euclidean) distance from a record's
  Global_X/Global_Y to the vehicle's own zone-entry point. This assumes straight
  approaches over the reference distance and avoids accumulating position jitter.
* Model demand is the count of vehicles crossing a virtual upstream detector at
  ``reference_distance_m`` (default 150 m, the length of the CTM road) before the
  stop line. Trips first observed closer than that are "censored" for that detector.
* Vehicle IDs are reused across the two 15-minute files and are "not linked" according
  to the dictionary, so a trip is a run of records of one Vehicle_ID with no gap larger
  than ``max_gap_s``.
* A record is "queued" when its speed is below ``queue_speed_mps`` (default 5 mph =
  2.235 m/s, an HCM-style queued-vehicle convention).

Nothing here infers signal phases, lane semantics for Lane_ID >= 10 or intersection
geometry; those must come from the official supporting documents and are exposed as
configuration (``data/config/*.json``).
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

FT = 0.3048  # metres per foot (exact)
APPROACHES = ("N", "S", "E", "W")
# NGSIM Direction code -> travel direction; the approach is named after the side the
# vehicle comes *from*: a southbound vehicle (Direction 4) uses the North approach.
DEFAULT_DIRECTION_TO_APPROACH = {"4": "N", "2": "S", "3": "E", "1": "W"}
REQUIRED_COLUMNS = ("vehicle_id", "global_time", "global_x", "global_y", "v_vel",
                    "lane_id", "int_id", "direction", "movement")


@dataclass
class LankershimConfig:
    """Configuration of the approach mapping and aggregation (see data/config/)."""
    intersection_id: int = 2
    location: str = "lankershim"
    direction_to_approach: dict = field(default_factory=lambda: dict(DEFAULT_DIRECTION_TO_APPROACH))
    movements: tuple = (1,)                 # 1 = through only (the CTM has no turns)
    reference_distance_m: float = 150.0     # virtual upstream detector (CTM road length)
    reference_distance_overrides_m: dict = field(default_factory=dict)
    queue_speed_mps: float = 5 * 0.44704    # 5 mph
    max_gap_s: float = 1.0
    bin_s: float = 1.0
    start_ms: int | None = None
    end_ms: int | None = None
    through_lanes: dict = field(default_factory=dict)   # approach -> lanes; empty = infer
    min_uncensored_fraction: float = 0.8    # below this, the upstream detector is unreliable
    demand_source: dict = field(default_factory=dict)   # approach -> "reference"|"departures"|"auto"
    smoothing_window_s: int = 60
    n_cells: int = 10
    dx_m: float = 15.0
    notes: str = ""

    @classmethod
    def from_json(cls, path):
        raw = json.loads(Path(path).read_text())
        raw = {k: v for k, v in raw.items() if not k.startswith("_")}
        if "movements" in raw:
            raw["movements"] = tuple(int(m) for m in raw["movements"])
        cfg = cls(**raw)
        cfg.validate()
        return cfg

    def validate(self):
        vals = sorted(self.direction_to_approach.values())
        if any(v not in APPROACHES for v in vals) or len(set(vals)) != len(vals):
            raise ValueError("direction_to_approach must map to distinct N/S/E/W approaches")
        if self.reference_distance_m <= 0 or self.bin_s <= 0 or self.max_gap_s <= 0:
            raise ValueError("distances and time steps must be positive")
        for a, s in self.demand_source.items():
            if s not in ("reference", "departures", "auto"):
                raise ValueError(f"demand_source[{a}] must be reference, departures or auto")

    def ref_distance(self, approach):
        return float(self.reference_distance_overrides_m.get(approach, self.reference_distance_m))


# ------------------------------------------------------------------------------ loading
def load_trajectories(path, location="lankershim", chunksize=500_000):
    """Read an NGSIM CSV (portal export or SODA download), normalise column names to
    lower case, keep one location and the columns this pipeline uses.
    """
    keep = list(REQUIRED_COLUMNS) + ["section_id", "frame_id", "location", "v_class"]
    parts = []
    for chunk in pd.read_csv(path, chunksize=chunksize, low_memory=False):
        chunk.columns = [c.strip().lower() for c in chunk.columns]
        missing = [c for c in REQUIRED_COLUMNS if c not in chunk.columns]
        if missing:
            raise ValueError(f"{path}: missing NGSIM columns {missing}")
        if "location" in chunk.columns and location is not None:
            chunk = chunk[chunk["location"].astype(str).str.lower() == location]
        parts.append(chunk[[c for c in keep if c in chunk.columns]])
    df = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame(columns=keep)
    return clean_trajectories(df)


def clean_trajectories(df):
    df = df.copy()
    df.columns = [c.lower() for c in df.columns]
    for c in ("vehicle_id", "global_time", "lane_id", "int_id", "direction", "movement"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ("global_x", "global_y", "v_vel"):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=list(REQUIRED_COLUMNS))
    df = df.astype({"vehicle_id": "int64", "global_time": "int64", "lane_id": "int64",
                    "int_id": "int64", "direction": "int64", "movement": "int64"})
    df = df.drop_duplicates(subset=["vehicle_id", "global_time"])
    return df.sort_values(["vehicle_id", "global_time"]).reset_index(drop=True)


def segment_trips(df, max_gap_s=1.0):
    """Add ``trip`` (int): a new trip starts at a new Vehicle_ID or a time gap > max_gap_s."""
    df = df.sort_values(["vehicle_id", "global_time"]).reset_index(drop=True)
    new = (df["vehicle_id"].diff() != 0) | (df["global_time"].diff() > max_gap_s * 1000)
    df["trip"] = np.cumsum(new.to_numpy()) - 1
    return df


# ------------------------------------------------------------------------------ crossings
def extract_crossings(df, cfg: LankershimConfig):
    """One row per trip that enters intersection ``cfg.intersection_id``.

    Columns: trip, vehicle_id, approach, direction, movement, entry_ms, entry_x_m,
    entry_y_m, first_obs_ms, first_obs_dist_m, ref_cross_ms (NaN if censored),
    censored, included (movement in cfg.movements and approach mapped).
    Also returns the per-record approach table used for snapshots (records of the
    approach run: before entry, not inside any intersection, within the reference
    distance), with dist_m, speed_mps and the trip's approach.
    """
    k = cfg.intersection_id
    rows, recs = [], []
    d2a = {int(d): a for d, a in cfg.direction_to_approach.items()}
    for trip, g in df.groupby("trip", sort=False):
        inside = (g["int_id"].to_numpy() == k)
        if not inside.any():
            continue
        i_entry = int(np.argmax(inside))
        gi = g.iloc[i_entry:]
        gi = gi[gi["int_id"] == k]
        # Approach run: records immediately before entry that are outside every intersection
        before = g.iloc[:i_entry]
        ints = before["int_id"].to_numpy()
        j = len(before)
        while j > 0 and ints[j - 1] == 0:
            j -= 1
        run = before.iloc[j:]
        direction = int(run["direction"].iloc[-1]) if len(run) else int(gi["direction"].iloc[0])
        movement = int(gi["movement"].mode().iloc[0])
        approach = d2a.get(direction)
        ex, ey = g["global_x"].iloc[i_entry] * FT, g["global_y"].iloc[i_entry] * FT
        entry_ms = int(g["global_time"].iloc[i_entry])
        if len(run):
            dist = np.hypot(run["global_x"].to_numpy() * FT - ex, run["global_y"].to_numpy() * FT - ey)
            t = run["global_time"].to_numpy()
        else:
            dist, t = np.zeros(0), np.zeros(0, dtype=np.int64)
        dref = cfg.ref_distance(approach) if approach else cfg.reference_distance_m
        first_dist = float(dist[0]) if len(dist) else 0.0
        censored = first_dist < dref
        ref_ms = np.nan
        if not censored:
            # first record at or inside the reference distance
            ref_ms = float(t[int(np.argmax(dist <= dref))]) if (dist <= dref).any() else float(entry_ms)
        included = approach is not None and movement in cfg.movements
        rows.append(dict(trip=int(trip), vehicle_id=int(g["vehicle_id"].iloc[0]),
                         approach=approach, direction=direction, movement=movement,
                         entry_ms=entry_ms, entry_x_m=ex, entry_y_m=ey,
                         first_obs_ms=int(t[0]) if len(t) else entry_ms,
                         first_obs_dist_m=first_dist, ref_cross_ms=ref_ms,
                         censored=bool(censored), included=bool(included)))
        if included and len(run):
            within = dist <= dref
            recs.append(pd.DataFrame(dict(
                trip=int(trip), approach=approach, global_time=t[within],
                dist_m=dist[within], speed_mps=run["v_vel"].to_numpy()[within] * FT,
                lane_id=run["lane_id"].to_numpy()[within])))
    crossings = pd.DataFrame(rows, columns=[
        "trip", "vehicle_id", "approach", "direction", "movement", "entry_ms", "entry_x_m",
        "entry_y_m", "first_obs_ms", "first_obs_dist_m", "ref_cross_ms", "censored", "included"])
    approach_records = (pd.concat(recs, ignore_index=True) if recs else
                        pd.DataFrame(columns=["trip", "approach", "global_time", "dist_m",
                                              "speed_mps", "lane_id"]))
    return crossings, approach_records


def infer_through_lanes(approach_records, min_share=0.05):
    """Distinct regular lane IDs (1..9) used on each approach by included vehicles.

    Lane_ID 0 and codes >= 10 are excluded because their meaning (intersection box,
    turn bays, auxiliary lanes) is site specific and must be checked in the official
    Lankershim metadata; a lane counts if it carries >= ``min_share`` of the records.
    """
    out = {}
    for a, g in approach_records.groupby("approach"):
        lanes = g.loc[(g["lane_id"] >= 1) & (g["lane_id"] <= 9), "lane_id"]
        if len(lanes) == 0:
            continue
        share = lanes.value_counts(normalize=True)
        out[a] = int((share >= min_share).sum())
    return out


# ------------------------------------------------------------------------------ aggregation
def time_window(crossings, cfg: LankershimConfig):
    """[t0, t1) in epoch ms: from the first observation of any crossing trip (floored to
    a whole second) to one second after the last zone entry, unless set in the config."""
    t0 = (cfg.start_ms if cfg.start_ms is not None
          else int(crossings["first_obs_ms"].min() // 1000 * 1000))
    t1 = (cfg.end_ms if cfg.end_ms is not None
          else int(np.ceil(crossings["entry_ms"].max() / 1000) * 1000) + 1000)
    if t1 <= t0:
        raise ValueError("empty time window")
    return int(t0), int(t1)


def aggregate_per_second(crossings, approach_records, cfg: LankershimConfig):
    """Per-bin, per-approach measurements (long format).

    For bin [t0 + i*bin, t0 + (i+1)*bin):
      * ``arrivals_ref``: included, uncensored trips whose virtual-detector crossing
        (``ref_cross_ms``) falls in the bin (vehicles entering the modeled road);
      * ``departures``: included trips entering the intersection zone in the bin
        (stop-line discharge proxy);
      * ``censored_departures``: included departures whose trip was first observed
        closer than the reference distance (they are missing from ``arrivals_ref``);
      * snapshot at the bin start (records with global_time == bin start, i.e. the
        0.1 s frame at the full second): ``n_on_approach`` (vehicles within the
        reference distance, before entry), ``mean_speed_mps`` (arithmetic mean of
        their speeds, NaN if none), ``n_queued`` (speed < queue_speed_mps) and
        ``queue_extent_m`` (largest distance-to-stop-line among queued vehicles, an
        upper bound on the back of queue; 0 if none).
    """
    inc = crossings[crossings["included"]]
    t0, t1 = time_window(crossings, cfg)
    binms = int(round(cfg.bin_s * 1000))
    nb = int(np.ceil((t1 - t0) / binms))
    edges = t0 + binms * np.arange(nb + 1)
    rows = []
    for a in APPROACHES:
        ga = inc[inc["approach"] == a]
        dep = np.histogram(ga["entry_ms"], bins=edges)[0]
        cdep = np.histogram(ga.loc[ga["censored"], "entry_ms"], bins=edges)[0]
        arr = np.histogram(ga["ref_cross_ms"].dropna(), bins=edges)[0]
        rec = approach_records[approach_records["approach"] == a]
        snap = rec[rec["global_time"].isin(edges[:-1])]
        by = snap.groupby("global_time")
        n_on = by.size().reindex(edges[:-1], fill_value=0).to_numpy()
        vmean = by["speed_mps"].mean().reindex(edges[:-1]).to_numpy()
        q = snap[snap["speed_mps"] < cfg.queue_speed_mps].groupby("global_time")
        nq = q.size().reindex(edges[:-1], fill_value=0).to_numpy()
        qext = q["dist_m"].max().reindex(edges[:-1], fill_value=0.0).to_numpy()
        rows.append(pd.DataFrame(dict(
            t_s=(edges[:-1] - t0) / 1000.0, global_time_ms=edges[:-1], approach=a,
            arrivals_ref=arr, departures=dep, censored_departures=cdep,
            n_on_approach=n_on, mean_speed_mps=vmean, n_queued=nq, queue_extent_m=qext)))
    return pd.concat(rows, ignore_index=True)


def cell_densities(approach_records, crossings, cfg: LankershimConfig, lanes: dict):
    """CTM-cell densities (veh/m/lane) from second snapshots, long format.

    Cell index follows ``traffic_cps.core``: cell n_cells-1 is adjacent to the stop
    line. A vehicle at distance d occupies cell n_cells-1-floor(d/dx); vehicles beyond
    n_cells*dx are ignored. Density = count / (dx * lanes); approaches with unknown
    lane counts are skipped.
    """
    t0, t1 = time_window(crossings, cfg)
    binms = int(round(cfg.bin_s * 1000))
    snaps = approach_records[(approach_records["global_time"] - t0) % binms == 0]
    snaps = snaps[(snaps["global_time"] >= t0) & (snaps["global_time"] < t1)]
    snaps = snaps[snaps["dist_m"] < cfg.n_cells * cfg.dx_m]
    out = []
    for a, g in snaps.groupby("approach"):
        if not lanes.get(a):
            continue
        cell = cfg.n_cells - 1 - np.floor(g["dist_m"].to_numpy() / cfg.dx_m).astype(int)
        h = pd.DataFrame(dict(global_time_ms=g["global_time"].to_numpy(), cell=cell))
        c = h.groupby(["global_time_ms", "cell"]).size().rename("vehicles").reset_index()
        c["approach"] = a
        c["density_veh_per_m_lane"] = c["vehicles"] / (cfg.dx_m * lanes[a])
        c["t_s"] = (c["global_time_ms"] - t0) / 1000.0
        out.append(c)
    cols = ["t_s", "global_time_ms", "approach", "cell", "vehicles", "density_veh_per_m_lane"]
    return pd.concat(out, ignore_index=True)[cols] if out else pd.DataFrame(columns=cols)


def coverage_report(crossings, cfg: LankershimConfig):
    """Per approach: included crossings, uncensored fraction and chosen demand source."""
    rep = {}
    inc = crossings[crossings["included"]]
    for a in APPROACHES:
        g = inc[inc["approach"] == a]
        n = len(g)
        frac = float((~g["censored"]).mean()) if n else 0.0
        req = cfg.demand_source.get(a, "auto")
        if req == "auto":
            src = "reference" if n and frac >= cfg.min_uncensored_fraction else "departures"
        else:
            src = req
        rep[a] = dict(included_crossings=int(n), uncensored_fraction=frac,
                      reference_distance_m=cfg.ref_distance(a),
                      median_first_obs_dist_m=float(g["first_obs_dist_m"].median()) if n else None,
                      demand_source=src, requested=req)
    excluded = crossings[~crossings["included"]]
    rep["_excluded"] = {f"approach={a},movement={m}": int(n) for (a, m), n in
                        excluded.groupby(["approach", "movement"], dropna=False).size().items()}
    return rep


def demand_tables(per_second, coverage, lanes: dict, cfg: LankershimConfig):
    """Wide tables (t_s, N, S, E, W) in veh/s per lane for ``DemandSpec(profile="table")``.

    ``raw``: per-bin counts / (bin_s * lanes) from the chosen source (replays the
    observed counts exactly with deterministic arrivals); ``smoothed``: centred
    moving average over ``smoothing_window_s`` (a rate estimate for Poisson arrivals).
    Approaches with an unknown lane count use lanes = 1 and are flagged in metadata.
    The ``departures`` source measures discharge, a lower bound on demand while a
    queue persists beyond the observed region.
    """
    wide = {}
    for a in APPROACHES:
        g = per_second[per_second["approach"] == a].sort_values("t_s")
        src = coverage[a]["demand_source"]
        col = "arrivals_ref" if src == "reference" else "departures"
        wide[a] = g[col].to_numpy() / (cfg.bin_s * max(1, int(lanes.get(a) or 1)))
    t = per_second[per_second["approach"] == APPROACHES[0]].sort_values("t_s")["t_s"].to_numpy()
    raw = pd.DataFrame({"t_s": t, **wide})
    w = max(1, int(round(cfg.smoothing_window_s / cfg.bin_s)))
    sm = raw.copy()
    for a in APPROACHES:
        sm[a] = raw[a].rolling(w, center=True, min_periods=1).mean()
    return raw, sm


def two_approach_projection(table, rule="max"):
    """Optional, lossy projection of a four-approach per-lane table to the two-approach
    model (A = NS group, B = EW group). ``max`` keeps the critical lane of each group
    (what consumes green time); ``mean`` averages the pair. Use only for exploratory
    comparisons and say which rule was used.
    """
    f = np.maximum if rule == "max" else (lambda x, y: 0.5 * (x + y))
    return pd.DataFrame({"t_s": table["t_s"], "A_NS": f(table["N"], table["S"]),
                         "B_EW": f(table["E"], table["W"])})


def run_pipeline(df, cfg: LankershimConfig):
    """Full pipeline on a cleaned trajectory DataFrame. Returns a dict of outputs."""
    cfg.validate()
    df = segment_trips(df, cfg.max_gap_s)
    crossings, recs = extract_crossings(df, cfg)
    if crossings.empty:
        raise ValueError(f"No trips enter intersection {cfg.intersection_id}")
    inferred = infer_through_lanes(recs)
    lanes = {a: int(cfg.through_lanes.get(a) or inferred.get(a) or 0) for a in APPROACHES}
    per_second = aggregate_per_second(crossings, recs, cfg)
    cov = coverage_report(crossings, cfg)
    raw, sm = demand_tables(per_second, cov, lanes, cfg)
    cells = cell_densities(recs, crossings, cfg, lanes)
    t0, t1 = time_window(crossings, cfg)
    meta = dict(config=asdict(cfg), window_ms=[t0, t1], duration_s=(t1 - t0) / 1000.0,
                lanes_used=lanes, lanes_inferred=inferred,
                lanes_from_config={a: v for a, v in cfg.through_lanes.items() if v},
                coverage=cov, n_records=int(len(df)), n_trips=int(df["trip"].nunique()),
                n_crossings=int(len(crossings)),
                mean_rates_veh_per_s_lane={a: float(raw[a].mean()) for a in APPROACHES})
    return dict(crossings=crossings, per_second=per_second, demand_raw=raw,
                demand_smoothed=sm, cells=cells, metadata=meta)
