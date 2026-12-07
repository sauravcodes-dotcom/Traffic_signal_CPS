# Real-world traffic data: NGSIM Lankershim Boulevard

This folder holds the configuration and a small **synthetic** example for the NGSIM preprocessing pipeline (`scripts/prepare_ngsim_lankershim.py`, `traffic_cps/ngsim.py`). Raw NGSIM files and locally processed real-data outputs are **not** committed. `data/raw/` and `data/processed/` are listed in `.gitignore`.

```
data/
  README.md                     this file
  config/lankershim_int2.json   approach mapping and aggregation settings (Int_ID 2)
  config/ngsim_evidence_index.json stable claim IDs and evidence classes
  config/lankershim_signal_timing.json documented timing facts and explicit unknowns
  examples/synthetic_int2/      pipeline output on the SYNTHETIC fixture (not NGSIM data)
  raw/          (ignored)       downloaded NGSIM trajectories
  processed/    (ignored)       pipeline outputs from real data
```

## 1. Dataset assessment

### Official sources

| What | Where |
|---|---|
| Trajectory table and supporting data (FHWA, ITS JPO data portal) | https://data.transportation.gov/Automobiles/Next-Generation-Simulation-NGSIM-Vehicle-Trajectories-and-Supporting-Data/8ect-6jqj |
| Column dictionary (machine-readable) | https://data.transportation.gov/api/views/8ect-6jqj/columns.json |
| FHWA Lankershim fact sheet (FHWA-HRT-07-029) | https://www.fhwa.dot.gov/publications/research/operations/07029/ |
| Catalog entry (license, temporal coverage) | https://catalog.data.gov/dataset/next-generation-simulation-ngsim-vehicle-trajectories-and-supporting-data |

The catalog lists the license as **CC BY-SA 3.0**. Any redistributed derivative needs attribution and the same license. That is one more reason not to commit real-data outputs before the team agrees.

### What was collected

The FHWA fact sheet says:
- Five rooftop video cameras recorded about 500 m (1,600 ft) of Lankershim Boulevard in Universal City, Los Angeles, CA, on **16 June 2005**.
- The recording is **30 minutes** long, in two 15-minute periods, 8:30–8:45 and 8:45–9:00 a.m. The fact sheet describes it as primarily congested conditions.
- The NG-VIDEO software transcribed vehicle trajectories at **0.1 s** resolution.
- The arterial has three to four lanes per direction. The fact sheet states "complete coverage of three signalized intersections".
- The supporting data include CAD/GIS files, ortho-rectified aerial photos, loop detector data, raw and processed video, **signal timings**, sign locations, weather and analysis reports.

The portal attachments relevant to Lankershim are:
- `Lankershim_Blvd_Metadata_Documentation.pdf`
- the aerial ortho-photo zip
- `Lankershim-Boulevard-ProcessedVideo-0830am-0845am-Cam45.zip`
- `Algorithms_and_Reports.zip`

### Schema (verified on the live portal, 2026-12-06)

The trajectory table has 25 columns. Units and codes are from the official dictionary.

| Column | Meaning (paraphrased from the dictionary) | Used here |
|---|---|---|
| `Vehicle_ID` | Vehicle number in order of entry. **Repeated IDs are not linked.** | Trip key, together with time |
| `Frame_ID`, `Total_Frames` | 0.1 s frame number and frames per vehicle | – |
| `Global_Time` | ms since 1 Jan 1970 | Time base |
| `Local_X`, `Local_Y` | Lateral and longitudinal position (ft) in the section's local frame | – |
| `Global_X`, `Global_Y` | Front-centre position (ft), State Plane NAD83 | Distance to zone entry |
| `v_length`, `v_Width`, `v_Class` | Vehicle length and width (ft); class (1 motorcycle, 2 auto, 3 truck) | – |
| `v_Vel`, `v_Acc` | Instantaneous speed (ft/s) and acceleration (ft/s²) | Speed, queue state |
| `Lane_ID` | Current lane. For Lankershim, ordinary lanes count from the left; left-turn bays start at 11, right-turn bays at 31, and the special midblock left bay is 101. | Lane-resolved diagnostics; historical lane-count inference uses 1–9 |
| `O_Zone`, `D_Zone` | Origin zone (101–111) and destination zone (201–211) | – |
| `Int_ID` | Intersection 1 (southernmost) to 4 (northernmost); 0 = not in an intersection | Approach / zone entry |
| `Section_ID` | Arterial section 1–5; 0 = in an intersection | – |
| `Direction` | 1 EB, 2 NB, 3 WB, 4 SB | Approach |
| `Movement` | 1 through, 2 left, 3 right | Movement filter |
| `Preceding`, `Following`, `Space_Headway`, `Time_Headway` | Leader and follower IDs, headways (ft, s; 9999.99 is a sentinel) | – |
| `Location` | `lankershim`, `us-101`, `i-80` or `peachtree` | Site filter |

