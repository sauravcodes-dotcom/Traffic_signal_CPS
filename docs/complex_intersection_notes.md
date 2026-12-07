# Exploration notes: from two approaches to a four-arm intersection

*Saurav's task-board item "Simple method on complex intersections". These notes are a draft for the team. They cover code in `traffic_cps/complex_intersection.py`, `tests/test_complex_intersection.py` and `scripts/four_approach_experiment.py`. The results below come from `outputs/extension/four_approach/`, generated on 2026-12-06 with the command in the last section.*

## 1. What was built

The prototype is an **independent** module. The original two-approach model, the DQN checkpoints and `outputs/final/` are not touched.

- Four one-lane approaches: N, S, E and W. Each has its own 10 × 15 m CTM road, its own exogenous demand and its own unbounded upstream source queue.
- Two non-conflicting through phases: NS (N and S green together) and EW.
- No turns, pedestrians, lane changes, downstream junctions or interaction between opposing through movements.
- Demand profiles: constant, `variable` (60 s blocks shifting demand between the NS and EW groups), `wave`, and `table`. A table is an explicit per-second rate matrix, such as an NGSIM-derived profile.
- Baselines:
  - `FixedTimeSplit` (equal or unequal NS/EW greens);
  - `GeneralizedMaxPressure` with phase pressure equal to the **sum** (standard max-pressure weight) or the **max** (critical lane) of the served approaches' congested mass plus source queue.
- `monitor4` audits the trace independently of the controller code. It checks for:
  - conflicting greens, both from the served mask and from actual departures;
  - discharge from an unserved approach;
  - illegal actions;
  - minimum and maximum green from run lengths;
  - clearance-interval length;
  - per-approach queue capacity (with robustness and violation steps);
  - the per-approach service window;
  - the mass balance.
- No DQN was trained, as agreed. `FourApproachIntersection.observation()` defines a candidate 55-feature observation for later.

## 2. What carries over directly

| Component | Status in the four-approach prototype |
|---|---|
| LWR/Godunov CTM, triangular fundamental diagram, CFL check, physical parameters (v_f = 15 m/s, w = 5 m/s, ρ_jam = 0.15 veh/m, s = 0.56 veh/s, Δx = 15 m, Δt = 1 s) | **Reused unchanged** via `TrafficConfig`. The flux rules are the same expressions, vectorised over four roads. |
| Virtual source queue at the upstream boundary, mass-conservation check at every step | Same construction per approach. The test shows mass conservation holds to 1e-9 vehicles. |
| Timed signal automaton (g_min = 8 s, g_max = 40 s, 3 s yellow + 2 s all-red, legal-action mask) | **Reused unchanged** (`SignalController`). Its two "approaches" become the two phase *groups*. |
| Cost (vehicle-seconds in roads plus source queues), throughput, switches, finite-trace monitors | Generalised to four approaches, with the same definitions |
| Validation/test protocol (tune baselines on seeds 1101–1106, test on 2101–2112, identical arrival streams for every policy) | Reused |

**Exact equivalence check.** With N = S and E = W demand and deterministic arrivals, the four-approach model reproduces two copies of the original model exactly:
- the phase trace is identical;
- vehicle-seconds are exactly twice the original;
- this holds for fixed-time and pressure control on the constant, variable and wave profiles (`equivalence.csv`, plus a test).

So the generalisation adds no numerical artefact.

## 3. Assumptions that no longer hold

1. **One approach per phase is no longer true.** Each phase serves two approaches that discharge in parallel. Green time is consumed by the **critical** (most loaded) approach of the group, not by the sum. The relevant load measure is the critical flow ratio Y = Σ_groups max_{i∈group} λ_i / s (`degree_of_saturation`). In the within-group asymmetric scenario, N carries 0.30 veh/s and S carries 0.08 veh/s. The sum of the group's demand looks moderate, yet Y = 0.875.
2. **Stochastic pairs are not two copies.** With independent Poisson arrivals on N and S (equal means), the four-approach cost is on average **2.09×** the two-approach cost under fixed time (per-seed range 1.47–2.89, 36 seed-profile cases). It is **2.23×** under pressure control (range 1.45–3.04), not 2×. With pressure control the phase traces also diverge, because the controller reacts to the sum of two independent queues. The randomness of the critical lane costs extra delay. The two-approach model's "aggregate NS movement" interpretation hides this.
3. **The historical reduced theory and planners are two-queue objects.** These include the two-plan switching threshold τ*, `arrival_rule.py`, the reduced Bellman model and the original exhaustive CTM planner. The later analytical extension in `four_approach_arrival_rule.py` is separate: it retains four independent curves and queues and enumerates optimized legal continuations. Its results do not retroactively make the historical two-queue formulas valid for a four-arm state.
4. **Spillback and turning interactions.** Ignoring them was already a simplification for two approaches. A real four-arm intersection (Section 6) has turn bays, permitted left turns that conflict with opposing through traffic, and closely spaced neighbouring signals. These effects are first-order there.

