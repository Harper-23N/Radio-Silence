"""Map of the upper Guadalupe River and the gauges in the 4 July 2025 case study.

Run from the project folder, after get_river_lines.py:   python code/make_map_guadalupe.py
Reads   data/features.csv and data/site_meta_dev.csv, data/site_meta.csv (which gauges failed, and how), data/maps/guadalupe_lines.json (USGS NLDI, NHDPlus flowlines), data/maps/us_states.json (Natural Earth)
Writes  figs/map_guadalupe.png and .pdf, paper/figs_paper/map_guadalupe.png
River miles are measured along the main river line between the points nearest each gauge, not in a straight line.
Tributary line width grows with the total length of stream above it, so bigger creeks look bigger.
"""
import heapq
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import patheffects
from matplotlib.lines import Line2D

ROOT = Path(__file__).resolve().parent.parent
plt.rcParams["font.family"] = "DejaVu Sans"
VERM, BLUE, INK, INK2, RIVER, CREEK = "#D55E00", "#0072B2", "#0b0b0b", "#52514e", "#4f94bd", "#a9cbe0"
g = json.loads((ROOT / "data" / "maps" / "guadalupe_lines.json").read_text(encoding="utf-8"))
xy = {k: tuple(v["xy"]) for k, v in g["gauges"].items()}
COS = math.cos(math.radians(30.0))


def miles(a, b):
    return math.hypot((a[0] - b[0]) * 69.17 * COS, (a[1] - b[1]) * 68.88)


graph = defaultdict(list)
for l in g["main"]:
    p = [tuple(c) for c in l["xy"]]
    for a, b in zip(p, p[1:]):
        graph[a].append((b, miles(a, b))); graph[b].append((a, miles(a, b)))


def snap(p):
    return min(graph, key=lambda q: miles(p, q))


def along(a, b):
    """Shortest route along the main river line: (miles, points)."""
    a, b = snap(a), snap(b)
    best, prev, heap = {a: 0.0}, {}, [(0.0, a)]
    while heap:
        d, u = heapq.heappop(heap)
        if u == b:
            pts = [u]
            while u in prev:
                u = prev[u]; pts.append(u)
            return d, pts[::-1]
        if d > best[u]:
            continue
        for v, w in graph[u]:
            if d + w < best.get(v, 1e9):
                best[v] = d + w; prev[v] = u; heapq.heappush(heap, (d + w, v))
    raise SystemExit("the main river line is broken between two gauges")


# size of each tributary line: its own length plus everything that flows into it
main_ids = {l["id"] for l in g["main"]}
trib = [l for l in g["tributaries"] if l["id"] not in main_ids]
seg = [[tuple(c) for c in l["xy"]] for l in trib]
length = [sum(miles(a, b) for a, b in zip(p, p[1:])) for p in seg]
ends = defaultdict(list)
for i, p in enumerate(seg):
    ends[p[-1]].append(i)                       # NHDPlus lines are drawn downstream
total = {}


def upstream(i, seen=()):
    if i not in total:
        total[i] = length[i] + sum(upstream(j, seen + (i,)) for j in ends[seg[i][0]] if j != i and j not in seen)
    return total[i]


for i in range(len(seg)):
    upstream(i)

fig, ax = plt.subplots(figsize=(7.4, 4.3))
for i, p in enumerate(seg):
    ax.plot(*zip(*p), color=CREEK, lw=0.45 + 1.5 * (total[i] / max(total.values())) ** 0.5, zorder=1, solid_capstyle="round")
for l in g["main"]:
    ax.plot(*zip(*l["xy"]), color=RIVER, lw=2.6, zorder=2, solid_capstyle="round")
halo = [patheffects.withStroke(linewidth=2.6, foreground="white")]

for a, b in [("08165500", "08166200"), ("08166200", "08166250")]:
    d, pts = along(xy[a], xy[b])
    print(f"{g['gauges'][a]['name']} to {g['gauges'][b]['name']}: {d:.1f} river miles ({miles(xy[a], xy[b]):.1f} in a straight line)")
    run = np.cumsum([0] + [miles(p, q) for p, q in zip(pts, pts[1:])])
    m = pts[int(np.searchsorted(run, d / 2))]
    off = (-26, -30) if a == "08165500" else (-46, -8)
    ax.annotate(f"{d:.1f} river\nmiles", m, off, textcoords="offset points", ha="center", va="center", fontsize=8, color="#1f5f86",
                fontweight="bold", path_effects=halo, zorder=7, arrowprops=dict(arrowstyle="-", color="#1f5f86", lw=0.7))

