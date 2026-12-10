# Limitations

**Data.** Iowa State's archive stores when a reading was observed, not when it reached forecasters, so delivery
delays cannot be measured, and some live-feed oddities come from Iowa State mixing sensors or datums (values near
1310 ft). The repaired USGS archive was the reference standard for failures.

**Floods and labels.** Results rest on 24 floods: 7 hand-picked pilot floods used only for development, and 17
test floods chosen by the pre-registered rule (at least 50 surveyed high-water marks, or at least 10 deaths),
which favours large, well-surveyed floods; smaller or local floods are not represented. Development floods also
used different site filters, so dev and test rates are not directly comparable. Failure labels came from one
student; a second rater will check a sample (Cohen's kappa).

**Detector.** Thresholds were tuned on only 7 floods and did not carry over, and no setting within 25% did much
better. The under-read rule was documented but not locked, so the detector cannot catch a gauge that keeps sending
plausible but wrong numbers, as Center Point did. Scoring counted only archive gaps during the rise or crest, so
real live-feed errors on otherwise healthy gauges counted as false alarms. The live evaluation covered 15 calm days
and produced one alarm.

**Virtual gauge.** It uses one upstream gauge and stage only, ignoring rain and tributaries. It was tested on
healthy gauges with archive upstream data, and on one real failure. Its 90% intervals were too narrow, and it
was unreliable when a river rose beyond its training floods (Center Point: 18.3 ft too high).

**Impact.** Nothing here shows that any outage changed a warning or cost a life.