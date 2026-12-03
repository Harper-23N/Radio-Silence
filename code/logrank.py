"""Hour 70: do the Hour 69 curves differ? Log-rank tests.

Run from the project folder, after survival_km.py:   python code/logrank.py
Reads data/survival_big_rise.csv. Writes data/logrank_results.csv.

1. Log-rank test (as in the guide): crest above vs not above the prior record.
   Treats every gauge as independent, so the p-value is too optimistic when gauges in one flood fail together.
2. Stratified log-rank test: the same comparison made within each flood and summed, so differences between
   floods cannot drive it.
Computed here because lifelines cannot be installed on Python 3.15 (needs pandas < 3); the unstratified
test was checked against lifelines.statistics.logrank_test on the same data.
"""
import numpy as np
import pandas as pd
from scipy.stats import chi2


def o_minus_e(time, event, group):
    """Observed minus expected failures in group 1, and its variance, at each failure time."""
    time, event, group = (np.asarray(a, float) for a in (time, event, group))
    oe = var = 0.0
    for t in np.unique(time[event == 1]):
        at_risk = time >= t
        n, n1 = at_risk.sum(), (at_risk & (group == 1)).sum()
        d = ((time == t) & (event == 1)).sum()
        d1 = ((time == t) & (event == 1) & (group == 1)).sum()
        oe += d1 - d * n1 / n
        if n > 1:
            var += d * (n1 / n) * (1 - n1 / n) * (n - d) / (n - 1)
    return oe, var


s = pd.read_csv("data/survival_big_rise.csv", dtype={"site": str})
rows = []

oe, var = o_minus_e(s.feet_risen, s.failed, s.above_record)
rows.append(("log-rank (guide)", len(s), int(s.failed.sum()), s.event.nunique(), oe, var))

oe_s = var_s = 0.0
used = 0
for _, g in s.groupby("event"):
    if g.above_record.nunique() < 2 or g.failed.sum() == 0:
        continue            # a flood with only one group, or no failures, carries no within-flood comparison
    a, b = o_minus_e(g.feet_risen, g.failed, g.above_record)
    oe_s, var_s, used = oe_s + a, var_s + b, used + 1
rows.append(("stratified by flood", len(s), int(s.failed.sum()), used, oe_s, var_s))

out = []
for name, n, k, floods, oe, var in rows:
    stat = oe ** 2 / var if var > 0 else np.nan
    out.append(dict(test=name, gauges=n, failures=k, floods=floods,
                    observed_minus_expected_above_record=round(oe, 2),
                    chi2=round(stat, 3), p=round(float(chi2.sf(stat, 1)), 4)))
r = pd.DataFrame(out)
r.to_csv("data/logrank_results.csv", index=False)
print(r.to_string(index=False))
print("\nobserved_minus_expected > 0: more failures above the record than if the curves were the same.")
print("'floods' for the stratified test = floods with both groups and at least one failure.")
print("wrote data/logrank_results.csv")