### Coverage at each intersection

I ran aggregate queries on the Socrata API for `Location = lankershim`. They return:
- **1,607,319** records with 1,506 distinct `Vehicle_ID` values (IDs repeat across the two files).
- Global_Time spans about 34.4 minutes, from 08:28 to 09:02 local time.
- `Int_ID` takes the values **1–4**, while the fact sheet says three signalized intersections. **The team should check this discrepancy in the metadata PDF.**

Records per intersection and direction/movement (through / left / right) inside the intersection zone:

| Int_ID | EB (1) | NB (2) | WB (3) | SB (4) |
|---|---|---|---|---|
| 1 | 878 / – / – | 13,988 / 1,692 / 25,670 | – / 1,328 / 309 | 13,177 / – / – |
| 2 | 6,566 / 8,749 / 1,721 | 35,678 / 9,485 / 6,697 | 4,210 / 4,700 / 4,459 | 26,490 / 26,595 / 1,099 |
| 3 | – / 1,352 / 1,473 | 21,305 / 1,471 / 819 | 26 / 705 / 349 | 29,638 / 2,191 / 627 |
| 4 | – / 1,247 / 271 | 38,892 / 2,600 / 1,511 | 88 / 417 / 166 | 33,019 / 2,781 / 445 |

**Int_ID 2 is the only intersection with substantial through traffic in all four directions.** It is the natural real-world counterpart of the four-approach prototype and is the default in `config/lankershim_int2.json`.

Upstream coverage differs by direction:
- `Section_ID` 1–5 records are almost all NB or SB, so the Lankershim (N/S) approaches are tracked over long upstream sections.
- At Int_ID 2, records of the EB and WB through movements are mostly in `Lane_ID 0` inside the zone. The cross-street (E/W) approaches are therefore observed only over a short distance.

The pipeline measures this per approach (the censoring report below) rather than assuming it.

### Measurements the trajectories support

| Measurement | Definition in the pipeline |
|---|---|
| Arrivals and arrival rate | Vehicles crossing a virtual detector at `reference_distance_m` (default 150 m = CTM road length) upstream of the zone entry, per 1 s bin. Only "uncensored" trips first seen beyond that distance count. |
| Discharge (stop-line flow) | Vehicles entering the intersection zone (first record with `Int_ID = k`) per 1 s bin |
| Average speed | Arithmetic mean of `v_Vel` (converted to m/s) over vehicles on the approach (within the reference distance, before entry), using the 0.1 s frame at each full second |
| Vehicle positions | Straight-line distance from each record to the vehicle's own zone-entry point, binned into 15 m CTM cells |
| Queue | Vehicles on the approach with speed < 5 mph (2.235 m/s), and the largest such distance (an upper bound on the back of queue) |
| Demand variation | Per-second per-lane rates (`demand_raw.csv`) and a 60 s centred moving average (`demand_smoothed.csv`) |

### What the trajectories do **not** give directly

- **Signal states.** These are in the supporting signal-timing sheets, not in the trajectory table. The current portal no longer exposes the ATSAC timing sheet or RSM named by the metadata, so the pipeline does not infer phases.
- **Stop-line positions and geometry.** The zone entry (first record labelled `Int_ID = k`) stands in for the stop line.
- **Exact lane continuity and use restrictions.** The official metadata defines the code ranges, but the available raster map does not establish where every taper begins or ends. Through-lane counts remain inferred in historical outputs unless a physical count is explicitly configured.

## 2. Getting the raw data (manual, about 300 MB)

On 2026-12-06 the Lankershim rows were downloaded through a browser from the Socrata API, using the same query as Option A but restricted to the 12 columns the pipeline reads. The result was 1,607,319 rows, 155 MB, SHA-256 `60bbe762…8b25`. The pipeline was then run on them (Section 5). To reproduce, from a machine that can reach data.transportation.gov, at the repository root:

