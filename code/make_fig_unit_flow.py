"""Failure rate by feet of rise and by unit flow, side by side (17 test floods).

Run from the project folder, after unit_flow.py --real:   python code/make_fig_unit_flow.py
Reads   data/features.csv, data/unit_flow_table.csv
Writes  figs/fig_unit_flow.png and .pdf, paper/figs_paper/fig_unit_flow.png
(a) uses the same rows as the H1 test (fail known), so its first and last bars match H1.
(b) uses the saved unit flow table. Nothing is refitted. Whiskers are 95% Wilson intervals.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parent.parent
BLUE, INK, INK2, GRID = "#0072B2", "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})

f = pd.read_csv(ROOT / "data" / "features.csv", dtype={"site": str})
f = f[(f.dev_test == "test") & f.fail.notna() & f.rise_ft.notna()]
cut = pd.cut(f.rise_ft, [-float("inf"), 5, 10, 20, float("inf")], right=False)
a = f.groupby(cut, observed=False).fail.agg(["sum", "size"]).astype(int)
a_lab = ["under 5", "5-10", "10-20", "20 or more"]

u = pd.read_csv(ROOT / "data" / "unit_flow_table.csv")
u = u[u.basins == "all"]
b_lab = ["lowest\nquarter", "second\nquarter", "third\nquarter", "top quarter,\nbelow top 5%", "top 5%"]


def panel(ax, k, n, labels, title, xlabel):
    for i, (ki, ni) in enumerate(zip(k, n)):
        p = 100 * ki / ni
        lo, hi = (100 * v for v in proportion_confint(ki, ni, method="wilson"))
        ax.bar(i, p, width=0.62, color=BLUE)
        ax.errorbar(i, p, yerr=[[p - lo], [hi - p]], color=INK2, capsize=3, lw=1.1)
        ax.text(i, hi + 0.5, f"{p:.1f}%\n{ki:,} of {ni:,}", ha="center", va="bottom", fontsize=7.5, color=INK)
    ax.set_xticks(range(len(labels)), labels, fontsize=8)
    ax.set_title(title, loc="left", fontsize=9.5, color=INK, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_axisbelow(True)


fig, (x, y) = plt.subplots(1, 2, figsize=(7.4, 3.0), sharey=True, gridspec_kw={"width_ratios": [4, 5]})
panel(x, a["sum"], a["size"], a_lab, "(a) By feet of rise", "how far the river rose (ft)")
panel(y, u.failed, u.gauges, b_lab, "(b) By unit flow", "peak flow per square mile of drainage area")
x.set_ylabel("gauges that failed (%)")
x.set_ylim(0, 30)
fig.tight_layout()
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "fig_unit_flow.png", dpi=300)
fig.savefig(ROOT / "figs" / "fig_unit_flow.pdf")
fig.savefig(ROOT / "paper" / "figs_paper" / "fig_unit_flow.png", dpi=300)
print(a.to_string(), "\nwrote figs/fig_unit_flow.png, .pdf and paper/figs_paper/fig_unit_flow.png")
