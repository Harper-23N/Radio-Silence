"""Hour 69: time-to-failure as the river rises (Kaplan-Meier).

Run from the project folder:   python code/survival_km.py
Writes data/survival_big_rise.csv and figs/km_feet_risen.png.

Gauges: big rise (rise_ft >= 20), fail not blank, above_record known (dev + test, like the primary model).
"Time" = feet risen above the pre-flood level (window maximum - rise).
  fail = 1  -> feet risen at the last reading before the dark gap (event)
  fail = 0  -> feet risen at the crest = rise_ft (censored: still working at the crest)
Last reading before the gap: test floods from census_live.csv; development floods from census_mine_dev_rerun.csv
when its gap is the same one rule v2 picked, otherwise read from data/raw/<event>/<site>.csv
(last non-estimated reading before the v2 gap start).
Groups: crest above vs not above the prior record. No test statistic here; the log-rank test is Hour 70.
Kaplan-Meier is computed here (product-limit, Greenwood log-log 95% CI, as in lifelines), because lifelines
needs pandas < 3, which cannot be installed on Python 3.15. Checked against lifelines 0.30 on this data.
"""
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_census
from gd_gaps import is_estimated

K = ["event", "site"]
def read(p): return pd.read_csv("data/" + p, dtype={"site": str})


def kaplan_meier(time, event):
    """Product-limit estimate. Returns times, survival, CI low, CI high (Greenwood, log-log), starting at 0."""
    time, event = np.asarray(time, float), np.asarray(event, int)
    ts = np.unique(time[event == 1])
    s, var, out = 1.0, 0.0, [(0.0, 1.0, 1.0, 1.0)]
    for t in ts:
        n = int((time >= t).sum())
        d = int(((time == t) & (event == 1)).sum())
        s *= 1 - d / n
        var += d / (n * (n - d)) if n > d else np.inf
        if s > 0 and np.isfinite(var) and var > 0:
            se = np.sqrt(var) / abs(np.log(s))
            lo, hi = s ** np.exp(1.96 * se), s ** np.exp(-1.96 * se)
        else:
            lo = hi = s
        out.append((t, s, lo, hi))
    out.append((time.max(), s, out[-1][2], out[-1][3]))
    return [np.array(c) for c in zip(*out)]


def surv_at(curve, x):
    t, s = curve[0], curve[1]
    return float(s[np.searchsorted(t, x, side="right") - 1])


def last_before(event, site, start_utc):
    path = Path("data/raw") / event / f"{site}.csv"
    if not path.exists():
        return np.nan
    cut = int(datetime.fromisoformat(start_utc.replace("Z", "+00:00")).timestamp() * 1000)
    vals = [v for t, v, c in run_census.load(path) if t <= cut and v is not None and not is_estimated(c)]
    return vals[-1] if vals else np.nan


f = read("features.csv")
f = f[(f.rise_ft >= 20) & f.fail.notna() & f.above_record.notna()].copy()

test = read("census_live.csv")[K + ["max_ft", "stage_last_reading"]]
dev = read("census_dev_merged.csv")[K + ["max_ft", "v2_representative_start_utc"]].merge(
    read("census_mine_dev_rerun.csv")[K + ["gap_start_utc", "stage_last_reading"]], on=K, how="left")
same = pd.to_datetime(dev.v2_representative_start_utc, utc=True) == pd.to_datetime(dev.gap_start_utc, utc=True)
dev.loc[~same, "stage_last_reading"] = np.nan
f = f.merge(pd.concat([test, dev], ignore_index=True), on=K, how="left", validate="1:1")

need = (f.fail == 1) & (f.dev_test == "dev") & f.stage_last_reading.isna()
f.loc[need, "stage_last_reading"] = [last_before(r.event, r.site, r.v2_representative_start_utc)
                                     for r in f[need].itertuples()]
print(f"Dev failures read from raw files (gap differed from the re-run): {int(need.sum())}")

start = f.max_ft - f.rise_ft
f["feet_risen"] = np.where(f.fail == 1, (f.stage_last_reading - start).clip(lower=0), f.rise_ft)
f["feet_risen"] = np.minimum(f.feet_risen, f.rise_ft)
f["failed"] = f.fail.astype(int)
miss = f.feet_risen.isna()
if miss.any():
    print(f"Dropped {int(miss.sum())} failure(s) with no last reading:", ", ".join(f[miss].site))
f = f[~miss]
f[K + ["dev_test", "above_record", "rise_ft", "feet_risen", "failed"]].to_csv("data/survival_big_rise.csv", index=False)

fig, ax = plt.subplots(figsize=(7, 4.5))
for grp, label, color in [(0, "crest not above prior record", "#1f77b4"), (1, "crest above prior record", "#ff7f0e")]:
    g = f[f.above_record == grp]
    curve = kaplan_meier(g.feet_risen, g.failed)
    lab = f"{label} (n={len(g)}, {int(g.failed.sum())} failed)"
    ax.step(curve[0], curve[1], where="post", color=color, label=lab)
    ax.fill_between(curve[0], curve[2], curve[3], step="post", color=color, alpha=0.2)
    at = {x: round(surv_at(curve, x), 2) for x in (10, 20, 30, 40)}
    print(f"{label}: {len(g)} gauges, {int(g.failed.sum())} failed; share still working at 10/20/30/40 ft: {at}")
ax.legend(loc="lower left")
ax.set_xlabel("feet the river had risen above its pre-flood level")
ax.set_ylabel("share of gauges still reporting")
ax.set_title(f"Big-rise gauges (20 ft+), {f.event.nunique()} floods")
ax.set_ylim(0, 1.02)
ax.grid(alpha=0.3)
Path("figs").mkdir(exist_ok=True)
fig.tight_layout()
fig.savefig("figs/km_feet_risen.png", dpi=200)
print(f"\n{len(f)} gauges ({int(f.failed.sum())} failed). wrote figs/km_feet_risen.png and data/survival_big_rise.csv")