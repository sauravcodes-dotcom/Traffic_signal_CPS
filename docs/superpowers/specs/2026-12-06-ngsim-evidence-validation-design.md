# Stage 2 NGSIM Evidence Validation Design

**Status:** Draft for owner review; implementation is not authorized by this document  
**Date:** 2026-12-06  
**Branch:** `feature/four-approach-ngsim-extension`  
**Starting commit:** `5a19d78`  
**Scope owner:** Saurav Sharma

## 1. Intent

Stage 2 will make the existing Lankershim NGSIM integration scientifically
auditable. It will establish which site facts are documented by primary sources,
which are measured from the supplied trajectory data, which are inferences, and
which remain unresolved. It will then use that evidence to validate the current
intersection mapping, lane treatment, and South-approach density measurements.

This is a validation pass over the completed additive extension. It is not a new
traffic-control study and will not alter the completed two-approach project. A
successful result may be a documented incompatibility between the observations and
the single-lane CTM projection; success does not require making the data agree with
the simulator.

## 2. Current state and motivating gaps

The branch already contains:

- a four-approach, through-only CTM prototype;
- a preprocessing pipeline for Lankershim `Int_ID == 2`;
- a synthetic pipeline fixture and 13 pipeline tests;
- compact measured summaries and observed-demand experiments; and
- a verified 76-test baseline.

The pipeline maps Direction 4/2/3/1 to approaches N/S/E/W, filters to Movement 1,
uses the entry into the intersection zone as a stop-line proxy, and aggregates
through vehicles into 15 m CTM cells. It currently infers lane counts from regular
lane IDs 1--9 that account for at least 5% of included records. The site config
deliberately leaves `through_lanes` empty.

The unresolved issues are material:

- the fact sheet's phrase "complete coverage of three signalized intersections"
  has previously been confused with the four physical `Int_ID` zones;
- the current code does not encode the documented Lankershim lane-ID conventions;
- exact ATSAC timing sheets and RSM cycle records are described in the official
  metadata but are not exposed in the currently available portal attachments;
- the claim of a common 100 s actuated cycle currently rests on a secondary source
  that reports the missing timing sheets, not on primary timing files recovered in
  this repository; and
- 570 of 7,809 nonempty South cell snapshots exceed the configured CTM jam density
  of 0.15 veh/m/lane, including 73 snapshots containing eight or nine vehicles.

## 3. Goals

1. Create one claim-level evidence register for intersection IDs, sections and
   zones, lane IDs, approach lane counts, signal timing, observation coverage, and
   the South density anomaly.
2. Create a machine-readable signal-timing proposal that preserves unknowns and
   distinguishes nominal controller information from observed cycle operation.
3. Validate approach mappings, lane-ID classes, turning-bay exclusion, and any
   configured lane counts against source evidence and raw-data measurements.
4. Explain the South density exceedances numerically at the vehicle, lane, cell,
   and consecutive-snapshot levels without clipping observations or changing the
   CTM fundamental diagram.
5. Add focused tests and documentation while preserving the original model,
   committed result snapshots, and existing experiment behavior.

## 4. Non-goals and anti-goals

Stage 2 will not:

- add turning-demand or shared-lane simulation;
- calibrate saturation flow, jam density, or another fundamental-diagram value;
- change the two-approach environment, controllers, theory, checkpoints, or report;
- implement a four-approach analytical controller or DQN;
- infer cycle-by-cycle phases from vehicle trajectories;
- add SUMO or run broad scenario sweeps;
- treat a secondary transcription as a primary official record;
- silently change approach mappings or lane counts; or
- clip density measurements to make them CTM-admissible.

It would be a failure if the implementation produced a confident-looking site
configuration by filling evidence gaps with ordinary traffic-engineering defaults,
or if it changed existing outputs without explicitly identifying and reviewing the
cause.

## 5. Repository and data constraints

