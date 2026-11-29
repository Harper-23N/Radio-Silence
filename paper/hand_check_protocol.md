# Hand-Check Labelling Protocol
Version date: 11/28/2026  Written before opening any of the 150 plots.

## 1. What I look at
- Plot and data sources: USGS archive (blue) and Iowa State live feed (orange dashed line) from plot_gauge.py, in the flood's local time with --gap-min 20. Graphs are replotted zoomed in when scale hides detail.
- Time window: Flood's start to end in events.csv
- Crest value and where it comes from: Highest archive value in the window, including a USGS-inserted crest. If the archive stops while the river is rising and has no inserted crest, the true crest is marked unknown.
- "During the rise or crest" means: Begins at last low point before steady climb to the highest peak, judged by eye, ends at the crest. Problems in this period count, including a gap starting before the crest and running past it, or containing it. Problems completely before the climb or starting after the peak don't count.

## 2. Labels
- real_failure: Use when live feed was silent, frozen, too low, too high, or impossible during the rise or crest. Don't use when live feed stayed usable. Development example Helene 03479000, both feeds stop on a steep rise.
- inserted_crest_only: Use when an inserted crest point is the only oddity; neither feed has a gap of 60 min or more or a failure on the rise or crest. Don't use when real readings are missing around it. No example yet.
- maintenance: Use when there is direct evidence of maintenance (section 5). Don't use when only evidence is a gap. No example yet.
- ice: Use when there is direct evidence of ice (section 5). Don't use when the only evidence is the season or location. No example yet.
- data_removed_other: Use when the archive has a gap on the rise or crest, but the live feed stayed usable, and nothing shows maintenance or ice. Don't use when the live feed also failed. Development example of Texas 08150700 where live readings continue through the archive gap.
- no_failure: Use when neither feed has a problem on the rise or crest that meets these rules. Don't use when the live feed can't be checked (section 4). Development example of Helene 03467609 with both feeds continuous and matching.

## 3. Failure classes (real failures only)
- IMPLAUSIBLE: Impossible values make up most of the stretch: below -0.5 ft, error code such as 1310.71, 10 ft or more above the crest, or below pre-flood level. A flat line at an impossible level also counts here. Ex: Harvey 08072600
- FROZEN: Stays within 0.25 ft for at least 1.5 h, and at least 0.5 ft below the crest. Ex: Vermont 04290500
- SILENT: Live readings cover less than 50% of the stretch being judged. Ex: Helene 03479000
- UNDER_READ: Live peak is more than 2 ft below the crest. Ex: Texas 08166250
- WRONG_HIGH: live feed reads more than 3 ft above the archive at the same time or, during an archive gap, more than 3 ft above the crest for at least 60 min. Readings 10 ft or more above the crest are judged under IMPLAUSIBLE. No example yet.


I judge the live feed during the archive gap, or during the bad stretch if there isn't an archive gap. I check in this order, assigning the first match: IMPLAUSIBLE, FROZEN, SILENT, UNDER_READ, WRONG_HIGH.
No archive gap: Bad stretch must be at least 60 minutes for SILENT or IMPLAUSIBLE, and 1.5 h for FROZEN. A brief spike is noted but not considered a failure.

## 4. Hard cases
- Archive gap, but the live feed looks fine: data_removed_other because forecasters still had usable live readings.
- No usable live data (including UNRESOLVED): unclear, archive data written in the reason. Applies to dark and healthy cases. If unresolved turns out to have a usable plot, I'll label it normally.
- Failure only before or after the rise or crest: Not a failure, I'm only labelling what happened during the rise or crest, the other problem will be noted.
- Silent at the highest reading, with no inserted crest: if the live feed was also silent for 60 min or more and the river was rising when it stopped, real_failure:SILENT. I will write true crest unknown.
- More than one failure type: first match in section 3 order. The others that match will be named in the reason.
- 11/29 change after viewing began (no labels change because of this, suggested by Claude): Archive values marked ESTIMATED don't count as measured readings. I'll note them in the reason if a case has them and continue with using the live feed to judge failures.

## 5. Unsure cases and recording
- Evidence needed for maintenance or ice: needs USGS qualifier, station note or published notice covering that time. A gap alone is not enough.
- I put ? in `unsure` when a value is close to a cutoff, the rise period is hard to define, or two labels seem reasonable. I still try to provide the best label.
- "Unclear" label allowed: yes, allowed when data can't answer the question.
- What goes in `label` (including how I record the failure class): one label from section 2, or unclear. For failures, add the class. Ex: real_failure:IMPLAUSIBLE.
- What my one-line `reason` must include: one line saying what each feed did, when, at what stage, and how that compares with the crest.

## How results count
- Labels that count as a confirmed failure: real_failure only.
- Precision: real_failure among dark cases. data_removed_other cases will also be reported, since the archive gap is real in those.
- A healthy case counts as a miss when it's labelled real_failure.
- Unclear: reported as a count. I give each rate three ways, excluding these, counting them all as failures, counting none as failures.

## November 29, 2026 Revision, prompted by review of c004, added after viewing had begun. Applied to all cases.
- Lone reading rule: Lone reading is one archive reading with a break of at least 20 minutes before it, and either at least 20 minutes before the next reading or no later readings. If the whole break around it is 60 minutes or more, it's treated as one gap. The lone value still counts toward the crest.

- Judged stretch (cases with an archive gap): starts after the last archive reading before the gap and ends at crest time, or when the gap ends if that's earlier. Live readings at the same time as that last archive reading aren't inside the gap. For UNDER_READ specifically, live readings are counted up to 60 minutes after the crest, without going past the gap's end, to allow for timing differences.