f = pd.read_csv(ROOT / "data" / "features.csv", dtype={"site": str})
m = pd.concat([pd.read_csv(ROOT / "data" / n, dtype={"site": str}) for n in ("site_meta.csv", "site_meta_dev.csv")])
f = f[f.event == "texas"].merge(m[["event", "site", "latitude", "longitude"]].drop_duplicates(["event", "site"]), on=["event", "site"])
f = f[f.site.str.startswith(("08165", "08166", "08167")) & (f.longitude < -98.86)].set_index("site")   # upper Guadalupe gauges only
print(f[["fail", "live_class"]].to_string())
assert f.fail.notna().all()
# marker, colour and size come from the study's own results
for k, r in f.iterrows():
    mk, col, ms = ("o", "#77756f", 6) if r.fail == 0 else ("o", VERM, 10) if r.live_class == "SILENT" else ("D", BLUE, 8.5)
    ax.plot(r.longitude, r.latitude, mk, ms=ms, color=col, mec="white", mew=1.2, zorder=8)
NOTES = [("08165500", "Hunt", "went silent at 29.45 ft;\ncrest was 37.52 ft", (-40, 58)),
         ("08166200", "Kerrville", "sent an impossible 94.5 ft, then\nrecorded its 34.29 ft crest", (78, 50)),
         ("08166250", "Center Point", "read about 9 ft too low;\ncrest was 39.61 ft", (88, 22))]
for k, name, txt, off in NOTES:
    ax.annotate(f"{name}\n", xy[k], off, textcoords="offset points", ha="center", va="center", fontsize=9.5, fontweight="bold", color=INK,
                zorder=9, path_effects=halo, arrowprops=dict(arrowstyle="-", color=INK2, lw=0.7, shrinkB=5))
    ax.annotate(txt, xy[k], (off[0], off[1] - 11), textcoords="offset points", ha="center", va="center", fontsize=7.8, color=INK, zorder=9,
                bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85))
x0, x1, y0, y1 = -99.70, -98.86, 29.835, 30.262
for t, lo, la, rot in [("North Fork", -99.475, 30.078, 0), ("South Fork", -99.36, 29.985, 0), ("Johnson Creek", -99.43, 30.205, 0),
                       ("Guadalupe River", -98.985, 29.922, 0)]:
    ax.text(lo, la, t, fontsize=8, style="italic", color="#1f5f86", ha="center", va="center", rotation=rot, zorder=6, path_effects=halo)
ax.annotate("", (-98.90, 29.895), (-98.965, 29.895), arrowprops=dict(arrowstyle="-|>", color="#1f5f86", lw=1.3))
ax.text(-98.9325, 29.885, "flow", fontsize=7.5, color="#1f5f86", ha="center", va="top")
ax.set_xlim(x0, x1); ax.set_ylim(y0, y1); ax.set_aspect(1 / COS); ax.set_xticks([]); ax.set_yticks([])
for s in ax.spines.values():
    s.set_color("#a9a7a0")
w = 5 / (69.17 * COS)
ax.plot([-99.675, -99.675 + w], [29.86, 29.86], color=INK, lw=2, zorder=9)
ax.text(-99.675 + w / 2, 29.866, "5 miles", ha="center", va="bottom", fontsize=8)
ins = ax.inset_axes([0.845, 0.70, 0.15, 0.29]); ins.set_facecolor("white")
for r in json.loads((ROOT / "data" / "maps" / "us_states.json").read_text(encoding="utf-8"))["states"]["TX"]:
    ins.fill(*np.array(r).T, facecolor="#efede6", edgecolor="#8f8d86", lw=0.7)
ins.plot((x0 + x1) / 2, (y0 + y1) / 2, "s", color=VERM, ms=4.5)
ins.text(-99.2, 32.2, "Texas", fontsize=7.5, ha="center", color=INK2)
ins.set_aspect(1 / math.cos(math.radians(31))); ins.set_xticks([]); ins.set_yticks([])
for s in ins.spines.values():
    s.set_color("#c9c7c0")
ax.legend(handles=[Line2D([], [], ls="", marker="o", ms=8, color=VERM, label="went silent"),
                   Line2D([], [], ls="", marker="D", ms=7, color=BLUE, label="kept sending wrong numbers"),
                   Line2D([], [], ls="", marker="o", ms=5.5, color="#77756f", label="did not fail")],
          loc="upper center", bbox_to_anchor=(0.5, -0.01), ncol=3, frameon=False, fontsize=8.5, handletextpad=0.2)
fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.08)
for d in (ROOT / "figs", ROOT / "paper" / "figs_paper"):
    d.mkdir(parents=True, exist_ok=True)
fig.savefig(ROOT / "figs" / "map_guadalupe.png", dpi=300)
fig.savefig(ROOT / "figs" / "map_guadalupe.pdf")
fig.savefig(ROOT / "paper" / "figs_paper" / "map_guadalupe.png", dpi=300)
print("wrote figs/map_guadalupe.png, .pdf and paper/figs_paper/map_guadalupe.png")