- Work only on `feature/four-approach-ngsim-extension` in the personal fork
  `https://github.com/sauravcodes-dotcom/Traffic_signal_CPS`. The underscore-suffixed
  URL in the approval text is stale; direct Git inspection shows that the
  non-underscore repository contains commits `1693543` and `5a19d78` and is the
  configured `origin`.
- Keep `upstream` fetch-only and never push, merge, force-push, rewrite history, or
  modify `main`.
- Do not modify `outputs/final/`, `REPORT.md`, `REPORT.pdf`, `report/`, checkpoints,
  or the historical class-project snapshot.
- Use the supplied raw CSV only from
  `~/data/ngsim_lankershim/raw/ngsim_lankershim.csv` and the supplied processed
  archive only from `~/data/ngsim_lankershim/lankershim_int2_processed.tgz`.
- Raw data and full processed outputs remain ignored. Only compact aggregates and
  representative diagnostics may be committed under
  `outputs/extension/ngsim_geometry/`, with NGSIM attribution and CC BY-SA 3.0
  handling documented.
- Add no dependency unless the existing Python stack cannot perform a required
  calculation. The expected implementation needs only pandas, NumPy, matplotlib,
  and the standard library already in the project.

## 6. Approaches considered

### 6.1 Evidence-first register plus independent diagnostics -- selected

Treat each important claim as an evidence object, preserve unresolved fields in
configuration, and compute geometry/density diagnostics without changing the
production preprocessing result. This creates a trace from a documented fact or a
raw-data measurement to each conclusion and makes negative findings first-class.

Trade-off: this adds schema and provenance work and may leave `through_lanes` or
phase details unresolved. That is appropriate because the aim is defensibility, not
configuration completeness.

### 6.2 Configuration-first transcription -- rejected

Populate lane counts and a nominal 100 s signal plan, then validate them against the
data. This would produce a more immediately usable model config, but it risks
converting the absence of primary timing material into apparently official values.
It also encourages tuning geometry to eliminate density anomalies.

### 6.3 Broad calibration and model repair -- rejected for this stage

Fit effective lane counts, jam spacing, saturation flow, or turning demand until the
observed queues resemble the simulation. That may be useful in a later study, but it
would mix evidence validation with model calibration and violate the bounded Stage 2
scope.

## 7. Evidence model

### 7.1 Canonical register

`docs/ngsim_evidence_register.md` will be the human-readable canonical register. Each
material claim will receive a stable ID, for example `GEOM-INT-001`,
`LANE-ID-003`, `SIGNAL-CYCLE-001`, or `DENS-S-004`. Each entry will contain:

| Field | Meaning |
|---|---|
| Claim | A narrow statement that can be supported or rejected independently. |
| Category | Intersection, section/zone, lane ID, lane count, timing, coverage, or density. |
| Evidence class | `primary_document`, `raw_dataset_measurement`, `secondary_source`, `inference`, or `unresolved`. |
| Source | Document/dataset title, stable URL or local supplied artifact name, and access date. |
| Locator | Exact PDF page, table, metadata field, query, script output, or CSV columns. |
| Evidence | Concise paraphrase or numerical result. |
| Confidence | `high`, `moderate`, `low`, or `not_established`, with a reason. |
| Uncertainty | What the source cannot establish. |
| Consequence | Which configuration, diagnostic, or prose statement depends on the claim. |

Evidence class and confidence are separate: a precisely measured raw-data property
can have high confidence without becoming an official geometry fact, and a secondary
source can be credible without being promoted to primary evidence.

### 7.2 Source hierarchy and conflict handling

The priority order is:

1. FHWA/US DOT site-specific source documents and ITS JPO metadata;
2. values independently recomputed from the supplied raw trajectory CSV;
3. peer-reviewed or academic secondary sources that identify the site records they
   used;
4. transparent inference from the above; and
5. unresolved.

When sources conflict, the register will retain both claims, state the conflict, and
avoid selecting a model value unless the higher-priority source resolves it. Portal
availability is not evidence that a historically described file never existed.

### 7.3 Evidence tests

