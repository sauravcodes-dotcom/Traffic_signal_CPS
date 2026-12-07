# Handoff for Codex: four-approach and NGSIM extension (state on 2026-12-07)

## Four-approach analytical switching completion

- Implementation commit: `92ec03d` on `feature/four-approach-ngsim-extension`; the handoff update follows separately.
- The authorized design is `docs/superpowers/specs/2026-12-07-four-approach-arrival-rule-design.md`.
- `traffic_cps/four_approach_arrival_rule.py` adds four independent arrival curves/queues, optimized legal reduced continuation, a diagnostic exhaustive continuation, and the independent deterministic four-CTM schedule enumerator. Do not replace the primary optimized continuation with the exhaustive heuristic.
- `scripts/four_approach_arrival_study.py` writes the prespecified compact panel to `outputs/extension/four_approach_arrival/`. The 52 cases give 100% action agreement with CTM, zero regret, and exact symmetric reduction. A separately fixed asymmetric-arrival counterexample proves exhaustive continuation can be action-wrong (+0.64 versus −7.28 vehicle-second gap).
- Ten focused tests cover independent curves, no capacity sharing, historical two-approach reduction, the continuation counterexample, CTM parity/equivalence, asymmetry, empty partners, legal actions and validation.
- No DQN was trained. Historical modules, checkpoints, report artifacts and `outputs/final/` remain unchanged.
- Final local verification: 94 tests pass; all 14 protected snapshot hashes match; a fresh run reproduces every non-timing result exactly.

## Stage 2 completion state

- Stage 2 implementation is committed locally as `199fe0c` on `feature/four-approach-ngsim-extension` (design commit `a801cb0`).
- The approved Stage 2 design is `docs/superpowers/specs/2026-12-06-ngsim-evidence-validation-design.md`.
- Evidence is now indexed by stable IDs in `data/config/ngsim_evidence_index.json` and explained in `docs/ngsim_evidence_register.md`. The classifications deliberately distinguish official primary documents, secondary reporting, raw-data measurements, inference and unresolved facts.
- `data/config/lankershim_signal_timing.json` is an evidence configuration, not an operational plan. The currently supported values are a secondary-reported 100 s cycle, actuated operation and approximately +28 s video-clock offset, plus official aggregate red fractions. The missing ATSAC `int088` timing sheet and `RSM088` mean phase order, green splits, clearance intervals and coordination offset remain `null`.
- `scripts/validate_ngsim_geometry.py` uses the independent module `traffic_cps/ngsim_geometry.py`. It verifies hashes/configs, reproduces the historical processed cells, and writes compact diagnostics to `outputs/extension/ngsim_geometry/`.
- South result: 7,809 nonempty cells, 570 historical above-jam flags, 34 consecutive runs and 536/536 adjacent pairs with Jaccard overlap at least 0.5. Only one flagged snapshot contains a turn-bay lane. A four-lane sensitivity reduces the maximum from 0.20 to exactly 0.15 veh/m/lane, but the map does not establish lane 4 continuity throughout the measured link. Do not silently replace the historical divisor or clip observations.
- New focused tests are in `tests/test_ngsim_geometry.py`. The raw CSV and full processed data stay outside Git.
- Final verification on 2026-12-07: 21 focused tests and all 84 repository tests pass; all 14 protected snapshot hashes pass. Preprocessing recreates all six numeric CSVs (four byte-identical; two differ only by at most 5.7e-14). The default four-approach episode table is exact. The observed-demand episode table differs by at most 1.2e-16 and summaries by at most 1.5e-11; policy selection and validation are exact.

Read this first, then `AGENTS.md` (repository rules), `HANDOFF.md` and `CHANGELOG.md`. This file covers only Saurav's separately scoped extension of the CSCI 513 project. The original class-project work (two-approach model, DQN, planners, report) is complete and must not be changed.

## 1. Where the work lives

| Item | Location |
|---|---|
| Working repo (private copy) | https://github.com/sauravcodes-dotcom/Traffic_signal_CPS |
| Branch | `feature/four-approach-ngsim-extension` (commit `1693543`, plus this handoff file) |
| Base | `main` at `14373cb`, identical to upstream `hcheng85/Traffic_signal_CPS` |
| Upstream (team repo) | https://github.com/hcheng85/Traffic_signal_CPS. Saurav has **no push access**, and nothing has been pushed or opened as a PR there. |
| Raw NGSIM CSV (not in Git) | Saurav's Mac: `~/data/ngsim_lankershim/raw/ngsim_lankershim.csv` (1,607,319 rows, 155 MB, SHA-256 `60bbe7625c969b79ca64e2092e56026ca54ca7b58633f9e92163a8b6f9e38b25`) |
| Processed real-data outputs (not in Git) | `~/data/ngsim_lankershim/lankershim_int2_processed.tgz`. Unpack to `data/processed/lankershim_int2/`. |

