# Changelog

`outputs/final/` (the report's snapshot) is unchanged throughout. `SHA256SUMS.txt` records the
package as first committed (1b56bff): every file under `outputs/final/` still matches it, and
the source and documentation files changed in the entries below differ from it on purpose.

## 2026-12-07: Four-approach analytical switching extension

- Added a four-approach arrival-curve rule that preserves independent N/S/E/W queues, serves opposing approaches simultaneously with separate saturation constraints, and optimizes every legal reduced continuation by first-switch delay. The historical two-approach `arrival_rule.py` is unchanged.
- Added a generalized exhaustive-service continuation as a diagnostic rather than an assumed optimum. It reduces exactly to twice the historical two-approach cost under pairwise symmetry, but a fixed asymmetric-arrival counterexample changes the preferred first action: exhaustive service gives a +0.64 vehicle-second gap (keep), while optimized continuation gives −7.28 (switch) and saves 16.92 vehicle-seconds.
- Added an independent vectorized four-arm CTM schedule enumerator with direct-environment parity tests and common horizons, signal clocks, forecasts and legal schedules.
- Added a deterministic 52-case study spanning pairwise symmetry, within-phase asymmetry, empty partners, differing arrival times and green ages 8, 20 and 39 s. The optimized reduced rule agrees with CTM on all 52 actions (49 outside a predeclared ±1 vehicle-second tie band), with zero CTM first-action regret. Gap MAE/max error are 0.138/4.00 vehicle-seconds. This is a compact mechanism panel, not a prevalence or universal-optimality claim.
- Added the mathematical design, ten focused tests, compact CSV/JSON results, and research/handoff documentation. No DQN was trained and no historical output was modified.
- Verification: all 94 repository tests pass, all 14 original snapshot hashes match, and a fresh experiment run exactly reproduces all non-timing case columns and non-runtime summary fields.

## 2026-12-07: Stage 2 NGSIM evidence and geometry validation

- Added a human-readable evidence register and machine-readable evidence index with stable claim IDs, evidence classes, confidence, source locators and explicit unresolved claims.
- Added a non-operational signal-timing schema. It records the supported 100 s cycle, actuation, clock-offset and aggregate-red evidence while leaving phase sequence, splits, yellow/all-red intervals and coordination offset `null` because the named ATSAC/RSM files are not available from the current portal.
- Added an independent geometry utility and tests. It validates the evidence/config schemas, checks source hashes, replays the existing South cell calculation exactly, and emits compact lane-, cell-, run-, snapshot- and spacing-level diagnostics without changing `traffic_cps/ngsim.py`.
- The supplied data contain 7,809 nonempty South cells and 570 above-jam flags under the historical three-lane divisor. They form 34 consecutive runs; all 536 adjacent pairs retain at least half their trip keys, and only one flagged snapshot includes a turn-bay code. A map-supported four-lane sensitivity removes the flags, but the raster does not establish lane 4's complete longitudinal availability, so historical preprocessing remains unchanged and no density is clipped.
- Added compact derived evidence under `outputs/extension/ngsim_geometry/`; raw and full processed NGSIM data remain outside Git.
- Verification: 21 focused NGSIM tests and all 84 repository tests pass; all 14 protected `outputs/final/` hashes match. The synthetic pipeline recreates all CSV and metadata files exactly. The real-data pipeline reproduces all six numeric tables (four byte-identical, two within 5.7e-14 serialization tolerance). The default four-approach episode table is exact, and the observed-demand episode table agrees within 1.2e-16 (aggregate summaries within 1.5e-11).

## 2026-12-06: Four-approach prototype and NGSIM Lankershim data (separately scoped extension)

Branch `feature/four-approach-ngsim-extension`, from `14373cb`. This is additive: no existing module, checkpoint, report or `outputs/final/` file changed.

- `traffic_cps/complex_intersection.py`: an independent four-arm (N/S/E/W) CTM with two through phases. It reuses `TrafficConfig` and `SignalController`. It adds fixed-time (split) and generalized pressure (sum or critical-lane max) baselines and a trace monitor (`monitor4`) for conflicts, min/max green, clearance, queue capacity, service window and mass balance. With symmetric pairs and deterministic arrivals it reproduces the two-approach model exactly.
- `scripts/four_approach_experiment.py`: equivalence check, validation tuning (seeds 1101–1106) and held-out evaluation (2101–2112) on seven synthetic scenarios, plus optional observed-demand scenarios. Results are in `outputs/extension/four_approach/` and `outputs/extension/four_approach_ngsim/`.
- NGSIM pipeline:
  - `traffic_cps/ngsim.py`, `traffic_cps/ngsim_synthetic.py` (a schema-faithful synthetic fixture), `scripts/prepare_ngsim_lankershim.py` and `scripts/summarize_ngsim.py`;
  - configuration in `data/config/lankershim_int2.json`, with documentation in `data/README.md`;
  - ran on the real Lankershim rows (1,607,319 records, not committed) for Int_ID 2. The compact summary is in `outputs/extension/ngsim_lankershim_int2/`.
- Docs: `docs/complex_intersection_notes.md` and `docs/data_experimental_setup.md`.
- Tests: 40 new (27 four-approach, 13 pipeline). The full suite has 76 tests, all passing. `.gitignore` now whitelists `outputs/extension/` and ignores `data/raw/` and `data/processed/`.

## 2026-12-04: Final theory, CTM and DQN comparison

- Added matched-state switching landscapes, independently evaluated the frozen DQN with paired forced-action returns, and compared its deterministic continuation with optimized CTM. Reused the committed, rate-free and imitation checkpoints.
- Archived the compact Section 9 evidence and audited optimal inlet trajectories using the discrete cumulative-discharge identity. A known-cap correction to the arrival curves missed the robust congested reversal.
- Incorporated the final diagnostics and figures into the editable class manuscript. All 36 tests passed on the remote Linux machine. The original snapshot is unchanged.

## 2026-12-04: Matched inlet and admission intervention

- Added a matched-placement panel and a fixed-density inlet cap to distinguish relocated traffic from delayed admission. Preserved the control clock during mesh and horizon refinement.
- Ran the experiment and all 36 tests on the remote Linux machine. Four placement reversals and one same-density cap reversal survived refinement. Published the raw costs and gated DQN probes under outputs/investigation/inlet_counterfactual/.

## 2026-12-04: Physical boundary and Bellman-to-DQN study

- Added analytical red-shock, green-release, and blocked-inlet checks, and a matched-state study that holds the control clock fixed under PDE mesh refinement. The study compares CTM, count-only Bellman, arrival-curve Bellman, ADB and the trained DQN.
- Added optional physical-time discounting to CTM schedule costs and optional multi-step targets to DQN. The one-step setting remains the default and reproduced the prior weights and logs in a same-environment comparison.
- Ran the paired one-step/eight-step screen and documented its negative result and the arrival-curve limitation in INVESTIGATION.md, section 9, and the report appendix. All 35 tests pass. All 14 reference files match their original checksums.

## 2026-12-04: CSCI 513 final report

- Continued the recovered `report/final_report.tex` and aligned the manuscript with the local course template and rubric. The final PDF uses six new vector figures built from the existing records by `report/make_figures.py`.
- Checked the deterministic planner's schedule grids, the assumptions behind the platoon threshold, and the difference between indication timing and queue guarantees. Corrected the strict integer threshold comparison, the pressure validation endpoints, and the DAgger timing of agreement measurements.
- Reaggregated the stored results and documented their sources and build commands in `report/RESULTS.md`. Ran the 32 repository tests and verified all 14 original snapshot checksums. Simulation and training code are at the existing `78ee170` revision.
- Updated `HANDOFF.md` with the recovered files, verification, and open research questions.

## 2026-12-02 (second round): arrival-curve rule, regime map, planner imitation

`outputs/final/` is unchanged. Re-evaluating `outputs/final/dqn.pt` after these changes still
reproduces `episode_metrics.csv` and `baseline_validation.csv` exactly (72 of 72 rows).
Physics, the report's scenario seeds, training budget and metrics are unchanged.

New options. Their defaults reproduce the original behaviour.

* `CTMIntersection.reset(..., profile="platoon", platoon=dict(burst, cycle, mu_up))`: arrivals from
  an upstream fixed-time signal (60 s cycle, discharge 0.5 veh/s by default) with the same mean
  rate. Controllers see only the mean rate.
  * `arrival_intensity(t)` is the Poisson intensity that `step` now draws from. It equals
    `demand_rate(t)` for every other profile, so their random streams are unchanged; a test
    checks this against the stored metrics.
* `rollout(..., **reset_kw)` passes reset options through.
* `evaluation.unsignalized_reference(cfg, seed, ...)`: vehicle-seconds of the same arrival stream
  with no signal conflict, each approach permanently green. A policy's cost minus this is its
  signal delay. Total vehicle-seconds include free-flow travel time, so only delay compares
  across road lengths. This qualifies INVESTIGATION.md §4's "steady 5%" (see §6).

New code:

* `traffic_cps/arrival_rule.py`: the arrival-curve delay balance (ADB). It is a switching rule
  that sees the road only as per-second stop-line arrival curves. It compares "switch now" with
  "keep c more seconds", with exhaustive service afterwards, using point queues. Views: full,
  stopped, stop-line, or a different view per approach.
* Scripts:
  * `scripts/arrival_rule_eval.py`: the rule against the stored exact-planner results;
  * `scripts/regime_sweep.py`: value of positions across burstiness × demand × road length ×
    lost time, with new test seeds 3101–3112 and validation seeds 1201–1206. It is resumable;
  * `scripts/distill_planner.py`: DAgger imitation of the exact planner by the DQN's network.
* `scripts/investigation_figures.py`: Figs. 5–7.
* `tests/test_arrival_rule.py`: 15 tests.
* Results: `INVESTIGATION.md` §6–8, `outputs/investigation/{arrival_rule,regime,distill}/`.

## 2026-12-02: verification, fixes and follow-up investigation

Verification of the committed package (Python 3.12, torch 2.15, numpy 2.5, pandas 3.1, on a
20-core Apple M1 Ultra):

* The 8 original tests pass, the smoke run works, and the stress results match REPORT §7.2.
* Re-evaluating `outputs/final/dqn.pt` with `--no-train --eval-seeds 12 --horizon 300` reproduces
  `outputs/final/episode_metrics.csv` exactly (72 of 72 rows, zero numeric difference), and
  `baseline_validation.csv` too.
* The paired bootstrap intervals agree within resampling noise.
* Trace audit: green 8–40 s, yellow 3 s, all-red 2 s, no conflicting greens, and identical arrival
  streams for every policy in all 24 held-out cases.

Fixes. Physics, scenario seeds, training budget and metrics are unchanged.

* **`traffic_cps/bellman.py`: reduced model rounding.**
  * *Bug:* queues were rounded to whole vehicles after every 2 s step. The per-step arrivals (0.44
    and 0.50 vehicles) were rounded away, so a red queue at an even count never grew.
  * *Fix:* the default is now exact queues (`bin_width=None`). `ReducedConfig(bin_width=1.0)`
    reproduces the stored map, and a test checks that.
  * *Effect:* on the report's grid no preferred action changes; Δ changes by up to 33.5
    vehicle-seconds.
* **`stress_test.py`** wrote into `outputs/final/`. It now writes `outputs/stress/stress_results.csv`
  by default and takes `--output`.

New options. Their defaults reproduce the original behaviour.

* `TrafficConfig(observe_rates=False)` zeroes the two arrival-rate features of the observation, for
  an information-parity ablation. The input size is unchanged.
* `train_dqn(..., bootstrap_truncation=True)` keeps the bootstrap term at the time limit (a
  continuing-task target); the checkpoint records the setting.
* `CTMIntersection.demand_rate(t)` queries the mean-rate profile at a future step (planners only).

New code:

* `traffic_cps/planner.py`: exact finite-horizon first-action values on the full CTM state, by
  enumerating every legal switching schedule. Tests check it against `env.step` and against
  exhaustive search.
* Scripts:
  * `scripts/platoon_rule.py`: matched-count counterfactuals and the platoon delay rule;
  * `scripts/spatial_value.py`: closed-loop planner with full vs queue-only state, road lengths
    150–600 m;
  * `scripts/seed_study.py`: 10 training seeds × 3 variants;
  * `scripts/dqn_vs_planner.py`: seed-averaged DQN variants against the exact planner;
  * `scripts/bellman_exact.py`;
  * `scripts/investigation_figures.py`.
* `tests/test_extensions.py`: 9 tests.
* Results: `INVESTIGATION.md`, `outputs/investigation/`.

Documentation:

* REPORT.md has a follow-up note under its status line; its body is unchanged.
* REPORT.pdf has not been regenerated and still matches the original report text.
* README.md and AGENTS.md point to the follow-up.