The Markdown register itself will remain reviewable prose. A compact checked-in
`data/config/ngsim_evidence_index.json` will provide the machine-readable ID index.
Each index entry will contain only `id`, `evidence_class`, `confidence`, `source`,
`locator`, and `register_anchor`; it will not duplicate the claim discussion. Tests
will verify that every populated timing or documented geometry value has at least
one evidence ID, that every referenced ID exists in this index and has a matching
register anchor, and that unresolved values remain null.

## 8. Signal-timing configuration

### 8.1 File and structure

Create `data/config/lankershim_signal_timing.json` with a versioned schema:

```json
{
  "schema_version": 1,
  "site": "NGSIM Lankershim Boulevard",
  "intersection_id": 2,
  "nominal_controller": {
    "cycle_length_s": {
      "value": 100,
      "status": "secondary_reported",
      "evidence_ids": ["SIGNAL-CYCLE-001"]
    },
    "coordination": {"value": null, "status": "inferred", "evidence_ids": ["SIGNAL-COORD-001"]},
    "actuation": {"value": true, "status": "secondary_reported", "evidence_ids": ["SIGNAL-ACT-001"]},
    "phase_sequence": {"value": null, "status": "unresolved", "evidence_ids": []},
    "green_intervals_s": {"value": null, "status": "unresolved", "evidence_ids": []},
    "yellow_intervals_s": {"value": null, "status": "unresolved", "evidence_ids": []},
    "all_red_intervals_s": {"value": null, "status": "unresolved", "evidence_ids": []},
    "offset_s": {"value": null, "status": "unresolved", "evidence_ids": []}
  },
  "actual_operation": {
    "cycle_records_available": {"value": false, "status": "primary_documented", "evidence_ids": ["SIGNAL-RSM-001"]},
    "rsm_source_available": {"value": false, "status": "primary_documented", "evidence_ids": ["SIGNAL-RSM-002"]},
    "clock_alignment_s": {"value": null, "status": "unresolved", "evidence_ids": []}
  }
}
```

This example records the expected evidence level rather than promoting the secondary
report. The final config will change if the primary-source search recovers stronger
or conflicting evidence. `coordination.value` remains null because a common reported
cycle and offsets suggest coordination but do not independently establish the exact
site operation.

### 8.2 Treatment of the 100 s and actuated claims

The design does not accept the statement "100-second coordinated, actuated cycle"
as primary official evidence merely because it appears in the Stage 2 brief. The
official metadata establishes that an ATSAC signal-timing directory originally
contained timing sheets and RSM reports and explains what the RSM contains. A
secondary dissertation reports common 100 s cycles, actuated control, and video-clock
offsets from those materials. Unless the original timing sheet/RSM is recovered from
an official source, these values will be recorded as `secondary_source`, not as an
officially verified timing plan. No phase splits will be reconstructed from the
nominal cycle.

### 8.3 Schema validation

Validation will enforce:

- numeric values are finite and physically nonnegative where applicable;
- allowed statuses are `primary_documented`, `raw_measured`,
  `secondary_reported`, `inferred`, and `unresolved`;
- `value` must be null for `unresolved`, and may also be null for an inference whose
  direction is documented but whose value is not established;
- any non-null site-specific value has one or more evidence IDs;
- nominal settings and actual cycle-by-cycle observations occupy separate sections;
- intervals are not required to sum to the cycle when actual actuation is unknown;
- no default SignalController values are imported as Lankershim facts.

## 9. Geometry and lane validation

### 9.1 Implementation boundary

Add a small pure module, proposed as `traffic_cps/ngsim_geometry.py`, and a CLI
`scripts/validate_ngsim_geometry.py`. The production functions in
`traffic_cps/ngsim.py` will remain behaviorally unchanged unless a narrowly additive
field is needed to retain vehicle length or vehicle identity for diagnostics. Any
such addition must leave existing CSV columns and numerical outputs unchanged unless
the design is reviewed again.

The validator will accept explicit paths:

