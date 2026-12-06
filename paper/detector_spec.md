# RadioSilence detector specification (v1, LOCKED 5 Dec 2026)

**Purpose.** Flag, in real time, when a river gauge stops giving usable data during a flood.
It reports what the gauge is doing; it does not forecast floods or replace official warnings.

## Inputs (only what was available at time t)
- The gauge's own readings up to t: stage (ft) and time received (live feed, not the later USGS archive).
- Its usual reporting interval: median gap between its past readings.
- Upstream and downstream neighbours' readings up to t (from neighbours.csv).
- Fixed facts known in advance: USGS operational maximum, the gauge's normal (pre-flood) stage.
- Never used: future readings, the later archive, survey crests USGS inserted afterwards.

## Output, every 15 minutes, per gauge
`OK`, or `ALARM` + reason + time. One alarm per episode; it clears when normal readings return.

| Reason | Fires when (locked values, tuned on development floods only) |
|---|---|
| SILENT | No reading for more than 2x the usual interval (floor 30 min, chosen on dev floods 4 Dec 2026; see data/silence_floor_dev.csv) AND stage rose >= 0.5 ft in the hour before going quiet |
| FROZEN | Readings stay within 0.05 ft for at least 2 h (4+ readings) AND the stage is at least 6 ft above the lowest reading in the previous 24 h AND (gauge rose >= 0.5 ft in the 3 h before OR an upstream neighbour is rising); not at an impossible level (locked 5 Dec 2026; data/frozen_combo_dev.csv) |
| UNDER_READ | Upstream neighbour rose > 15 ft (sustained over its last two readings, implausible readings ignored) in a 1-h window ending one travel time ago (data/travel_times.csv), AND this gauge is still reporting, AND it rose < 0.3x that in the last hour (R chosen on dev floods 5 Dec 2026; see data/under_read_tuning_dev.csv) |
| IMPLAUSIBLE | Reading < -0.5 ft AND > 1 ft below the last good reading (or < -50 ft); OR above max(operational maximum, prior record) + 2 ft AND > 15 ft above the last good reading; OR a one-reading jump > 15 ft that comes back within 5 ft (timed at the next reading) (chosen on dev floods 5 Dec 2026; see data/implausible_dev.csv) |

Locked detector (5 Dec 2026): SILENT, FROZEN, IMPLAUSIBLE. UNDER_READ is documented but not used: no hits on dev floods (F1 tie, simpler wins); Center Point is reported as a case study.

## How it is judged
- **Failure episode** = an archive dark gap during the rise or crest on a failed gauge whose live feed was not fine (hand label first, else census label); LIVE_PRESENT and NO_LIVE_DATA excluded.
- **Hit** = an alarm from 1 h before to 2 h after the episode starts. **Recall** = episodes with a hit / all episodes.
- **Precision** = alarm episodes inside a failure episode (1 h before its start to its end) / all alarm episodes. A lower bound: live-only failures are not labelled.
- **False alarms per 100 gauge-days** of live data on healthy gauges (fail = 0).
- **Delay** = first hit minus episode start; **lead** = USGS crest time at the gauge minus first hit (positive = before the crest); medians.
- **Baselines:** plain missing-data flag (any gap >= 1 h), range check (outside historical min-max), silence rule alone.

## Success rule (H3, set before testing)
On TEST floods, with thresholds locked beforehand:
- **Supported:** precision >= 0.6 AND recall >= 0.6, AND detector F1 beats the plain flag in >= 95% of flood-bootstrap resamples.
- **Contradicted:** F1 beats the silence-only rule or plain flag in < 50% of resamples.
- **Unresolved:** anything in between; explain why with the error analysis.

## Fairness rules
Thresholds are tuned on development floods only, written to thresholds.json, committed and marked LOCKED
in the logbook before any test flood is replayed. Test results are reported whatever they show.