"""Hour 75, Decision K3: H1 on TEST floods only.

Run from the project folder:   python code/k3_h1_test.py
Reads   data/features.csv   (fail = any live or archive failure during rise/crest, Hour 65)
Writes  data/k3_h1_results.csv

H1 rule (Part 4, written before the test data; do not change):
  big = rise 20 ft or more, small = rise under 5 ft (5-20 ft gauges are not in this comparison).
  Supported     flood-clustered OR (big vs small) has 95% CI lower bound above 2
  Contradicted  OR point estimate below 1.5 AND CI includes 1
  Unresolved    anything in between, OR fewer than 8 test floods with big rises
Failure rates: share failed in each group, 95% CI clustered by flood (intercept-only logit with
cluster-robust errors, back-transformed). Unclustered Wilson CIs printed beside them for comparison.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf
from statsmodels.stats.proportion import proportion_confint

d = pd.read_csv("data/features.csv", dtype={"site": str})
t = d[(d.dev_test == "test") & d.fail.notna() & d.rise_ft.notna()].copy()
t["group"] = np.select([t.rise_ft >= 20, t.rise_ft < 5], ["big", "small"], "middle")
t = t[t.group != "middle"].copy()
t["big"] = (t.group == "big").astype(int)
t["fail"] = t["fail"].astype(int)
print(f"TEST floods only: {len(t)} gauge-floods ({t.event.nunique()} floods), 5-20 ft rises left out")


def clustered_rate(s):
    """Share failed with a 95% CI clustered by flood."""
    codes = pd.factorize(s.event)[0]
    f = smf.logit("fail ~ 1", data=s).fit(disp=False, cov_type="cluster", cov_kwds={"groups": codes})
    b, (lo, hi) = f.params.iloc[0], f.conf_int().iloc[0]
    inv = lambda x: 1 / (1 + np.exp(-x))
    return inv(b), inv(lo), inv(hi)


rows = []
for g, label in [("big", "rise 20 ft or more"), ("small", "rise under 5 ft")]:
    s = t[t.group == g]
    k, n = int(s.fail.sum()), len(s)
    p, lo, hi = clustered_rate(s)
    wlo, whi = proportion_confint(k, n, method="wilson")
    rows.append({"group": label, "failed": k, "gauges": n, "floods": s.event.nunique(),
                 "rate_pct": 100 * p, "ci_lo_clustered": 100 * lo, "ci_hi_clustered": 100 * hi,
                 "ci_lo_wilson": 100 * wlo, "ci_hi_wilson": 100 * whi})
    print(f"  {label:20s} {k:4d}/{n:<5d} = {100*p:5.1f}%  clustered CI {100*lo:.1f}-{100*hi:.1f}%"
          f"  (Wilson, unclustered {100*wlo:.1f}-{100*whi:.1f}%)  {s.event.nunique()} floods")

codes = pd.factorize(t.event)[0]
f = smf.logit("fail ~ big", data=t).fit(disp=False, cov_type="cluster", cov_kwds={"groups": codes})
OR = float(np.exp(f.params["big"]))
lo, hi = np.exp(f.conf_int().loc["big"]).astype(float)
pval = float(f.pvalues["big"])
nbig = t[t.group == "big"].event.nunique()

if nbig < 8:
    verdict = "UNRESOLVED (fewer than 8 test floods with big rises)"
elif lo > 2:
    verdict = "SUPPORTED"
elif OR < 1.5 and lo <= 1 <= hi:
    verdict = "CONTRADICTED"
else:
    verdict = "UNRESOLVED"
print(f"\nOR big vs small = {OR:.2f}, 95% CI {lo:.2f}-{hi:.2f} (clustered by flood), p = {pval:.2g}")
print(f"test floods with big rises: {nbig} (rule needs at least 8)")
print(f"H1 verdict (K3): {verdict}")

out = pd.DataFrame(rows)
out["odds_ratio"], out["or_ci_lo"], out["or_ci_hi"], out["p_clustered"] = OR, lo, hi, pval
out["floods_with_big_rises"], out["verdict"] = nbig, verdict
out.round(3).to_csv("data/k3_h1_results.csv", index=False)
print("wrote data/k3_h1_results.csv")