# Test-flood analysis plan (written 5 Dec 2026, before the test run)

The detector and thresholds are unchanged (thresholds-locked, data/thresholds.json).
This file only adds how results are reported.

Sensitivity: SILENT alarms whose silence began in a shared ingest gap (≥ 5 gauges in the same
flood whose live gaps began within 15 minutes) are also reported separately, as likely archive
gaps (validated against NOAA NCEI for Ida, Hour 105). The primary result counts all alarms.