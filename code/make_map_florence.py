"""Close-up map of one flood: Hurricane Florence, 2018. Do failures sit where rivers rose most?

Run from the project folder:   python code/make_map_florence.py
Reads   data/features.csv, data/site_meta.csv, data/maps/us_states.json (Natural Earth, public domain)
Writes  figs/map_florence.png and .pdf, paper/figs_paper/map_florence.png
Why Florence: of the 17 test floods it has the most gauges that rose 20 ft or more (checked below, not hand-picked).
Illustration only: nothing is tested here. Needs numpy, pandas, matplotlib.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import patheffects
from matplotlib.lines import Line2D

plt.rcParams["font.family"] = "DejaVu Sans"
ROOT = Path(__file__).resolve().parent.parent
D, EVENT = ROOT / "data", "2018_florence"
VERM, INK, INK2 = "#D55E00", "#0b0b0b", "#52514e"
BINS = [(-1e9, 5, "#cfe0ee", 9, "under 5 ft"), (5, 10, "#8fbbdc", 13, "5-10 ft"),
        (10, 20, "#3a82b8", 19, "10-20 ft"), (20, 1e9, "#0b3c66", 30, "20 ft or more")]

f = pd.read_csv(D / "features.csv", dtype={"site": str})
t = f[(f.dev_test == "test") & f.fail.notna()]
big = t[t.rise_ft >= 20].groupby("event").size().sort_values(ascending=False)
assert big.index[0] == EVENT, big
m = pd.read_csv(D / "site_meta.csv", dtype={"site": str})
f = t[t.event == EVENT].merge(m[["event", "site", "latitude", "longitude"]].drop_duplicates(["event", "site"]),
                              on=["event", "site"], how="left", validate="1:1")
assert f.latitude.notna().all() and f.rise_ft.notna().all()
states = json.loads((D / "maps" / "us_states.json").read_text(encoding="utf-8"))["states"]

fig, ax = plt.subplots(figsize=(7.2, 4.9))
ax.set_facecolor("#ffffff")
for rings in states.values():
    for r in rings:
        ax.fill(*np.array(r).T, facecolor="#f6f5f1", edgecolor="#a9a7a0", lw=0.7, zorder=1)
h = []
for i, (lo, hi, col, size, lab) in enumerate(BINS):
    s = f[(f.rise_ft >= lo) & (f.rise_ft < hi)]
    k, n = int(s.fail.sum()), len(s)
    ax.scatter(s.longitude, s.latitude, s=size, color=col, edgecolor="white", lw=0.35, zorder=2 + i)
    h.append(Line2D([], [], ls="", marker="o", ms=size ** 0.5 + 1, mfc=col, mec="white",
                    label=f"{lab}: {k} of {n} failed ({100 * k / n:.1f}%)"))
    print(f"{lab:15s} {k:3d} of {n:3d} failed")
bad = f[f.fail == 1]
ax.scatter(bad.longitude, bad.latitude, s=88, facecolor="none", edgecolor=VERM, lw=1.7, zorder=8)
h.append(Line2D([], [], ls="", marker="o", ms=9, mfc="none", mec=VERM, mew=1.7, label=f"gauge failed ({len(bad)})"))
x0, x1, y0, y1 = f.longitude.min() - .35, f.longitude.max() + .35, f.latitude.min() - .3, f.latitude.max() + .3
for text, lo, la in [("NORTH CAROLINA", -78.9, 35.45), ("SOUTH CAROLINA", -80.6, 33.75), ("VIRGINIA", -78.3, 37.35), ("WEST VIRGINIA", -81.1, 38.1)]:
    if x0 < lo < x1 and y0 < la < y1:
        ax.text(lo, la, text, fontsize=7, color="#77756f", ha="center", va="center", zorder=9,
                path_effects=[patheffects.withStroke(linewidth=2.2, foreground="white")])
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1)
ax.set_aspect(1 / np.cos(np.radians((y0 + y1) / 2)))
ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#a9a7a0")
# 50-mile scale bar
la = y0 + 0.07 * (y1 - y0); w = 50 / (69.17 * np.cos(np.radians(la))); xs = x1 - 0.05 * (x1 - x0) - w
ax.plot([xs, xs + w], [la, la], color=INK, lw=2, zorder=9)
ax.text(xs + w / 2, la + 0.015 * (y1 - y0), "50 miles", ha="center", va="bottom", fontsize=8, zorder=9)
fig.legend(handles=h, title="How far the river rose", title_fontsize=8.5, fontsize=8, frameon=False, loc="center left",
           bbox_to_anchor=(0.60, 0.5), alignment="left", labelspacing=0.8)
fig.subplots_adjust(left=0.01, right=0.60, top=0.99, bottom=0.01)
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "map_florence.png", dpi=300, bbox_inches="tight", pad_inches=0.04)
fig.savefig(ROOT / "figs" / "map_florence.pdf", bbox_inches="tight", pad_inches=0.04)
fig.savefig(ROOT / "paper" / "figs_paper" / "map_florence.png", dpi=300, bbox_inches="tight", pad_inches=0.04)
print("wrote figs/map_florence.png, .pdf and paper/figs_paper/map_florence.png")
