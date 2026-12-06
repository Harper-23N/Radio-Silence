# Results C: Virtual gauge (v0)

**K5 was unresolved.** The fitted model met the crest-error limits (median ≤ 2 ft, CI upper bound ≤ 3 ft) but beat both simple methods in only 66% of test pairs (80% required).

**Methods compared.** On 417 pair-floods from 12 held-out floods, the downstream gauge was hidden from rise start to crest and estimated by holding the last value, copying the upstream change, or a lagged linear model fitted on that pair's earlier floods.

**Errors.** Median absolute crest error was 1.51 ft for the fitted model (95% flood-bootstrap CI 1.31–2.12), 2.75 ft for copying the upstream change and 8.75 ft for holding the last value. It was nearly unbiased (median −0.08 ft) and beat upstream copying in 67% of pairs. Error grew with the size of the rise: 1.37 ft under 10 ft (n = 259), 1.69 ft for 10–20 ft (n = 133) and 5.37 ft above 20 ft (n = 25). Over the whole rise it was no better than upstream copying (median RMSE 1.80 vs 1.74 ft); its advantage is at the crest (Figure 5). By rise speed it was 1.49 ft under 1 ft/h and 2.90 ft for 1–3 ft/h; no test pair rose faster than 3 ft/h on average.

**Uncertainty.** The 90% prediction intervals held only 64% of hidden points and 60% of crests; training errors understated errors on new floods.

**Real failure: Center Point, 4 July 2025.** From Kerrville, the model estimated 57.92 ft at 12:45 UTC against the 39.61 ft survey crest at 12:30: 18.3 ft too high, 15 minutes late. Its 90% interval (57.0–59.2 ft) missed the survey crest. Kerrville reached 2.3 times its highest training stage, so the model was extrapolating. The live feed peaked at 30.51 ft, then read about 19–21 ft.

**Takeaway.** Neighbour-based estimates were accurate at ordinary crests but not in the largest floods, where a dark gauge matters most. At Center Point the estimate was far too high, but it still pointed to a much bigger crest than the live feed showed.