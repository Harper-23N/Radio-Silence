# Methods: virtual gauge (v0)

## Pairs
Each downstream gauge D was paired with its nearest upstream neighbour U (USGS NLDI) if the estimated travel time
(Hour 83) was over 0 and at most 12 h. Blank-out pairs came from test floods in which both gauges stayed healthy
and both rose at least 5 ft. One real-failure pair was added: Kerrville → Center Point on 4 July 2025.

## Training floods
For each pair-flood, training used the five highest annual peaks of D since October 2007 (start of most 15-min
records) that ended before the test flood began and, where U's peaks were known, in a water year when U also
peaked. Both gauges were pulled for 3 days around each peak. A training flood was usable if both gauges covered at
least 36 of the 72 h and D had a reading on its peak day. Pairs with fewer than 3 usable floods were dropped,
leaving 451 of 479 pair-floods (355 pairs; 12 test floods plus the Guadalupe).

## Model
Both gauges were put on a 15-min grid (gaps over 90 min left empty). The lag (0–12 h) was the shift that best
correlated U's and D's 15-min changes, pooled over training floods. The model was D(t) = a + b·U(t − lag), fitted
by least squares on training floods only. A quadratic option was dropped before any test scoring: 104 of the 155
pairs where it would have been chosen curved downward, 62 of them within their own training range, predicting a
lower stage for a bigger flood. The 90% prediction interval was the estimate plus the 5th–95th percentiles of
training residuals.

## Blank-out test
On test floods, D was hidden from the start of its rise (lowest reading in the 48 h before the crest) to its crest,
and estimated by holding the last value, copying U's lagged change since the rise start, or the fitted model.
Crest error was estimate minus truth at the true crest time. 421 test pair-floods were tested; 29 were skipped
(23 with no rise to hide, 6 with no upstream data at the rise start).

## Decision rule (K5, set before testing)
Supported if the model's median absolute crest error was ≤ 2 ft, its 95% bootstrap upper bound ≤ 3 ft, and it
beat both simple methods in ≥ 80% of pairs. Contradicted if the median exceeded 5 ft or it beat copying in fewer
than half. Otherwise unresolved. Confidence intervals for the median came from 1,000 resamples of whole floods
(seed 2026).