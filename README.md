# Traffic-signal CPS: LWR/CTM + timed signals + RL + Bellman

This is a reproducible **research prototype**, not a production traffic-signal controller. It implements a physically conservative two-approach Cell Transmission Model, a timed signal automaton enforcing green/clearance constraints, fixed-time/max-pressure baselines, masked double-DQN, quantitative finite-trace monitoring, and an **independent approximate reduced queue-model** finite-horizon Bellman action comparison.

## Repository guide for a local agent

**CSCI 513 final report:** [PDF](report/final_report.pdf), [LaTeX source](report/final_report.tex), and [numerical provenance and build commands](report/RESULTS.md). [HANDOFF.md](HANDOFF.md) records the recovery and current project status.

The [final theory–CTM–DQN diagnostic](INVESTIGATION.md#11-final-comparison-of-physical-theory-optimal-ctm-actions-and-learned-values) compares common-state switching landscapes and independently evaluates the frozen network's first-action values. Its [data and figures](outputs/investigation/final_diagnostics/) include paired returns and the bounded inlet audit.

The [PDE–Bellman–DQN follow-up](INVESTIGATION.md#9-connecting-the-pde-boundary-fluxes-optimal-switching-and-learned-values) adds boundary benchmarks, a mesh-controlled switching comparison, and a paired eight-step DQN screen. Run it with [scripts/physical_chain.py](scripts/physical_chain.py).

The [matched inlet study](INVESTIGATION.md#10-can-inlet-admission-alone-reverse-the-preferred-switch) separates congestion placement from entry admission and records which first-action reversals survive mesh and horizon refinement. Run it with [scripts/inlet_counterfactual.py](scripts/inlet_counterfactual.py).

**Start with [`AGENTS.md`](AGENTS.md)** for explicit verification tasks, expected scientific limitations, and commands to run without overwriting reported results. The experiment report is [`REPORT.md`](REPORT.md) ([PDF](REPORT.pdf)). `outputs/final/` contains the snapshot used by the report, including `dqn.pt`, CSVs and generated figures. Do not treat the report as a claim of production-ready signal control or proven full-CTM optimality.

**Follow-up (Dec 2026):** [`INVESTIGATION.md`](INVESTIGATION.md) covers several items:

* independent verification of the snapshot;
* two fixed defects;
* an exact full-CTM counterfactual planner (`traffic_cps/planner.py`) and the rule it reveals for
  when vehicle positions change the optimal switch;
* closed-loop tests of the value of spatial information;
* a 10-seed DQN study with two ablations.

Code changes are listed in [`CHANGELOG.md`](CHANGELOG.md); new results are in `outputs/investigation/`.

A second round (INVESTIGATION.md §6–8) covers three more items:

* `traffic_cps/arrival_rule.py`: a delay-balance rule on stop-line arrival curves. It matches
  the exact planner within 1% in closed loop.
* `scripts/regime_sweep.py`: when vehicle positions are worth something, across arrival
  burstiness, demand, road length and lost time.
* `scripts/distill_planner.py`: whether the DQN's network can learn to use positions when it
  imitates the planner.

```bash
python scripts/arrival_rule_eval.py  # rule vs stored exact-planner results (~1 min)
python scripts/regime_sweep.py       # regime map (~40 min on 18 workers; resumable)
python scripts/distill_planner.py    # DAgger imitation of the exact planner
python scripts/bellman_exact.py      # reduced model: original rounding vs exact
python scripts/platoon_rule.py       # matched-count counterfactuals (~8 min on 16 cores)
python scripts/spatial_value.py      # closed-loop planner, full vs queue-only state
python scripts/seed_study.py         # 10 training seeds x 3 variants
python scripts/dqn_vs_planner.py     # seed-averaged DQN vs the exact planner
python scripts/investigation_figures.py
```

## Extension: four-approach intersection and real-world data (Dec 2026)

This extension is separately scoped and additive. It adds a four-arm CTM prototype ([`traffic_cps/complex_intersection.py`](traffic_cps/complex_intersection.py), [notes](docs/complex_intersection_notes.md)) and an NGSIM Lankershim preprocessing pipeline ([`data/README.md`](data/README.md)). Stage 2 adds a claim-level [evidence register](docs/ngsim_evidence_register.md), an uncertainty-preserving signal schema and an independent geometry/density audit; it does not alter the historical pipeline outputs. The four-approach analytical extension retains independent N/S/E/W arrival curves and queues, optimizes legal reduced continuations, and compares them with a deterministic four-arm CTM enumerator in [`traffic_cps/four_approach_arrival_rule.py`](traffic_cps/four_approach_arrival_rule.py). The Data and Experimental Setup draft is [`docs/data_experimental_setup.md`](docs/data_experimental_setup.md). Reproduce the analytical comparison with `python scripts/four_approach_arrival_study.py --output outputs/extension/four_approach_arrival`.

## Quick start

```bash
python -m pip install -r requirements.txt
python -m pytest -q
python run_experiments.py --train-episodes 120 --eval-seeds 8
```

To run a quick smoke test: `python run_experiments.py --train-episodes 8 --eval-seeds 2 --horizon 120 --skip-bellman --output outputs/smoke`.

Baseline timing and max-pressure margins are tuned on validation seeds 1101–1106, then performance is evaluated on held-out seeds 2101 onward.

To re-evaluate the included 180-episode checkpoint **without changing the reported snapshot**:

```bash
mkdir -p outputs/reproduced
cp outputs/final/dqn.pt outputs/reproduced/dqn.pt
python run_experiments.py --no-train --eval-seeds 12 --horizon 300 --output outputs/reproduced
python scripts/paired_bootstrap.py --metrics outputs/reproduced/episode_metrics.csv --output outputs/reproduced/paired_bootstrap.json
```

To train from scratch with the report settings: `python run_experiments.py --train-episodes 180 --eval-seeds 12 --horizon 300 --output outputs/retrained`.
The percentile bootstrap is descriptive; rerunning with a fresh random seed may produce a slightly different interval than the stored `outputs/final/paired_bootstrap.json`.

Outputs are CSV tables, a PyTorch checkpoint, configuration JSON, and figures under `outputs/`. The top-level `REPORT.md` documents model assumptions, physical equations, methods, results, interpretation, and limitations.

## Key modeling assumptions

- Two **nonconflicting, one-lane approaches** (A and B); equivalent to aggregate north–south and east–west movements but not four independently simulated roads. Right turns, intersections inside link, pedestrians, and downstream junctions are omitted.
- Each road has 10 cells of length 15 m; CFL holds for dt=1 s, vf=15 m/s, w=5 m/s. Triangular fundamental diagram with jam density 0.15 veh/m and capacity 0.5625 veh/s. Signal saturation 0.56 veh/s.
- Upstream arrivals join a **virtual unlimited source queue** if there is insufficient space on the finite link. They are included in cost and spillback monitoring; this prevents artificially discarding cars at saturated boundaries.
- Yellow 3 s and all-red 2 s have no permitted discharge in the **prototype**. Actual engineering would need lawful yellow entry/clearance modeling, geometry, detectors and safety certification.
- Green min=8 s, max=40 s; switch permitted only in green, forced by max; switch causes yellow followed by all-red before opposite green. The legal-action filter is enforced independently of RL.
- Cost is vehicle-seconds of occupancy in the **modeled roads plus virtual source queues**. This measures time spent in the modeled system, not purely delay relative to uncongested free flow.
- RL observes full density, external queue, present arrival-rate, discrete phase and elapsed phase time. No future demand realization or hidden simulator ground truth is passed to it.
- Baselines see the same observation-derived physical state, and all are tested on the same held-out random seeds. Behavior is not a real-world guarantee.
- `service_window` checks that an approach with congested mass over 2 vehicles receives any green within 50 s; it does not ensure full queue discharge or prevent starvation under unbounded arrivals.
- Bellman `ReducedConfig` uses two aggregate point queues at 2 s resolution, an approximate combined 6 s clearance, and finite horizon. This is **not** the exact Bellman equation for the high-dimensional CTM and its comparison is conceptual/diagnostic.

## Files

- `traffic_cps/core.py`: finite volume, boundary queues, automaton
- `traffic_cps/policies.py`: fixed-time, queue-pressure baseline
- `traffic_cps/rl.py`: masked double-DQN and loading
- `traffic_cps/evaluation.py`: independently recorded metrics and temporal monitoring
- `traffic_cps/bellman.py`: reduced dynamic programming, no learned surrogate (exact queues by default since Dec 2026)
- `traffic_cps/planner.py`: exact finite-horizon first-action values on the full CTM state (schedule enumeration)
- `traffic_cps/arrival_rule.py`: arrival-curve delay-balance switching rule (Dec 2026, INVESTIGATION.md §6)
- `traffic_cps/figures.py`: figure generation and test-state projections
- `tests/test_system.py`: CFL, mass conservation, timing, repeatability, DP
- `run_experiments.py`: end-to-end experiment runner
- `REPORT.md`: course-style report draft and rigor/limitations

## Scientific cautions

Do not claim full CTM optimality from the aggregated Bellman plot. Do not claim provable no-spillback under arbitrary arrivals. Compare physical cost on held-out seeds and report failure rates. For publication, add an exact or controlled full-CTM first-action counterfactual and multiple demand/geometry regimes, quantify uncertainty and demonstrate a robust novel mechanism.

## Publication / access

No open-source license has been chosen. Keep the GitHub repository **private** unless the owner explicitly approves public release. The bundled report and results are preliminary and require author review before academic submission.