```text
python scripts/validate_ngsim_geometry.py \
  --input ~/data/ngsim_lankershim/raw/ngsim_lankershim.csv \
  --config data/config/lankershim_int2.json \
  --processed data/processed/lankershim_int2 \
  --output outputs/extension/ngsim_geometry
```

It will fail clearly if raw or processed data are absent and will never download
data implicitly.

### 9.2 Lane-ID classes

Lane classification will encode site-specific documented semantics separately from
movement classification. The proposed namespace, subject to confirmation against the
primary metadata during implementation, is:

- ordinary numbered lanes 1--10;
- left-turn bay identifiers 11--30;
- right-turn bay identifiers 31--100;
- the documented special mid-block left-turn bay 101;
- 0 as intersection/zone or unclassified; and
- negative or greater-than-101 codes as unknown, never silently regular.

The boundaries derive from the official numbering starts (regular lanes before 11,
left bays beginning at 11, right bays beginning at 31, special bay 101), not from
which codes happen to occur in this sample. They will be recorded with evidence IDs.
If the primary wording does not support the complete intervening ranges, those
ranges will instead be classified unknown and the implementation will stop for
review. `Movement == 1` remains the authoritative current through-movement filter;
lane class is an independent contamination and geometry check. A vehicle with
through movement but a turn-bay lane ID will be reported, not automatically
reclassified or removed from existing outputs.

### 9.3 Documented versus observed lane counts

For each approach the validator will report:

- lane IDs used by included through trips;
- record count, record share, unique trip count, and unique-trip share per lane;
- documented through-lane count, if primary geometry supports one;
- current inferred count and its 5% record-share rule;
- configured count, if present; and
- a pass, conflict, or unresolved result.

Observed lane usage is not itself proof of physical lane count: a rarely used lane
may be real, and a turning bay may temporarily carry a trajectory labeled through.
Therefore Stage 2 will set `through_lanes` in `lankershim_int2.json` only if primary
geometry provides an unambiguous approach-specific count. Otherwise it will retain
the empty configuration and document why.

### 9.4 Direction and intersection validation

The utility will cross-check:

- official `Int_ID` ordering and `Section_ID` meanings;
- raw-data combinations of intersection, section, direction, and movement;
- Direction-to-approach naming (approach means the side vehicles come from);
- the identity of physical intersection 2 from site maps/timing-sheet index; and
- the distinction between four physical intersection IDs and complete video coverage
  of three signalized intersections.

It will not infer a separate traffic signal solely from the presence of an ID. The
claim will be accepted only when the official metadata/map supports the physical
intersection interpretation.

## 10. South density anomaly diagnostic

### 10.1 Reproduction before explanation

The validator will first reproduce the current cell calculation exactly:

```text
cell = n_cells - 1 - floor(distance_to_zone_entry / dx)
density = vehicles / (dx * lanes_used)
```

It will assert or report the known counts (7,809 nonempty South snapshots, 570 above
0.15 veh/m/lane, 497 with seven vehicles, 64 with eight, and 9 with nine) against the
supplied processed archive. A mismatch stops interpretation and records pipeline,
config, and input checksums.

### 10.2 Vehicle persistence

For each violating `(time, approach, cell)` snapshot, reconstruct the set of trip
keys. Group consecutive one-second violations into runs and report:

- run start/end, duration, cell, maximum occupancy, and maximum density;
- intersection and Jaccard overlap of trip sets at adjacent snapshots;
- number of vehicles persisting from the preceding/following snapshot; and
- whether a violation is a stable standing queue or a one-frame boundary event.

Trip keys, rather than reusable `Vehicle_ID` alone, will identify vehicles.
Committed outputs will contain overlap counts and deterministic run-local ordinals,
not raw vehicle or trip identifiers.

### 10.3 Lane composition and turning contamination

