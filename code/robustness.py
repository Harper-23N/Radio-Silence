"""Hour 68: robustness of the Hour 66 primary model to my own choices.

Run from the project folder:   python code/robustness.py
Writes data/table_robustness.csv (every variant, one row per variant and term).

Variants (same model, errors clustered by flood, rows missing a variable dropped):
  A  baseline, all floods                     = Hour 66 primary model
  B  baseline, test floods                    = Hour 66 test-only check
  C  3-hour gaps, test floods                 fail counts only if the archive gap was >= 3 h (dark3h, rule v2);
                                              1-3 h gaps become 0. Test floods only: development has no v2 3-h flag.
                                              Compare with B. The live class is the one found for the >= 1 h gap.
  D  rise as share of prior record            log2(rise / (prior record - pre-flood level)) replaces log1p(rise).
                                              Pre-flood level = window maximum - rise. Share > 1 = new record.
                                              Rows with share <= 0 dropped. OR is per doubling of the share.
  E  excluding USGS-inserted values           drop gauges with any inserted reading (n_inserted > 0).
"Holds" = the rise-type odds ratio is above 1 with its 95% CI excluding 1 (rule set before fitting).
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

K = ["event", "site"]
def read(p): return pd.read_csv("data/" + p, dtype={"site": str})

f = read("features.csv")
test = read("census_live.csv")[K + ["max_ft", "dark3h", "n_inserted"]]
dev = read("census_dev_merged.csv")[K + ["max_ft"]].merge(
    read("census_mine_dev_rerun.csv")[K + ["n_inserted"]], on=K, how="left", validate="1:1")
extra = pd.concat([test, dev], ignore_index=True)
f = f.merge(extra, on=K, how="left", validate="1:1")

f["fail_3h"] = np.where(f.dark3h == 1, f.fail, np.where(f.dark3h == 0, 0, np.nan))
f.loc[f.dark3h.isna(), "fail_3h"] = np.nan
den = f.prior_record_ft - (f.max_ft - f.rise_ft)
share = f.rise_ft / den.where(den > 0)
f["log2_share"] = np.log2(share.where(share > 0))

BASE = ["max_rise_1h_ft", "log10_area", "above_record"]
VARIANTS = [
    ("A baseline, all floods", "fail", "np.log1p(rise_ft)", lambda x: x),
    ("B baseline, test floods", "fail", "np.log1p(rise_ft)", lambda x: x[x.dev_test == "test"]),
    ("C 3-h gaps, test floods", "fail_3h", "np.log1p(rise_ft)", lambda x: x[x.dev_test == "test"]),
    ("D rise as share of prior record", "fail", "log2_share", lambda x: x),
    ("E excluding USGS-inserted values", "fail", "np.log1p(rise_ft)", lambda x: x[x.n_inserted == 0]),
]

rows = []
for name, y, rise, pick in VARIANTS:
    raw = ["rise_ft" if rise.startswith("np.") else rise] + BASE
    d = pick(f).dropna(subset=[y] + raw)
    fit = smf.logit(f"{y} ~ {rise} + " + " + ".join(BASE), data=d).fit(
        disp=False, cov_type="cluster", cov_kwds={"groups": pd.factorize(d.event)[0]})
    ok = fit.mle_retvals.get("converged", True)
    ci = fit.conf_int()
    for term in [rise, "above_record"]:
        lo, hi = np.exp(ci.loc[term])
        rows.append(dict(variant=name, term=term, odds_ratio=round(np.exp(fit.params[term]), 3),
                         ci_low=round(lo, 3), ci_high=round(hi, 3), p_clustered=round(fit.pvalues[term], 4),
                         rows=len(d), failures=int(d[y].sum()), floods=d.event.nunique(), converged=ok))
    r = rows[-2]
    verdict = "not estimable (did not converge)" if not ok else \
        ("holds" if r["ci_low"] > 1 else "does not hold")
    print(f"{name}: {len(d)} rows, {int(d[y].sum())} failures, {d.event.nunique()} floods -> rise effect {verdict}")

t = pd.DataFrame(rows)
t.to_csv("data/table_robustness.csv", index=False)
pd.options.display.float_format = "{:.3f}".format
print("\n" + t[["variant", "term", "odds_ratio", "ci_low", "ci_high", "rows", "failures"]].to_string(index=False))
print("\nwrote data/table_robustness.csv")