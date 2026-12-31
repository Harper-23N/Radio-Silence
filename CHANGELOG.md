## 2026-11-21
- Fixed a bug with the estimated value filter (rule 1) in code/gd_gaps.py. The problem was that it was dropping everything with an 'e' and the marking for old USGS was A e for Approved|Estimated but new Approved and Approved|Estimated meaning that it would get rid of all of them because 'Approved' contains an 'e'.
    The fix is that it drops a reading only if there's a whole 'ESTIMATED' (New API) or 'e' (Old codes).
- The label was confirmed by finding 5 ice-affected gauges that have 'Approved|ESTIMATED' readings.
- Before: Hunt had 0 gaps, after Hunt 1 Dark gap, 35.0 h, 8.07 ft deficit
- Centerpoint: 81.0 h, 33.45 ft. Old tests still pass
- Made files code/test_new_api.py and code/check_codes.py

Converted mine_*.csv from UTF-16 to UTF-8 and removed blank rows (to_utf8.py). gd_fetch.py can now save straight to a file in UTF-8.

- Hour 20: dark1h agreement with the pilot 386/387 (99.7%). The only disagreement is Kerrville 08166200 (rise readings missing from today's archive; live feed shows the gauge worked). The 7 non-river sites were not compared (no pilot rows).

Separate gage-height time series in bbox_pull.py
- Problem: some USGS sites have two gage-height time series (e.g. primary and secondary sensor).
  The new API returns both under one site number, and bbox_pull.py mixed them into one file.
  Found at 6 gauges: harvey 08079120; texas 08101310, 08101330, 08101340, 08170950, 08194840.
  Signs: median interval 0 min, double the readings, impossible rises (08170950: 18.28 ft vs pilot 2.46 ft).
- Fix: readings are now grouped by time_series_id. One series per site goes in <site>.csv; the
  others go in data/raw/<event>/extra_series/ (ignored by run_census.py).
- How the series is chosen: (1) hand choice in data/series_choices.csv; (2) the only series USGS
  flags primary; (3) the only series described as "Primary Sensor"; (4) otherwise most readings,
  flagged CHECK BY HAND. USGS flagged both series primary at all 6 sites, so 5 were chosen by the
  "Primary Sensor" description, and 08079120 (Landward/Seaward) by hand: Seaward, matches pilot.
- Re-pulled Texas and Harvey with the same bbox and dates. Gauge counts unchanged.
- Effect: dark1h agreement unchanged (386/387). Small rises 1/101 -> 1/102. 08194840 now uses the
  Primary Sensor (rise 7.96 ft); the pilot used the Secondary (rise 1.41 ft).

- The bbox query returns every site reporting gage height, not only rivers. 7 non-river sites found:
  springs 08168000, 08170990; lakes/reservoirs 08072000, 02162285, 021623961, 13039000;
  estuary 08067118. Not compared with the pilot. To be excluded from the river census
  (filter to be added before the full census, Hour 33).

## 2026-11-23 — gd_live_rules.py: two fixes to the spike check (Hour 26)

What was wrong
1. Spike alarms were timed too early. A spike is a jump of more than 15 ft that comes
   straight back, so it can only be confirmed when the NEXT reading arrives. The alarm was
   stamped at the spike reading itself, about one reading (usually 15 min) earlier than it
   could really have fired. That broke the file's rule that every alarm uses only readings
   available at the moment it fires.
2. The spike check skipped the second-to-last reading. The condition `i + 2 < len(recs)`
   was one stricter than needed; only the last reading has no next reading to check.

What changed
1. Spike alarms are now timed at the next reading: `t = recs[i + 1][0]` for spikes.
   Negative, above-maximum and far-above-normal alarms still use the bad reading's own
   time, because one reading is enough to see them.
2. `i + 2 < len(recs)` changed to `i + 1 < len(recs)`.

Tests
- Added a self-test with a spike in the second-to-last reading: it must be caught and
  timed at the next reading. This test fails on the old code and passes on the new.
- Added a check that a one-reading problem (1310.71 ft) is still timed at itself.
- Comment fixes: silence gap in the self-test is ~7.75 h (not 7.5 h); removed a leftover
  `* 0` that added nothing.
- `python -I code/gd_live_rules.py` → "gd_live_rules self-test passed".

Effect
- Thresholds unchanged. Only spike alarms move, by one reading.
- P9 check on 5 gauges (code/run_p9_check.py) still matches the pilot exactly; none of
  the five alarms is a spike.

  ## 2026-11-26

  Mark counts use marks with a measured elevation (elev_ft) located in the lower 48 (state_name not Alaska, Hawaii or a territory)

  Excluded: studies, exercises, tsunamis and coastal-only storm-surge events.

  Counts use surveyed lower-48 marks whose environment is not Coastal (Riverine, Urban, Rural or blank), because the project studies inland flooding and Coastal marks record storm surge.

  A STN event's NOAA window = the earliest start to the latest end of all Flood and Flash Flood records that (a) lie inside the event's lower-48 box and (b) begin between the STN start date and the STN end date (or 30 days after the start if there is no end date), plus 1 day each side. If no records match, the event is dropped.

  Events whose NOAA window spans more than one month (more than 31 days) are treated as a season of floods and excluded. Set cutoff after seeing window dates but before viewing any outage data.
  Central US Spring 2019 (91 days) excluded; all other kept events are 29 days or less

  292 (2018 Sep SC DOT Bridge) merged into 283 (Florence): overlapping box and dates; marks flagged Dec 2018–Feb 2019 at bridges on the Pee Dee and Waccamaw rivers, likely Florence flood marks

  ## 2026-11-26 — Part B (deadly floods) applied

- Source: NOAA Storm Events details files 2017–2025 (downloaded 2026-11-26,
  files dated c20261119).
- Rule as pre-registered: one flood = one NOAA episode; direct deaths summed
  over its Flood/Flash Flood records; keep episodes with 10 or more.
- Result: 12 episodes qualified.
  - 10 match floods already on the list (same storm, overlapping area and dates)
    and were merged into them. The STN box and window are kept, as prereg.md says:
      Harvey (dev): 119753, 119746
      Waverly (dev): 162118
      Ida (test): 163555, 162538, 163518
      Kentucky (dev): 172563
      Helene (dev): 196694, 195887
      Texas July 2025 (dev): 204934
  - 2 have no STN event and were added as new test floods, using the NOAA box
    (record coordinates + 0.25°) and window (first to last record date, ±1 day):
      NOAA-119185: Arizona, 14–16 Jul 2017, 10 direct deaths
      NOAA-204035: Texas, 10–13 Jun 2025, 13 direct deaths
- Waverly (dev) has no STN high-water marks, so it had no box. Its box is taken
  from NOAA episode 162118: west -88.1682, south 35.2834, east -86.8226, north 36.7008.
- Decided before looking at any outage data for these floods.
Final list: 17 test floods (15 STN + 2 NOAA Part B) and 7 development floods; see data/events_decisions.csv.

Rules above were set while building the list on 2026-11-26; no gauge outage data for any test flood had been viewed.

## 2026-11-26 — census_pull.py (Hour 33) and a retry fix in gd_fetch.py

What I did
- Wrote a first draft of code/census_pull.py: loops over data/events.csv, runs the same
  bbox pull as bbox_pull.py for each flood, skips finished events (_pull_summary.json),
  skips dev floods unless --include-dev, and logs every site to data/raw/_census_log.csv.

AI-assisted review and fixes (Claude, Anthropic; 26 Nov 2026)
- I asked Claude to review my draft. It found problems and wrote the fixes below;
  the code changes in this entry are AI-written, not mine.
- Bugs found (reproduced with a fake downloader, no USGS calls):
  1. --force with a new box left the old box's gauge CSVs in the folder, so the census
     would have analysed gauges outside the box. Fix: the old folder is renamed to
     <event>__replaced_<time> before saving (nothing is deleted).
  2. A pull that returned 0 gauges (e.g. a wrong box) was marked finished and never
     retried. Fix: logged as no_gauges and not marked finished.
  3. A half-written _pull_summary.json crashed every later run. Fix: summary is written
     in one step; an unreadable summary is skipped until --force.
- Added: events.csv is checked before pulling (box order, lower-48 range, dates,
  dev/test value, duplicate names); script stops if USGS_API_KEY is not set; bbox_pull's
  "full page but no next link" warning is saved in the summary (replaces the rows % LIMIT check).
- Non-river filter (promised for Hour 33 in the 21 Nov entry; prereg.md: stream sites only):
  every site is still downloaded, but marked ST or not_ST using the monitoring-locations
  collection (bbox + site_type_code=ST). The census analysis must keep only ST rows.
- gd_fetch.py _get(): now also retries network drops, timeouts and HTTP 500/502/504,
  and respects Retry-After on 429. Other HTTP errors still fail at once. Also affects bbox_pull.py.

My tests (26 Nov 2026)
- Caching: ran census_pull.py twice on 2024_november_sc_flood. First run: 39 gauges
  (all with data), 15,936 rows, 2 pages, 4.3 s. Second run: skipped, 0 s. Caching works.
- Paging: page 1 held exactly 10,000 rows and the script followed the next link to
  page 2 (5,936 rows); no paging warning.
- Stream filter: monitoring-locations query for the Texas box with site_type_code=ST
  returned 352 sites, all ST; includes 08165500 (Hunt), 08166200 (Kerrville) and
  08167000 (Comfort); excludes springs 08168000 (Hueco Springs) and 08170990 (Jacobs Well).
  In the census test, 38 of 39 sites were marked ST; 02196999 was marked not_ST
  (site type on waterdata.usgs.gov: RV reservoir), correctly excluded by the filter.
- census_pull.py written; caching works.

## Post-registration additions (declared 28 Nov 2026)
Added AFTER prereg.md was written, BEFORE any test-flood outage result was seen:
- non-coastal mark count rule        (date added: 11/26/2026)
- 31-day window cutoff               (date added: 11/26/2026)
- NOAA window definition: A STN event's NOAA window = the earliest start to the latest end of all Flood and Flash Flood records that (a) lie inside the event's lower-48 box and (b) begin between the STN start date and the STN end date (or 30 days after the start if there is no end date), plus 1 day each side. If no records match, the event is dropped.   (date added: 11/26/2026)

## 28 Nov 2026 - note on prereg.md
The 26 Nov entries above (non-coastal mark count, NOAA window for STN events, 31-day cutoff)
changed or added to rules in prereg.md. prereg.md itself was not edited. Each was set on
26 Nov 2026 before any test-flood outage data was viewed.

Thu Nov 26 02:14:40 2026 -0600 Pre-register flood-selection from git log --format="%ad %s" -- prereg.md



2026-11-28 — Fixes after an AI-assisted review (Claude, Anthropic; code below is AI-written)

Rule code put under version control

code/gd_gaps.py now holds BOTH the 21 Nov estimated-value fix (whole-word 'ESTIMATED' / 'e') and gap rule v2 (rules 7-8, logbook 22 Nov). Before this, GitHub had the fix without v2 and my working copy had v2 without the fix. Results do not change: v1 output is identical, and the v1/v2 census converted codes to pilot style first.
code/test_gd_gaps.py: v2 tests added (h15, h14, h10, Hunt, new-API codes) plus a test that documents a known v2 blind spot: a gauge that goes silent for good AT its highest reading, with no inserted crest, is not dark under rule 7. v2 stays frozen; this goes in Limitations.

Live feed (gd_fetch.iem_hads)

Bug: it took the first non-empty stage (HG...) column in EACH row, so stations sending two stage channels were mixed into one series. Now ONE column is used for the whole record (most-filled, or --column), and the CSV gets a stage_col column. Live files pulled before today must be re-pulled.

DarkWatch

Bug: sites with two or more gage-height time series flipped between them from poll to poll (08101340, 08104590, 08167200, 08168770). New log data/darkwatch_log_v2.csv has one row per time series (time_series_id column). data/darkwatch_log.csv (21-28 Nov) is kept unchanged; its values for those 4 sites are not usable.
Requests are now retried on HTTP 429/5xx and network errors (3 polls were lost to 429 on 27 Nov).

Hour 46

code/census_archive.py: v1 and v2 on every flood in events.csv, site types from the pull log, window ends from _pull_summary.json (test) or the pilot census (dev), ignores _replaced folders, prints no test-flood rates.
code/check_hour46.py: checks which rule an existing census file used.

## 11/29/2026 Hand-Check clarifications and plot script fixes assisted by AI.

Protocol (paper/hand_check_protocol.md)

Changed after viewing had begun, prompted by c004. Rules suggested by Claude. Added a lone-reading rule (20 min break, 60 min whole break) and a judged-stretch rule for archive-gap cases (ends at crest time or end of gap; for UNDER_READ, live readings up to 60 min after the crest count, within the gap). Original wording left unchanged. Commits 6d866d8 and 4018ddc. For hand labelling only; does not change which cases the census calls dark.

Known limitation: on a gauge that normally reports every 30 min or less often, ordinary readings can meet the lone-reading definition.

Bug: the gap list only showed gaps with archive readings on both sides. When the archive stopped and never came back, it listed no gap and no live coverage for it. Now both are listed.
Added: times of the highest live readings, and a list of readings that meet the lone-reading rule.
The script does not edit the label sheet. Coverage on the "live inside archive gap" lines is still calculated for each gap separately; LONE lines give it for the whole break.

Plot scripts (AI-written, Claude)

The bug fix and additions above are in code/plot_hand_check.py. Added code/zoom_all.py, which zooms around every archive gap for a range of cases (6 h either side; if the archive never comes back, 6 h either side of where it stops). It does not edit the label sheet.

AI help with labels c001-c025

Claude checked these cases against the protocol. My first label or idea changed after its input on c004, c014, c017, c022 and c025. Claude's analysis also produced the c020 label, and it worked out c025. It drafted most reason lines.

Open protocol issues (no rule changes made for these)

- Lone-reading rule: does not say how to treat overlapping breaks from nearby lone readings (c016).
- IMPLAUSIBLE: "pre-flood level" is not defined, and the -0.5 ft cutoff may not suit gauges that normally read below zero (c009).
- UNDER_READ: a gap ending well before the crest could count as under-read only because the river had not peaked yet.
- WRONG_HIGH: does not say how to measure the 60 minutes (c020).
- Rise start was hard to judge on some tidal, flat or spiky gauges.

Cases rechecked: c001-c025 were all labeled or reviewed after the first 11/29 protocol rules. Lone-reading script lines for c002, c003, c008 and c015 checked on 11/29; no label or reason changes.

11/29: Checked saved archive qualifiers for c001–c031 after labeling had begun (check suggested by Claude). EQUIP on c002 and c031, FLOOD on c008; no ice or maintenance qualifiers; no label changes. Station notes and notices not checked.

11/29: Labeled hand-check cases c026-c050.
- Claude help: drafted the reason lines. My first label or idea changed after its input on c028, c029, c040 and c048. Suggested ? flags; I added it on c040 but not c027. 
- Added the c002 EQUIP note.
- Qualifier check c032-c050: FLOOD on c034, ESTIMATED on c043 and c048, EQUIP on c044. No ice or maintenance qualifiers. Station notes and notices not checked.
- Credit for the ESTIMATED rule suggestion was added after c043 and c048 were labeled.
- c001-c050 totals: 18 real_failure (9 SILENT, 6 FROZEN, 2 UNDER_READ, 1 IMPLAUSIBLE), 11 no_failure, 12 unclear, 9 data_removed_other. Not a precision result yet.

11/29 open protocol issue: A fixed live-archive offset (c054, 110.30 ft) counts as IMPLAUSIBLE even though the two feeds change together. The protocol has no rule for height-reference differences. Rule unchanged; flagged with ?. (proposed by Claude, prompted by viewing c054, may change precision).

11/29 open protocol issue: "most of the stretch" for IMPLAUSIBLE doesn't say whether to measure by time or by number of readings (noticed on c058). Measured c058 by time and flagged it with ?. Rule wording unchanged.

11/29 open protocol issue: FROZEN can match a flat stretch that may be real river behavior, when a long archive gap begins before the final climb (noticed on c059). Kept FROZEN under the written rule and flagged with ?. Rule unchanged. Issue pointed out by Claude.

11/29 c066: FROZEN doesn't say how to treat live and archive both flat with a small offset. Labeled no_failure ?. Rule unchanged. Issue raised by Claude after viewing; may affect results.

11/29 c067: a long flat archive gap overlapped only the first 15 min of the climb and met FROZEN despite a likely flat river. Labeled real_failure:FROZEN ?. Rule unchanged. Issue raised by Claude after viewing; may affect precision.

11/29, after viewing c072: the lone-reading rule doesn't apply to regular reporting intervals; the 60-min gap rule still applies. Suggested by Claude; may affect results. Recheck earlier cases.

11/29: Screened labeled cases for >10% of archive readings spaced 30–60 min apart (command from Claude). Only c043 listed; remains unclear (no live values). The 60-min rule's handling of normal hourly spacing remains open.

11/29 open protocol issue: FROZEN can match a slow drift that stays within 0.25 ft for 1.5 h (noticed on c091). Kept FROZEN under the written rule and flagged with ?. Rule unchanged. Issue pointed out by Claude.

11/30, after viewing began: for gap length alone, "close to a cutoff" means exactly 60 min. Other reasons for ? are unchanged. I questioned the ? on 75-min gaps, and Claude agreed. Labels unchanged by this clarification.

11/30, raised after viewing began: some short live-feed gaps occur at matching or overlapping times across gauges, suggesting a possible shared transmission or data-record problem. Cause unverified; protocol and labels unchanged. Pattern identified by Claude; may affect the miss rate.

11/30: c110 (after viewing began)
- Coverage problem: live readings often arrive at uneven intervals (such as 3 and 27 min, or 5 and 25 min). The script's 5-min median likely understates coverage. For the 1/3 gap it showed 25%; Claude's rough estimate using the average interval (about 14.5 min) was about 73%. I did not use the 25% for this label.
- Used a one-off plot with --gap-min 59 instead of the protocol's 20, because most of the live line was unreadable.
- UNDER_READ: the literal wording could match because the river had not peaked yet.  I did not apply it because the live feed tracked the archive through the crest on the plot.
- This was already an open issue; protocol wording unchanged.
- Flagged for the rise start, the exactly 60-min gap and the UNDER_READ wording.
- Claude identified the coverage problem

11/30: c125 (after viewing began)
- Used a one-off zoomed plot with --gap-min 59 instead of the protocol's 20, to make the live line readable on the climb.
- Live reads somewhat low partway up (about 1.5 ft at most, judged from the plot) but peaks at 36.27 ft vs the archive's 36.28 ft. I counted no failure.
- The live readings table was not included in the review; the check relied on the plot and gap list.
- No protocol wording changed.

11/30: c127 (after viewing began)
- Label: no_failure ?
- Both feeds normally report every 30 min. Read literally, the lone-reading rule counts that normal spacing as gaps. I did not treat it as gaps; same open issue as c072.
- Used one-off plots with --gap-min 59 instead of the protocol's 20 because the normal plot was unreadable.

11/30: c135, hourly gauge (after viewing began)
- Label: real_failure:SILENT ?.
- Normal 60-min spacing was not treated as gaps. This is an interpretation; the hand protocol does not address hourly gauges.
- Live has a 120-min gap on the climb (9/1 03:00–05:00 UTC).
- The automatic rule needs both 60 min and 3.5 × the median interval (210 min here). The hand protocol has no multiplier, so I didn't apply it.
- Flagged because only one expected hourly reading appears to be missing, so no_failure is also arguable.
- Used a one-off plot with --gap-min 61.
- Checked all 150 cases for mostly or partly hourly reporting (more than 10% of spacings): only c043, c135 and c138. c043 is unaffected (no live values). Handle c138 the same way as c135.

11/30: Completed the earlier-case check for the c072 lone-reading change (c001–c071, cases with LONE lines; check run by Claude after all cases were labeled). Test for regular spacing: at least three consecutive equal intervals of 30 min or more. Matches in c013, c016, c034, c038, c043 and c053; no label changes. A few readings in c004, c036, c041 and c043 could not be tested this way. Updated the c016 reason to remove a gap caused by regular spacing.

## 11/30/2026: Are the errors in the rule systematic?

Decision: No change to the automatic rule. All 150 cases are from the test floods, none from the development floods. Prereg.md says that changes are never made after seeing a test result.
Patterns found (limitations, not rule changes):
- 7 of the 8 healthy misses are 75- or 120-min live-only gaps. The rule looks only at the archive, so it cannot see them. At about a 90-min cutoff, 6 of those 8 would not count, so the miss rate depends on the 60-min cutoff.
- The 8 misses cluster: 3 in Ida, 3 in Florence, 2 in the June 2024 Iowa flood. Some overlap in time, so the confidence interval is probably too narrow.
- The hand protocol uses a fixed 60-min gap. The automatic rule also needs 3.5 × the median interval, so hourly gauges (c135, c138) are handled differently.
- Precision differs by event (Florence 11/14, Ida 7/19). The 19 dark no_failure labels were gaps off the rise, the 22 unclear labels had no usable live data, and 16 were data_removed_other.
Any variant (readings-based gap length, a 90-min cutoff) is exploratory and will be tested on development floods only.

12/1/2026, after viewing began: c155 labeled real_failure:UNDER_READ ? .
Literal UNDER_READ (live peak 88.76 ft vs the 93.03 ft crest) matches only in the 9/17
12:15-17:30 UTC archive gap, 28 h before the crest. I applied it because live
clearly departed from the archive's path (dip to 73.64 ft, about 13 ft low, more than
2 ft low for about 3 h by straight-line interpolation between the archive's edge
values); live tracked the archive around the crest. In c110 and c142 I did not apply it
(river had not peaked); c138 was flagged for the same reason. The UNDER_READ wording still has no "before the peak" rule;
protocol unchanged.

