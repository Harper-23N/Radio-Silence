"""Four real gauges, one for each way a live feed can fail (Section 2.3).

Run from the project folder:   python code/make_fig_failure_types.py
Reads   data/dark_rows/*_iem.csv (live feed, Iowa State) and *_usgs.csv (USGS archive) for four gauges
Writes  figs/fig_failure_types.png and .pdf, paper/figs_paper/fig_failure_types.png
Nothing is computed or classified here; the plot shows the saved readings. Lines break where readings are over 90 min apart.
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data" / "dark_rows"
ORANGE, BLUE, INK, INK2, GRID = "#D55E00", "#0072B2", "#0b0b0b", "#52514e", "#e4e3df"
TZ = "America/Chicago"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})


def load(name, kind):
    d = pd.read_csv(D / f"{name}_{kind}.csv")
    d["t"] = pd.to_datetime(d.time_utc, utc=True, format="mixed").dt.tz_convert(TZ).dt.tz_localize(None)
    return d.dropna(subset=["value_ft"]).sort_values("t")[["t", "value_ft"]].reset_index(drop=True)


def broken(d):
    """Insert a blank wherever two readings are more than 90 minutes apart, so the line breaks there."""
    hole = d[d.t.diff() > pd.Timedelta("90min")].copy()
    hole["t"] -= pd.Timedelta("1min")
    hole["value_ft"] = np.nan
    return pd.concat([d, hole]).sort_values("t")


PANELS = [  # file, title, place, window start, end, y limits, surveyed or archive crest to mark (time, ft)
    ("04_08165500_texas", "SILENT: the readings stop", "Hunt, Texas, July 2025", "2025-07-03 22:00", "2025-07-05 18:00", (0, 42)),
    ("20_08068800_harvey", "FROZEN: the same number repeats", "08068800, near Houston, Harvey 2017", "2017-08-27 07:00", "2017-08-29 00:00", (122, 131.5)),
    ("24_08166250_texas", "UNDER_READ: believable but too low", "Center Point, Texas, July 2025", "2025-07-03 22:00", "2025-07-05 00:00", (0, 44)),
    ("30_08072600_harvey", "IMPLAUSIBLE: a number no river could reach", "08072600, near Houston, Harvey 2017", "2017-08-28 01:00", "2017-09-01 00:00", (80, 88))]

fig, axes = plt.subplots(2, 2, figsize=(7.4, 5.0))
for ax, (name, title, place, a, b, yl) in zip(axes.flat, PANELS):
    live, arch = load(name, "iem"), load(name, "usgs")
    a, b = pd.Timestamp(a), pd.Timestamp(b)
    live, arch = (x[(x.t >= a) & (x.t <= b)] for x in (live, arch))
    if name.startswith("04"):      # the 37.52 ft crest was inserted after the flood; the gauge never sent it
        live = live[live.value_ft != 37.52]
    lone = arch[(arch.t.diff() > pd.Timedelta("90min")) & (arch.t.shift(-1) - arch.t > pd.Timedelta("90min"))]
    top = arch.loc[[arch.value_ft.idxmax()]]
    A = broken(arch[~arch.index.isin(top.index)])
    ax.plot(A.t, A.value_ft, color=BLUE, lw=3.2, alpha=0.45, solid_capstyle="round", zorder=2)
    ax.plot(top.t, top.value_ft, "o", mfc="white", mec=BLUE, mew=1.6, ms=6.5, zorder=5)
    ax.annotate(f"crest {top.value_ft.iloc[0]:.1f} ft", (top.t.iloc[0], top.value_ft.iloc[0]), xytext=(7, 1),
                textcoords="offset points", fontsize=7.5, color=BLUE, va="center")
    off = live.value_ft > yl[1]
    L = broken(live[~off])
    ax.plot(L.t, L.value_ft, color=ORANGE, lw=1.5, marker=".", ms=2.2, zorder=4)
    if off.any():
        y = yl[1] - 0.05 * (yl[1] - yl[0])
        ax.plot(live.t[off], [y] * off.sum(), "|", color=ORANGE, ms=6, zorder=4)
        ax.text(live.t[off].iloc[0], y - 0.05 * (yl[1] - yl[0]), f"live feed says {live.value_ft[off].mode()[0]:,.2f} ft (far off this scale)",
                fontsize=7.5, color=ORANGE, va="top")
    ax.set_xlim(a, b); ax.set_ylim(*yl)
    ax.set_title(title, loc="left", fontsize=9, color=INK, fontweight="bold", pad=15)
    ax.text(0, 1.03, place, transform=ax.transAxes, fontsize=7.8, color=INK2)
    loc = mdates.AutoDateLocator(minticks=3, maxticks=5)
    ax.xaxis.set_major_locator(loc); ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d\n%H:%M"))
    ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
    print(name, "live", len(live), "archive", len(arch), "archive max", float(top.value_ft.iloc[0]), "live max", live.value_ft.max())
for ax in axes[:, 0]:
    ax.set_ylabel("gage height (ft)")
fig.legend(handles=[Line2D([], [], color=ORANGE, lw=1.5, marker=".", label="live feed"),
                    Line2D([], [], color=BLUE, lw=3.2, alpha=0.45, label="USGS archive"),
                    Line2D([], [], ls="", marker="o", mfc="white", mec=BLUE, mew=1.6, label="highest archive value")],
           loc="lower center", ncol=3, frameon=False, fontsize=8.5)
fig.tight_layout(rect=(0, 0.05, 1, 1), h_pad=1.6)
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "fig_failure_types.png", dpi=300)
fig.savefig(ROOT / "figs" / "fig_failure_types.pdf")
fig.savefig(ROOT / "paper" / "figs_paper" / "fig_failure_types.png", dpi=300)
print("wrote figs/fig_failure_types.png, .pdf and paper/figs_paper/fig_failure_types.png")
