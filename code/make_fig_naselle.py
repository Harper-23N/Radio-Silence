"""The Naselle River outage, 23-24 Dec 2026: what the live feed showed at the time, and what the USGS record shows now.

Run from the project folder:   python code/make_fig_naselle.py
Reads   data/darkwatch_log_v2/2026-12-23.csv to 2026-12-25.csv (my own live logger), data/nas_usgs1.csv (USGS record, pulled later)
Writes  figs/fig_naselle.png and .pdf, paper/figs_paper/fig_naselle.png
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
ORANGE, BLUE, INK, INK2, GRID = "#D55E00", "#0072B2", "#0b0b0b", "#52514e", "#e4e3df"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 8.5, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})
local = lambda s: pd.to_datetime(s, utc=True, format="mixed").dt.tz_convert("America/Los_Angeles").dt.tz_localize(None)

log = pd.concat([pd.read_csv(ROOT / "data" / "darkwatch_log_v2" / f"2026-12-{d}.csv", dtype={"site": str}) for d in (23, 24, 25)])
log = log[log.site == "12010000"].copy()
log["obs"] = local(log.latest_obs_time_utc)
live = log.drop_duplicates("obs").sort_values("obs")
arch = pd.read_csv(ROOT / "data" / "nas_usgs1.csv"); arch["t"] = local(arch.time_utc)
a, b = pd.Timestamp("2026-12-23 17:00"), pd.Timestamp("2026-12-24 09:00")
live, arch = live[live.obs.between(a, b)], arch[arch.t.between(a, b)]


def longest(t):
    g = t.diff(); i = g.idxmax()
    return t[i] - g[i], t[i]


fig, axes = plt.subplots(2, 1, figsize=(7.0, 4.0), sharex=True, sharey=True)
for ax, t, v, col, what, note in [
        (axes[0], live.obs.reset_index(drop=True), live.latest_value_ft, ORANGE, "What the live feed showed at the time", "nothing new"),
        (axes[1], arch.t.reset_index(drop=True), arch.value_ft, BLUE, "What the USGS record showed about two days later", "gap")]:
    s, e = longest(t)
    h = (e - s).total_seconds() / 3600
    lab = f"{int(h)} h" + (f" {round(h % 1 * 60)} min" if h % 1 else "")
    ax.axvspan(s, e, color=col, alpha=0.13, lw=0)
    ax.plot(t, v.values, "o", color=col, ms=5 if col == ORANGE else 3)
    ax.text(s + (e - s) / 2, 10.2, f"{lab}\n{note}", ha="center", va="center", fontsize=8.5, color=INK, fontweight="bold")
    ax.set_title(what, loc="left", fontsize=9, color=INK, fontweight="bold")
    ax.set_ylabel("gage height (ft)"); ax.grid(color=GRID, lw=0.6); ax.set_axisbelow(True)
    print(what, "| longest gap", s, "to", e, "=", h, "h |", len(t), "readings")
axes[1].xaxis.set_major_formatter(mdates.DateFormatter("%H:%M\n%b %d")); axes[1].xaxis.set_major_locator(mdates.HourLocator(interval=3))
axes[1].set_xlim(a, b); axes[1].set_xlabel("Pacific time"); axes[1].set_ylim(6, 11.4)
fig.tight_layout()
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "fig_naselle.png", dpi=300)
fig.savefig(ROOT / "figs" / "fig_naselle.pdf")
fig.savefig(ROOT / "paper" / "figs_paper" / "fig_naselle.png", dpi=300)
print("wrote figs/fig_naselle.png, .pdf and paper/figs_paper/fig_naselle.png")