## 12/1/2026:(AI-assisted: Claude, Anthropic)

Decision: no change to the automatic rule (see 11/30 entry). The patterns found
are reported as limitations.

Recheck of no_failure labels (script written by Claude; I ran it)
- code/recheck_no_failure.py lists live-only gaps of 60 min or more on the climb for
  every no_failure label (52 cases). I rechecked these because the c072 lone-reading
  change and the live-only misses among the healthy gauges meant no_failure could
  hide a live-only gap.
- Result: 36 cases clean, 16 with gaps. 6 needed a look: c022, c027, c033, c080, c082, c089.
  No label changed. Added '?' and notes to c022 (8/27 live gap, before the climb),
  c033 (crest may fall inside the gap, can't tell from the plot) and c080 (climb start
  is ambiguous; if it starts at the 9/23 low, the 9/24 live gap would be on it and the
  label would be real_failure:SILENT ?). c027, c082 and c089: no gap on the climb on the plot
  c027 was hard to tell; kept as no_failure.
- Script limits: it only knows single dates in the reason, so it keeps flagging c080
  (the reason gives the range 9/9-9/26). It only looks for live-only gaps, not other
  failure types.

Population mismatch and extension (found by Claude)
- Problem: the 100 sampled dark gauges include small rises (only 20 of the 273 dark
  gauges have a rise of 20 ft or more; 11 of those were sampled), but the 50 healthy
  gauges are all big rises. Comparing precision to the miss rate mixes populations.
  prereg.md limits gauges to a rise of 20 ft or more; the guide's Hour 50 draw took dark
  gauges of any rise. This is an inconsistency between the two, logged as a deviation.