```bash
mkdir -p data/raw
# Option A: the built-in pager (Socrata API, no key needed)
python scripts/prepare_ngsim_lankershim.py --download data/raw/ngsim_lankershim.csv
# Option B: one curl request (same rows)
python scripts/prepare_ngsim_lankershim.py --print-download-command   # prints the URL
# Option C: in the portal, Actions -> Export -> CSV after filtering Location = lankershim
```

The full four-site CSV export is several GB. Filter to Lankershim. Also download `Lankershim_Blvd_Metadata_Documentation.pdf` and the signal timing material from the portal's Attachments section into `data/raw/` for the manual checks above.

## 3. Running the pipeline

```bash
python scripts/prepare_ngsim_lankershim.py --input data/raw/ngsim_lankershim.csv \
    --config data/config/lankershim_int2.json --output data/processed/lankershim_int2
# synthetic demo (no download needed):
python scripts/prepare_ngsim_lankershim.py --synthetic
```

Processing steps:
1. Load and clean the records.
2. Split them into trips (`Vehicle_ID` plus a gap of at most 1 s).
3. For each trip, find the first record inside the zone.
4. Take the approach from the travel direction just before entry and the movement from the records inside the zone.
5. Keep the movements listed in the config (through only by default).
6. Compute distances to the zone entry.
7. Aggregate to 1 s bins.
8. Write the model demand tables.

`metadata.json` records:
- the configuration;
- the time window;
- the inferred and configured lane counts;
- the counts of excluded movements;
- for each approach, the **uncensored fraction** and the demand source.

The demand source is the upstream detector when at least 80% of an approach's trips are first seen beyond the reference distance. Otherwise it is the discharge counts, which are a lower bound on demand while queues extend past the observed region. The config can force either source per approach. The reference distance can be shortened per approach (`reference_distance_overrides_m`) if a cross street is tracked over less than 150 m. Then the CTM road for that approach should be shortened to match.

## 4. Using the outputs in the model

`demand_raw.csv` and `demand_smoothed.csv` have the columns `t_s,N,S,E,W` in veh/s **per lane**. The prototype roads have one lane, so per-lane rates are the comparable quantity.

```python
import pandas as pd
from traffic_cps.complex_intersection import DemandSpec
tab = pd.read_csv("data/processed/lankershim_int2/demand_smoothed.csv")[["N", "S", "E", "W"]].to_numpy()
spec = DemandSpec(profile="table", table=tab)
```

To compare against synthetic demand on the same tuned baselines:

```bash
python scripts/four_approach_experiment.py --demand-csv data/processed/lankershim_int2/demand_smoothed.csv \
    --output outputs/extension/four_approach_ngsim
```

This adds two scenarios:
- `observed_table`: the observed time-varying profile;
- `observed_mean_constant`: the same mean rates held constant.

Comparing them isolates the effect of the observed temporal variation.

With `TrafficConfig(stochastic_arrivals=False)`, `demand_raw.csv` replays the observed per-second counts exactly. Fractional per-lane counts are kept as fluid vehicles.

The original two-approach model is **not** changed to accept four-approach data. `two_approach_projection.csv` gives an explicitly lossy NS/EW projection (the critical lane of each group) for exploratory use only.

## 5. Results of the first real-data run (Int_ID 2, 2026-12-06)

Command:

```bash
python scripts/prepare_ngsim_lankershim.py --input data/raw/ngsim_lankershim.csv \
    --config data/config/lankershim_int2.json --output data/processed/lankershim_int2
python scripts/summarize_ngsim.py --processed data/processed/lankershim_int2 \
    --output outputs/extension/ngsim_lankershim_int2
```

The pipeline took about 5 s.

| | N (southbound) | S (northbound) | E (westbound) | W (eastbound) |
|---|---|---|---|---|
| Through crossings (34.3 min window) | 731 | 609 | 29 | 57 |
| Excluded left / right turns | 341 / 65 | 27 / 176 | 20 / 74 | 77 / 6 |
| Median first-observation distance before the zone | 162 m | 77 m | 2.5 m | 0 m |
| Virtual detector / demand source | 150 m / upstream detector | **75 m** / upstream detector | none / discharge counts | none / discharge counts |
| Through lanes (inferred from Lane_ID 1–9) | 3 | 3 | 1 | 2 |
| Mean through demand (veh/s per lane) | 0.118 | 0.099 | 0.014 (lower bound) | 0.014 (lower bound) |
| Max queued vehicles in a snapshot (< 5 mph, within the detector distance) | 25 | 30 | 2 | 2 |

