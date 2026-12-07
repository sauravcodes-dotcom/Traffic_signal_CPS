# NGSIM Lankershim Evidence Register

**Scope:** Intersection 2 geometry, lane interpretation, signal timing, observation
coverage, and the South-approach density diagnostic  
**Dataset:** FHWA/ITS JPO NGSIM Vehicle Trajectories and Supporting Data,
dataset `8ect-6jqj`  
**Access date for portal metadata:** 2026-12-06  
**Machine-readable index:** `data/config/ngsim_evidence_index.json`

## Evidence classes

| Class | Meaning |
|---|---|
| `primary_document` | Site-specific FHWA, US DOT, or ITS JPO documentation or metadata. |
| `raw_dataset_measurement` | A value independently recomputed from the supplied trajectory or processed data. |
| `secondary_source` | A paper, thesis, or report outside the original data package that describes or used the site records. |
| `inference` | A transparent conclusion combining documented or measured evidence. |
| `unresolved` | The available evidence does not establish the claim. |

Confidence describes the strength of the stated claim, not the prestige of a source.
A raw-data count can have high confidence while remaining a measurement rather than an
official geometry fact.

## Source inventory

| Source | Role and availability |
|---|---|
| [ITS JPO dataset metadata API](https://data.transportation.gov/api/views/8ect-6jqj) | Official live metadata, column dictionary, attachment inventory, license, and attribution. |
| [Lankershim Blvd Metadata Documentation](https://data.transportation.gov/api/views/8ect-6jqj/files/38de7132-edbb-44ea-b9c5-c53b33317ee5) | Official 17-page site metadata. Available through the portal attachment API. |
| [FHWA-HRT-07-029 Lankershim Boulevard Dataset](https://www.fhwa.dot.gov/publications/research/operations/07029/) | Official fact sheet describing collection and complete camera coverage. |
| FHWA-HEP-21-008, *Evaluation of Methods for Modeling Vehicle Activity at Signalized Intersections for Air Quality Hot-Spot Analyses* | Official 2020 final report. Pages 3-6 identify Intersection 2, reproduce the NGSIM lane map, and summarize coverage and red fractions. |
| [Dongyan Su (2014), *Modeling, Estimation and Control of Traffic*](https://escholarship.org/uc/item/9570v0wj) | Secondary source that reports values read from the original timing sheets and RSM files. |
| Supplied raw CSV | 1,607,319 Lankershim rows; SHA-256 `60bbe7625c969b79ca64e2092e56026ca54ca7b58633f9e92163a8b6f9e38b25`. Not committed. |
| Supplied processed archive | Pipeline outputs; SHA-256 `cf0e1a31d264d910ec5a5c42efc4616fd316ca3995650e24159dca5170f0d69e`. Not committed. |

The official metadata says the original data package included CAD, GIS, ten signal
timing text files, ten intersection images, and ten timing-sheet PDFs. The current
portal attachment inventory exposes the Lankershim metadata PDF, aerial imagery, and
processed video, but not the site CAD/GIS or signal-timing directory. Absence from the
current attachment list does not imply those files never existed.

## Intersection and section geometry

### GEOM-INT-001

| Field | Entry |
|---|---|
| Claim | `Int_ID` identifies four intersection zones, numbered 1 at the southernmost to 4 at the northernmost; 0 means the record is outside an intersection zone. |
| Category | Intersection/zone |
| Evidence class | `primary_document` |
| Source and locator | Lankershim metadata PDF, page 16, `Int_ID` attribute. |
| Supporting evidence | The attribute definition explicitly gives IDs 1-4 and their south-to-north order. |
| Confidence | High. The site-specific data dictionary is explicit. |
| Remaining uncertainty | `Int_ID` marks an immediate intersection vicinity, not a surveyed stop line or controller location. |
| Consequence | The preprocessing interpretation of `Int_ID == 2` is supported. Zone entry remains a stop-line proxy. |

### GEOM-SEC-001

| Field | Entry |
|---|---|
| Claim | `Section_ID` divides Lankershim Boulevard into five sections: south of Intersection 1, between each adjacent pair, and north of Intersection 4. |
| Category | Section/zone |
| Evidence class | `primary_document` |
| Source and locator | Lankershim metadata PDF, page 16, `Section_ID` attribute. |
| Supporting evidence | The definition enumerates the five section locations and states that 0 denotes an intersection vicinity. |
| Confidence | High. |
| Remaining uncertainty | Section boundaries are categorical labels; exact surveyed boundary coordinates require GIS/CAD. |
| Consequence | Section IDs can check approach-run continuity but cannot supply exact stop-line geometry. |

### GEOM-COVER-001

| Field | Entry |
|---|---|
| Claim | The phrase “complete coverage of three signalized intersections” describes camera coverage, not the number of physical `Int_ID` zones. |
| Category | Observation coverage |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HRT-07-029, Description; Lankershim metadata PDF, page 1. |
| Supporting evidence | Both sources use the phrase in their description of the approximately 500 m camera study area. The same official metadata separately defines four intersection IDs. |
| Confidence | High. The two statements concern different concepts and are not contradictory. |
| Remaining uncertainty | Coverage completeness at each edge must still be assessed from observed trajectories. |
| Consequence | The project will describe four physical intersection zones and complete camera coverage of three signals. |

### GEOM-INT2-001

| Field | Entry |
|---|---|
| Claim | NGSIM Intersection 2 is Lankershim Boulevard at Universal Hollywood Drive/Campo De Cahuenga Way. |
| Category | Intersection identity |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HEP-21-008, page 3 and Figure 1; Lankershim metadata PDF, timing-sheet inventory for `int088.pdf`. |
| Supporting evidence | The FHWA report names Intersection 2 directly. The timing inventory identifies ATSAC intersection 88 at the same streets. |
| Confidence | High. |
| Remaining uncertainty | The mapping establishes site identity, not precise lane-center or stop-line coordinates. |
| Consequence | Intersection 2 remains the site for the four-approach comparison. |

### GEOM-LANES-N-001

| Field | Entry |
|---|---|
| Claim | The North approach to Intersection 2 has three ordinary southbound through lanes in the published NGSIM lane map. |
| Category | Lane count |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HEP-21-008, page 5, Figure 3, adapted from the NGSIM Data Analysis Summary Report. |
| Supporting evidence | The approach is labeled with ordinary lanes 1-3; special bay numbers are shown separately. Raw through-trip records use lanes 1-3, plus rare lane 31 records. |
| Confidence | Moderate. The official raster map is explicit but lower resolution than the missing CAD source. |
| Remaining uncertainty | Exact taper and lane-use restrictions require CAD or intersection imagery. |
| Consequence | The current inferred count of three agrees with documented geometry. |

### GEOM-LANES-S-001

| Field | Entry |
|---|---|
| Claim | The South approach to Intersection 2 has four ordinary northbound through lanes in the published NGSIM lane map. |
| Category | Lane count |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HEP-21-008, page 5, Figure 3, adapted from the NGSIM Data Analysis Summary Report. |
| Supporting evidence | The northbound approach south of Intersection 2 is labeled with ordinary lanes 1-4. Raw included through trips also contain lane 4, though it carries fewer than 5% of records. |
| Confidence | Moderate. The map and raw lane use agree; the original CAD is unavailable. |
| Remaining uncertainty | The distance over which lane 4 is continuously available is not established by the raster map. |
| Consequence | The current 5% record-share inference of three lanes conflicts with the documented physical count. Stage 2 reports the conflict without silently changing historical demand outputs. |

## Lane and direction codes

### LANE-ID-001

| Field | Entry |
|---|---|
| Claim | Ordinary lanes are numbered from the left; left-turn bays begin at 11, right-turn bays begin at 31, and the special mid-block left-turn bay between Intersections 3 and 4 is 101. |
| Category | Lane ID |
| Evidence class | `primary_document` |
| Source and locator | Lankershim metadata PDF, page 15, `Lane_ID` attribute. |
| Supporting evidence | The site-specific attribute definition states each numbering rule explicitly. |
| Confidence | High for the documented starting values and special code. |
| Remaining uncertainty | The metadata does not enumerate every theoretically possible code. The validator treats 1-10 as ordinary, 11-30 as left bays, 31-100 as right bays, and 101 as the special bay, and reports all other values as unknown. |
| Consequence | Turning-bay codes are excluded from documented through-lane counts and reported separately when a Movement 1 trajectory uses them. |

### DIR-CODE-001

| Field | Entry |
|---|---|
| Claim | Direction codes are 1 eastbound, 2 northbound, 3 westbound, and 4 southbound. Approach names refer to the side a vehicle comes from. |
| Category | Direction mapping |
| Evidence class | `primary_document` for codes; `inference` for project approach naming. |
| Source and locator | Lankershim metadata PDF, page 16, `Direction` attribute; `data/config/lankershim_int2.json`. |
| Supporting evidence | A southbound vehicle comes from the North approach, northbound from South, westbound from East, and eastbound from West. |
| Confidence | High. |
| Remaining uncertainty | None for the code mapping. Approach naming is a project convention and is documented as such. |
| Consequence | The current Direction-to-approach mapping is retained. |

## Signal timing

### SIGNAL-PACKAGE-001

| Field | Entry |
|---|---|
| Claim | The original Lankershim package contained ten signal-timing text files, ten intersection images, and ten timing-sheet PDFs. |
| Category | Signal timing source |
| Evidence class | `primary_document` |
| Source and locator | Lankershim metadata PDF, page 4, Native Data Set Environment. |
| Supporting evidence | Signal Timing is one of eight listed datasets, with file counts and formats. |
| Confidence | High. |
| Remaining uncertainty | The current portal does not expose the full historical package. |
| Consequence | Exact timing values are treated as recoverable missing primary evidence, not invented. |

### SIGNAL-RSM-001

| Field | Entry |
|---|---|
| Claim | ATSAC timing sheets provide controller settings; RSM reports provide cycle-by-cycle green split breaks and do not report pedestrian calls. Intersection 2 corresponds to `int088.pdf` and `RSM088-061605`. |
| Category | Signal timing source |
| Evidence class | `primary_document` |
| Source and locator | Lankershim metadata PDF, pages 10-12, Signal Timing. |
| Supporting evidence | The metadata describes the files and names both Intersection 88 artifacts for Lankershim at Universal Hollywood/Campo De Cahuenga. |
| Confidence | High for file purpose and names. |
| Remaining uncertainty | The files themselves are unavailable, so their numeric contents cannot be independently transcribed. |
| Consequence | Phase order, green, yellow, all-red, coordination offset, and actual per-cycle splits remain unknown in the proposed config. |

### SIGNAL-PORTAL-001

| Field | Entry |
|---|---|
| Claim | The current ITS JPO attachment inventory does not expose the Lankershim signal timing, CAD, or GIS package. |
| Category | Source availability |
| Evidence class | `primary_document` |
| Source and locator | Dataset `8ect-6jqj` metadata API, `metadata.attachments`, accessed 2026-12-06. |
| Supporting evidence | The attachment list includes the Lankershim metadata PDF, aerial archive, and processed video but no `int088.pdf`, RSM file, CAD, or GIS archive. |
| Confidence | High for current portal availability. |
| Remaining uncertainty | Files may be recoverable from an archive or directly from FHWA/ITS JPO. |
| Consequence | `cycle_records_available` and `rsm_source_available` are false for this project snapshot. |

### SIGNAL-CYCLE-001

| Field | Entry |
|---|---|
| Claim | All four signals used a 100 s cycle during the studied period. |
| Category | Signal timing |
| Evidence class | `secondary_source` |
| Source and locator | Su (2014), Chapter 3, page 42. |
| Supporting evidence | The dissertation states that the four intersections had a 100 s cycle and used 100 s aggregation. It reports using the original timing sheets and RSM records. |
| Confidence | Moderate. The source is specific and traceable but the primary timing files are unavailable for confirmation. |
| Remaining uncertainty | Nominal plan, cycle-by-cycle deviations, and controller coordination settings are not independently verified. |
| Consequence | The timing config records 100 s as `secondary_reported`, not `primary_documented`. |

### SIGNAL-ACT-001

| Field | Entry |
|---|---|
| Claim | The four signals operated under actuated control, with cycle-specific green durations recorded in the RSM reports. |
| Category | Signal timing |
| Evidence class | `secondary_source` |
| Source and locator | Su (2014), Chapter 3, pages 36 and 41. |
| Supporting evidence | The dissertation states that the timing sheets identified actuated control and that RSM reports recorded green duration and cycle boundaries. |
| Confidence | Moderate. |
| Remaining uncertainty | Actuation mode and detector logic cannot be independently verified without `int088.pdf`. |
| Consequence | `actuation=true` is retained with secondary status; actual intervals remain unknown. |

### SIGNAL-COORD-001

| Field | Entry |
|---|---|
| Claim | Coordination is plausible but not established by the currently available primary evidence. |
| Category | Signal timing |
| Evidence class | `inference` |
| Source and locator | Inference from SIGNAL-CYCLE-001 and SIGNAL-CLOCK-001. |
| Supporting evidence | A common cycle and intersection-specific clock relations are consistent with a coordinated system, but neither proves the controller coordination plan. |
| Confidence | Low. |
| Remaining uncertainty | Requires the ATSAC timing sheet or another primary controller record. |
| Consequence | The timing configuration leaves coordination value and coordination offset null. |

### SIGNAL-CLOCK-001

| Field | Entry |
|---|---|
| Claim | At Intersection 2, the signal clock was approximately 28 s ahead of the video/trajectory clock. |
| Category | Clock alignment |
| Evidence class | `secondary_source` |
| Source and locator | Su (2014), Chapter 3, page 36. |
| Supporting evidence | The dissertation reports approximate differences of -3, +28, +17, and +30 s for Intersections 1-4. |
| Confidence | Moderate. |
| Remaining uncertainty | The value has not been rechecked against the unavailable RSM and video. It is not a coordination offset. |
| Consequence | The timing config records +28 s separately as `signal_clock_minus_video_clock_s`. |

### SIGNAL-RED-001

| Field | Entry |
|---|---|
| Claim | FHWA reports Intersection 2 red fractions of 48% for southbound through, 64% for northbound through, and 75% for southbound left-turn traffic. |
| Category | Observed signal operation |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HEP-21-008, pages 5-6. |
| Supporting evidence | The report publishes all three aggregate fractions and notes long queues in the two southbound left-turn lanes. |
| Confidence | High for the published aggregate values. |
| Remaining uncertainty | The fractions do not recover phase order or cycle-by-cycle intervals. |
| Consequence | Values are recorded only as observed aggregate operation, never expanded into a fabricated phase plan. |

## Observation coverage and raw data

### DATA-COVER-001

| Field | Entry |
|---|---|
| Claim | Cross-street trajectory coverage near Intersections 2 and 3 is limited to approximately 100 ft from the intersection centers. |
| Category | Observation coverage |
| Evidence class | `primary_document` |
| Source and locator | FHWA-HEP-21-008, page 4, Section 2.1. |
| Supporting evidence | The report explicitly contrasts arterial-focused tracking with limited Universal Hollywood Drive coverage. |
| Confidence | High. |
| Remaining uncertainty | The exact usable length varies by trajectory and direction. |
| Consequence | East/West upstream demand remains censored; discharge is a lower-bound demand proxy. |

### DATA-RAW-001

| Field | Entry |
|---|---|
| Claim | The supplied Lankershim CSV contains 1,607,319 rows and matches the recorded SHA-256 checksum. |
| Category | Raw data provenance |
| Evidence class | `raw_dataset_measurement` |
| Source and locator | Supplied CSV; all rows and header. |
| Supporting evidence | Independent row/checksum audit; the official portal metadata also reports 1,607,319 Lankershim rows. |
| Confidence | High. |
| Remaining uncertainty | The supplied reduced-column export omits vehicle length/class and cannot support net bumper-gap estimates. |
| Consequence | Stage 2 uses front-center longitudinal spacing only and labels that limitation. |

### DATA-LANE-S-001

| Field | Entry |
|---|---|
| Claim | Included South through trips use ordinary lane 4 even though lane 4 accounts for less than the current 5% record-share inference threshold. |
| Category | Observed lane use |
| Evidence class | `raw_dataset_measurement` |
| Source and locator | `outputs/extension/ngsim_geometry/lane_usage.csv`, approach S. |
| Supporting evidence | The diagnostic reports lane-level record and unique-trip counts from the exact approach records used for cells. |
| Confidence | High for observed use. |
| Remaining uncertainty | Sparse use does not establish the full longitudinal availability of lane 4. The official map supplies the physical-count evidence. |
| Consequence | Record share is not a defensible physical lane-count estimator for this approach. |

## South density anomaly

### DENS-S-001

| Field | Entry |
|---|---|
| Claim | The supplied processed result has 7,809 nonempty South cell snapshots; 570 exceed 0.15 veh/m/lane under the current three-lane divisor. Occupancy counts include 497 snapshots with seven vehicles, 64 with eight, and 9 with nine. |
| Category | Density measurement |
| Evidence class | `raw_dataset_measurement` |
| Source and locator | `outputs/extension/ngsim_geometry/summary.json` and `density_by_cell.csv`. |
| Supporting evidence | The Stage 2 utility reproduces the existing `cells.csv` exactly before running sensitivities. |
| Confidence | High. |
| Remaining uncertainty | Density is a transformed observation and depends on the physical lane divisor and zone-entry projection. |
| Consequence | No values are clipped. The diagnostic traces cells, runs, lane composition, and boundary sensitivity. |

### DENS-S-MECH-001

| Field | Entry |
|---|---|
| Claim | The current three-lane record-share divisor is sufficient to create the above-jam classification relative to the map-supported four-lane sensitivity; the available evidence does not establish that four lanes are continuously usable over every measured cell. |
| Category | Density interpretation |
| Evidence class | `inference` |
| Source and locator | Stage 2 diagnostic summary, lane usage, and FHWA Figure 3. |
| Supporting evidence | Seven vehicles exceed 0.15 in a 15 m cell when divided by three lanes (0.1556), while the maximum observed nine vehicles equals, but does not exceed, 0.15 when divided by four lanes. Lane 4 is present in the raw through records but falls below the 5% inference threshold. Restricting to regular-lane records removes only one flag (570 to 569), and a common median zone-entry reference leaves 557 flags, so neither turn-bay contamination nor per-vehicle entry variation explains the pattern. |
| Confidence | Moderate for the divisor mechanism, not for a production geometry correction. The arithmetic and lane evidence are direct; exact lane continuity and the stop-line proxy remain imperfect. |
| Remaining uncertainty | Cell-boundary phase, per-vehicle zone-entry references, and trajectory accuracy affect which vehicles share a cell. Turning-bay contamination and persistence are reported separately. |
| Consequence | Historical outputs remain unchanged. Future observational density conversion should use an explicitly documented physical lane count; direct CTM initialization should retain lane-resolved counts and flag unresolved geometry rather than clip densities. |

## Unresolved source requests

The following primary files would materially improve the configuration:

1. `int088.pdf`, the ATSAC timing sheet for Lankershim at Universal
   Hollywood/Campo De Cahuenga;
2. `RSM088-061605`, the cycle-by-cycle split monitor report;
3. `int088.jpg` and `signal-locations.jpg`, for phase/detector interpretation; and
4. the original CAD/GIS package, for lane-center, taper, and stop-line geometry.

Until those files are recovered, exact phase order, green/yellow/all-red durations,
coordination offset, detector logic, and cycle-by-cycle operation remain unresolved.