- Action: I labeled the 9 dark gauges with a rise of 20 ft or more that were not in
  the draw (c151-c159, group dark_ext; code/add_dark_ext.py, written by Claude).
  Together with the 11 sampled ones that is all 20.
- Disclosure: I chose this after I had seen the rise-size pattern and the 100
  labels, so I labeled c151-c159 knowing the pattern. They were not part of the random
  draw and are reported separately. No rule change.

Totals after labeling (c001-c159)
- Sampled dark (100): 43 real_failure (22 SILENT, 15 FROZEN, 3 UNDER_READ, 3 IMPLAUSIBLE),
  19 no_failure, 16 data_removed_other, 22 unclear.
- Healthy (50): 8 real_failure (7 SILENT, 1 FROZEN), 33 no_failure, 3 data_removed_other, 6 unclear.
- dark_ext (9): 5 SILENT, 2 FROZEN, 2 UNDER_READ.

Error rates (code/precision_miss_ci.py, written by Claude; Wilson intervals checked against statsmodels)
- Precision, 100 sampled dark, unclear left out: 43/78 = 55.1% [44.1, 65.7]
- Precision, all 20 dark gauges with rise >= 20 ft, unclear left out: 18/19 = 94.7% [75.4, 99.1]
- Miss rate, 50 healthy, unclear left out: 8/44 = 18.2% [9.5, 32.0]
- unclear counted as a failure / as not a failure: see data/precision_miss_ci.csv.
- code/error_rates.py (Hour 57) gives the same sampled-dark and healthy numbers but stops
  on dark_ext rows. Canonical script from now on: code/precision_miss_ci.py..
- Precision is much lower over all rises than for rises of 20 ft or more, so the 55%
  mostly reflects small rises. The 20-gauge figure is the one comparable to the miss rate.

11/30 note added 12/1 to the 11/30 entry above: the 8/27 Ida live gaps are the same time (about 01:15-02:45 UTC)
on c022, c089, c111 and c157. c101, c133 and the Florence 9/24 gaps are not verified.

## 2026-12-01
- H2 , live vs archive at census scale. New code/h2_ci.py, code/h2_live_only_outages.py; new data/h2_class_by_event.csv, data/h2_live_only_outages.csv. No existing code or data changed.
- Census: 6,783 gauge-events, 273 archive-dark (dark1h == 1), 17 events. live_class among the 273: LIVE_PRESENT 71, SILENT 68, FROZEN 45, NO_LIVE_DATA 43, UNDER_READ 20, UNRESOLVED 13, IMPLAUSIBLE 13.
- H2 "wrong but alive" (FROZEN + UNDER_READ + IMPLAUSIBLE) = 78 of 230 dark gauges with live data (NO_LIVE_DATA excluded) = 33.9%, 95% Wilson CI 28.1-40.3%. Sensitivity: 78/217 (also excluding UNRESOLVED) = 35.9% [29.9, 42.5]; 78/273 = 28.6% [23.5, 34.2]. Pilot was 16/33 (48%).
- Live-only outages (live_only_gap_count > 0): 552 of 6,783 raw, before the Hour 61 network-wide gap exclusion. 517 archive-healthy, 35 archive-dark. Ida is 343 of the 552, so most are probably Iowa State ingest gaps, not gauge failures.

- Hour 61 (archive vs reality). New: code/archive_vs_reality.py, code/plot_six_cases.py; data/archive_vs_reality.csv, data/ingest_clusters.csv, data/six_cases.csv, figs/six_cases/. No existing code or data changed.
- (a) Archive-dark gauge-events where live had data: 149/217 = 68.7% [62.2, 74.5]. Treating the one LIVE_PRESENT row with a long overlapping live gap (Ian 02135200) as SILENT: 148/217 = 68.2%.
- (b) Live gaps >= 60 min the archive did not share (LIVE_ONLY / (LIVE_ONLY + ARCHIVE_GAP_OVERLAP); 7 UNKNOWN left out): 706/821 = 86.0% raw; 223/335 = 66.6% [61.4, 71.4] after removing 16 shared ingest clusters (490 gaps). Per gauge-event 123/189 = 65.1% [58.0, 71.5]. At 90 and 120 min: 59.9% and 60.9%.
- Found: 79% of live gaps are exactly 75 min; Hour 42's 80% bar cannot be reached in 8 of 17 events (needed > gauges with a live series), so it excluded nothing.

## 2026-12-02

- Hour 62: added code/prevalence_table.py; wrote data/table1_prevalence.csv and figs/f_prevalence.png (Figure 1, Table 1). Dev 20 ft+ bin 41/117 dark (v2), test 20/108; USGS data pulled 27 Nov 2026. No rule or bin changes.

- Hour 63: added code/darkwatch_review.py; wrote data/darkwatch_episodes.csv, darkwatch_events.csv (0 candidates), darkwatch_cadence.csv. v2 duplicates: kept newest reading per (site, poll).

12/2/2026, after viewing the Hour 60 result: Results A reports H2 on the with-live-data base, 78/217 = 35.9% (95% Wilson CI 29.9-42.5), leaving NO_LIVE_DATA and UNRESOLVED out of the denominator. This is the same base as measure (a) (149/217) and closer to the H2 wording "among those with live data". The Hour 60 headline, 78/230 = 33.9% (28.1-40.3), counted the 13 UNRESOLVED as not failed, and 78/217 was already listed there as a sensitivity. The H2 verdict (supported) is the same under all bases; all are reported.

12/2/2026: Hour 64, logistic regression toy example (fake data, odds ratio, seed and sample-size check).

