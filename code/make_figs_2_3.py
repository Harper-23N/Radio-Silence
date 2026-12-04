"""Hour 73: Figure 2 (forest plot of odds ratios) and Figure 3 (Kaplan-Meier curves).

Run from the project folder, after fit_main_model.py, survival_km.py and logrank.py:
    python code/make_figs_2_3.py
Reads   data/table2_main.csv        (fit_main_model.py: odds ratios, clustered 95% CIs)
        data/survival_big_rise.csv  (survival_km.py: feet risen, failed, above_record)
        data/logrank_results.csv    (logrank.py: plain and flood-stratified p)
Writes  figs/fig2_forest.png, figs/fig3_km.png (300 dpi, plus .pdf for print)
Nothing is refitted here, so the figures always match Table 2 and the Hour 69-70 results.
No lifelines needed (it does not install on Python 3.15); the Kaplan-Meier function is the
same product-limit + Greenwood log-log CI used in survival_km.py.
Colours: Okabe-Ito blue / vermillion (colour-blind safe); the two KM lines also differ in
line style, so the figure still works in greyscale.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.ticker import FixedLocator, NullFormatter

BLUE, VERM = "#0072B2", "#D55E00"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
Path("figs").mkdir(exist_ok=True)


def save(fig, name):
    for ext in ("png", "pdf"):
        fig.savefig(f"figs/{name}.{ext}", dpi=300)
    plt.close(fig)
    print(f"wrote figs/{name}.png and .pdf")


# ---------------- Figure 2: forest plot ----------------
LABELS = {"np.log1p(rise_ft)": "Size of rise\n(per e-fold of 1 + rise)",
          "max_rise_1h_ft": "Fastest 1-hour rise\n(per extra foot)",
          "log10_area": "Drainage area\n(per 10x larger)",
          "above_record": "Crest above prior record\n(yes vs no)"}
t = pd.read_csv("data/table2_main.csv")
t = t[t.term.isin(LABELS)].reset_index(drop=True)
rows, fails, floods = int(t.rows[0]), int(t.failures[0]), int(t.floods[0])

fig, (ax, tx) = plt.subplots(1, 2, figsize=(7.0, 0.62 * len(t) + 1.5), sharey=True,
                             gridspec_kw={"width_ratios": [2.2, 1.3], "wspace": 0.02})
y = np.arange(len(t))[::-1]
sig = (t.ci_low > 1) | (t.ci_high < 1)
ax.axvline(1, color=INK2, lw=0.9, ls=(0, (3, 2)), zorder=1)
ax.hlines(y, t.ci_low, t.ci_high, color=INK2, lw=1.5, zorder=2)
ax.scatter(t.odds_ratio, y, s=48, zorder=3, color=[BLUE if s else "white" for s in sig],
           edgecolor=BLUE, linewidth=1.5)
tx.axis("off"); tx.set_xlim(0, 1)
tx.text(0.08, len(t) - 0.45, "OR (95% CI)", fontsize=8, color=INK2, fontweight="bold")
tx.text(0.80, len(t) - 0.45, "p", fontsize=8, color=INK2, fontweight="bold")
for yi, r in zip(y, t.itertuples()):
    tx.text(0.08, yi, f"{r.odds_ratio:.2f} ({r.ci_low:.2f}-{r.ci_high:.2f})", va="center", fontsize=8, color=INK)
    tx.text(0.80, yi, "<0.001" if r.p_clustered < 0.001 else f"{r.p_clustered:.3f}", va="center",
            fontsize=8, color=INK)
ax.set_ylim(-0.6, len(t) - 0.1)
ax.set_xscale("log")
lo, hi = t.ci_low.min() / 1.3, t.ci_high.max() * 1.3
ticks = [v for v in (0.25, 0.5, 1, 2, 4, 8, 16) if lo <= v <= hi]
ax.set_xlim(lo, hi)
ax.xaxis.set_major_locator(FixedLocator(ticks)); ax.set_xticklabels([f"{v:g}" for v in ticks])
ax.xaxis.set_minor_formatter(NullFormatter())
ax.set_yticks(y); ax.set_yticklabels(t.term.map(LABELS), fontsize=8.5); ax.grid(axis="y", visible=False)
ax.set_xlabel("odds ratio for going dark (log scale)")
ax.tick_params(axis="y", length=0)
fig.suptitle("Figure 2. What predicts a gauge going dark", x=0.01, ha="left",
             fontsize=10.5, color=INK, fontweight="bold")
fig.text(0.01, 0.015, f"Logistic regression, {rows:,} gauge-floods, {fails} failures, {floods} floods; "
         "95% CIs clustered by flood.\nFilled dot = CI excludes 1. Right of the dashed line = higher odds "
         "of going dark.", fontsize=7, color=INK2)
fig.subplots_adjust(left=0.27, right=0.98, top=0.86, bottom=0.27)
save(fig, "fig2_forest")


# ---------------- Figure 3: Kaplan-Meier ----------------
def kaplan_meier(time, event):
    """Same as survival_km.py: product-limit, Greenwood log-log 95% CI, starting at 0."""
    time, event = np.asarray(time, float), np.asarray(event, int)
    s, var, out = 1.0, 0.0, [(0.0, 1.0, 1.0, 1.0)]
    for tt in np.unique(time[event == 1]):
        n = int((time >= tt).sum()); d = int(((time == tt) & (event == 1)).sum())
        s *= 1 - d / n
        var += d / (n * (n - d)) if n > d else np.inf
        if s > 0 and np.isfinite(var) and var > 0:
            se = np.sqrt(var) / abs(np.log(s))
            lo_, hi_ = s ** np.exp(1.96 * se), s ** np.exp(-1.96 * se)
        else:
            lo_ = hi_ = s
        out.append((tt, s, lo_, hi_))
    out.append((time.max(), s, out[-1][2], out[-1][3]))
    return [np.array(c) for c in zip(*out)]


sv = pd.read_csv("data/survival_big_rise.csv", dtype={"site": str})
lr = pd.read_csv("data/logrank_results.csv").set_index("test")
fig, ax = plt.subplots(figsize=(6.0, 3.8))
for grp, label, col, ls in [(0, "Crest within prior record", BLUE, "-"),
                            (1, "Crest above prior record", VERM, (0, (5, 2)))]:
    g = sv[sv.above_record == grp]
    t_, s_, l_, h_ = kaplan_meier(g.feet_risen, g.failed)
    ax.fill_between(t_, l_, h_, step="post", color=col, alpha=0.13, lw=0)
    ax.step(t_, s_, where="post", color=col, lw=2, ls=ls,
            label=f"{label} (n={len(g)}, {int(g.failed.sum())} went dark)")
    c = g[g.failed == 0]   # censored: still working at the crest
    ax.plot(c.feet_risen, [s_[np.searchsorted(t_, x, side="right") - 1] for x in c.feet_risen],
            ls="none", marker="|", ms=5, color=col, alpha=0.7)
p1, p2 = lr.loc["log-rank (guide)", "p"], lr.loc["stratified by flood", "p"]
ax.text(0.98, 0.04, f"log-rank p = {p1:.3f}\nstratified by flood p = {p2:.3f}", transform=ax.transAxes,
        ha="right", va="bottom", fontsize=7.5, color=INK2)
ax.set_ylim(0, 1.02); ax.set_xlim(left=0)
ax.set_xlabel("feet the river had risen above its pre-flood level")
ax.set_ylabel("share of gauges still reporting")
ax.legend(frameon=False, fontsize=7.5, loc="lower left")
fig.suptitle(f"Figure 3. Big-rise gauges dropping out as the river climbs ({sv.event.nunique()} floods)",
             x=0.01, ha="left", fontsize=10.5, color=INK, fontweight="bold")
fig.text(0.01, 0.015, "Gauges that rose 20 ft or more. Ticks = still reporting at the crest (censored). "
         "Shading = 95% CI.", fontsize=7, color=INK2)
fig.tight_layout(rect=(0, 0.05, 1, 0.95))
save(fig, "fig3_km")