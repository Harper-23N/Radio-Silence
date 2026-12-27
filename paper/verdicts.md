# RadioSilence: hypothesis verdicts (all on held-out test floods, rules fixed before testing)

**H1 · Big rises break gauges: SUPPORTED (K3).**
Gauges rising 20 ft or more failed during the rise or crest 16.8% of the time (18 of 107) vs 1.1% for rises
under 5 ft (50 of 4,353); flood-clustered odds ratio 17.4 (95% CI 9.4–32.1). Rule: CI lower bound above 2, with
at least 8 test floods with big rises (there were exactly 8).

**H2 · Real-time failure is often "wrong but alive": SUPPORTED.**
78 of 217 archive-dark gauge-events with live data (35.9%, 95% CI 29.9–42.5%) kept sending frozen, too-low or
impossible values. Rule: at least 25% with CI lower bound at least 15%. 33.9% (78 of 230) with the 13 UNRESOLVED cases added back; removing
network-wide silences excluded no cases.

**H3 · A real-time detector beats a plain "no data" flag: CONTRADICTED (K4).**
Precision 0.037, recall 0.113, F1 0.055 (95% CI 0.035–0.100), against 0.43 on development floods. It beat the
plain flag in 87.6% of flood resamples but the silence rule alone in only 18.2%. Rule: contradicted if it beats
either baseline in under 50%. Not a threshold problem (±25% changed F1 by at most 0.007); post hoc, 87% of its
"false" alarms were real live-feed errors the archive no longer shows.

**H4 · A virtual gauge can estimate a hidden crest: UNRESOLVED (K5).**
Median crest error 1.51 ft (95% CI 1.31–2.12), against 2.75 ft (copy upstream change) and 8.65 ft (hold last
value). It met the error limits (≤ 2 ft, CI upper ≤ 3 ft) but beat both baselines in only 66% of pairs (80%
required). Weak in the largest floods: 5.37 ft for rises over 20 ft; Center Point 18.3 ft too high.

**H5 · Equipment limits explain only part of it: UNRESOLVED.**
Gauges reaching their USGS operational limit failed more often (16 of 28 vs 112 of 5,860; OR 68.4, 95% CI
28.9–162.3), and 123 of 128 failures stopped below the limit. But all 28 limits were changed during the flood,
which the rule treats as unresolved.

**In one line:** gauges fail most in the biggest floods, often by sending wrong numbers rather than going
silent; simple rules did not catch those failures reliably, and a neighbour-based estimate works at ordinary
crests but not in record floods.