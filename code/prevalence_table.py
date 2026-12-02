"""Hour 62: Figure 1 (archive outages by size of rise) and Table 1, development and test floods separately.

Run from the project folder:   python code/prevalence_table.py

Reads   data/census_live.csv                         TEST floods: dark1h, live_class (archive rule v2, main rule)
        data/census_archive_dev.csv, data/census_live_dev.csv   DEVELOPMENT floods: v2_dark1h, v2_live_class
Writes  data/table1_prevalence.csv, figs/f_prevalence.png (Figure 1)

Definitions (bins and rule as in the pilot figure figs/f2_dose.png; do not change after seeing test results):
  rise bins   under 5 ft, 5-10 ft, 10-20 ft, 20 ft or more  (rise_ft, left-closed, right-open)
  dark        archive gap >= 60 min  (dark1h == 1; frozen v2 rule)
  Among dark gauges: live class SILENT; wrong-but-alive = FROZEN + UNDER_READ + IMPLAUSIBLE;
  LIVE_PRESENT (live looked normal); NO_LIVE_DATA; UNRESOLVED (kept as separate columns).
  "live failed" = SILENT + wrong-but-alive, as a share of dark gauges minus NO_LIVE_DATA. This is the same
  denominator as the H2 headline (78/230), so UNRESOLVED stays in the denominator but never counts as failed.
Checked 2 Dec: every test row is USGS site type ST (data/raw/_census_log.csv), and census_live.csv holds the
17 test floods only. Development rows come from the dev census files; on GitHub 369 of 387 are
'unverified_window', so the dev bars need the dev census re-run on your computer first. Cross-check for the
dev 20 ft+ bin under the v2 rule: 41 of 117 at recomputed rise (Hour 48 run; pilot 28 of 116).
  All CIs are 95% Wilson, treating gauges as independent (they are not: gauges in one flood are correlated;
  the flood-level analysis comes later), so say "unclustered" in the caption.
Only gauges with status ok and a rise_ft are counted; rows dropped are printed.
"""
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

BINS = [-1e9, 5, 10, 20, 1e9]
LABELS = ["under 5 ft", "5-10 ft", "10-20 ft", "20 ft or more"]
WRONG = ["FROZEN", "UNDER_READ", "IMPLAUSIBLE"]
BLUE, ORANGE = "#2a78d6", "#eb6834"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#fcfcfb"
plt.rcParams.update({"font.family": ["Inter", "DejaVu Sans"], "font.size": 9, "axes.edgecolor": GRID,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "figure.facecolor": SURF, "axes.facecolor": SURF,
                     "savefig.facecolor": SURF})


def wilson(k, n):
    if n == 0:
        return float("nan"), float("nan")
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return lo, hi


def load_test():
    d = pd.read_csv("data/census_live.csv", dtype={"site": str})
    d["set"] = "test"
    return d[d.status == "ok"].assign(dark=lambda x: x.dark1h)[["set", "event", "site", "rise_ft", "dark", "live_class"]], \
        int((d.status != "ok").sum())


def load_dev():
    a = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})
    l = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})
    d = a.merge(l, on=["event", "site"], how="left")
    bad = int((d.archive_status != "ok").sum())
    if bad:
        print(f"WARNING: {bad} of {len(d)} development rows are not 'ok' (archive_status). Re-run the development "
              f"census on your computer (needs data/raw/) before trusting the dev bars.")
    d = d[d.archive_status == "ok"]
    d = d.assign(set="dev", dark=d.v2_dark1h, live_class=d.v2_live_class)
    miss = (d.dark == 1) & d.live_class.isna()
    if miss.any():
        print(f"note: {int(miss.sum())} dev dark gauge(s) have no v2_live_class (no live file or unverified window); "
              f"counted as UNRESOLVED")
        d.loc[miss, "live_class"] = "UNRESOLVED"
    return d[["set", "event", "site", "rise_ft", "dark", "live_class"]], bad


tests, drop_t = load_test()
devs, drop_d = load_dev()
allr = pd.concat([devs, tests], ignore_index=True)
print(f"rows dropped (status not ok): test {drop_t}, dev {drop_d}")
no_rise = allr.rise_ft.isna()
print(f"rows with no rise_ft dropped: {int(no_rise.sum())}")
allr = allr[~no_rise].copy()
allr["bin"] = pd.cut(allr.rise_ft, BINS, right=False, labels=LABELS)

