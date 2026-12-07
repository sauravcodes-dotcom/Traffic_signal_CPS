# Data and Experimental Setup

*Draft section for the CSCI 513 final report (owner: Saurav). It describes what the code in this repository implements. Each result is labelled as **measured** (produced by a committed script, with the output file named), **proposed** (designed but not run) or **future work**. It does not replace `REPORT.md` or the team's Overleaf manuscript. Text can be moved there once the team agrees.*

## 1. Traffic simulation environment

### 1.1 Macroscopic model

On each approach, traffic density ρ(x,t) (veh/m/lane) follows the Lighthill–Whitham–Richards (LWR) conservation law

  ∂ρ/∂t + ∂Q(ρ)/∂x = 0,  Q(ρ) = min(v_f ρ, w(ρ_jam − ρ)),

with a **triangular fundamental diagram**:

| Quantity | Value |
|---|---|
| Free-flow speed v_f | 15 m/s |
| Backward-wave speed w | 5 m/s |
| Jam density ρ_jam | 0.15 veh/m |
| Capacity Q_max = v_f w ρ_jam / (v_f + w) | 0.5625 veh/s |
| Critical density | 0.0375 veh/m |
| Saturation (stop-line discharge) rate s | 0.56 veh/s, kept ≤ Q_max by a configuration check |

### 1.2 Discretisation

The PDE is solved with the Godunov finite-volume scheme, which for this flux is the **Cell Transmission Model** (CTM):

| Quantity | Value |
|---|---|
| Cell length Δx | 15 m |
| Time step Δt | 1 s |
| Cells per approach | 10 (a 150 m approach) |
| Sending flow | D(ρ) = min(v_f ρ, Q_max) |
| Receiving flow | S(ρ) = min(Q_max, w(ρ_jam − ρ)) |
| Interface flux | F = min(D(ρ_upstream), S(ρ_downstream)) |

The CFL condition Δt·max(v_f, w)/Δx ≤ 1 holds with equality, and the configuration constructor rejects violations. The update is conservative. Code checks raise errors on negative densities, densities above jam, and per-step vehicle-balance residuals above 1e-7 vehicles.

### 1.3 Boundary conditions

- **Upstream.** Exogenous arrivals join an unbounded **virtual source queue**. Vehicles enter the first cell at min(queue + arrivals over Δt, S(ρ_1)). Vehicles that cannot enter are never discarded, and source queues count in every cost.
- **Downstream.** The stop-line flux is min(D(ρ_last), s) while the approach's phase is green and 0 otherwise. Yellow is modelled as zero discharge, a conservative abstraction rather than traffic-engineering practice.

### 1.4 Signal timing constraints (timed automaton)

The automaton has six modes: green, yellow and all-red for each of two phases. The constraints are:
- minimum green 8 s and maximum green 40 s;
- yellow 3 s and all-red 2 s, giving a 5 s lost time per switch;
- the controller may only request *keep* or *switch* during green, through a legal-action mask (keep is forced before 8 s, switch is forced at 40 s);
- conflicting greens are structurally impossible.

### 1.5 Intersection configurations

| Configuration | Code | Description |
|---|---|---|
| **Two-approach** (original study) | `traffic_cps/core.py` | Two one-lane approaches A and B, one per phase. Interpretable as aggregate NS and EW movements, not four roads. |
| **Four-approach** (this extension) | `traffic_cps/complex_intersection.py` | Four one-lane approaches N, S, E and W, each with its own road, demand and source queue. Two through phases: NS and EW. Reuses `TrafficConfig` and `SignalController` unchanged. No turns, pedestrians, lane changes or downstream junctions. |

With N = S and E = W demand and deterministic arrivals, the four-approach model exactly reproduces two copies of the two-approach model. The phase trace is identical and the cost is exactly 2× (**measured**, `outputs/extension/four_approach/equivalence.csv`, plus a unit test).

### 1.6 Traffic demand profiles

Arrivals are Poisson draws with intensity λ(t)Δt per step. When `stochastic_arrivals=False`, they are the fluid amount λ(t)Δt instead. The profiles are:

| Profile | Definition | Used in |
|---|---|---|
| `variable` | Base rates drawn per seed from U[0.18, 0.29] veh/s. Alternating 60 s blocks add +0.085 to one phase and −0.07 to the other (floor 0.04). | Original and four-approach |
| `wave` | Base rate × (1 + 0.5 sin(t/38 + φ)), with φ shifted by 2.3 rad between phases (floor 0.03) | Original and four-approach |
| `constant` | Fixed rates | Stress tests; four-approach scenarios |
| `platoon` | Arrivals from an upstream 60 s fixed-time signal (0.5 veh/s discharge) with the same mean rate. Controllers see only the mean. | Original regime study (INVESTIGATION.md §7) |
| `table` | Explicit per-second rate table, e.g. an NGSIM-derived profile (§2) | Four-approach |

## 2. Real-world dataset: NGSIM Lankershim Boulevard

### 2.1 Source and collection

The FHWA Next Generation Simulation (NGSIM) program recorded about 500 m of Lankershim Boulevard in Universal City, Los Angeles. The collection details are:
- **When:** 16 June 2005, 8:30–9:00 a.m., in two 15-minute periods. FHWA describes these as primarily congested conditions.
- **How:** five synchronised rooftop video cameras. The NG-VIDEO software transcribed vehicle trajectories at **0.1 s** resolution.
- **Coverage:** the FHWA fact sheet describes complete camera coverage of three signals, while the official metadata defines four south-to-north intersection zones (`Int_ID` 1–4). Stage 2 treats these as different statements—camera coverage versus dataset zone coding—rather than forcing them to agree.
- **Supporting data:** CAD/GIS geometry, ortho-photos, loop-detector data, signal timings, video, weather and analysis reports.
- **Access:** the data are distributed by the US DOT data portal under CC BY-SA 3.0.

Sources: FHWA-HRT-07-029; data.transportation.gov dataset 8ect-6jqj and its column dictionary. Full references and acquisition steps are in `data/README.md`.

### 2.2 Available measurements

Each 0.1 s record has:
- vehicle ID and timestamp;
- global and local position (ft);
- speed (ft/s) and acceleration;
- vehicle class, length and width;
- lane;
- origin and destination zone;
- intersection (`Int_ID`) and section (`Section_ID`);
- direction (EB, NB, WB, SB);
- movement (through, left, right);
- leader and follower IDs and headways.

Signal states and surveyed stop-line positions are **not** in the trajectory table. The official metadata defines the Lankershim lane-code families: ordinary lanes 1–10, left-turn bays 11–30, right-turn bays 31–100 and special midblock left bay 101. Exact taper locations remain unresolved without the original CAD.

The Lankershim subset has 1,607,319 records. **Intersection 2 is the only zone with substantial through traffic in all four directions** (portal query, 2026-12-06), so the four-approach comparison uses it.

Pipeline results at Intersection 2 (**measured**, `data/README.md` §5, `outputs/extension/ngsim_lankershim_int2/`):
- Through crossings in the 34.3-minute window: N 731, S 609, E 29, W 57.
- N trips are first observed about 162 m upstream. S trips are first observed only about 77 m upstream, where the Int_ID 1 zone ends. E/W trips are first observed essentially at the zone entry.
- The demand inputs are therefore:
  - N: a 150 m virtual detector;
  - S: a 75 m detector;
  - E/W: discharge counts, which are lower bounds on demand.

### 2.3 Preprocessing

The pipeline is `traffic_cps/ngsim.py`, driven by `scripts/prepare_ngsim_lankershim.py`, with the configuration in `data/config/lankershim_int2.json`.

1. **Clean.** Normalise column names, coerce types, drop duplicate (vehicle, time) records and filter `Location = lankershim`.
2. **Split into trips.** Vehicle IDs are reused across files and are documented as unlinked, so a trip is a run of one ID with no time gap above 1 s.
3. **Assign approach and movement.** For each trip entering intersection k:
   - the zone entry is the first record with `Int_ID = k`, a proxy for the stop line;
   - the approach is the travel direction on the last record before entry, mapped SB→N, NB→S, WB→E, EB→W (the approach is named after the side vehicles come from);
   - the movement is the modal `Movement` code inside the zone;
   - only through movements are kept, because the CTM has no turns. The excluded counts are reported.