## 2026-12-02 - feature table (Hour 64)
- Added code/make_features.py and data/features.csv.
- fail = archive-dark AND live class SILENT, FROZEN, UNDER_READ or IMPLAUSIBLE; no archive gap = 0; LIVE_PRESENT = 0; no usable live class = blank. Based on the research plan's real-time wording and procedure. prereg.md does not define failure.
- Live-only failures are not counted (limitation).
- Added op_max_ft, flood_stage_ft, reached_op_max, reached_flood_stage. "Reached" = highest archived value at or above the limit or stage.
- Test floods: a limit or flood stage that changed during the flood or was entered after it started is blank.
- Development floods: limits and flood stage are current values from gauge_thresholds_usgs.csv. Limits for 08104590, 03466500, 08072050 and 03463300 are blank (Hour 25).
- Development max_rise_1h_ft and report interval come from stations_7floods_v3.csv (pilot values).
- Development rows have no prior record yet, so they are not in the main model.
- Gauges dark before the crest may show as not reaching a record, limit or stage (limitation).
- These choices were made after test-flood failure counts had been viewed, including a split by above_record.

## 2026-12-02 - clarification of prereg.md (file not edited)
- "big rise >= 20 ft" under "Gauges included" defines a big rise. It does not exclude those gauges.
- Written after test-flood results had been viewed.

## 2026-12-03 - missing values
Counts are dev (of 387) / test (of 6775).
- fail 25 / 56: archive-dark with no usable live class. Dropped from models.
- log10_area 166 / 491 and region 166 / 18: test = blank in site_meta.csv; dev = only filled if the gauge also appears in a test flood.
- prior_record_ft, ft_above_record, above_record 387 / 1417: dev not pulled; test = no usable earlier peak or held for datum review.
- op_max_ft, reached_op_max 276 / 878: no usable published limit, or blanked because it changed around the flood.
- flood_stage_ft, reached_flood_stage 323 / 4514: no flood stage found in the metadata used.
- Rule: no filling or imputing. Each model drops rows missing any of its own variables and reports rows and failures used.
- Main model on current data: test only, 5183 of 6775 rows, 115 of 146 failures.
- Flood stage: not in the main model (blank for most test rows); secondary model only. This differs from the research plan.
- fail differs from the guide ("any live or archive failure"); definition recorded on 2026-12-02.
- Written after test-flood failure counts had been viewed.
- Dev metadata to be pulled before Hour 66.

## 2026-12-03 - development metadata
- Added code/site_meta_dev.py and data/site_meta_dev.csv: drainage area, HUC, equipment limit, flood stage and prior record for the 387 development gauge-events, using the same rules as site_meta.py. site_meta.csv unchanged.
- Development stage series: the series bbox_pull.py kept for multi-series gauges; otherwise the only series with readings in the census window. 0 not identified.
- Filled: drainage area 376/387, prior record 352/387, op max 363/387, flood stage 131/387.
- features.csv now uses these for development rows; limits and flood stage are matched to flood dates, replacing the current-day values from gauge_thresholds_usgs.csv. The Hour 25 exclusions for 4 gauges no longer apply.
- Re-ran run_census.py on the 7 development floods (3 Dec) with current code; saved as data/census_mine_dev_rerun.csv. data/census_mine.csv (Hour 20 record) kept unchanged.
- Development max_rise_1h_ft and reporting interval now come from census_mine_dev_rerun.csv. Matches the pilot table (median difference 0.00 ft; 3 gauges > 0.5 ft).
- The re-run found 763 development gauges (was 394); the extras are not in features.csv. Cause to check (likely a later re-download with larger boxes).
- The 37 dark1h differences from the Hour 20 file reflect rule-code changes since then; features.csv takes dark flags from census_dev_merged.csv.
- Supersedes the 2026-12-03 "dev metadata to be pulled" line.
- Last-reading-vs-flood-stage column not built; defined only for dark gauges, so not usable as a predictor.

AI disclosure: code/make_features.py, code/site_meta_dev.py and code/check_rerun.py were written by Claude (Anthropic); I ran them and checked the outputs.

## 2026-12-03 - fix: equipment limit and flood stage (Hour 65)
- Bug: make_features.py blanked any limit or flood stage that changed during the flood. All 45 gauges whose peak reached their limit (16 dev, 29 test) had a mid-flood change, so reached_op_max was 0 for every gauge.
- New rule: keep the value in effect at flood start; blank only if entered after the flood started. New columns op_max_changed_in_flood and flood_stage_changed_in_flood.
- reached_op_max and op_max_changed_in_flood almost coincide (45 of 49 changed limits were reached), likely because USGS updated limits after floods exceeded them. Not usable as a sensitivity check; ask USGS.
- Found while testing the Hour 66 script on fake outcomes; no real model results had been seen.

Correction: the 2026-12-02 "feature table (Hour 64)" entry is Hour 65 in GaugeDark_Research_Guide_1.

## 2026-12-03 - Hour 66 decisions (before fitting)
- Primary model (the one reported as Table 2): fail ~ log1p(rise_ft) + max_rise_1h_ft + log10_area + above_record (guide formula), dev + test floods, errors clustered by flood.
- Secondary models (exploratory): main + reached_op_max (equipment limit, for H5); main + reached_op_max + reached_flood_stage (blank for most rows).
- Check: the primary model refit on test floods only. Dev fail uses hand-reviewed live classes where they exist; test uses automatic classes, so pooling mixes the two.
- Rows missing any model variable are dropped; rows and failures used are reported.
- If a model does not converge, it is reported as not estimable. No predictors are added or removed after seeing results.
- Known bias: peak and rise come from the archive (including USGS-inserted crests). Gauges dark through the crest with no inserted crest have understated peaks, which is more likely for failed gauges, so above_record, reached_op_max and rise may be biased toward no effect.
- About 24 floods (20 in the flood-stage model) is few for clustered errors; CIs may be slightly too narrow.
- Table 2 describes what predicts failure. The H1 verdict comes later (Hour 75), from test floods only, using the 20 ft+ vs under-5 ft comparison.
- code/fit_main_model.py written by Claude (Anthropic).

## 2026-12-03 - Hour 66 results
- All 4 models converged. Files: data/table2_main.csv (Table 2), table2_main_test.csv, table2_secondary.csv, table2_stage.csv.
- Primary (5511 rows, 148 failures, 24 floods), clustered OR [95% CI]: log1p(rise) 3.99 [2.23, 7.12]; max 1-h rise 0.93 [0.81, 1.06]; log10 area 0.78 [0.61, 0.99]; above record 4.22 [2.22, 8.00].
- Test-only check: rise 3.25 [1.50, 7.07]; above record 5.08 [2.38, 10.87]; area 0.84 [0.64, 1.10]. Same direction; area not significant.
- Secondary: reached_op_max 20.7 [9.8, 43.9] (45 gauges, all with mid-flood limit changes; exploratory).
- Stage model: reached_flood_stage 1.34 [0.61, 2.93] (2060 rows).
- Not the H1 verdict (Hour 75, test floods only).

## 2026-12-03 - Hour 67 decisions (before fitting)
- Same rows and predictors as the Hour 66 primary model, plus C(event) fixed effects; errors still clustered by flood.
- Floods where every model row has the same fail value carry no within-flood information and cannot be fitted; they are dropped and listed.
- The conclusion "holds" if the rise and above_record odds ratios stay above 1 with CIs excluding 1. A big shrink in the rise OR would mean part of the Hour 66 effect comes from differences between floods; reported in Results B either way.
- If the model does not converge, it is reported as not estimable.
- code/fit_fixed_effects.py written by Claude (Anthropic).

## 2026-12-03 - Hour 67 results
- Fixed effects: 5398 rows, 148 failures, 15 floods; 9 floods with no failures dropped (113 rows).
- OR [95% CI], Hour 66 -> fixed effects: rise 3.99 [2.23, 7.12] -> 3.15 [1.77, 5.60]; above record 4.22 [2.22, 8.00] -> 3.90 [2.21, 6.88]; area 0.78 -> 0.85 [0.68, 1.07]; 1-h rise 0.93 -> 0.99.
- Conclusion holds under the pre-set rule. Rise shrinks modestly: part of the Hour 66 effect is between floods. Area effect weak (CI includes 1 here and in the test-only check).

## 2026-12-03 - Hour 68 decisions (before fitting)
- Robustness of the Hour 66 primary model; all variants in data/table_robustness.csv, including any that look worse.
- A: baseline, all floods. B: baseline, test floods (should reproduce the Hour 66 test-only fit).
- C: 3-hour gaps, test floods only (development has no v2 3-hour flag). fail counts only if the archive gap was >= 3 h; 1-3 h gaps become 0, including 18 gauges with a 1-3 h gap and no live record (blank in the main model). Uses the live class found for the >= 1 h gap. Compared with B.
- D: rise as share of prior record = rise / (prior record - pre-flood level), log2, replacing log1p(rise). "rise / prior record" was not used because stage datums are arbitrary. Rows with share <= 0 dropped. above_record is kept; it equals share > 1.
- E: excluding gauges with any USGS-inserted value (stands in for "inserted-crest-only cases"). Dev inserted counts from census_mine_dev_rerun.csv.
- "Holds" = rise-type OR above 1 with 95% CI excluding 1. Non-converged variants reported as not estimable.
- code/robustness.py written by Claude (Anthropic).

## 2026-12-03 - Hour 68 results
- Rise effect holds in all 5 variants (data/table_robustness.csv). B reproduces the Hour 66 test-only fit (3.252).
- C 3-h gaps (test): rise 5.33 [2.14, 13.30], above record 6.35 [2.54, 15.87]; 83 failures. Stronger than B.
- D share of prior record: log2 share 1.52 [1.18, 1.96] per doubling; above record 4.25 [2.03, 8.90].
- E no inserted values: rise 2.83 [1.25, 6.40], above record 2.70 [1.62, 4.53]; only 60 of 148 failures remain (inserted crests mostly fall in failure gaps).

