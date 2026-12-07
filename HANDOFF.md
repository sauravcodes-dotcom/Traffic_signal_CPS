# Traffic Signal CPS handoff

## Four-approach analytical switching extension (2026-12-07)

- **Branch and implementation commit.** `feature/four-approach-ngsim-extension` at `92ec03d` before this handoff update; push only to `origin/feature/four-approach-ngsim-extension`.
- **Model.** `traffic_cps/four_approach_arrival_rule.py` retains four independent arrival curves and queues. NS or EW approaches discharge in parallel at independent per-approach saturation rates; capacity is never transferred between partners. The primary rule enumerates all legal reduced schedules and minimizes continuation cost separately for each first-switch delay.
- **Reference.** The same module includes an independent vectorized four-arm CTM schedule enumerator using the existing one-second signal clock, deterministic forecast, initial state and pre-step vehicle-time convention. The original two-approach rule and CTM are untouched.
- **Results.** The 52-case compact panel in `outputs/extension/four_approach_arrival/` has 52/52 action agreement with CTM, including 49 decisions outside ±1 vehicle-second, zero first-action regret, and 0.138/4.00 vehicle-second mean/maximum gap error. Pairwise symmetry reduces exactly to twice the historical two-approach exhaustive cost.
- **Important negative result.** Exhaustive continuation is not generally optimal. In the archived asymmetric-arrival counterexample it chooses keep (+0.64 vehicle-second gap), while optimized continuation chooses switch (−7.28) and lowers total reduced cost by 16.92 vehicle-seconds. Exhaustive service remains only a diagnostic.
- **Limits.** The arrival projection remains a free-flow point-queue model without spillback or schedule-dependent inlet admission. The panel is constructed and deterministic; it does not establish prevalence or stochastic optimality.
- **Reproduce.** Run `python scripts/four_approach_arrival_study.py --output outputs/extension/four_approach_arrival` and `python -m pytest -q`.
- **Verification.** All 94 repository tests pass and all 14 protected `outputs/final/` hashes match. A fresh rerun exactly reproduces all 26 non-timing case columns and the non-runtime JSON summary; wall-clock fields are descriptive and machine-dependent.

## Stage 2: NGSIM evidence validation (2026-12-07)

- **Branch.** `feature/four-approach-ngsim-extension`; Stage 2 implementation commit `199fe0c`. The original two-approach work and completed four-approach extension are preserved.
- **Implemented.** Stable claim IDs and uncertainty classes (`docs/ngsim_evidence_register.md`, `data/config/ngsim_evidence_index.json`), an uncertainty-preserving timing schema (`data/config/lankershim_signal_timing.json`), and an independent geometry/density diagnostic (`traffic_cps/ngsim_geometry.py`, `scripts/validate_ngsim_geometry.py`).
- **Verified evidence.** The official metadata defines `Int_ID` 1–4 south-to-north and the Lankershim lane-code families. The current portal does not expose the ATSAC `int088` sheet or `RSM088`; unavailable timing fields remain `null`. A secondary dissertation reports a 100 s cycle, actuation and an approximately +28 s clock offset for Intersection 2; these are labeled secondary rather than promoted to official facts.
- **South anomaly.** Independent replay matches all 7,809 nonempty processed cells and 570 three-lane above-jam flags. The flags are temporally persistent and almost entirely ordinary lanes. Four-lane normalization removes the flags, but lane 4's full longitudinal continuity is unresolved; this remains a sensitivity, not a production change.
- **Outputs.** Compact diagnostics are in `outputs/extension/ngsim_geometry/`. The raw CSV and complete processed archive remain local and uncommitted.
- **Verification.** 21 focused and 84 full tests pass. All 14 `outputs/final/` checksums match. Real-data preprocessing and both four-approach experiment families reproduce their archived numeric results; only machine-precision serialization/reduction differences remain (maximum 5.7e-14 for preprocessing and 1.5e-11 for experiment summaries).
- **Next research stage.** The four-approach analytical arrival-curve generalization is now implemented in the section above. Do not treat the incomplete NGSIM timing schema as a controller plan.