4. **Compute positions.** Each record's distance to its own zone-entry point is the straight-line distance from Global_X/Y.
5. **Measure per 1 s bin** (snapshot quantities use the 0.1 s frame at each full second):
   - `arrivals_ref`: vehicles crossing a virtual detector 150 m upstream (the CTM road length);
   - `departures`: zone entries, the discharge proxy;
   - `n_on_approach`: vehicles within 150 m;
   - `mean_speed_mps`: their arithmetic mean speed;
   - `n_queued`: vehicles slower than 5 mph;
   - `queue_extent_m`: the farthest queued vehicle;
   - CTM-cell densities: counts per 15 m cell / (Δx × through lanes).
6. **Check censoring.** Trips first seen inside 150 m cannot cross the virtual detector. If fewer than 80% of an approach's trips are uncensored, its demand falls back to discharge counts, which are a lower bound on demand while queues persist. The choice is recorded and can be overridden in the config.
7. **Convert to model demand.** Per-second counts are divided by the number of through lanes to give per-lane rates (`demand_raw.csv`), and smoothed with a 60 s centred moving average (`demand_smoothed.csv`). The lane count is set in the config, or inferred from regular lanes 1–9 and reported.

### 2.4 Stage 2 evidence validation

The claim-level source audit is `docs/ngsim_evidence_register.md`, with a machine-readable index in `data/config/ngsim_evidence_index.json`. Evidence is classified as primary document, secondary report, raw-dataset measurement, inference, or unresolved. The timing schema in `data/config/lankershim_signal_timing.json` records supported values and leaves phase sequence, green splits, change intervals and coordination offset explicitly `null`; it must not be mistaken for a deployable timing plan.

The independent utility `scripts/validate_ngsim_geometry.py` replays the existing cell calculation before any sensitivity analysis. On the supplied archive it reproduces all 7,809 nonempty South cells and 570 historical above-jam classifications. The flags form 34 consecutive runs and are overwhelmingly ordinary-lane observations: regular-only filtering leaves 569, and replacing per-vehicle zone-entry points with one median reference leaves 557. A four-lane divisor, supported at moderate confidence by the published NGSIM map, changes the maximum from 0.20 to 0.15 veh/m/lane and removes the flags. Because the raster does not establish lane 4's full longitudinal extent, this is reported as a sensitivity; production preprocessing and historical outputs are unchanged, and no density is clipped.

### 2.5 Mapping to model inputs

- **Four-approach model.** `DemandSpec(profile="table", table=...)` takes the N, S, E, W per-lane rates directly. With deterministic arrivals, `demand_raw` replays the observed counts. With Poisson arrivals, `demand_smoothed` acts as a time-varying intensity.
- **Two-approach model.** It is deliberately **not** modified to accept four-approach data. An explicitly lossy critical-lane projection (A = max(N, S), B = max(E, W)) is provided for exploration only.
- **Synthetic vs observed demand.** `scripts/four_approach_experiment.py --demand-csv ...` evaluates the same tuned baselines on two scenarios:
  - the observed profile;
  - a constant profile with the same mean rates.

  The cell densities can also serve as observed initial conditions.

### 2.5 Data limitations

- The data cover one site and one 30-minute morning period, which is too little to estimate demand distributions or to validate controllers statistically.
- The geometry does not match the model:
  - the real approaches have three to four lanes, turn bays, permitted and protected turns and pedestrians;
  - the four intersections are closely spaced, so spillback between them matters;
  - per-lane through rates are a projection onto a one-lane, through-only model.
- Cross-street arrivals are censored by the short observed upstream distance.
- The zone entry is not a surveyed stop line, and straight-line distance assumes straight approaches.
- NGSIM trajectories contain transcription noise. Published evaluations of the freeway datasets report implausible accelerations and collisions (Punzo et al., 2011; Coifman and Li, 2017). Counts are more robust than speeds.
- Signal timing has to be transcribed from the supporting documents before observed discharge can be compared with modelled phases (**future work**).

## 3. Experimental scenarios

Only implemented experiments are listed.

### 3.1 Two-approach model (original study, measured; see REPORT.md and INVESTIGATION.md)

