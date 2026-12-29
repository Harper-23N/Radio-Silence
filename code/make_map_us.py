"""Map of every gauge-event in the study, marked by whether the gauge failed.

Run from the project folder:   python code/make_map_us.py
Reads   data/features.csv, data/site_meta.csv, data/site_meta_dev.csv, data/maps/us_states.json (Natural Earth, public domain)
Writes  figs/map_us.png and .pdf, paper/figs_paper/map_us.png
Needs only numpy, pandas and matplotlib. Projection: Albers equal-area (29.5, 45.5, centre 96 W, 37.5 N).
A gauge in several floods is drawn once per flood at the same place; failures are drawn on top.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.lines import Line2D

plt.rcParams["font.family"] = "DejaVu Sans"   # ships with matplotlib, so it looks the same everywhere
ROOT = Path(__file__).resolve().parent.parent
D = ROOT / "data"
BLUE, VERM, GREY, INK, INK2 = "#0072B2", "#D55E00", "#b9b7b1", "#0b0b0b", "#52514e"


def albers(lon, lat):
    p1, p2, p0, l0 = np.radians([29.5, 45.5, 37.5, -96.0])
    lon, lat = np.radians(np.asarray(lon, float)), np.radians(np.asarray(lat, float))
    n = (np.sin(p1) + np.sin(p2)) / 2
    c = np.cos(p1) ** 2 + 2 * n * np.sin(p1)
    rho, rho0 = (6371 * np.sqrt(c - 2 * n * np.sin(p)) / n for p in (lat, p0))
    return rho * np.sin(n * (lon - l0)), rho0 - rho * np.cos(n * (lon - l0))


f = pd.read_csv(D / "features.csv", dtype={"site": str})
m = pd.concat([pd.read_csv(D / n, dtype={"site": str}) for n in ("site_meta.csv", "site_meta_dev.csv")])
f = f.merge(m[["event", "site", "latitude", "longitude"]].drop_duplicates(["event", "site"]), on=["event", "site"],
            how="left", validate="1:1")
f = f[f.fail.notna()].copy()
assert f.latitude.notna().all()
f["x"], f["y"] = albers(f.longitude, f.latitude)
bad = f[f.fail == 1]
silent, wrong = bad[bad.live_class == "SILENT"], bad[bad.live_class.isin(["FROZEN", "UNDER_READ", "IMPLAUSIBLE"])]
ok = f[f.fail == 0]
assert len(silent) + len(wrong) == len(bad), "a failure has no failure type"

states = json.loads((D / "maps" / "us_states.json").read_text(encoding="utf-8"))["states"]


def draw(ax, s_ok, s_bad):
    for rings in states.values():
        for r in rings:
            ax.fill(*albers(*np.array(r).T), facecolor="#f6f5f1", edgecolor="#a9a7a0", lw=0.5, zorder=1)
    ax.scatter(ok.x, ok.y, s=s_ok, color=GREY, lw=0, zorder=2)
    ax.scatter(wrong.x, wrong.y, s=s_bad, marker="D", color=BLUE, edgecolor="white", lw=0.4, zorder=4)
    ax.scatter(silent.x, silent.y, s=s_bad * 1.25, marker="o", color=VERM, edgecolor="white", lw=0.4, zorder=3)
    ax.set_aspect("equal")
    ax.margins(x=0.02, y=0.01)
    ax.axis("off")


fig, ax = plt.subplots(figsize=(7.4, 4.75))
draw(ax, 3.2, 17)
# (label, longitude, latitude of the text, pointer lon, lat or None)
for text, lo, la, plo, pla in [
        ("Harvey\n2017", -92.6, 27.6, -94.6, 29.2), ("Guadalupe River\nJuly 2025", -103.2, 27.6, -99.4, 29.9),
        ("Irma 2017\nIan 2022", -86.3, 26.6, -82.6, 27.6), ("Florence\n2018", -73.4, 33.4, -77.4, 34.7),
        ("Helene\n2024", -75.6, 30.6, -82.3, 35.3), ("California\n2022-23", -117.3, 39.6, -121.0, 37.2),
        ("Iowa and Midwest\n2018, 2024", -101.6, 44.6, -96.4, 43.1), ("Kentucky\n2022", -92.6, 38.6, -83.7, 37.6),
        ("Ida\n2021", -70.4, 39.0, -74.2, 40.4), ("Vermont\n2023", -77.6, 46.6, -72.9, 44.3),
        ("Yellowstone\n2022", -106.2, 47.3, -109.6, 45.8), ("Arizona\n2017", -113.6, 36.0, -112.0, 34.2),
        ("New Mexico\n2024, 2025", -105.4, 35.4, -105.6, 33.7)]:
    (x, y), (px, py) = albers(lo, la), albers(plo, pla)
    ax.annotate(text, (px, py), (x, y), fontsize=7.5, color=INK, ha="center", va="center", zorder=6,
                arrowprops=dict(arrowstyle="-", color=INK2, lw=0.6, shrinkA=1, shrinkB=1),
                bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.8))
h = [Line2D([], [], ls="", marker="o", ms=5.5, color=VERM, label=f"Went silent ({len(silent):,})"),
     Line2D([], [], ls="", marker="D", ms=4.5, color=BLUE, label=f"Kept sending wrong numbers ({len(wrong):,})"),
     Line2D([], [], ls="", marker="o", ms=3, color=GREY, label=f"Did not fail ({len(ok):,})")]
ax.legend(handles=h, loc="upper center", bbox_to_anchor=(0.5, 0.02), ncol=3, frameon=False, fontsize=8.5, handletextpad=0.2)
fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.08)
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "map_us.png", dpi=300)
fig.savefig(ROOT / "figs" / "map_us.pdf")
fig.savefig(ROOT / "paper" / "figs_paper" / "map_us.png", dpi=300)
print(f"{len(f):,} gauge-events, {f.event.nunique()} floods: {len(bad)} failed ({len(silent)} silent, {len(wrong)} wrong numbers)")
print("wrote figs/map_us.png, .pdf and paper/figs_paper/map_us.png")
