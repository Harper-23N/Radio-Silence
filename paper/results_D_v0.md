# Results D: Detector on held-out floods (v0)

**K4 was contradicted.** The locked detector did not beat the simple baselines on held-out floods: its F1 was
higher than the silence rule alone in only 18.2% of flood-bootstrap resamples and higher than the range check in
17.4% (at least 50% was required against both the silence rule and the plain missing-data flag). However, it did
beat the plain missing-data flag in 87.6% of resamples.

**Test run.** The detector (SILENT, FROZEN and IMPLAUSIBLE rules, thresholds locked on 5 December 2026 using 7
development floods) was run once on 17 test floods: 6,775 gauge-floods, 5,339 with live data. These held 213
failure episodes on 130 gauges and 87,372 calm gauge-days. The output was committed before scoring.

**Scores.** The detector's F1 was 0.06 (95% flood-bootstrap CI 0.04–0.10), with precision 0.04 and recall 0.11,
against 0.40 on development floods. The plain missing-data flag scored 0.04, the range check 0.07 and the silence
rule alone 0.08. All F1 differences between the detector and each baseline had 95% intervals that included zero.

**False alarms and lead time.** The detector raised fewer false alarms than on development floods (0.99 vs 2.27
per 100 calm gauge-days, against 4.68 for the plain flag), and when it caught a failure, it did so a median 6.6 h
before the archive crest (Table 3, Figure 4). Removing alarms during shared ingest gaps gave the same conclusion.
Post-hoc, 87% of the alarms counted as false flagged a real live-feed problem that the archive-based definition
does not count (see error analysis).

**Live evaluation.** Run live on my own DarkWatch log (21 November–6 December 2026, 166 gauges), it raised one
alarm, a false one according to the USGS record.