"""primary model with event fixed effects.

Run from the project folder:   python code/fit_fixed_effects.py
Writes data/table2_fixed_effects.csv and prints a side-by-side with data/table2_main.csv (Hour 66).

Same rows and predictors as the Hour 66 primary model, plus C(event): one term per flood, so each gauge is
compared only with gauges in the same flood. Errors still clustered by flood.
Rule (logged before fitting): floods where every model row has the same fail value (all 0 or all 1) carry no
within-flood information and make the model impossible to fit, so they are dropped and listed.
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

TERMS = ["np.log1p(rise_ft)", "max_rise_1h_ft", "log10_area", "above_record"]
RAW = ["rise_ft", "max_rise_1h_ft", "log10_area", "above_record"]

f = pd.read_csv("data/features.csv", dtype={"site": str})
d = f.dropna(subset=["fail"] + RAW).copy()
n0, k0, e0 = len(d), int(d.fail.sum()), d.event.nunique()

varies = d.groupby("event").fail.transform("nunique") > 1
dropped = sorted(d.loc[~varies, "event"].unique())
d = d[varies]
print(f"Hour 66 primary rows: {n0} ({k0} failures, {e0} floods)")
print(f"Dropped {len(dropped)} flood(s) with no variation in fail ({n0 - len(d)} rows): {', '.join(dropped) or 'none'}")
print(f"Fixed-effects rows: {len(d)} ({int(d.fail.sum())} failures, {d.event.nunique()} floods)")

groups = pd.factorize(d.event)[0]
fit = smf.logit("fail ~ " + " + ".join(TERMS) + " + C(event)", data=d).fit(
    disp=False, maxiter=200, cov_type="cluster", cov_kwds={"groups": groups})
if not fit.mle_retvals.get("converged", True):
    print("WARNING: the model did not converge. Report it as not estimable; do not change predictors.")

ci = fit.conf_int()
fe = pd.DataFrame({"term": TERMS,
                   "odds_ratio": np.exp(fit.params[TERMS]).round(3).values,
                   "ci_low": np.exp(ci.loc[TERMS, 0]).round(3).values,
                   "ci_high": np.exp(ci.loc[TERMS, 1]).round(3).values,
                   "p_clustered": fit.pvalues[TERMS].round(4).values})
fe["rows"], fe["failures"], fe["floods"] = len(d), int(d.fail.sum()), d.event.nunique()
fe["floods_dropped"] = "; ".join(dropped)
fe.to_csv("data/table2_fixed_effects.csv", index=False)

main = pd.read_csv("data/table2_main.csv")[["term", "odds_ratio", "ci_low", "ci_high"]]
side = main.merge(fe[["term", "odds_ratio", "ci_low", "ci_high"]], on="term", suffixes=("_hour66", "_fixed"))
print("\n" + side.to_string(index=False))
print("\nwrote data/table2_fixed_effects.csv")