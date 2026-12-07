# NGSIM Lankershim geometry diagnostic

These compact tables were generated from the locally supplied FHWA NGSIM Lankershim
trajectory CSV. The raw CSV and full processed tables are not committed.

## Result

The existing pipeline result is reproduced before sensitivity analysis. It contains
7,809 nonempty South cell snapshots and
570 values above 0.15 veh/m/lane using the current
3-lane divisor. The published lane map supports
4 ordinary northbound lanes. With that divisor the
maximum observed occupancy has density 0.150000
veh/m/lane and 0 snapshots exceed 0.15.
The raster does not establish lane 4's full longitudinal availability, so this is a
sensitivity result rather than a production geometry correction.

No observation was clipped and the CTM jam density was not changed. The historical
pipeline outputs remain unchanged. See `docs/ngsim_evidence_register.md` for claim
provenance and uncertainty.

## Reproduce

```bash
python scripts/validate_ngsim_geometry.py \
  --input ~/data/ngsim_lankershim/raw/ngsim_lankershim.csv \
  --config data/config/lankershim_int2.json \
  --processed data/processed/lankershim_int2 \
  --output outputs/extension/ngsim_geometry
```

The supplied reduced-column CSV omits vehicle length and class. `spacing_summary.csv`
therefore reports front-center longitudinal spacing only, not net bumper gaps.

## License and attribution

Source: U.S. Department of Transportation Federal Highway Administration (2016),
*Next Generation Simulation (NGSIM) Vehicle Trajectories and Supporting Data*, ITS
DataHub dataset `8ect-6jqj`, DOI 10.21949/1504477. Accessed 2026-12-06. The portal
lists CC BY-SA 3.0; these derived tables are distributed under the same terms.
