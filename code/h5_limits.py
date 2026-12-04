"""Hour 72: H5 mechanism test, equipment limits and flood stage.

Run from the project folder:   python code/h5_limits.py
Writes data/h5_results.csv. Prints everything needed for the H5 rule in Part 4.

1. Failure rate when the crest reached the equipment limit (reached_op_max = 1) vs not, by dev and test floods:
   counts, rates, and odds ratio from fail ~ reached_op_max with flood-clustered errors.
2. Failed gauges only: share whose last reading before the gap was BELOW their limit; share whose crest never
   reached it; share whose last reading was AT OR ABOVE NWS flood stage.
   Last reading: test from census_live.csv; dev from census_mine_dev_rerun.csv when its gap is the v2 gap,
   otherwise the last non-estimated reading before the v2 gap start in data/raw/<event>/<site>.csv.
3. Sensitivity: step 1 again without limits that changed during the flood (op_max_changed_in_flood = 1).
4. Checks for the H5 rule on test floods (verdict written by me, not by this script).
"""
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_census
from gd_gaps import is_estimated

K = ["event", "site"]
def read(p): return pd.read_csv("data/" + p, dtype={"site": str})


def last_before(event, site, start_utc):
    path = Path("data/raw") / event / f"{site}.csv"
    if not path.exists():
        return np.nan
    cut = int(datetime.fromisoformat(start_utc.replace("Z", "+00:00")).timestamp() * 1000)
    vals = [v for t, v, c in run_census.load(path) if t <= cut and v is not None and not is_estimated(c)]
    return vals[-1] if vals else np.nan


def compare(d, label):
    """Rates and flood-clustered OR for fail ~ reached_op_max."""
    d = d.dropna(subset=["fail", "reached_op_max"])
    yes, no = d[d.reached_op_max == 1], d[d.reached_op_max == 0]
    row = dict(analysis=label, reached_failed=int(yes.fail.sum()), reached_n=len(yes),
               not_reached_failed=int(no.fail.sum()), not_reached_n=len(no), floods=d.event.nunique(),
               odds_ratio=np.nan, ci_low=np.nan, ci_high=np.nan, note="")
    if len(yes) == 0 or yes.fail.sum() in (0, len(yes)) or no.fail.sum() == 0:
        row["note"] = "not estimable (a group is empty or has all/no failures)"
    else:
        fit = smf.logit("fail ~ reached_op_max", data=d).fit(
            disp=False, cov_type="cluster", cov_kwds={"groups": pd.factorize(d.event)[0]})
        lo, hi = np.exp(fit.conf_int().loc["reached_op_max"])
        row.update(odds_ratio=round(float(np.exp(fit.params["reached_op_max"])), 3),
                   ci_low=round(float(lo), 3), ci_high=round(float(hi), 3))
        if not fit.mle_retvals.get("converged", True):
            row["note"] = "did not converge: not estimable"
    rate = lambda k, n: f"{k}/{n} ({k / n:.0%})" if n else "0/0"
    print(f"{label}: reached limit {rate(row['reached_failed'], row['reached_n'])} failed vs "
          f"not reached {rate(row['not_reached_failed'], row['not_reached_n'])}; "
          f"OR {row['odds_ratio']} [{row['ci_low']}, {row['ci_high']}] {row['note']}")
    return row


f = read("features.csv")

# last reading before the dark gap, for failed gauges
test = read("census_live.csv")[K + ["stage_last_reading"]]
dev = read("census_dev_merged.csv")[K + ["v2_representative_start_utc"]].merge(
    read("census_mine_dev_rerun.csv")[K + ["gap_start_utc", "stage_last_reading"]], on=K, how="left")
same = pd.to_datetime(dev.v2_representative_start_utc, utc=True) == pd.to_datetime(dev.gap_start_utc, utc=True)
dev.loc[~same, "stage_last_reading"] = np.nan
f = f.merge(pd.concat([test, dev], ignore_index=True), on=K, how="left", validate="1:1")
need = (f.fail == 1) & (f.dev_test == "dev") & f.stage_last_reading.isna()
f.loc[need, "stage_last_reading"] = [last_before(r.event, r.site, r.v2_representative_start_utc)
                                     for r in f[need].itertuples()]

rows = []
print("== 1. Failure rate by reaching the equipment limit ==")
for s in ("dev", "test"):
    rows.append(compare(f[f.dev_test == s], f"{s} floods"))

print("\n== 2. Failed gauges: where were they when they went dark? ==")
for s in ("dev", "test"):
    x = f[(f.dev_test == s) & (f.fail == 1)]
    lim = x.dropna(subset=["op_max_ft", "stage_last_reading"])
    below = int((lim.stage_last_reading < lim.op_max_ft).sum())
    never = int((x.reached_op_max == 0).sum())
    known = int(x.reached_op_max.notna().sum())
    fs = x.dropna(subset=["flood_stage_ft", "stage_last_reading"])
    above_fs = int((fs.stage_last_reading >= fs.flood_stage_ft).sum())
    missing = int(x.stage_last_reading.isna().sum())
    print(f"{s}: {len(x)} failures. Last reading below own limit: {below}/{len(lim)}. "
          f"Crest never reached limit: {never}/{known}. "
          f"Last reading at/above NWS flood stage: {above_fs}/{len(fs)}."
          + (f" ({missing} failure(s) with no last reading)" if missing else ""))
    rows.append(dict(analysis=f"{s} failures: shares", below_limit=below, with_limit=len(lim),
                     crest_never_reached=never, reached_known=known,
                     at_or_above_flood_stage=above_fs, with_flood_stage=len(fs), note=""))

print("\n== 3. Sensitivity: without limits that changed during the flood ==")
for s in ("dev", "test"):
    x = f[(f.dev_test == s) & (f.op_max_changed_in_flood == 0)]
    rows.append(compare(x, f"{s} floods, unchanged limits only"))

print("\n== 4. Checks for the H5 rule (test floods) ==")
t = f[f.dev_test == "test"].dropna(subset=["fail", "reached_op_max"])
r = t[t.reached_op_max == 1]
print(f"Test gauges reaching their limit: {len(r)} (rule needs at least 10)")
print(f"Of those, limit changed during the flood: {int(r.op_max_changed_in_flood.sum())}/{len(r)}")
print("Apply the Part 4 H5 rule with the numbers above and write the verdict yourself.")

pd.DataFrame(rows).to_csv("data/h5_results.csv", index=False)
print("\nwrote data/h5_results.csv")