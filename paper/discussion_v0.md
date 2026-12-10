# Discussion (v0)

**Gauges fail when they matter most (H1, supported).** On 17 held-out floods, gauges whose river rose 20 ft or more
failed during the rise or crest 16.8% of the time, against 1.1% for rises under 5 ft (flood-clustered odds ratio
17.4, 95% CI 9.4–32.1). Across 24 floods, a bigger rise and a crest above the prior record were each associated
with failure; the fastest one-hour rise was not. Missing data are therefore not random: the gauges most likely to
go dark sit on the rivers flooding worst, as Polz et al. (2023) found for microwave rain sensors, which lose
signal in the heaviest rain.

**Failure is often not silence (H2, supported).** Of 217 archive-dark gauge-events with live data, 78 (35.9%, CI
29.9–42.5%) kept sending frozen, too-low or impossible values instead of going quiet. Removing silences shared across the network did not change 
it: under the source check's main rule, none of these silences was network-wide, and a stricter rule removed only 2. A missing-data flag cannot 
catch this, because data keep arriving.

**Answering "USGS already knows."** USGS does know gauges fail in floods: it reported about 98% of data recovered
during the 2015 Texas floods (Fact Sheet 2016-3027) and counted 192 gauges damaged in Harvey, Irma and Maria. What
had not been measured is how failure depends on flood size, or what forecasters actually received. A 98% average
hides a 16.8% failure rate at the biggest rises. And the repaired archive misleads in both directions: 68.7% of
archive-dark gauge-events with usable live data were still transmitting, and 66.6% of long live gaps left no
trace in the archive.

**The detector did not beat simple rules (H3, K4 contradicted).** The locked detector's F1 fell from 0.41 on
development floods to 0.06 on test floods, and it beat the silence rule alone in only 18% of resamples. The rules,
not their exact settings, were the problem: no threshold moved 25% either way did better, and 7 of 10 sampled
missed failures were too small for the locked limits or happened outside a rise. The scoring was also narrow: it
counted only archive gaps, yet 87% of the "false" alarms flagged a real live-feed problem, mostly values USGS
later removed.

**The virtual gauge works at ordinary crests (H4, K5 unresolved).** A lagged regression on one upstream gauge
estimated hidden crests within a median 1.51 ft, against 2.75 ft for copying the upstream change and 8.75 ft for
holding the last value, but it beat both in only 66% of pairs (80% was required). Like Vlah et al. (2024),
simple regression did well, here tested at flood crests. Unlike SHEM (Petty & Dhingra 2018), which estimates
discharge from clustered gauges, my contribution is the measurement and the detector; the virtual gauge is a
baseline in that tradition. Error rose to 5.37 ft for rises over 20 ft, and at Center Point the estimate was
18.3 ft too high because Kerrville rose far beyond its training floods.

**Equipment limits are not a warning (H5, unresolved).** Gauges whose crest reached USGS's operational limit
failed far more often (16 of 28 vs 112 of 5,860), but all 28 of those limits were changed during the flood, so
the comparison cannot be trusted. Either way, 123 of 128 failures stopped reporting below the gauge's own limit,
so the published limit would not have warned of most failures.

**Who could use this.** Forecasting models depend on gauges: Quintero et al. (2026) found high flows detected far
more often with assimilated gauges than without, and Baruah et al. (2026) describe the model losing its
correction when Hunt failed. The detector and virtual gauge fit best as a dashboard flag ("this gauge may be
wrong; its neighbour suggests a much higher river"), not an automatic warning.