## Extension: four-approach intersection and NGSIM data (2026-12-06)

- **Scope and owner.** Saurav's task-board items: real-world data, complex intersections, and the Data and Experimental Setup section. This work is separate from the completed class-project pass above. Branch `feature/four-approach-ngsim-extension`, from `main` at `14373cb`.
- **Completed.**
  - Four-approach CTM prototype with tests and a small experiment.
  - NGSIM Lankershim pipeline, run on the real data for Int_ID 2.
  - Draft write-ups in `docs/`.
  - See the CHANGELOG entry for the file list.
- **Key results.**
  - The prototype reproduces the two-approach model exactly under symmetric deterministic demand. Independent Poisson pairs cost 2.09–2.23× the two-approach model.
  - Critical-lane pressure helps under asymmetric demand.
  - Observed Int_ID 2 through demand, projected to one lane, is light (Y ≈ 0.25) despite real queues of up to 30 vehicles.
- **Next steps for the team.**
  - Transcribe the Lankershim signal timing and check `Int_ID` 1–4 against the "three signalized intersections" in the metadata PDF.
  - Decide whether processed real-data outputs may be committed (CC BY-SA 3.0).
  - Extend phases and turning movements before any four-arm RL.

## Final class-project pass

- Fast-forwarded to 6ace5ee and completed the final roadmap: 42 archived, 6 earlier and 49 independent platoon states, 9 stratified DQN-visited states, and 12 independent frozen-policy gap checks. The theory matched 47/49 independent actions and the committed DQN 25/49. Six dry states and one visited state showed opposite network versus return preferences at both horizons.
- Completed the inlet discharge replay, one known-cap reduction check, and the Section 9 evidence archive. No retraining was required. The 36 tests passed on the designated remote resource. The manuscript was compiled remotely and includes the central comparison.
- Results and exact commands are in INVESTIGATION.md section 11 and outputs/investigation/final_diagnostics/. The class-project work stops here. The next administrative step is owner review for submission. A congestion-aware reduction or a new training intervention belongs to a later research study.

## Matched inlet experiment

- Followed the matched-state roadmap in AGENTS.md. All tests and numerical runs for this extension ran on the designated remote machine.
- From 60 cases, four placement reversals and one same-density inlet-cap reversal survived mesh and horizon refinement. The committed DQN missed the switch member of each placement pair. The tested fixed-duration inlet cap isolates admission from density relocation.
- See INVESTIGATION.md section 10 and outputs/investigation/inlet_counterfactual/ for reproduction and results. Next, compare a receiving-constrained arrival estimate against the CTM gaps on the verified reversals, with the moderate horizon-sensitive case as a control.

## Physical boundary and Bellman-to-DQN extension