- Held-out comparison: 12 seeds × {`variable`, `wave`}, 300 s episodes, Poisson arrivals.
- Overloaded counterexample: deterministic constant 0.45 veh/s per approach, versus 0.22 (`stress_test.py`).
- Matched-state counterfactuals, closed-loop spatial-information tests, the regime map (Poisson vs platoon arrivals, five demand levels, 150 m and 600 m roads, 600 s episodes, seeds 3101–3112), multi-seed DQN training and imitation (INVESTIGATION.md §§3–11).

### 3.2 Four-approach model (this extension, measured; `outputs/extension/four_approach/`)

| Scenario | Demand (veh/s per approach, N,S,E,W) | Critical flow ratio Y | Purpose |
|---|---|---|---|
| `sym_constant` | 0.20, 0.20, 0.20, 0.20 | 0.71 | Constant, symmetric |
| `asym_groups` | 0.27, 0.27, 0.13, 0.13 | 0.71 | Asymmetric between phases |
| `asym_within` | 0.30, 0.08, 0.19, 0.19 | 0.875 | Asymmetric within a phase (critical lane) |
| `variable` | Random base U[0.18, 0.29], 60 s blocks | – | Time-varying |
| `wave` | Random base, sinusoidal | – | Time-varying |
| `congested` | 0.27, 0.25, 0.26, 0.24 | 0.95 | Near saturation (above the capacity of the 90 s maximum cycle) |
| `overloaded` | 0.40 ×4 | 1.43 | Infeasible demand, stress counterexample |

Y = Σ_phases max_{i∈phase} λ_i / s.

All scenarios use Poisson arrivals and 300 s episodes, and start empty in NS green. The deterministic equivalence check against the two-approach model uses rates (0.23, 0.26).

### 3.3 Observed-demand scenarios (measured; `outputs/extension/four_approach_ngsim/`)

The scenarios use Lankershim Int_ID 2 through demand per lane (`demand_smoothed.csv`, 60 s moving average) as a Poisson intensity over 1,800 s episodes:
- `observed_table`: the observed time-varying profile;
- `observed_mean_constant`: the same mean rates (N 0.127, S 0.104, E 0.015, W 0.015 veh/s/lane over the first 1,800 s; Y = 0.25) held constant.

Baselines were tuned on the synthetic scenarios at the same 1,800 s horizon. The observed day is one realisation and cannot be split into validation and test sets. The 12 seeds vary only the Poisson draws, not the day.

## 4. Baselines and evaluation metrics

### 4.1 Controllers

| Controller | Two-approach | Four-approach |
|---|---|---|
| Fixed time | `FixedTime(g)`, g ∈ {12, 16, 20, 24, 30, 36} s (selected: 24) | `FixedTimeSplit(g)`, same grid (selected: 30) |
| Queue-pressure | `MaxPressure(m)`: switch if the other approach's congested mass + source queue exceeds the current one's by m. m ∈ {0, 1, 2, 3, 5, 8, 12} (selected: 8). | `GeneralizedMaxPressure`, phase pressure = **sum** (m ∈ {0, 2, 4, 6, 10, 16, 24}, selected 16) or **max** (critical lane, m ∈ {0, 1, 2, 3, 5, 8, 12}, selected 8) of the served approaches |
| Learned | Masked Double-DQN (31 inputs, 2×64 hidden units, 180 episodes × 300 s); checkpoint `outputs/final/dqn.pt` | Not trained (out of scope for the prototype) |
| Planners / theory | Exhaustive full-CTM schedule planner, reduced Bellman, arrival-curve delay balance | Not extended |

Baseline parameters are selected on **validation seeds 1101–1106** and reported on disjoint **test seeds 2101–2112**. For the four-approach model, selection minimises mean vehicle-seconds over all scenarios except `overloaded`. Every policy sees identical arrival streams for a given (scenario, seed).

### 4.2 Metrics