For every violating snapshot, count vehicles by lane ID and lane class. Report how
many physical lanes contribute to the aggregate cell, the maximum within-lane count,
and any records in documented turning-bay or unknown lanes. Repeat the density count
as labeled-through vehicles restricted to documented regular lanes as a sensitivity
diagnostic only. The original measurement remains present and unchanged.

This directly distinguishes a multilane aggregate with a questionable divisor from
an impossible single-lane occupancy.

### 10.4 Cell-boundary and stop-line-proxy sensitivity

The current longitudinal coordinate is Euclidean distance to each vehicle's own first
record inside the intersection zone. The diagnostic will quantify:

- each violating vehicle's distance to the nearest 15 m cell boundary;
- occupancy under a half-cell shifted grid, which tests dependence on arbitrary cell
  phase;
- occupancy under small shifts matching documented coordinate uncertainty, if that
  uncertainty is available from a primary source; and
- sensitivity to a common approach-level zone-entry reference versus per-vehicle
  zone-entry points, where the raw geometry supports computing it.

These are sensitivity analyses, not replacements for surveyed stop-line geometry.
No shifted grid will be chosen because it reduces violations.

### 10.5 Empirical spacing

Within each lane and violating snapshot, sort vehicles longitudinally and calculate
front-center spacing. If raw vehicle length is available, also calculate an
approximate net gap and an occupancy-based density proxy. Summaries will be stratified
by queued status and vehicle class and will include sample size and robust quantiles.

Any derived empirical jam-spacing proxy will be labeled descriptive. It will not
replace the CTM's `rho_jam = 0.15` and will not be presented as a calibrated
fundamental-diagram parameter because zone-entry projection, lane changes, trajectory
noise, and vehicle dimensions can all affect it.

The geometry module will read the extra raw fields needed for this diagnostic
(`v_length`, `v_class`, and trip identity) through a diagnostic-only loader. It will
not expand or alter the production CSV schema in `traffic_cps/ngsim.py`.

### 10.6 Interpretation rule

The final diagnosis will assign evidence to one or more mechanisms without forcing a
single cause:

- stable same-vehicle queue;
- aggregation across multiple lanes;
- turning-bay/unknown-lane contamination;
- cell-boundary sensitivity;
- inconsistent lane divisor;
- stop-line/zone projection error;
- empirical close spacing; or
- unresolved measurement artifact.

If observed snapshots remain above the CTM jam density after supported lane and
geometry checks, the recommended representation will be to retain raw vehicle counts
and lane-resolved occupancy as observations and mark those snapshots inadmissible for
direct CTM-state initialization. The recommendation will not be clipping or parameter
tuning.

## 11. Diagnostic outputs

Commit only compact, reviewable outputs under
`outputs/extension/ngsim_geometry/`:

| File | Content |
|---|---|
| `summary.json` | Input/config hashes, reproduction counts, key conclusions, and evidence IDs. |
| `lane_usage.csv` | Approach/lane class, records, unique trips, shares, and geometry status. |
| `density_by_cell.csv` | Nonempty and violating snapshot counts, count histogram, and maxima by cell. |
| `density_violation_runs.csv` | Consecutive-run summaries and adjacent trip-set persistence. |
| `density_lane_composition.csv` | Compact aggregation by cell/occupancy/lane composition and contamination class. |
| `representative_snapshots.csv` | A prespecified small set of traceable examples, not cherry-picked screenshots. |
| `spacing_summary.csv` | Lane/queued/class sample sizes and spacing quantiles. |
| `README.md` | Command, interpretation, limitations, attribution, and license notice. |

Representative examples will be selected by deterministic rules before examining
their narrative value: first occurrence at each occupancy 7/8/9, maximum occupancy,
longest violation run, highest turn-bay contribution, and strongest boundary
sensitivity. Duplicate selections collapse to one row group.

No full trajectory rows, full processed tables, source PDFs, or raw vehicle histories
will be committed.

## 12. Tests

Add focused tests, expected primarily in `tests/test_ngsim_geometry.py`:

1. Lane-ID classification covers ordinary, left-bay, right-bay, special 101, zero,
   and unknown codes using source-backed boundaries.