## 4. What changes in the signal controller

- **The automaton itself does not change** for two phase groups: min/max green, clearance and the mask apply to groups. Conflicting greens stay structurally impossible, and `monitor4` confirms zero conflicts in every test episode.
- **Pressure must be aggregated over a group.** The aggregation is a modelling choice:
  - `sum` is the textbook max-pressure phase weight and reproduces the original decisions under symmetric pairs;
  - `max` (critical lane) matches what actually consumes green time when the group is imbalanced.
- **Thresholds scale with the number of movements.** With `sum`, the validated margin roughly doubles (16 here vs 8 in the original study).
- **Fixed-time control should allow unequal splits** (`FixedTimeSplit`). With equal splits it wastes green on the light group, which is visible in `asym_groups`.
- **Phase sequences grow combinatorially for realistic layouts:** protected/permitted left turns, NEMA dual rings, overlaps. The current automaton cycles through exactly two phases. A ring-barrier automaton would need a new legal-action structure, not just more approaches.

## 5. What changes in observations and policies

- The observation grows from 31 features (2 × 10 cells + 11) to 55 (4 × 10 cells + 15). For a turning model with lanes per movement it grows proportionally. The existing DQN architecture (31 → 64 → 64 → 2) and checkpoints are **not reusable**: the input size differs, and so does the meaning of "the other approach".
- Two actions (keep/switch) still suffice for two phases. With more phases the action becomes "which phase next", subject to ring-barrier legality. Action masking then matters even more.
- **Symmetry.** N↔S and E↔W permutations leave the dynamics unchanged. A learned policy should be equivariant to them, through feature sharing or data augmentation. This was not exploited in the original network.
- **Baseline information parity** (an earlier finding in INVESTIGATION.md) needs rechecking: pressure baselines see four congested counts. Any future DQN must be compared under the same information.

## 6. Experiment (actual results)

Settings:
- 300 s episodes with Poisson arrivals.
- Baseline settings were tuned on validation seeds 1101–1106 over every scenario except `overloaded`, which is a stress case like `stress_test.py`.
- Selected: fixed time 30 s, pressure-sum margin 16, pressure-max margin 8. All three are interior to their candidate grids.
- Results are the mean ± SD over 12 held-out seeds (2101–2112).

| Scenario (λ in veh/s per approach, N,S,E,W) | Y | Fixed-time g=30 | Pressure-sum m=16 | Pressure-max m=8 |
|---|---|---|---|---|
| `sym_constant` (0.20 ×4) | 0.71 | 7,069 ± 1,067 | 7,434 ± 925 | 7,262 ± 969 |
| `asym_groups` (0.27, 0.27, 0.13, 0.13) | 0.71 | 9,270 ± 2,094 | 7,233 ± 922 | 6,990 ± 866 |
| `asym_within` (0.30, 0.08, 0.19, 0.19) | 0.875 | 8,388 ± 1,752 | 7,965 ± 1,411 | 7,777 ± 1,546 |
| `variable` (random base 0.18–0.29, 60 s blocks) | – | 11,154 ± 1,881 | 10,040 ± 1,715 | 9,889 ± 1,985 |
| `wave` (random base, sinusoidal) | – | 12,056 ± 2,017 | 10,813 ± 1,996 | 10,690 ± 2,117 |
| `congested` (0.27, 0.25, 0.26, 0.24) | 0.95 | 12,684 ± 2,704 | 12,507 ± 2,443 | 12,593 ± 2,563 |
| `overloaded` (0.40 ×4), stress | 1.43 | 33,787 ± 4,176 | 33,904 ± 4,310 | 34,001 ± 4,603 |

Units are vehicle-seconds per episode; lower is better. The SD is across seeds, so it mixes demand realisations. Paired differences on the same seeds are more informative:

- **Pressure-max vs fixed time:**
  - lower on `asym_groups` (mean −2,280, 11/12 seeds);
  - lower on `variable` (−1,265, 11/12) and `wave` (−1,366, 12/12);
  - lower on `asym_within` (−612, 10/12);
  - not distinguishable on `congested` (−91, 7/12) or `sym_constant` (+193, 4/12). Constant symmetric demand is the case fixed time is built for.
- **Pressure-max vs pressure-sum:**
  - lower on `asym_groups` (−243 ± 172, 95% normal interval, 11/12);
  - on `asym_within`, −188 ± 277 (8/12), which is not resolved with 12 seeds;
  - elsewhere the difference is within noise.
- **Critical-lane effect on queues.** In `asym_within` the mean maximum N source queue is:
  - 12.8 vehicles under fixed time;
  - 9.3 under pressure-sum;
  - 5.9 under pressure-max.

  The S queue is 1.4 vehicles under every policy. Sum-pressure dilutes the critical lane with its light partner.

Safety and monitoring:
- All 252 test episodes satisfy every signal-safety monitor: no conflicting greens, no unserved discharge, no illegal actions, greens within 8–40 s and clearance exactly 5 s.
- Mass-balance residuals are at most about 1e-14 vehicles.
- The 50 s service-window property holds in every episode.
- In the `overloaded` stress case (Y = 1.43 > 1, so no timing can serve the demand), the 45-vehicle source-queue limit is violated in 75% of episodes under every policy. The monitors report this rather than claiming safety.

**Interpretation.** Two physical and formal properties carry over unchanged: the CTM conservation and the signal-safety properties. The control-relevant state is no longer "two queues", because the **critical approach of each phase** matters. That is the main thing a four-arm extension of the theory, planner or RL would have to account for.

## 7. Limitations of the prototype (do not overstate)

- **It is not a realistic intersection.** It has one lane per approach, through movements only, and no turns, pedestrians, lane changes, permitted-left conflicts, ring-barrier phasing, lost-time detail inside yellow, neighbouring signals or downstream spillback.
- Demand is synthetic, apart from one observed-demand run (Lankershim Int_ID 2, `docs/data_experimental_setup.md` §4.3). That run shows the one-lane through-only projection is far less loaded than the real intersection, whose queues come from turns, signal timing and the neighbouring signal.
- The baselines are simple engineering heuristics. Pressure control is not the network max-pressure stability theorem, because the margins, min/max green and clearance break its assumptions.
- The sample is small: 12 test seeds, 300 s horizons and one parameter set. Differences of a few hundred vehicle-seconds are within seed noise unless the paired win counts say otherwise.
- The finite-trace monitors are empirical checks on simulated traces, not proofs for arbitrary demand.

## 8. Reproduce

```bash
python -m pytest -q tests/test_complex_intersection.py      # 27 tests
python scripts/four_approach_experiment.py                  # ~35 s on one CPU core
# outputs/extension/four_approach/{equivalence,validation,episode_metrics,summary}.csv,
#   config.json, fig_cost_by_scenario.png, fig_queues_asym_within.png
```

## 9. Analytical arrival-curve extension

The analytical extension keeps a separate stop-line arrival curve and point queue for N, S, E and W. During NS green, N and S each discharge up to their own saturation rate; EW behaves analogously. Unused service on an empty partner is not transferred. For each legal first-switch delay, the method enumerates all later legal two-group schedules and minimizes total post-service queueing time. A four-arm CTM enumerator supplies the deterministic numerical reference on the same initial state, forecast, horizon and signal clock.

The 52-case compact study covers pairwise-symmetric reductions, within-phase imbalance, an empty partner, different approach arrival times, both starting groups and green ages near the minimum and maximum. The reduced method and CTM agree on every first action; 49 cases lie outside the declared ±1 vehicle-second tie band, and reduced-policy CTM regret is zero. The gap MAE is 0.138 vehicle-seconds and the maximum error is 4.00. Under pairwise symmetry, generalized exhaustive continuation is exactly twice the historical two-approach ADB cost.

That symmetry does not justify exhaustive service generally. A preserved four-curve counterexample gives a +0.64 vehicle-second exhaustive gap (keep) but a −7.28 optimized gap (switch), with 16.92 vehicle-seconds lower optimized cost. The primary rule therefore optimizes continuation; exhaustive service is only a diagnostic. The free-flow curve projection still omits spillback and schedule-dependent admission, and the compact deterministic panel is not a prevalence estimate.

```bash
python -m pytest -q tests/test_four_approach_arrival_rule.py
python scripts/four_approach_arrival_study.py --output outputs/extension/four_approach_arrival
```
