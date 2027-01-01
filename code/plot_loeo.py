"""Hour 71: dot plot of the leave-one-flood-out estimates.

Run from the project folder, after loeo.py:   python code/plot_loeo.py
Reads data/loeo.csv and data/table2_main.csv. Writes figs/loeo_rise_or.png.
One dot per dropped flood (rise odds ratio, 95% CI as a line), dashed line = all floods, grey line = 1 (no effect).
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

BLUE, ORANGE = "#0072B2", "#D55E00"  # same palette as the other paper figures (Okabe-Ito)
plt.rcParams["font.family"] = "DejaVu Sans"

o = pd.read_csv("data/loeo.csv").sort_values("odds_ratio").reset_index(drop=True)
main = pd.read_csv("data/table2_main.csv")
base = float(main.loc[main.term == "np.log1p(rise_ft)", "odds_ratio"].iloc[0])

fig, ax = plt.subplots(figsize=(7.5, 0.28 * len(o) + 1.4))
y = range(len(o))
ax.hlines(y, o.ci_low, o.ci_high, color=BLUE, lw=1.5)
ax.plot(o.odds_ratio, y, "o", color=BLUE, ms=5)
ax.axvline(base, color=ORANGE, ls="--", lw=1.5, label=f"all {len(o)} floods ({base:.2f})")
ax.axvline(1, color="grey", lw=1, label="no effect (1)")
ax.set_yticks(list(y))
ax.set_yticklabels(o.dropped_event.str.replace("_", " "), fontsize=8)
ax.set_xscale("log")
ax.set_xticks([1, 2, 3, 5, 10])
ax.set_xticklabels(["1", "2", "3", "5", "10"])
ax.set_xlabel("odds ratio for log(1 + rise), with 95% CI")
ax.set_ylabel("flood left out")
ax.legend(loc="upper left", fontsize=8)
ax.grid(axis="x", alpha=0.3)
Path("figs").mkdir(exist_ok=True)
fig.tight_layout()
fig.savefig("figs/loeo_rise_or.png", dpi=200)
Path("paper/figs_paper").mkdir(parents=True, exist_ok=True)
fig.savefig("paper/figs_paper/loeo_rise_or.png", dpi=200)
print(f"{len(o)} estimates, range {o.odds_ratio.min():.2f}-{o.odds_ratio.max():.2f}; "
      f"lowest CI bound {o.ci_low.min():.2f}. wrote figs/loeo_rise_or.png")