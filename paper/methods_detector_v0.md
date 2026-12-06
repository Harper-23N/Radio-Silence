# Methods: real-time failure detector (v0)

## Inputs
The detector used only data available at time t: the gauge's live-feed readings (Iowa State HADS), its usual reporting interval, its nearest upstream neighbour's readings, and its operational maximum and prior record. Later archive values and survey crests were never used.

## Rules
Every 15 minutes, three locked rules checked each gauge. SILENT: no reading for over twice the usual interval (at least 30 min) after a rise of 0.5 ft or more in the previous hour. FROZEN: readings within 0.05 ft for 2 h while at least 6 ft above the 24-h low, with the gauge or its upstream neighbour (USGS NLDI) rising. IMPLAUSIBLE: an impossible reading, meaning well below zero, above the gauge's ceiling, or a one-reading spike. A fourth rule, UNDER_READ, flagged gauges rising far less than their upstream neighbour but was not locked because it caught no failures on development floods. Each alarm gives a reason and time; repeats of one rule within 6 h form one episode.

## Tuning and lock
Thresholds were tuned on seven development floods only, choosing the setting with the best whole-detector F1 (ties went to the simpler setting). They were written to data/thresholds.json and locked on 5 Dec 2026 (git tag thresholds-locked) before any test flood was replayed. A later bug fix (FROZEN now skips impossible readings) changed no thresholds.

## Baselines
The detector was compared with three simpler baselines: a plain missing-data flag (any gap of 1 h or more), a range check (any reading below the gauge's USGS operational minimum or above its prior record stage), and the silence rule alone.

## Metrics
A failure episode was an archive gap during a gauge's rise or crest whose live feed also failed. An alarm was a hit if it fired from 1 h before to 2 h after the episode began. Metrics were precision, recall, F1, false alarms per 100 calm gauge-days, and median delay (alarm time minus episode start) and lead (crest time minus alarm time); F1 was compared with baselines across 1000 flood-bootstrap resamples.

## Figure: detector flowchart

```mermaid
flowchart LR
    A["Every 15 min:<br/>reading arrives (or not)"] --> S["SILENT<br/>no reading for > 2x usual interval (min 30 min)<br/>after a rise of ≥ 0.5 ft in 1 h"]
    A --> F["FROZEN<br/>within 0.05 ft for ≥ 2 h (4+ readings),<br/>≥ 6 ft above 24-h low, rising or upstream rising"]
    A --> I["IMPLAUSIBLE<br/>below −0.5 ft, above ceiling + 2 ft,<br/>or a one-reading spike > 15 ft"]
    A -.-> U["UNDER_READ<br/>(case study only, not locked)"]
    S --> D{"Any rule<br/>fired?"}
    F --> D
    I --> D
    D -- no --> OK["OK"]
    D -- yes --> AL["ALARM<br/>reason + time<br/>(one per episode, 6 h merge)"]
    AL -.-> VG["Optional: virtual-gauge<br/>estimate (Part C)"]
```

## Table: locked thresholds (5 Dec 2026, data/thresholds.json)

| Rule | Setting | Locked value |
|---|---|---|
| All | Check interval | 15 min |
| All | Same-rule alarms merged into one episode within | 6 h |
| SILENT | Gap that counts as silent | > 2x usual interval, at least 30 min |
| SILENT | Rise needed in the hour before going quiet | ≥ 0.5 ft, with readings covering ≥ 45 of the 60 min |
| FROZEN | Flat tolerance | 0.05 ft |
| FROZEN | Flat for at least | 2 h and at least 4 readings |
| FROZEN | Must be above the 24-h low by | ≥ 6 ft |
| FROZEN | Rising before | own gauge ≥ 0.5 ft in 3 h, or upstream neighbour rising |
| IMPLAUSIBLE | Negative reading | < −0.5 ft and > 1 ft below last good (or < −50 ft) |
| IMPLAUSIBLE | Ceiling | > max(operational max, prior record) + 2 ft and > 15 ft above last good |
| IMPLAUSIBLE | No ceiling known | > 150 ft above the 24-h median |
| IMPLAUSIBLE | Spike | one-reading jump > 15 ft, next reading back within 5 ft of the one before, gap ≤ 60 min |
| UNDER_READ (not used) | Fires when | upstream rose > 15 ft in a 1-h window ending one travel time ago, this gauge reported in the last 30 min, and it rose < 0.3x as much |