# Test-flood analysis plan (written 5 Dec 2026, before the test run)

The detector and thresholds are unchanged (git tag thresholds-locked, data/thresholds.json).
This file only fixes how test results are reported.

Primary result: all alarms, scored with metrics.py as on development floods. The H3 verdict uses
the primary result only.

Sensitivity (likely archive gaps): in each test flood, take every live-feed silence longer than
30 min (the SILENT floor), dated by the gauge's last reading. Chain silence start times in time
order: a start joins a cluster if it is within 15 min of the previous start. A cluster of 5 or
more gauges is a shared ingest gap (the census rule; NOAA NCEI had data during 340 of 349 such
Ida silences, Hour 105). Alarms from silence-based methods (detector SILENT, PLAIN_FLAG,
SILENCE_ONLY) whose silence began in a shared ingest gap are removed, for every method alike,
and precision, recall, F1, false alarms per 100 calm gauge-days and the flood bootstrap are
reported again. FROZEN, IMPLAUSIBLE, RANGE_CHECK and the failure episodes are not changed.