Findings that shape how the data can be used:

- **The S approach is only about 77 m long in the data.** Northbound vehicles leave the Int_ID 1 zone about 77 m before the Int_ID 2 zone, so a 150 m detector would censor every trip. The config therefore places the S detector at 75 m. That approach's demand is the controlled discharge of the neighbouring signal, not free arrivals.
- **The cross streets are effectively unobserved upstream.** E/W through volumes are small (29 and 57 vehicles in 34 minutes; most cross-street traffic turns). Their per-lane lane counts rest on very few records.
- **The South density flags are reproducible but geometry-dependent.** An independent replay exactly reproduces all 7,809 nonempty South cells and the 570 above-jam flags under the historical three-lane divisor. The violations occur in 34 consecutive runs; all 536 adjacent pairs retain at least half their trip keys, so they are not isolated rows. Restricting to regular lanes removes only one flag, and using a common median zone-entry reference leaves 557, so turn-bay contamination and per-vehicle stop-line variation are not sufficient explanations. A map-supported four-lane sensitivity removes every above-jam classification (maximum 0.15 veh/m/lane) without clipping observations or changing the jam density. This is a sensitivity result, not a silent correction: the available raster does not resolve how far lane 4 remains continuously available. See `docs/ngsim_evidence_register.md` and `outputs/extension/ngsim_geometry/`.
- **Mean per-lane demand is light in the one-lane projection** (critical flow ratio Y ≈ 0.25), yet the observed S approach queues up to 30 vehicles. The real queues are not explained by through demand at the model's saturation rate. Signal timing, turning vehicles and the upstream signal must matter. Comparing with the official signal timing is the next step.

The committed compact summary is in `outputs/extension/ngsim_lankershim_int2/` (`per_minute.csv`, `metadata.json`, `fig_ngsim_demand.png`). The per-second outputs remain local in `data/processed/` (ignored).

## 6. Limitations to discuss with the team

- **One site, one morning, 30 minutes.** That is too little data to estimate demand distributions or to validate a controller statistically.
- **The real intersection has several lanes per approach, turn bays, protected turns, pedestrians and upstream/downstream signals** (spillback between the closely spaced intersections). The prototype has one lane per approach and through movements only. Per-lane through rates are a modelling projection, not a like-for-like input.
- **Arrival censoring on the cross streets.** Their demand estimate may come from discharge counts, which understate demand during red.
- **The zone entry is not a surveyed stop line**, and straight-line distances assume straight approaches.
- **Known NGSIM data-quality issues.** Video-transcribed trajectories contain position and speed noise. Published evaluations of the NGSIM freeway datasets report physically implausible accelerations and collisions (Punzo, Borzacchiello and Ciuffo, *Transportation Research Part C* 19(6), 2011; Coifman and Li, *Transportation Research Part B* 105, 2017). Speeds and accelerations here are used as recorded, without smoothing. Counts and entry times are less sensitive to this noise than speeds.
- **Signal timing is incomplete.** `data/config/lankershim_signal_timing.json` records only supported facts: a secondary source reports a 100 s cycle, actuation and an approximately +28 s video-clock offset; an official FHWA study reports aggregate red fractions. Phase sequence, green splits, yellow/all-red intervals and coordination offset remain `null` because the ATSAC sheet and RSM are unavailable from the current portal.

## 7. Stage 2 evidence and geometry audit

Run the independent utility without changing the preprocessing pipeline:

```bash
python scripts/validate_ngsim_geometry.py \
    --input data/raw/ngsim_lankershim.csv \
    --processed data/processed/lankershim_int2 \
    --config data/config/lankershim_int2.json \
    --output outputs/extension/ngsim_geometry
```

The evidence register uses stable claim IDs and separates primary documents, secondary reports, raw-data measurements, inferences and unresolved facts. The signal configuration preserves unknown quantities as `null`; it is not a controller timing plan. The geometry utility verifies source hashes, replays the existing cell transformation, reports lane/cell/run-level anomaly evidence, and performs lane-divisor and cell-boundary sensitivities. Raw trajectories and full processed outputs remain outside Git.