- **Current branch and base.** Local `main` at `78ee170`, with the report and these changes in the working tree. All extension runs used the local CPU.
- **Completed.** `scripts/physical_chain.py` runs red-shock, green-release and blocked-inlet checks, computes CTM and reduced first-action values on matched states, and compares those actions with trained DQN checkpoints. The 35 tests pass. A one-step DQN parity run reproduced every weight and training log from the prior implementation.
- **Latest results.** All 58 matched actions agree across the three control meshes. A matched jam relocation changes the CTM gap by 84 vehicle-s while preserving the approximate arrival curves. Both placements still favor keep. The committed DQN agrees with CTM on 27 of 42 platoon states. Eight-step targets worsen held-out cost on all three paired seeds.
- **Outputs and reproduction.** [INVESTIGATION.md section 9](INVESTIGATION.md#9-connecting-the-pde-boundary-fluxes-optimal-switching-and-learned-values) gives the equations, results and commands. Results are under `outputs/physical_chain/{matched,learning}/`. Appendix D of the LaTeX report summarizes the study.
- **Next research task.** Build matched states with equal counts, source queues and stop-line demand, varying entrance supply independently. Evaluate whether a revised arrival-curve representation recovers both CTM action values and preferences before another RL training sweep.

## Recovery on 4 December 2026

- **Objective.** Explain when a signal should switch in the modeled intersection, how stop-line arrival timing changes the decision, and what the learned policy does with that information. Finish the CSCI 513 manuscript using existing results.
- **Git.** `main` at `78ee1709e9a7e4d69edd864011cf8166fe568aa1`, matching the local `origin/main` reference. The index and tracked working tree were clean at recovery. The untracked `report/` directory contained a 651-line manuscript, bibliography, 22-page PDF and TeX build files. No project experiment or TeX build was running.
- **Completed before recovery.** `REPORT.md` describes the original snapshot and `INVESTIGATION.md` documents the completed Bellman correction, CTM planner, matched-state and closed-loop tests, multiple DQN seeds, arrival-curve rule, regime sweep, and DAgger imitation. The CSVs, JSONs, checkpoints and plots are present under `outputs/final/` and `outputs/investigation/`. The prior checkpoint verification reproduced all 72 reference rows. Regime and imitation logs show completed runs.
- **Interrupted work.** The latest local work was preparing and compiling `report/final_report.tex` at about 13:00 Pacific. The resulting PDF carries a draft label. The source and bibliography are substantial, but the draft still has overbroad interpretation, two administrative placeholders, and build warnings. The pre-resume `report/` is backed up in ignored `outputs/report-recovery.hjMHdL/report/`.
- **Work completed on resumption.** The existing LaTeX manuscript has been audited and compiled as [report/final_report.pdf](report/final_report.pdf). The editable files are [final_report.tex](report/final_report.tex) and [references.bib](report/references.bib). Six figures in `report/figures/` are regenerated by [make_figures.py](report/make_figures.py). [RESULTS.md](report/RESULTS.md) maps the figures, tables and numerical claims to their source rows and records their denominators and bootstrap units. Historical report artifacts and all simulation results are intact.
- **Course materials.** Found `CSCI_513_Final_Report_Template.pdf` and `CSCI_513_Final_Report_Rubric.pdf` in `~/Downloads`. The draft follows their section order. Neither specifies a page limit or a disclosure format. The rubric assigns 35 points each to rigor and results, 20 to context and novelty, and 10 to writing.
- **Latest verified results.** All 32 tests pass and all 14 reference files match their original SHA-256 checksums. The paired snapshot DQN advantage over pressure remains 3.1%, with an interval crossing zero. The reduced Bellman correction changes values by up to 33.52 vehicle-s with no coarse-grid action flips. The strict integer platoon prediction matches 21/24 long-road no-background boundaries, and 78/80 observed boundaries are within one second. ADB and the CTM planner agree in 2,382/2,400 matched-count states. Across the 42 regimes, the 5 s clearance slice saves 2.26–4.59 s per arrival with full state, relative to the stopped view. Four regimes select a pressure margin of zero. The full-input student costs 221.46 fewer vehicle-s per case than the stopped-input student. The 98.5% agreement measures training rollouts before the fifth refit, and the reported held-out costs use the final refit.
- **Current work and next task.** The manuscript deliverables are complete locally. The next task is the owner’s course-submission review, including confirming the author line inherited from the draft. A next research experiment, if the project continues, is to vary upstream blockage at matched counts and forecast, then compare ADB and deterministic CTM first-action values on the same states and schedule grid.
- **Open scientific questions.** Whether the position benefit persists under strong spillback and imperfect sensing, whether alternative RL recipes find the mechanism, and how well deterministic planning transfers to stochastic optimal control.
- **Local commands.** From the root, `.venv/bin/python -m pytest -q` checks the implementation and `.venv/bin/python report/make_figures.py` regenerates the figures. Then `cd report && latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build final_report.tex` rebuilds the PDF. [RESULTS.md](report/RESULTS.md) gives the preserved checkpoint re-evaluation commands. [CHANGELOG.md](CHANGELOG.md) records the local completion.
