"""what predicts failure? Logistic regression, errors clustered by flood.

Run from the project folder:
    python code/fit_main_model.py              # main model      -> data/table2_main.csv
    python code/fit_main_model.py secondary    # + reached_op_max -> data/table2_secondary.csv
    python code/fit_main_model.py stage        # + reached_op_max + reached_flood_stage -> data/table2_stage.csv
    python code/fit_main_model.py main test    # same model, test floods only (pre-registered check) -> data/table2_main_test.csv

Data: data/features.csv, development + test floods together. Rows with fail blank, or missing any model
variable, are dropped (counts printed). Cluster-robust standard errors by flood (event).
Odds ratios with 95% CIs. With about 24 floods, clustered CIs can still be somewhat too narrow.

Reading the odds ratios:
  log1p(rise_ft)   per 1 unit of ln(1 + rise). One unit = 1 + rise multiplied by e (about 2.7),
                   e.g. a 7 ft rise vs a 20.7 ft rise.
  max_rise_1h_ft   per extra foot of fastest 1-hour rise.
  log10_area       per 10 times larger drainage area.
  above_record     peak above the prior record (1) vs not (0).
  reached_*        archived peak at or above the limit/stage (1) vs not (0).
"""
import sys

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

BASE = ["np.log1p(rise_ft)", "max_rise_1h_ft", "log10_area", "above_record"]
MODELS = {"main": BASE,
          "secondary": BASE + ["reached_op_max"],
          "stage": BASE + ["reached_op_max", "reached_flood_stage"]}

which = sys.argv[1] if len(sys.argv) > 1 else "main"
subset = sys.argv[2] if len(sys.argv) > 2 else "all"
if which not in MODELS or subset not in ("all", "test"):
    sys.exit(f"usage: fit_main_model.py [{'|'.join(MODELS)}] [test]")
terms = MODELS[which]
raw = ["rise_ft" if t.startswith("np.log1p") else t for t in terms]

f = pd.read_csv("data/features.csv", dtype={"site": str})
if subset == "test":
    f = f[f.dev_test == "test"]
d = f.dropna(subset=["fail"] + raw).copy()
print(f"{which} model ({subset} floods): {len(d)} of {len(f)} rows used "
      f"({int(f.fail.isna().sum())} fail blank, {len(f) - len(d) - int(f.fail.isna().sum())} missing a variable)")
print("by set:", {s: f"{len(x)} rows, {int(x.fail.sum())} failures, {x.event.nunique()} floods"
                  for s, x in d.groupby("dev_test")})

groups = pd.factorize(d.event)[0]
fit = smf.logit("fail ~ " + " + ".join(terms), data=d).fit(
    disp=False, cov_type="cluster", cov_kwds={"groups": groups})
if not fit.mle_retvals.get("converged", True):
    print("WARNING: the model did not converge. Report it as not estimable; do not change predictors.")

ci = fit.conf_int()
t2 = pd.DataFrame({"term": fit.params.index,
                   "odds_ratio": np.exp(fit.params).round(3),
                   "ci_low": np.exp(ci[0]).round(3),
                   "ci_high": np.exp(ci[1]).round(3),
                   "p_clustered": fit.pvalues.round(4)})
t2 = t2[t2.term != "Intercept"]
t2.insert(1, "model", which)
t2.insert(2, "floods_used", subset)
t2["rows"], t2["failures"], t2["floods"] = len(d), int(d.fail.sum()), d.event.nunique()
out = f"data/table2_{which}{'_test' if subset == 'test' else ''}.csv"
t2.to_csv(out, index=False)
print("\n" + t2.drop(columns=["model", "floods_used", "rows", "failures", "floods"]).to_string(index=False))
print(f"\nwrote {out}")