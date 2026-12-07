# Four-approach arrival-curve study

This directory contains a deterministic, prespecified comparison of four independent
arrival curves with an exact finite-horizon four-approach CTM schedule enumerator.
No DQN was trained and no historical output was modified.

There are 52 cases, including pairwise-symmetric reductions, within-phase
asymmetry, empty partners, different arrival times, and legal green ages. The reduced
rule agrees with CTM on 100.0% of all cases and
100.0% outside the predeclared 1 vehicle-second tie
band. Maximum CTM first-action regret is 0.000 vehicle-s.

`summary.json` records the continuation counterexample, metrics, conventions, runtime,
and limitations. `cases.csv` contains both action costs, signed switch-minus-keep gaps,
regret, first-switch delay, schedule count, and runtime for every state.

Reproduce from the repository root:

```bash
python scripts/four_approach_arrival_study.py --output   outputs/extension/four_approach_arrival
```