## 2. Rules to keep following

- Never push to `main` or upstream, merge, force-push or rewrite commits without Saurav's explicit OK. Work on a branch.
- Do not modify `outputs/final/`, `REPORT.md`, `REPORT.pdf`, `report/`, the original checkpoints or the team's Overleaf. Verify with `grep outputs/final SHA256SUMS.txt | sha256sum -c`.
- Keep raw and processed NGSIM data out of Git. `data/raw/` and `data/processed/` are gitignored. The data are CC BY-SA 3.0, and attribution is documented in `data/README.md`.
- Do not fabricate data or results. Label everything as measured, proposed or future work.
- Additive changes only, with unit tests for new behaviour. Do not retrain RL or run long sweeps unless asked.

## 3. What is complete

### 3.1 Four-approach intersection prototype (Task B)

- `traffic_cps/complex_intersection.py`:
  - N/S/E/W one-lane roads, each with its own CTM, demand and source queue, and two through phases (NS, EW);
  - reuses `TrafficConfig` and `SignalController` from `core.py` unchanged;
  - demand profiles `constant`, `variable`, `wave` and `table` (a per-second matrix, e.g. from NGSIM);
  - baselines `FixedTimeSplit` and `GeneralizedMaxPressure` (phase pressure = `sum` or critical-lane `max`);
  - trace monitor `monitor4`: conflicting greens, unserved discharge, illegal actions, min/max green, clearance, queue capacity, service window, mass balance;
  - helpers `rollout4` and `degree_of_saturation`;
  - candidate 55-feature observation (no DQN trained).
- `tests/test_complex_intersection.py`: 27 tests, including an exact equivalence test against the two-approach model.
- `scripts/four_approach_experiment.py`: equivalence check, baseline tuning on seeds 1101–1106, held-out seeds 2101–2112, seven synthetic scenarios, optional `--demand-csv` for observed demand.
- Measured results in `outputs/extension/four_approach/` (300 s episodes):
  - With symmetric pairs and deterministic arrivals, the model reproduces the two-approach model exactly (identical phase trace, cost ×2).
  - With independent Poisson arrivals the cost ratio is 2.09× under fixed time and 2.23× under pressure control.
  - Selected baselines: fixed time 30 s, pressure-sum margin 16, pressure-max margin 8.
  - Critical-lane pressure beats fixed time under asymmetric demand (e.g. `asym_groups` −2,280 vehicle-seconds, 11/12 seeds).
  - All 252 episodes pass the signal-safety monitors.
  - `overloaded` (Y = 1.43) violates queue capacity in 75% of episodes under every policy.

### 3.2 NGSIM Lankershim pipeline (Task A)

- Code:
  - `traffic_cps/ngsim.py`: load, trip segmentation, crossings at `Int_ID` k, per-second aggregation, cell densities, censoring/coverage report, demand tables, lossy two-approach projection;
  - `traffic_cps/ngsim_synthetic.py`: synthetic fixture in the NGSIM schema;
  - `scripts/prepare_ngsim_lankershim.py`: CLI with `--synthetic`, `--download`, `--print-download-command` and `--input`;
  - `scripts/summarize_ngsim.py`: per-minute summary and figure.
- Config: `data/config/lankershim_int2.json`.
  - Direction mapping: SB→N, NB→S, WB→E, EB→W; through movements only.
  - Virtual detectors at 150 m, except the S detector at 75 m, which the data force.
- Docs: `data/README.md` (sources, schema, coverage table, acquisition, measurement definitions, real-data results, limitations, license).
- Tests: `tests/test_ngsim_pipeline.py` (13 tests on the synthetic fixture).
- Real data, processed on 2026-12-06 for Int_ID 2 (the only intersection with through traffic in all four directions). The compact summary is in `outputs/extension/ngsim_lankershim_int2/`. Over the 34.3-minute window:

| | N (SB) | S (NB) | E (WB) | W (EB) |
|---|---|---|---|---|
| Through crossings | 731 | 609 | 29 | 57 |
| Demand source | 150 m detector | 75 m detector | discharge (lower bound) | discharge (lower bound) |
| Mean per-lane demand | 0.118 | 0.099 | 0.014 | 0.014 |

- Observed-demand experiment, `outputs/extension/four_approach_ngsim/` (1,800 s episodes):
  - The one-lane, through-only projection is lightly loaded (Y ≈ 0.25), but the real S approach queued up to 30 vehicles.
  - Pressure controllers tuned on synthetic demand are worse than fixed time here. They hold every green to 40 s because the cross-street demand is tiny.
  - At 1,800 s the tuned margins hit the edges of their grids.

