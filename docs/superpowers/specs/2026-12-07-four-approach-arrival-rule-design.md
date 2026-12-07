# Four-Approach Arrival-Curve Switching Design

**Status:** Approved formulation; implementation authorized by owner
**Date:** 2026-12-07
**Branch:** `feature/four-approach-ngsim-extension`

## Intent

Generalize the two-approach arrival-curve delay-balance (ADB) method to the
independent N/S/E/W CTM without changing the historical two-approach implementation.
The extension must preserve four queues, simultaneous service of the two approaches
in the active phase group, independent saturation constraints, legal signal timing,
and total four-approach vehicle-time.

## Mathematical model

Let `G_0={N,S}` and `G_1={E,W}`. For approach `i`, `a_i[k]` is the mass reaching its
point queue in step `k`, constructed with the existing free-flow arrival projection.
For a legal served-group schedule `p[k]` in `{0,1,clearance}`,

```text
b_i[k]   = q_i[k] + a_i[k]
d_i[k]   = 1{i in G_p[k]} min(b_i[k], mu dt)
q_i[k+1] = b_i[k] - d_i[k]
J(p)     = dt sum_k sum_i q_i[k+1].
```

Each approach has its own `mu`; unused capacity is never transferred to its opposing
approach. The post-service queue convention matches `arrival_rule.plan_costs`, so the
symmetric exhaustive special case is directly comparable with the historical ADB.

For every legal first-switch delay `c`, define `P_c` as the legal schedules whose
first clearance starts after `c` served steps and

```text
V(c) = min_{p in P_c} J(p).
```

The reduced first-action gap is

```text
Delta_AC = V(0) - min_{c>=1} V(c),
```

where negative favors switching now. Legal schedules obey the existing minimum and
maximum greens and yellow/all-red clearance exactly.

## Continuation-policy question

Three constructions were considered:

1. **Four independent queues with optimized legal continuation — selected.** Enumerate
   the finite legal phase schedules over the stated horizon, simulate the four point
   queues vectorially, and minimize separately for each first-switch time. This keeps
   the reduced physical representation independent of the full CTM while avoiding an
   unsupported continuation assumption.
2. **Generalized exhaustive continuation — retained as a diagnostic.** End a phase
   only when both served queues are empty and the other group has work, or at maximum
   green. This reduces exactly to twice the historical two-approach ADB cost under
   pairwise symmetry, but is not assumed optimal. Parallel service creates a structural
   counterexample: a group with one active queue has service rate `mu`, while the other
   can have rate `2 mu`, so an early switch may improve total departures despite lost
   time.
3. **Aggregate or critical-lane curves — rejected as the primary rule.** A `2 mu`
   aggregate silently transfers unused capacity; a max/critical curve discards part of
   the total vehicle-time objective. Either may be reported only as a diagnostic.

The implementation will report whether exhaustive and optimized reduced continuations
agree on the evaluation panel and preserve any counterexample rather than forcing a
positive result.

## Full-CTM numerical reference

An independent four-approach schedule enumerator will use the same legal schedule set,
initial density, source queues, signal clock, deterministic arrival forecast, horizon,
CTM flux order, and pre-step occupancy cost as `FourApproachIntersection.step`. It will
return optimized keep-first and switch-first costs. This is an exact deterministic
finite-horizon reference for the enumerated one-second signal clock, not a stochastic
optimal value function.

Arrival-curve and CTM gap signs/actions are comparable. Their magnitudes are reported
with the cost-convention caveat: the reduced cost omits on-road travel occupancy common
to its point-queue projection and uses the historical post-service queue convention.

## Evaluation

A compact prespecified panel will include:

- pairwise-symmetric states that reduce to the two-approach construction;
- asymmetric mass and arrival timing within a phase;
- one empty approach opposite a congested partner;
- free-flow platoons at several travel times;
- legal ages near minimum and maximum green; and
- near-boundary states selected by a fixed parameter grid, not by fitting the rule.

For each state record both first-action costs and gaps, actions with a declared tie
tolerance, CTM regret of the reduced action, exhaustive-versus-optimized continuation,
best first-switch delay, schedule counts, and wall-clock runtime. The experiment remains
small and deterministic; it will not train a DQN.

## Engineering boundary

- New module: `traffic_cps/four_approach_arrival_rule.py`.
- New focused tests and a reproducible experiment under `scripts/`.
- New results only under `outputs/extension/four_approach_arrival/`.
- Reuse the existing arrival projection and legal schedule generator without changing
  `arrival_rule.py`, the original CTM, checkpoints, or historical outputs.
- Validate exact symmetric exhaustive reduction, per-approach capacity, legal actions,
  vectorized CTM parity with direct environment rollouts, and deterministic results.

## Limitations and stop rule

The arrival projection remains free-flow/point-queue and can fail under spillback or
schedule-dependent admission. Finite-horizon terminal effects remain. If optimized
reduced continuation still disagrees with CTM, report the mechanism and regret rather
than adding fitted penalties or tuning the panel. Completion requires a defensible
comparison, not universal action agreement.
