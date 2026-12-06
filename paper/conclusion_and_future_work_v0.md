# Conclusion and future work (v0)

When a river rises highest, its gauge is most likely to fail: on 17 held-out floods, gauges that rose 20 ft or
more failed during the rise or crest 16.8% of the time, against 1.1% for small rises, and more than a third of
archive-dark gauge-events with live data kept sending frozen, too-low or impossible values instead of going silent. Simple
real-time rules did not beat the silence rule alone on held-out floods, although in a post-hoc check most of their "false" alarms
flagged real live-feed errors that the repaired archive no longer shows. A virtual gauge built from one upstream
neighbour estimated ordinary crests within a median of 1.5 ft but failed in the largest floods. The archive that
researchers use is not what forecasters saw, and measuring the live feed is the first step to fixing that.

**Future work.** Receipt-time logs from the National Weather Service would show when data actually reached
forecasters, not just when it was measured. Radar rainfall could estimate stage where no upstream gauge exists.
A version 2 detector would count live-feed errors as failures, scale its thresholds to river size and restore an
under-read rule, and should be tested on new floods. Working with a USGS water science centre, and running
DarkWatch through a full flood season, would test the detector where it would actually be used.