## 2026-12-03 - Hour 69 decisions (before running)
- Kaplan-Meier on big-rise gauges (rise >= 20 ft), dev + test, fail not blank, above_record known.
- Time = feet risen above the pre-flood level (window max - rise). Failed: at the last reading before the dark gap. Not failed: censored at the crest (rise_ft).
- Last reading: test from census_live.csv; dev from census_mine_dev_rerun.csv when its gap matches the v2 gap, otherwise read from the raw file (3 gauges).
- Groups: crest above vs not above the prior record. The log-rank test is Hour 70.
- Limitation: the group uses the archived crest, which can be understated for gauges that failed, so some failed gauges may be put in the "not above" group. Gauges whose crest is above the record also tend to have bigger rises, so the curves partly reflect rise size.
- code/survival_km.py written by Claude (Anthropic).
- lifelines could not be installed (needs pandas < 3, no build for Python 3.15), so survival_km.py computes Kaplan-Meier itself (product-limit, Greenwood log-log CI); checked against lifelines 0.30 on the same data.

## 2026-12-03 - Hour 69 results
- 185 big-rise gauges, 46 failed; 3 dev last readings read from raw files, none dropped. figs/km_feet_risen.png, data/survival_big_rise.csv.
- Still reporting at 10/20/30/40 ft risen: crest not above record (99 gauges, 17 failed) 0.98/0.95/0.77/0.56; above record (86 gauges, 29 failed) 0.98/0.87/0.59/0.45.
- Drop-out mostly after ~20 ft; the above-record curve falls faster. 40 ft values rest on few gauges. No test yet (Hour 70).

## 2026-12-03 - Hour 70 decisions (before running)
- H1b (gauges fail more once the river goes above the prior record) is from the guide, not my research plan: reported as a secondary analysis.
- Test 1: log-rank test on the Hour 69 curves (above vs not above prior record). Ignores clustering by flood, so its p-value is too optimistic.
- Test 2: log-rank stratified by flood (compares gauges only within the same flood); floods with only one group or no failures carry no comparison and are skipped.
- Report both. If neither shows a difference, say so plainly.
- lifelines unavailable (Python 3.15); code/logrank.py (written by Claude, Anthropic) checked against lifelines' logrank_test.

## 2026-12-03 - Hour 70 results
- Log-rank: chi2 4.35, p = 0.037; above-record gauges had 7.05 more failures than expected (185 gauges, 46 failed, 14 floods).
- Stratified by flood: chi2 3.68, p = 0.055; 5.80 more than expected (9 floods with both groups and a failure).
- Same direction in both; the flood-aware test is borderline, so H1b is suggestive, not conclusive. Consistent with the Hour 66 above_record OR (4.2).

## 2026-12-03 - Hour 71 decisions (before running)
- Leave-one-flood-out: Hour 66 primary model refit 24 times, each time without one flood; same rows, formula and flood-clustered errors.
- Recorded for each: rows and failures left, rise OR and 95% CI (data/loeo.csv).
- If dropping one flood makes the rise CI include 1, that flood is named in the paper.
- Non-converged fits reported as not estimable.
- code/loeo.py written by Claude (Anthropic).
- Committed after running loeo.py (results seen before the commit); the decisions above were written before running.

## 2026-12-03 - Hour 71 results
- 24 refits, all converged (data/loeo.csv). Rise OR range 3.31 (without 2018_florence) to 5.05 (without 2022_ian); all-floods 3.99.
- No refit has a CI including 1 (lowest lower bound 1.75, without Florence), so no flood decides the result.
- Without Harvey: 3.97. Without Ida (largest, 2559 rows): 4.75.
- Dot plot: figs/loeo_rise_or.png (code/plot_loeo.py).
- Largest moves: without 2022_ian 5.05 (up), without 2018_florence 3.31 (down). Appendix v0 (paper/appendix_v0.docx) holds the LOEO plot, robustness, fixed-effects and log-rank table.

Ian check: 3 of the small-rise failures were 75-min gaps about five days before the crest (02198500 has no gap over 60 min in the raw file; cause not found). Consistent with short off-rise gaps counting as failures; 3-h variant (Hour 68) is the check. No rule change.

## 2026-12-03 - Hour 72 decisions (before running)
- H5 test with code/h5_limits.py (written by AI): failure rate when the crest reached the equipment limit vs not (dev and test, flood-clustered OR); among failures, share with last reading below own limit, share whose crest never reached it, share at/above NWS flood stage; sensitivity without limits that changed during the flood.
- H5 rule (Part 4), applied on test floods in this order: (1) Unresolved if fewer than 10 test gauges reach their limit, or many limits look post-flood; (2) otherwise Supported or Contradicted as written.
- "Many limits look post-flood" = more than half of the test gauges that reached their limit had the limit change during the flood.
- "Failures below the limit" = last reading before the dark gap below the gauge's own limit (as in the pilot's "stopped reporting below it").
- Known before running (from the limits only, not failure data): all 29 test gauges that reached their limit had a mid-flood limit change, so H5 is expected to be unresolved whatever the failure numbers show, and the sensitivity check has no gauges left at the limit (not estimable).
- Descriptive shares and the clustered OR are reported either way.

## 2026-12-03 - Hour 72 results
- H5 verdict: UNRESOLVED under the pre-set rule (28/28 test gauges reaching their limit had a mid-flood limit change). Descriptive shares only.
- Test: failed 16/28 (57%) when the crest reached the limit vs 112/5860 (2%) when not (unadjusted clustered OR 68.4 [28.9, 162.3]; exploratory). Dev: 7/10 vs 21/319.
- Failures with last reading below own limit: test 123/128 (96%), dev 25/28. Crest never reached limit: test 112/128, dev 21/28.
- Failures at/above NWS flood stage: test 19/46, dev 10/15 (pilot 11/14).
- Sensitivity without changed limits: not estimable (no gauges left at the limit), as expected.

## 2026-12-04 - Hour 73 results
- Figure 2 (figs/fig2_forest.png/.pdf): forest plot of the Table 2 main model (data/table2_main.csv), flood-clustered 95% CIs. Figure 3 (figs/fig3_km.png/.pdf): Kaplan-Meier curves, crest above vs within prior record (data/survival_big_rise.csv), with plain and flood-stratified log-rank p (data/logrank_results.csv).
- Made by code/make_figs_2_3.py (written by AI). It reads the saved result files and does not refit, so the figures match Table 2 and Hours 69-70. lifelines does not install on Python 3.15, so it reuses the Kaplan-Meier function from survival_km.py.
- Colour-blind check with code/cvd_check.py (daltonlens) instead of the Coblis website, so it can be re-run: curves and markers stay distinct under protan, deutan and tritan simulation (figs/fig2_forest_cvd.png, figs/fig3_km_cvd.png). Okabe-Ito colours; KM lines also solid vs dashed.
- Figures committed in 16bd1cb. No result or rule changes.

## 2026-12-04 - Hour 75 K3
- H1 SUPPORTED on test floods (Part 4 rule unchanged): OR 17.41 [9.43, 32.14], 8 floods with big rises (minimum 8). data/k3_h1_results.csv.

## 2026-12-04 - Hour 78 detector spec (before building)
- detector_spec.md v0: inputs limited to data available at time t; outputs OK or ALARM (SILENT, FROZEN, UNDER_READ, IMPLAUSIBLE) every 15 min; starting thresholds to be tuned on dev floods only and locked in thresholds.json before any test flood is replayed.
- Success rule = H3 (Part 4), unchanged.
- Decision: lead time = crest time at next downstream gauge minus alarm time, so positive = alarm came first (the guide had the opposite sign).

## 2026-12-04 - Hour 79 silence rule
- silent_alarm uses 2 x usual interval (spec and guide); the pilot gd_live_rules.py used 3x.
- Hunt test expects 09:50 UTC with a 15-min floor (09:35 last reading + 15 min). The guide's 09:45 is the no-floor value. Iowa State's inserted 37.52 ft crest at 10:10 UTC is removed, as in Hour 26.

## 2026-12-04 - Hour 79 silence floor chosen (dev floods only)
- Downloaded dev live feeds (code/pull_live_dev.py): 348 saved, 11 no live record. 324 dev gauge-floods usable.
- data/silence_floor_dev.csv: false alarms per 100 calm gauge-days 1.41 / 0.43 / 0.32 and failures caught 11 / 10 / 9 of 34 for 15 / 30 / 60-min floors.
- Chosen: 30 min. Cuts false alarms by 70% vs 15 min for one fewer catch; 60 min gains little and delays every alarm 30 min (Hunt 10:35, after the estimated crest). No test flood used.

## 2026-12-04 - Hour 80 frozen rule (dev floods only)
- frozen_alarm added to gd_detect.py. Guide's start (8 readings within 0.05 ft, rising 0.5 ft before) caught 4/10 of my FROZEN gauges, fired on 2 of 20 calm low-flow gauges and gave 9.15 false alarms per 100 calm gauge-days.
- Tried 48 settings (data/frozen_tuning_dev.csv). Chosen: within 0.10 ft for >= 2 h (4+ readings), rise 0.5 ft in 3 h before, and >= 3 ft above the 24-h low (in flood). 8/10 caught, 0/20 calm low-flow, 4.98 false alarms per 100 calm gauge-days.
- Rejected 0.25 ft / 1 h: 9/10 caught but 42.81 false alarms per 100 gauge-days.
- Limitation: 71 of 290 healthy gauges still get a false alarm (flat natural crests); the upstream-neighbour check should address this. Chosen on only 10 FROZEN gauges, so the test floods will show whether it holds.