| Category | Metric (code) |
|---|---|
| Traffic-flow performance | Total vehicle-seconds in roads plus source queues (`total_vehicle_seconds`). This includes free-flow travel time and is not pure delay. Also mean vehicles in system and end-of-episode vehicles. The original study also reports signal delay relative to an unsignalised reference (`evaluation.unsignalized_reference`). |
| Queueing and congestion | Per-approach maximum source queue, maximum congested mass (vehicles above critical density plus queue), mean and maximum density, and mean occupancy |
| Throughput | Departures per episode, total and per approach |
| Signal safety | Conflicting greens; discharge from an unserved approach; illegal actions; green durations within [8, 40] s; clearance exactly 5 s. Audited from the trace (`monitor4`). The two-approach monitor checks conflicts and action legality. |
| Finite-trace formal monitoring | STL-style properties on simulated traces: G(Q_i ≤ 45) with robustness min(45 − Q_i) and violation steps; bounded service G(congested_i > 2 → F_[0,50] green_i). These are empirical checks on finite traces, not proofs for arbitrary demand. |
| Numerical | Per-step and cumulative mass-balance residuals; density and queue bounds; CFL. Unit tests check conservation to 1e-9. |
| Computational | Four-approach rollouts take about 0.03 s per 300 s episode, and the full four-approach experiment runs in about 35 s on one core. The original exact planner and regime sweep are far more expensive (INVESTIGATION.md). |

The experiments report paired differences on common seeds rather than relying on across-seed SDs, which mix demand realisations.

### 4.3 Measured four-approach results (summary)

Mean vehicle-seconds over 12 test seeds (`summary.csv`):

| Scenario | Fixed time | Pressure-sum | Pressure-max |
|---|---|---|---|
| `sym_constant` | 7,069 | 7,434 | 7,262 |
| `asym_groups` | 9,270 | 7,233 | 6,990 |
| `asym_within` | 8,388 | 7,965 | 7,777 |
| `variable` | 11,154 | 10,040 | 9,889 |
| `wave` | 12,056 | 10,813 | 10,690 |
| `congested` | 12,684 | 12,507 | 12,593 |
| `overloaded` | 33,787 | 33,904 | 34,001 |

- **Safety.** Every test episode satisfies all signal-safety monitors, and mass residuals are at most about 1e-14. In `overloaded`, 75% of episodes violate the queue-capacity property under every controller.
- **Independent arrivals.** With independent Poisson arrivals, a symmetric four-approach intersection costs 2.09× (fixed time) to 2.23× (pressure) the two-approach model, not 2×.

The interpretation is in `docs/complex_intersection_notes.md`.

**Observed Lankershim demand** (1,800 s episodes, 12 Poisson seeds; mean vehicle-seconds):

| Scenario | Fixed time g=36 | Pressure-sum m=24 | Pressure-max m=12 |
|---|---|---|---|
| `observed_table` | 13,036 ± 571 | 13,428 ± 805 | 13,429 ± 807 |
| `observed_mean_constant` | 12,641 ± 952 | 13,330 ± 831 | 13,330 ± 831 |

At the 1,800 s horizon, validation picked the largest pressure margins in their grids (24 and 12) and fixed time 36 s. The selections sit at the grid edges, so the grids were too narrow for long episodes.

- **Pressure vs fixed time.** With observed demand, both pressure controllers are worse than fixed time:
  - +689 ± 326 vehicle-seconds on the constant profile, worse on 12/12 seeds;
  - +394 ± 697 on the time-varying profile, worse on 9/12 seeds.

  The cross-street per-lane demand is tiny, so congested mass never exceeds the tuned margin. The pressure controllers then hold every green to the 40 s maximum, including EW greens that serve almost no traffic.
- **Temporal variation.** Fixed time costs +395 ± 984 more on the observed profile than on its constant mean (9/12 seeds), a difference not resolved with 12 seeds.
- **Queues.** All runs satisfy the safety and queue monitors. The one-lane, through-only projection is lightly loaded (Y ≈ 0.25), whereas the real S approach queued up to 30 vehicles.

So **observed through demand alone does not reproduce the observed congestion**. Signal timing, turning traffic and the neighbouring signal have to enter the model before observed queues can be compared with simulated ones.

## 5. Reproducibility

**Environment.** Python ≥ 3.10 with `numpy`, `pandas`, `matplotlib`, `torch` (only for the original DQN) and `pytest` (`requirements.txt`). The extension adds no new dependencies. Verified with Python 3.13, numpy 2.5.5, pandas 3.1.2, matplotlib 3.11.2 and torch 2.15.0 on Linux.