### 3.3 Write-ups (Task C)

- `docs/data_experimental_setup.md`: draft of the report's "Data and Experimental Setup" section (simulation environment, NGSIM, scenarios, baselines and metrics, reproducibility, references).
- `docs/complex_intersection_notes.md`: what carries over from the two-approach model, what breaks, what changes in the controller and in observations/policies, results and limitations.
- `CHANGELOG.md`, `HANDOFF.md` and `README.md` have short entries pointing to the extension.

### 3.4 Verification (last run 2026-12-06)

- `python -m pytest -q`: 76 passed (36 original, 40 new).
- All 14 `outputs/final/` files match `SHA256SUMS.txt`.
- Re-evaluating `outputs/final/dqn.pt` (`--no-train --eval-seeds 12 --horizon 300`) reproduces all 72 rows of `episode_metrics.csv` exactly.
- The smoke run succeeds.

## 4. Reproduce

```bash
python -m pip install -r requirements.txt      # torch only needed for the original DQN
python -m pytest -q
python scripts/four_approach_experiment.py     # ~35 s -> outputs/extension/four_approach/
python scripts/prepare_ngsim_lankershim.py --synthetic
# real data (raw CSV placed at data/raw/ngsim_lankershim.csv):
python scripts/prepare_ngsim_lankershim.py --input data/raw/ngsim_lankershim.csv \
    --config data/config/lankershim_int2.json --output data/processed/lankershim_int2
python scripts/summarize_ngsim.py --processed data/processed/lankershim_int2 \
    --output outputs/extension/ngsim_lankershim_int2
python scripts/four_approach_experiment.py --horizon 1800 \
    --demand-csv data/processed/lankershim_int2/demand_smoothed.csv \
    --output outputs/extension/four_approach_ngsim   # ~3.5 min
```

Note: data.transportation.gov was blocked from the cloud sandbox and from the Mac's sandboxed shell. The download worked through a browser fetch of the Socrata API. `--download` should work on a normal internet connection.

## 5. Next steps (in suggested order)

1. **Team review and upstream.**
   - Share the private repo with the team, or get write access to `hcheng85/Traffic_signal_CPS` and open a PR from this branch.
   - Team decision needed: may NGSIM-derived outputs (CC BY-SA 3.0) be committed? Only the small per-minute summary is committed now.
2. **Signal timing.**
   - Transcribe the Lankershim signal timing from the portal's supporting documents (`Lankershim_Blvd_Metadata_Documentation.pdf` and the signal-timing material) into a config file.
   - Compare the observed discharge (`per_second.csv` `departures`) with the documented phases.
   - Resolve why `Int_ID` takes values 1–4 when the FHWA fact sheet says "three signalized intersections".
3. **Geometry checks.**
   - Verify the lane counts and the meaning of `Lane_ID` ≥ 10 against the metadata, then set `through_lanes` explicitly in the config.
   - Investigate why about 7% of S cell snapshots exceed ρ_jam = 0.15 veh/m/lane before using cells as initial conditions.
4. **Make the observed comparison meaningful.** Add turning demand or shared-lane effects, or calibrate per-lane saturation, so that the simulated queues can be compared with the observed queues (`n_queued`, `queue_extent_m`). Replay `demand_raw.csv` with deterministic arrivals.
5. **Baseline grids for long horizons.** Widen the fixed-time and pressure-margin grids, since the 1,800 s run selected grid-edge values. Consider a demand-proportional (Webster-style) split as an extra baseline.
6. **Controller and theory extensions** (only after steps 2–4):
   - ring-barrier phasing with protected/permitted lefts;
   - extend the reduced theory, CTM planner or arrival-curve rule to two critical queues;
   - a four-approach DQN with N↔S/E↔W symmetry, compared under information parity.
7. **Report integration.** Move `docs/data_experimental_setup.md` and the notes into the team's Overleaf, with the team's agreement. Saurav's task-board items are "Real-world data", "Simple method on complex intersections" and "Data and experimental setup".

## 6. File map (new in this extension)

```
traffic_cps/complex_intersection.py   traffic_cps/ngsim.py   traffic_cps/ngsim_synthetic.py
scripts/four_approach_experiment.py   scripts/prepare_ngsim_lankershim.py   scripts/summarize_ngsim.py
tests/test_complex_intersection.py    tests/test_ngsim_pipeline.py
data/README.md   data/config/lankershim_int2.json   data/examples/synthetic_int2/*
docs/complex_intersection_notes.md    docs/data_experimental_setup.md
outputs/extension/four_approach/*     outputs/extension/four_approach_ngsim/*
outputs/extension/ngsim_lankershim_int2/*
CODEX_HANDOFF.md (this file)
```