## 2026-12-05 - Hour 81 implausible rule (dev floods only)
- implausible_alarm added to gd_detect.py (from gd_live_rules.implausible_alarms): negative (< -0.5 ft), above ceiling = max(op max, prior record) + 2 ft (guide), one-step spike > 15 ft that comes back.
- Unit tests (test_implausible.py): 1310.71 and negative alarm; Kerrville flash rise does not (its 94.5 ft error at 09:30 UTC does).
- Dev run 1 (guide rule): 70 episodes, 11 real water. All 11 were record floods climbing past the ceiling gradually (e.g. WCAN7 ceiling 11.03 ft, crest 22.87 ft). Change: above-ceiling must also be > 15 ft above the last good reading. Run 2: 58 episodes, 0 real water, about 1 real error lost.
- Checked the 22 negative episodes by eye: 9 were error codes (-91 to -961 ft), SSLS1 and NFSN7 were sudden one-reading drops (glitches), but BSJT2 and JCIT2 sit steadily at -0.5 to -0.7 ft (real low water). Change: a negative must also be > 1 ft below the last good reading, or below -50 ft. Run 3: 49 episodes, all confirmed wrong, 0 real water.
- Unit tests added for both changes (gradual record flood; steady low flow below 0 vs sudden drop).

## 2026-12-05 - Hour 82 neighbours (NLDI)
- code/nldi_neighbours.py: USGS NLDI upstream (UM) and downstream (DM) mainstem NWIS sites within 100 km; data/neighbours.csv. Guadalupe order verified (Hunt -> Kerrville abv Bear Ck -> Kerrville -> Center Point -> Comfort).
- Distance is straight-line between gauges (NLDI gives no river distance); mainstem only.
- HTTP 429 (rate limited) during the dev run: added 2 s pacing and back-off. For test-flood gauges added --fast: coordinates from site_meta.csv, upstream only (downstream among my gauges by reversing upstream lists), only gauges with a live file. Result: 3,511 gauges requested, 75,791 rows, 3,589 gauges with a neighbour (2,884 upstream, 3,454 downstream).
- Gauges without a live file have no neighbours (the detector cannot run on them).
- travel_times.py rerun so test gauges get travel times (still measured on dev floods only).

