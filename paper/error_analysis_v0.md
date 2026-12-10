# Error analysis (v0)

**Missed failures.** Of 10 randomly drawn missed failures, 4 were changes too small for the locked thresholds
(a 6 ft in-flood rise, 15 ft spikes, −0.5 ft), 3 happened outside a rise (calm water or at the crest), 2 had no
matching rule (the water fell below the sensor, or the sensor dropped out), and 1 was unclear.

**False alarms.** Of 10 randomly drawn false alarms, 9 flagged a real error on the live feed.

**Post-hoc check, after scoring.** Of the 918 detector alarm episodes checked against the USGS archive (Table 3 counts 917 false alarms; the two 
counts were made by separate scripts and differ by one episode), 790 of 913 checkable (87%) flagged a real live-feed problem that the 
archive-based definition does not count. These were mostly impossiblevalues that USGS later removed or corrected (719 of 720 IMPLAUSIBLE alarms). 
Almost all genuinely false alarms came from the FROZEN rule on rivers that really were flat (122 of 123). One repeating glitch at a single gauge
produced 91 episodes. This does not change K4: the reference standard was fixed before testing.

## What a version 2 would change
- Count live-feed errors as failures.
- Merge a repeating glitch into one episode.
- Scale the thresholds to river size.
- Add a rule for a sudden drop followed by a flat line.
- Bring back an under-read rule (40 test failures were under-reads).
- Make FROZEN stricter on naturally flat rivers.