```bash
python -m pip install -r requirements.txt
python -m pytest -q                                   # full suite (76 tests, ~6 s)
python -m pytest -q tests/test_complex_intersection.py tests/test_ngsim_pipeline.py

# four-approach experiment (~35 s) -> outputs/extension/four_approach/
python scripts/four_approach_experiment.py

# NGSIM pipeline: synthetic demo, then real data (see data/README.md)
python scripts/prepare_ngsim_lankershim.py --synthetic           # -> data/examples/synthetic_int2/
python scripts/prepare_ngsim_lankershim.py --download data/raw/ngsim_lankershim.csv
python scripts/prepare_ngsim_lankershim.py --input data/raw/ngsim_lankershim.csv \
    --config data/config/lankershim_int2.json --output data/processed/lankershim_int2
python scripts/summarize_ngsim.py --processed data/processed/lankershim_int2 \
    --output outputs/extension/ngsim_lankershim_int2
python scripts/four_approach_experiment.py --horizon 1800 \
    --demand-csv data/processed/lankershim_int2/demand_smoothed.csv \
    --output outputs/extension/four_approach_ngsim         # ~3.5 min

# original study (unchanged): smoke run and checkpoint re-evaluation
python run_experiments.py --train-episodes 8 --eval-seeds 2 --horizon 120 --skip-bellman --output outputs/smoke
```

**Configuration.**
- Physical and signal parameters: `TrafficConfig` defaults (§1).
- Scenarios and candidate grids: top of `scripts/four_approach_experiment.py`.
- NGSIM mapping: `data/config/lankershim_int2.json`.
- Every run writes its effective configuration (`config.json` or `metadata.json`).

**Random seeds.**
- Baseline validation: 1101–1106.
- Test: 2101–2112.
- Original DQN training: 513.
- Regime study: validation 1201–1206, test 3101–3112.
- Arrivals depend only on (seed, demand), never on the controller.

**Expected outputs.**
- `outputs/extension/four_approach/`: `equivalence.csv`, `validation.csv`, `episode_metrics.csv`, `summary.csv`, `config.json` and two figures.
- `outputs/extension/four_approach_ngsim/`: the same files for the 1,800 s run with the observed-demand scenarios.
- `outputs/extension/ngsim_lankershim_int2/`: `per_minute.csv`, `metadata.json` and `fig_ngsim_demand.png` (the compact real-data summary).
- `data/processed/lankershim_int2/` (local, ignored): the full per-second outputs.
- `data/examples/synthetic_int2/`: `crossings.csv`, `per_second.csv`, `cells.csv`, `demand_raw.csv`, `demand_smoothed.csv`, `two_approach_projection.csv` and `metadata.json`.
- `outputs/final/` (the original snapshot) is untouched. Its SHA-256 sums match `SHA256SUMS.txt`.

## 6. References

- Lighthill, M. J., and Whitham, G. B. (1955). On kinematic waves II: a theory of traffic flow on long crowded roads. *Proc. R. Soc. Lond. A* 229, 317–345.
- Richards, P. I. (1956). Shock waves on the highway. *Operations Research* 4(1), 42–51.
- Daganzo, C. F. (1994). The cell transmission model: a dynamic representation of highway traffic consistent with the hydrodynamic theory. *Transportation Research Part B* 28(4), 269–287.
- Varaiya, P. (2013). Max pressure control of a network of signalized intersections. *Transportation Research Part C* 36, 177–195.
- Maler, O., and Nickovic, D. (2004). Monitoring temporal properties of continuous signals. *FORMATS/FTRTFT*, LNCS 3253.
- Federal Highway Administration (2007). *Lankershim Boulevard Dataset* (fact sheet FHWA-HRT-07-029). https://www.fhwa.dot.gov/publications/research/operations/07029/
- U.S. DOT ITS JPO. *Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data*. https://data.transportation.gov/d/8ect-6jqj (column dictionary: https://data.transportation.gov/api/views/8ect-6jqj/columns.json)
- Punzo, V., Borzacchiello, M. T., and Ciuffo, B. (2011). On the assessment of vehicle trajectory data accuracy and application to the NGSIM program data. *Transportation Research Part C* 19(6), 1243–1262.
- Coifman, B., and Li, L. (2017). A critical evaluation of the Next Generation Simulation (NGSIM) vehicle trajectory dataset. *Transportation Research Part B* 105, 362–377.
- Transportation Research Board (2016). *Highway Capacity Manual, 6th ed.* (queued-vehicle speed convention).