## 2026-12-05 - Hour 83 under-read rule (dev floods only)
- under_read_alarm added. Guide's literal rule (no travel time) fired at Center Point 11:15 UTC, before the wave arrived; added a travel-time lag, a sustained upstream rise, and ignoring implausible upstream readings (Kerrville 94.5 ft error).
- travel_times.py: crest lag per neighbour pair from dev floods (32 measured, 137 estimated from each flood's median speed; 2 lags < 1 km/h dropped). Rough: Center Point estimated 2.33 h vs ~0.75 h observed on 4 Jul 2025.
- Tried 81 settings (data/under_read_tuning_dev.csv). Changed only R (10 -> 15 ft): false alarms per 100 calm gauge-days 1.78 -> 0.65 (10 -> 4 of 96 healthy gauges). Kept F 0.3, 1 h, travel x1: R 15 with any F and x0.5-1.5 gives 0.49-0.81, so the extra changes were driven by Center Point alone (overfitting risk).
- Center Point caught at 14:00 UTC (1.5 h after the crest); with travel x0.5 it would be 12:45 (sensitivity check).
- Limitation: only 1 catchable labelled under-read gauge (08074000's straight-line filled values are not an upstream mismatch). Stage, not flow, is compared.

## 2026-12-05 - Hour 84 replay harness (dev floods only)
- code/replay.py: steps each dev gauge-flood every 15 min through all four rules with past data only; upstream = nearest neighbour with live data; known inserted readings (data/known_inserted_live.csv: Hunt 37.52 ft) removed.
- Guadalupe: Hunt SILENT 10:05 UTC (5:05 am CDT); Kerrville IMPLAUSIBLE 94.5 ft 09:30; Center Point UNDER_READ 14:00; Center Point FROZEN 8 Jul 00:15 (known false alarm after reset).
- Reading the texas + harvey log by eye (123 alarms) found three problems, fixed on dev data: (1) repeats of one problem counted as separate alarms -> same rule on same gauge within 6 h = one episode; (2) FROZEN fired on feeds stuck at 1310.71 ft -> frozen skips impossible levels (Hours 23-24 rule: that is IMPLAUSIBLE); (3) a spike "confirmed" by a reading 20 h later (NSBT2) -> next reading must arrive within 1 h.
- Known weakness: FROZEN fires on slow, flat Harvey bayou crests.

## 2026-12-05 - Hour 85 thresholds LOCKED (all 7 dev floods)
- tune_lock_dev.py: baseline all four rules F1 0.24 (P 0.16, R 0.51, 6.95 false/100 calm gauge-days); 35 failure episodes, 1,898 calm gauge-days. Only FROZEN settings moved F1; others within 0.24-0.25 -> kept current values (ties -> simpler).
- tune_frozen_combo_dev.py (decision rule set before running: keep FROZEN only if best F1 >= SILENT+IMPLAUSIBLE alone, 0.38): best FROZEN 0.05 ft, 2 h, 6 ft -> F1 0.40 -> FROZEN kept with these values (was 0.10 ft, 3 ft).
- UNDER_READ left out of the locked detector (no hits; F1 0.40 with or without it).
- Locked detector: SILENT + FROZEN + IMPLAUSIBLE. Dev scores: P 0.34, R 0.49, F1 0.40, 2.27 false alarms per 100 calm gauge-days. data/thresholds.json written from gd_detect.py; replay.py refuses test floods unless it is locked and matches.
- Precision is a lower bound (live-only failures are not labelled).
- Spec v1: "How it is judged" updated to match metrics.py (Hour 87). Lead time is now USGS crest time at the gauge minus alarm (was crest at the next downstream gauge, Hour 78), because many gauges have no downstream neighbour with data.

## 2026-12-05 - Hour 86 baselines (dev floods, locked detector)
- baselines.py: locked detector vs plain missing-data flag (gap >= 1 h), range check (below operational minimum or above prior record), silence rule alone; scored with metrics.py.
- F1: detector 0.40 (P 0.34, R 0.49, 2.27 false/100 calm gauge-days), plain flag 0.24, range check 0.30 (highest recall 0.63, 5.58 false/100), silence only 0.32 (P 0.53).
- Flood bootstrap preview (1,000 resamples, dev only): detector F1 beats plain flag 99.7%, range check 96.1%, silence only 68.7%. Real H3 test is on test floods, once.

## 2026-12-05 - Post-lock bug fix: FROZEN ignored error readings (before any test flood)
- Found by the calm-data stress test (Hour 88): after one impossible reading (e.g. -657.5 ft), frozen_alarm's "in flood" and "rising before" checks measured from it, so normal flat readings looked like a 650 ft rise. Also in dev floods (OHBT2: -873.82 ft then a false FROZEN at 4.11 ft).
- Fix: frozen_alarm ignores readings implausible_flags already marks. No thresholds changed; thresholds.json and the tag unchanged; no test flood used.
- test_frozen.py: error reading no longer fakes a flood (191 -> 0 false alarms); Cypress Creek still caught at 128.05 ft; calm low flow quiet.
- Dev baselines before -> after: DETECTOR alarm episodes 73 -> 70, precision 0.34 -> 0.36, recall 0.49 -> 0.49, F1 0.40 -> 0.41, false alarms per 100 calm gauge-days 2.27 -> 2.11. Bootstrap: beats plain flag 99.7% -> 99.8%, range check 96.1% -> 97.0%, silence only 68.7% -> 70.3% (before: data/baselines_dev_prefix.csv).

## 2026-12-05 - Hour 88 calm-data stress test (locked detector)
- calm_stress.py: Iowa State live feed, 1-31 Oct 2026 (chosen in advance), 50 random census gauges (seed 2026), 1,392 gauge-days; locked detector; every alarm counts as false; no re-tuning.
- Before the FROZEN fix: 16 alarm episodes, 1.15 per 100 gauge-days (SILENT 2, FROZEN 4, IMPLAUSIBLE 10); all 4 FROZEN alarms followed an impossible negative reading (the bug).
- After the fix: 12 episodes on 7 gauges, 0.86 per 100 gauge-days (SILENT 2 = 0.14, FROZEN 0 = 0.00, IMPLAUSIBLE 10 = 0.72).
- All IMPLAUSIBLE alarms were real impossible readings (-131.39, -99.99, 422.76, 615 ft; TMRN4 one per day at 10:00 UTC): sensor errors on calm days, not false detections. SILENT's 2 followed small 0.5 ft rises (genuinely false: 0.14 per 100 gauge-days).
- Pre-fix calm results (data/calm_stress_*_prefix.csv) were rebuilt from the console output of the first run, because the files were overwritten by the post-fix rerun.

## Hours 89-91 (5 Dec 2026)
- Hour 89: Guadalupe 4 July 2025 timeline with the locked detector (paper/guadalupe_timeline.md). Replayed Hunt,
  Kerrville, Center Point, Comfort: Kerrville IMPLAUSIBLE 4:30 am CDT, Hunt SILENT 5:05 am CDT; no locked alarm at
  Center Point or Comfort.
- Hour 90: detector methods (paper/methods_detector_v0.md) and flowchart (figs/fig_detector_flowchart.png,
  code/make_flowchart.py).
- Hour 91: pytest setup (pytest.ini), code/test_locked.py (code matches thresholds.json; Hunt fires 10:05 UTC),
  out-of-date docstrings fixed in gd_detect.py. All tests pass.
- Note on dev scores: thresholds.json stores the dev scores from the lock (F1 0.40); after the post-lock FROZEN bug
  fix, which changed no thresholds, dev F1 was 0.41 (data/baselines_dev.csv). Use the post-fix numbers in Results.

  ## Hour 94 (6 Dec 2026): virtual-gauge models, pre-test decision
- Fitted all 451 pair-floods (355 pairs) on training floods only (code/fit_vg.py). Lag median 2.25 h (37 at the
  12 h limit); lag vs Hour 83 travel time r = 0.49; linear models: training RMSE median 1.27 ft,
  leave-one-flood-out crest error median 0.99 ft, 344 of 451 within 2 ft.
- Decision, made before any test scoring: linear model for every pair. Under the planned rule, quadratic won in
  155 pairs, but 104 curved downward and 62 turned over inside their own training range (code/check_quad.py,
  data/vg_quad_check.csv), so they predict a lower downstream stage for a bigger upstream flood. Example:
  Kerrville -> Center Point (training max 14.65 ft) peaks at 23.6 ft when Kerrville reaches 20 ft, and would
  give about 11.8 ft at the 4 Jul 2025 Kerrville crest of 34.29 ft (survey 39.61 ft). Quadratic coefficients
  are kept in vg_models.json for a sensitivity check only.

  ## Hours 95-98 (6 Dec 2026): virtual gauge on test floods, K5
- K5 UNRESOLVED. On 417 test pair-floods (12 floods) the fitted model's median |crest error| was 1.51 ft
  (95% flood-bootstrap CI 1.31-2.12), meeting the 2 ft / 3 ft limits, but it beat both hold-last-value and naive
  transfer in only 66% of pairs (rule: 80%). Error grows with rise size: 1.37 ft (< 10 ft), 1.69 ft (10-20 ft),
  5.37 ft (> 20 ft).
- 90% intervals were too narrow: 63.9% of hidden points and 60.2% of crests inside. Training residuals
  understate error on new floods, worst at crests.
- Center Point 4 Jul 2025: estimate 57.92 ft vs survey 39.61 ft (+18.31 ft, 15 min late); live feed ~21 ft.
  Kerrville reached 2.3x its highest training stage, so the model was extrapolating.
- No test pair rose faster than 3 ft/h on average (max 2.84, median 0.26), so the speed breakdown has two groups.

## Hour 101 (6 Dec 2026): test run
- Locked detector and baselines run once on 17 test floods (6,775 gauge-floods; 5,339 with live data), 448 min.
  Output committed before scoring. Detector code unchanged since e49d6fe, thresholds since ab836e9
  (test_run_info.json records the later commit at the end of the run).
- DarkWatch live evaluation (21 Nov-6 Dec 2026, 166 gauges): 1 alarm (FROZEN, 11023000), a false alarm by
  the USGS record (river really was flat near its crest).

  ## Hours 102-103 (6 Dec 2026): test scoring, K4
- K4 CONTRADICTED. On 17 test floods (213 failure episodes on 130 gauges; 87,372 calm gauge-days) the locked
  detector scored F1 0.06 (95% flood-bootstrap CI 0.04-0.10; precision 0.04, recall 0.11), against 0.40 on dev
  floods. It beat the plain missing-data flag in 87.6% of resamples but the silence rule alone in only 18.2%
  and the range check in 17.4% (rule: >= 50% against both silence-only and plain flag). All F1 differences'
  95% intervals include 0.
- Fewer false alarms than on dev floods (0.99 vs 2.27 per 100 calm gauge-days); median lead 6.6 h when it hit.
  Ingest-gap sensitivity check: same conclusion.
- Error analysis: 189 of 213 failure episodes missed; 918 of 952 alarm episodes false.
## Hour 104 post-hoc (6 Dec 2026): false alarms checked against the archive
- Exploratory, after scoring; does not change K4. 790 of 913 checkable "false" alarm episodes (87%) flagged a
  real live-feed problem: 719/720 IMPLAUSIBLE values removed or corrected by USGS, 66 real live silences outside
  rise/crest, 5 stuck feeds. Genuinely false: 123, nearly all FROZEN on flat rivers (122/132). Without SILENT: 85%.
  One gauge (Debby 03078000) gives 91 episodes from a glitch repeating every 8 h.

## 6 Dec 2026: paper files
- Renamed the virtual-gauge working list to paper/limitations_notes.md; paper/limitations.md is now the Hour 114
  Limitations section.

  10 Dec 2026, Hour 118 reproducibility run: the development live census (census_live_dev.csv, 2 Dec) predated the dev live-feed download (4 Dec, Hour 79), so 314 dev gauge-floods had no live data and 33 dark gauges were UNRESOLVED. Re-ran run_dev_census.py and every analysis that uses development floods. Test-flood results and all five verdicts are unchanged. Thresholds stay as locked on 5 Dec; development detector scores were recomputed with the updated census.

## 27 Dec 2026: paper corrections (no analysis re-run, no verdict changed)
- Failure definition in Methods and H1 now matches Table A5: archive-dark AND live feed failed; live-only outages not counted.
- H1 decision rule credited to the project guide (committed 28 Nov 2026), not prereg.md. README prereg.md row corrected.
- Hold-last-value crest error is now 8.65 ft on the same 417 pairs as the other methods (was 8.75 ft on 421 pairs).
- H2: removing network-wide silences excluded no cases; 33.9% is 78 of 230, with the 13 UNRESOLVED cases added back.
- Center Point live feed: peaked at 30.51 ft, then read about 19-21 ft (was "about 21 ft").
- Table A2, 3-hour rule CI now 2.14-13.30, matching the text. verdicts.md development F1 now 0.43.
- Table A5: added four rows (H4 regression baseline, H4 decision rule, interval coverage, flood-selection rules added 26 Nov).

## 27 Dec 2026: broader H1 failure definition (post hoc, added after mentor feedback, 13 Dec 2026)
- code/h1_broad_check.py: also counts live-only gaps of 1 h or more; test gauges with live data only.
- Shared ingest gaps left out: 19/95 vs 117/3421, OR 7.1 (3.3-15.2). Kept in: 24/95 vs 410/3421, OR 2.5 (1.2-5.3).
- Original definition on the same gauges: 18/95 vs 50/3421, OR 15.8 (7.8-31.9). H1 verdict unchanged.
- This entry was written after seeing the results. An earlier AI re-check gave 7.2 (3.3-15.7).

## 27 Dec 2026: second-rater draw (before any second-rater labels were received)
- Drew 50 of the 150 hand-check cases (dark_ext left out) with pandas sample, random_state=2028. Codes K01-K50 in draw order.
- Prof. Krajewski gets K01-K10 (limited availability). A second rater will be asked to rate all 50.
- Raters see plots, gap lists and the labeling guide, not my labels, the rule's answers or the original case numbers.
- Packet assembled by Claude from my existing plots and gap lists. The key stays private until ratings are back.

## 28 Dec 2026: Naselle (12010000 / NASW1) flood-warning check
- Source: Iowa State VTEC archive, by county (WAC049) and by point (46.37, -123.74), 18-28 Dec 2026. 
- No river flood warning, watch or advisory found. High Wind Warning (PQR #6) 24 Dec 03:00-18:00 UTC covered the first gap.
- Coastal Flood Advisory (PQR #11) 24 Dec 17:00 to 25 Dec 00:00 UTC overlapped the second gap; it is not a river alert.
- Classed as a live-feed outage on a rising river, no flood warning. Cause unknown; wind is possible but not confirmed.

## 28 Dec 2026: unit flow plan, final version (post hoc, after mentor feedback 13 Dec 2026)
Written before pulling any flow data. Replaces any earlier draft. Checked with simulated flows on my real gauge rows (by Claude). H1 verdict unchanged.
- q = peak flow (ft3/s, USGS 00060) / drainage area (sq mi). Same rules for failed and healthy gauges.
- Peak: annual peak dated inside the flood window (+/- 1 day), otherwise the highest 15-minute flow in the window. Source recorded.
- Annual peak with month but no day: used if the flood window touches that month, flagged, checked by hand.
- WEAK flag: peak is from 15-minute flow AND the gauge was archive-dark or its flow record is missing at the stage crest.
- ESTIMATED kept. Regulated or dam-failure peaks kept, left out in a check. Zero or negative flow excluded. 20 largest q values checked by hand.
- Missing q counted separately for failed and healthy gauges.
- Table (test floods): failure rate in 5 separate groups: lowest quarter, 2nd, 3rd, top quarter without the top 5%, top 5%.
  Repeated for small, medium and large basins (thirds by area), with groups set within each third. Small cells are descriptive only.
- Models, all floods, exactly the same rows, errors clustered by flood:
  A: fail ~ log1p(rise_ft) + max_rise_1h_ft + log10_area + above_record
  B: fail ~ log(q) + max_rise_1h_ft + log10_area + above_record
  Odds ratios per 1 standard deviation (to compare A and B) and per doubling of q.
- HOLDS if the odds ratio for log(q) is above 1 and BOTH 95% intervals exclude 1: flood-clustered, and flood bootstrap (1,000 resamples, seed 2026).
  If only one does: "suggestive". If neither: "not shown". An interval fully below 1: "opposite direction". Reported either way.
- Checks (none can change the verdict): WEAK rows left out; WEAK rows set to that water year's annual peak (upper limit);
  annual-peak rows only; test floods only; no regulated peaks; without max_rise_1h_ft; flood fixed effects;
  flood ratio (peak / median annual peak from at least 10 earlier water years) in place of q.
- Known limits: with area in the model, q and raw peak flow give the same odds ratio. Flow is computed from stage, so it is not independent of rise.
- Prof. Krajewski has not yet confirmed these exact choices.

## 28 Dec 2026: unit flow plan, amendment 1 (before pulling any test-flood flow data)
Prompted by a 4-gauge check on the Texas development flood only (Hunt, Kerrville, Center Point, Comfort).
- Center Point's flow record stops at 539 ft3/s before the crest and it has no annual peaks, so its q would be far too low.
- WEAK is now defined from the flow record alone, same rule for every gauge: peak comes from 15-minute flow and the record goes silent
  right before or after its highest value for more than max(60 min, 3.5 x usual interval). A USGS-inserted crest (DAYUNKNOWN) is not WEAK.
- MAIN MODEL CHANGE: WEAK rows are left out of models A and B and the table. All rows, WEAK included, is now a check.
  Reason: in simulations with large losses, keeping them missed a true odds ratio of 1.5 every time and often reversed it.
- If more than half of the failures are WEAK or have no q, the result is "cannot tell", whatever the odds ratio.
- "No regulated peaks" check leaves out REGULATED and dam-failure flags; UNKNOWNREGULATION is kept.
- Hunt: USGS now gives 234,000 ft3/s (REVISED, DAYUNKNOWN), so q is about 813. The project guide's 315,000 is not used.
- Everything else in the plan is unchanged.

## 28 Dec 2026: unit flow plan, amendment 2 (after a data check, before seeing any result)
The check did not show which gauges failed. Found while re-checking code/unit_flow.py.
- Some USGS annual peaks are flagged MAXDAILYMEAN (a daily average, not a peak). The 15-minute flow is used when it is higher.
- For any other annual peak, the 15-minute flow is used if it is more than 10% higher. Together these change 60 gauge-floods.
- Annual peaks must be dated from the day before the flood's start to its end date (was one day after the end).
  This matches the census window in U.S. local time.
- Hand check: where the annual and 15-minute peaks agree within 10%, that counts as the flow check. The others are checked by hand.
- Everything else is unchanged.

## 28 Dec 2026: unit flow result (post hoc; plan and amendments 1-2 were pushed before this run)
- VERDICT: HOLDS. Odds ratio for log(q) per 1 SD: 3.20 (flood-clustered 1.93-5.30; flood bootstrap 2.00-6.02).
  Same rows, feet of rise: 3.09 (1.88-5.10; bootstrap 1.88-6.38). 4,989 gauge-floods, 134 failures, 24 floods.
- Each doubling of q multiplies the odds of failure by 1.49.
- Test floods: 0.9% failed in the lowest quarter of q (12 of 1,288), 7.0% in the top 5% (18 of 258).
- 45 of 184 failures could not be used (39 with no q, 6 WEAK).
- All 8 checks point the same way (odds ratios 2.53 to 3.34, every interval above 1). Test floods only: 2.74 (1.32-5.72).
- Small basins level off at the top (4.4%, then 4.7% with 4 failures).
- 5 unusual peaks were checked by Claude against nearby gauges and past peaks, not on the USGS site. None were changed.
- H1 verdict unchanged.

## 29 Dec 2026: DarkWatch final run, plan and cut-off (written before the final run)
- CUT-OFF: the paper uses polls up to 15 January 2027, 23:59 UTC. The final run is on or after 16 January. My earlier plan said 9 January,
  but that was never logged here; I moved it later to collect 6 more days, not because of any result. Later polls are not used.
- One final run of the locked detector. Thresholds and rules stay as locked on 5 Dec 2026. They will not be changed to catch any outage.
- ALREADY SEEN: detector results for 21 Nov-6 Dec (1 alarm, false). Outage review up to 24 Dec (5 candidates: 3 at 12010000,
  1 at 12200500, 1 at 12061500), and preliminary delay and reliability numbers up to 24 Dec. Detector alarms after 6 Dec have not been looked at.
- Outage review (code/darkwatch_review.py, rules unchanged since Hour 63): every candidate is checked by hand. KEEP = the live feed had nothing
  new for over 3 times the gauge's usual interval while the river rose, and neither my logger nor a shared gap explains it.
  Otherwise DROP, with the reason. For each I note any river flood warning and whether the USGS record was later filled in.
- Detector (code/darkwatch_eval.py --verify): I report the number of alarms, how many the USGS record confirms, and how many kept outages it caught.
- Delay: share of gauge checks where the newest reading was over 30 minutes old, and the median age for a typical gauge.
  This covers the USGS live service only, not when the Weather Service received the data.
- Reliability: share of 15-minute slots with a poll, given separately for 21-28 Nov and from 28 Nov on. Goal: 95%.
- The result is reported whatever it is, including zero confirmed alarms. No H1-H5 verdict changes.
- Code: added the cut-off to darkwatch_log.py, and an --until option to darkwatch_review.py and darkwatch_eval.py (changes by Claude).
  Check: with --until 24 Dec the review gives the same 5 candidates as before.

## 29 Dec 2026: three quick checks (post hoc, no verdict changed)
Not planned in advance: I had already seen approximate answers in my 24 Dec guide, and Claude ran the script to test it before I did.
- Script: code/quick_checks.py (written by Claude). Output: results/quick_checks.txt. Flood bootstrap 1,000 resamples, seed 2026.
- H2 with my own hand labels (100 random dark cases, 78 judged): 21 of 78 wrong but alive = 26.9% (95% CI 18.3-37.7),
  against 35.9% (78 of 217) from the classifier. On the same 78 cases the classifier finds 29, and we agree on 64. H2 still passes, narrowly.
- Virtual gauge range from the other floods' errors: about +/-6.3 ft holds 378 of 417 crests (90.6%; flood bootstrap 81.6-93.6),
  against 60.2% for the range in the paper. It fails on rises of 20 ft or more (14 of 25) and at Center Point (18.3 ft miss).
- Basin size: median crest error 6.51 ft when the upstream gauge drains under 20% of the downstream area (16 pairs), 1.17 ft at 80-100% (132 pairs).
  Under 60% minus 60% or more: +0.60 ft (flood bootstrap -0.43 to +0.97), so the split at 60% is not clear. 410 of 417 pairs used.
- The guide's pair counts (14 and 116) were lower because its script dropped a leading zero from longer gauge numbers. These counts replace them.

## 29 Dec 2026: plan for hand-checking 25 small-rise healthy gauges (post hoc, written before drawing or plotting them)
Why: the 50 healthy gauges in my first hand check all rose 20 ft or more, so they cannot show how often the archive rule
misses failures on small rises. Most gauges in the test floods rose under 5 ft.
- Script: code/small_rise_check.py (written by Claude, tested on made-up data only). Seed 20261229.
- Pool: test-flood gauges that are not archive-dark (no gap of 60 min or more during the rise), rose under 5 ft and have at least 10 live readings: 3,322 gauge-events.
  The other 932 small-rise gauges have no usable live data, so I could only call them unclear. They are left out, and the result does not cover them.
- 25 drawn at random, split across floods by their share of the pool, as in the first check. Case names s001-s025.
- Same protocol (paper/hand_check_protocol.md) and same plots. I do not look at the classifier's answer before labelling.
- A miss is any real_failure label. I report misses with a 95% Wilson range, and unclear cases three ways, as before.
- Limits known now: UNDER_READ needs the live peak to be over 2 ft too low and FROZEN needs it to be 0.5 ft below the crest,
  so both are harder to reach on a small rise. 25 cases give a wide range (even 0 misses would allow up to about 13%).
- The result is reported whatever it is. No H1-H5 verdict changes.

## 12/29 s001 (small-rise check, noted after viewing): "below pre-flood level" in IMPLAUSIBLE
doesn't say which feed's level. I compare live with its own pre-flood level for s001-s025.
s001 has a steady live-archive offset (about 3.7-4 ft), like c054. Labeled UNDER_READ ? under
the written rules. Rule wording unchanged. Offset misses will also be counted separately.
doesn't change the miss count for s001.

## 30 Dec 2026: second-rater packet (before any second-rater labels were received)
- Built RadioSilence_50_cases.pdf (made by Claude): cases K01-K50 from the 27 Dec draw, same rules as my protocol in plainer words.
- It adds four worked examples from outside the 50, showing my labels (c107, c008, c042, c036). Prof. Krajewski's packet did not have these four.
- K11 reports hourly, so normal 60-minute spacing is not listed as a gap. K25 reports at uneven times, so the page says its coverage figures are unreliable. I treated both the same way when I labeled them.
- 9 of the 50 have no live record, so the rules lead straight to "unclear". I will report agreement and kappa with and without them.

12/30 s009 (small-rise check, noted after viewing): rise_ft is highest minus lowest reading, so a river that only falls can enter the small-rise pool. The protocol has no rule for a case with no climb. Labeled no_failure ? and will treat similar cases the same way. Rule wording unchanged. 

12/30 s010 (small-rise check, noted after viewing): steady live-archive offset of about 70.7 ft, like c054 and s001. Labeled IMPLAUSIBLE ? under the written rules. Rule unchanged. Both misses in this check (s001, s010) are steady offsets; reported as labeled, with the offset count given separately.

12/30 Result: hand check of 25 small-rise healthy gauges (post hoc, plan logged 12/29 before plotting)
- Missed: 2 of 25 = 8.0% (95% Wilson CI 2.2-25.0%). No unclear cases; 4 marked ?.
- Both misses (s001 UNDER_READ, s010 IMPLAUSIBLE) are steady live-archive height offsets, likely a height reference difference. No case showed a clear flood-caused failure.
- s009 only fell during the window, so it could not test the rule on a climb.
- First check (rises of 20 ft or more): 8 of 44 = 18.2% (9.5-32.0%). Ranges overlap; no claim that the rates differ.
- Covers only small-rise gauges with usable live data (3,322 of 4,254).
- I chose the labels from the plots. Claude drafted the reasons. No rule or verdict changes.

12/31 Correction to the 12/29 small-rise plan: the heading says it was written before drawing. The sample was committed at 19:04 and this plan at 19:13 on 29 Dec, so the plan was committed after the draw, but before any case was plotted or labeled.