out = []
for s in ("dev", "test"):
    for b in LABELS:
        x = allr[(allr.set == s) & (allr.bin == b)]
        n, k = len(x), int(x.dark.sum())
        dk = x[x.dark == 1]
        c = dk.live_class.value_counts()
        silent = int(c.get("SILENT", 0)); wrong = int(sum(c.get(w, 0) for w in WRONG))
        present = int(c.get("LIVE_PRESENT", 0))
        nolive, unres = int(c.get("NO_LIVE_DATA", 0)), int(c.get("UNRESOLVED", 0))
        other = len(dk) - silent - wrong - present - nolive - unres
        if other:
            sys.exit(f"{s} {b}: {other} dark rows have an unexpected live_class: {dk.live_class.unique()}")
        with_live = len(dk) - nolive                    # H2 headline denominator
        lo, hi = wilson(k, n)
        flo, fhi = wilson(silent + wrong, with_live)
        out.append(dict(set=s, rise_bin=b, gauges=n, floods=x.event.nunique(), dark=k,
                        dark_pct=round(100 * k / n, 1) if n else None, dark_ci_lo=round(100 * lo, 1),
                        dark_ci_hi=round(100 * hi, 1), live_silent=silent, live_wrong_but_alive=wrong,
                        live_present=present, no_live_data=nolive, unresolved=unres, dark_minus_no_live=with_live,
                        live_failed=silent + wrong,
                        live_failed_pct=round(100 * (silent + wrong) / with_live, 1) if with_live else None,
                        live_failed_ci_lo=round(100 * flo, 1), live_failed_ci_hi=round(100 * fhi, 1)))
t1 = pd.DataFrame(out)
os.makedirs("figs", exist_ok=True)
t1.to_csv("data/table1_prevalence.csv", index=False)
show = t1[["set", "rise_bin", "gauges", "floods", "dark", "dark_pct", "dark_ci_lo", "dark_ci_hi",
           "live_silent", "live_wrong_but_alive", "live_present", "no_live_data", "unresolved", "live_failed",
           "live_failed_pct"]]
print("\nTable 1 (also in data/table1_prevalence.csv):")
print(show.to_string(index=False))
for s_ in ("dev", "test"):
    t = t1[t1.set == s_]
    k, n = int(t.live_failed.sum()), int(t.dark_minus_no_live.sum())
    if n:
        lo, hi = wilson(k, n)
        print(f"{s_}: live failed among dark gauges (minus NO_LIVE_DATA), all bins: {k}/{n} = {k/n:.1%} "
              f"[{lo:.1%}, {hi:.1%}]")
dev20 = t1[(t1.set == "dev") & (t1.rise_bin == "20 ft or more")]
print(f"dev 20 ft+ here: {int(dev20.dark.iloc[0])} of {int(dev20.gauges.iloc[0])}; v2 cross-check (Hour 48 run): 41 of 117"
      " (they should match once the dev census is complete)")

# big-rise floods (Hour 75 needs enough of them)
big = allr[(allr.rise_ft >= 20) & (allr.set == "test")]
print(f"\ntest floods with at least one 20 ft+ gauge: {big.event.nunique()} of {tests.event.nunique()}")

# ---------- Figure 1 ----------
fig, axes = plt.subplots(1, 2, figsize=(8.2, 3.0), sharey=True)
for ax, s in zip(axes, ("dev", "test")):
    t = t1[t1.set == s]
    title = f"{'Development' if s == 'dev' else 'Test'} floods ({allr[allr.set == s].event.nunique()} with data)"
    p = t.dark_pct.fillna(0).values
    err = [p - t.dark_ci_lo.fillna(0).values, t.dark_ci_hi.fillna(0).values - p]
    bars = ax.bar(LABELS, p, color=BLUE, width=0.55, yerr=err, error_kw=dict(ecolor=INK2, lw=0.9, capsize=3))
    for b, (n, k, pp, hi) in zip(bars, t[["gauges", "dark", "dark_pct", "dark_ci_hi"]].values):
        ax.text(b.get_x() + b.get_width() / 2, (hi if pd.notna(hi) else 0) + 1.2,
                f"{k:.0f} of {n:.0f}" if n else "no data",
                ha="center", va="bottom", fontsize=8, color=INK)
    ax.set_title(title, loc="left", fontsize=10, color=INK, fontweight="semibold")
    ax.set_xlabel("how far the river rose during the flood")
    ax.tick_params(axis="x", labelsize=8)
axes[0].set_ylabel("gauges dark 1 h+ in the archive (%)")
axes[0].set_ylim(0, max(40, float(t1.dark_ci_hi.max()) + 8))
fig.tight_layout()
fig.savefig("figs/f_prevalence.png", dpi=220)
print("\nwrote figs/f_prevalence.png and data/table1_prevalence.csv")