2. Geometry validation distinguishes documented, observed, inferred, configured, and
   unresolved counts and rejects silent mismatches.
3. Through-movement filtering and lane class are independent; a labeled-through
   vehicle in a bay is reported as contamination.
4. Signal schema accepts explicit unknowns and rejects populated values without
   evidence references, invalid statuses, or invalid numeric types.
5. Evidence references in machine-readable configs resolve to register IDs.
6. Synthetic density fixtures recover known violating cells, persistent trip-set
   overlap, multilane composition, turning contamination, and boundary sensitivity.
7. Existing synthetic NGSIM pipeline outputs remain numerically unchanged.
8. CLI tests use temporary directories and synthetic data; real data are never a
   unit-test dependency.

## 13. Documentation changes

Update only the bounded extension documentation:

- `data/README.md`: replace stale unresolved lane-semantics language with the verified
  convention, source status, timing limitations, diagnostic command, and CC BY-SA
  note.
- `docs/data_experimental_setup.md`: correct the four-ID/three-coverage distinction,
  state timing evidence levels, and summarize the density finding without implying
  calibration.
- `docs/ngsim_evidence_register.md`: add the complete register.
- `CODEX_HANDOFF.md`: make it the detailed extension handoff with exact commands,
  outputs, and unresolved primary-source requests.
- `HANDOFF.md`: add only a concise pointer/status update for the broader project.
- `CHANGELOG.md`: list source, code, test, output, and documentation changes.

Historical report files and original experiment narratives remain untouched.

## 14. Verification and reproducibility

Implementation is complete only after executing and recording:

1. focused geometry/timing tests;
2. the complete test suite, preserving at least the 76 existing tests;
3. all `outputs/final/` SHA-256 checks from `SHA256SUMS.txt`;
4. the real NGSIM pipeline in a temporary or ignored output directory using the
   supplied raw CSV, with key outputs compared to the supplied processed archive;
5. the synthetic pipeline and its committed example regression;
6. the existing default four-approach experiment in a temporary output directory,
   compared to committed CSV results;
7. the existing observed-demand four-approach experiment using the unchanged demand
   table, compared to committed CSV results;
8. `git diff --check`, a complete diff inspection, and checks that raw/full processed
   data remain ignored and untracked; and
9. a credential and accidental-large-file review before any push.

Exact byte equality will be required for deterministic CSV/JSON outputs where the
same environment and serialization are used. Otherwise comparisons will use declared
numeric tolerances and explain metadata-only differences. Existing tracked outputs
will not be overwritten during verification.

## 15. Commit and push strategy

After this design is approved, implementation will use small additive commits, for
example:

1. evidence register and timing schema/config;
2. geometry validator and tests;
3. density diagnostics and compact outputs;
4. documentation, handoff, and verification record.

The exact split may change to keep tests with the code they verify. Existing commits
will not be amended. Push only the feature branch to the verified personal `origin`
after all checks pass; never push to `upstream` or `main`.

## 16. Builder decisions and stop conditions

The implementer may choose function names, internal dataclasses, table formatting,
and plot styling provided the schemas and scientific distinctions above remain
intact. The implementer must stop and return for review if:

- primary geometry contradicts the current Direction-to-approach mapping;
- a supported lane-count change would alter existing demand or density outputs;
- recovered primary timing materials would justify phase values outside this design;
- reproducing the supplied anomaly counts fails after checksum/config confirmation;
- a new dependency or modification to original project code becomes necessary; or
- compact derived-output licensing cannot be satisfied by attribution and share-alike
  documentation.

## 17. Acceptance criteria

Stage 2 is accepted when a reviewer can trace every material geometry/timing claim to
a source or explicit unknown; rerun the diagnostic from the supplied local data;
see which South cells, times, vehicles, and lane compositions cause the exceedances;
understand what the evidence does and does not establish; and confirm that the
original model, outputs, and experiments remain unchanged and reproducible.
