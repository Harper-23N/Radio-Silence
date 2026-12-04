"""Hour 71: leave-one-flood-out check of the Hour 66 primary model.

Run from the project folder:   python code/loeo.py
Writes data/loeo.csv: one row per dropped flood.

Same rows as the Hour 66 primary model (fail not blank, no missing model variable), same formula, same
cluster-robust standard errors by flood. The model is refit once per flood with that flood removed.
Columns: dropped_event, rows_left, failures_left, odds_ratio, ci_low, ci_high (all for log1p(rise_ft)),
plus converged (False = report that fit as not estimable).
"""
import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

TERM = "np.log1p(rise_ft)"
FORMULA = f"fail ~ {TERM} + max_rise_1h_ft + log10_area + above_record"
NEEDED = ["fail", "rise_ft", "max_rise_1h_ft", "log10_area", "above_record"]


def fit_rise(d):
    """Fit the primary model with flood-clustered errors; return OR, CI low, CI high, converged."""
    fit = smf.logit(FORMULA, data=d).fit(
        disp=False, cov_type="cluster", cov_kwds={"groups": pd.factorize(d.event)[0]})
    lo, hi = np.exp(fit.conf_int().loc[TERM])
    return np.exp(fit.params[TERM]), lo, hi, bool(fit.mle_retvals.get("converged", True))


f = pd.read_csv("data/features.csv", dtype={"site": str})
d = f.dropna(subset=NEEDED)

orr, lo, hi, ok = fit_rise(d)
print(f"All floods: {len(d)} rows, {int(d.fail.sum())} failures, {d.event.nunique()} floods; "
      f"rise OR {orr:.3f} [{lo:.3f}, {hi:.3f}] (should match data/table2_main.csv)")

rows = []
for event in sorted(d.event.unique()):
    left = d[d.event != event]
    orr, lo, hi, ok = fit_rise(left)
    rows.append(dict(dropped_event=event, rows_left=len(left), failures_left=int(left.fail.sum()),
                     odds_ratio=round(orr, 3), ci_low=round(lo, 3), ci_high=round(hi, 3), converged=ok))

out = pd.DataFrame(rows)
out.to_csv("data/loeo.csv", index=False)
print("\n" + out.to_string(index=False))
print(f"\n{len(out)} refits; {int((~out.converged).sum())} did not converge; "
      f"{int((out.ci_low <= 1).sum())} with a CI that includes 1.")
print("wrote data/loeo.csv")