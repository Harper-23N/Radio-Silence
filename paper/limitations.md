# Limitations

## Census
- v2 blind spot: "A gauge that goes silent permanently at its highest reading, with no inserted crest, is not
  classed as dark by rule 7." Rule v2 is frozen, so this is reported, not fixed. A test
  (test_v2_known_blind_spot) documents it.
- Development floods have no stream-site filter and use the pilot bounding boxes. Dev and test rates are not
  directly comparable.

## Virtual gauge
- **Big floods are its weak spot.** Median crest error was 5.37 ft for rises over 20 ft (only 25 pairs), against
  1.37 ft under 10 ft.
- **Extrapolation.** At Center Point, Kerrville reached 2.3 times its highest training stage (34.29 vs 14.65 ft);
  the estimate was 18.3 ft too high. A straight line likely cannot capture a river spreading across its
  floodplain.
- **Intervals too narrow.** The 90% intervals held 64% of hidden points and 60% of crests; training residuals
  understate error on new floods. They were not widened after testing.
- **Healthy gauges only.** Blank-out tests hid gauges that actually worked; only one real failure (Center Point)
  was tested.
- **Archive, not live, upstream data.** Blank-out tests used the USGS archive for the upstream gauge. In real use
  the upstream gauge comes from the live feed, which can itself go silent or send bad values (as Kerrville did on
  4 July).
- **One upstream gauge, stage only.** The model ignores rainfall and tributaries between the gauges, and uses
  stage, not flow.
- **Few training floods.** 3–5 per pair, limited to 15-min records since 2007. The lag was fixed from training;
  37 of 451 lags hit the 12 h limit, which may mean a weak match.
- **A change after the plan.** The quadratic option was dropped after seeing training fits, but before any test
  scoring.
- The live evaluation covers only 15 calm days (21 Nov–6 Dec 2026, 166 gauges) and produced a single alarm, a false one, so it shows the detector runs in real time but says little about its accuracy; DarkWatch also saw gauges that report every 5 minutes only every 15 minutes.