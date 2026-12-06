"""RadioSilence Hour 90: detector flowchart for the paper (figs/fig_detector_flowchart.png).

Run from the project folder:   python code/make_flowchart.py
Locked values from data/thresholds.json (5 Dec 2026).
"""
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

BLUE, ORANGE, GREY, INK = "#2a78d6", "#eb6834", "#8a8a8a", "#222222"
OUT = Path("figs") / "fig_detector_flowchart.png"

fig, ax = plt.subplots(figsize=(12, 7.4), dpi=200)
ax.set_xlim(0, 120)
ax.set_ylim(0, 74)
ax.axis("off")


def box(x, y, w, h, title, body, edge=INK, dashed=False, fill="white", title_color=INK):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2",
                                fc=fill, ec=edge, lw=1.6, ls=(0, (4, 3)) if dashed else "-"))
    ax.text(x + w / 2, y + h - 2.2, title, ha="center", va="top", fontsize=10.5, weight="bold", color=title_color)
    if body:
        ax.text(x + w / 2, y + h - 5.5, body, ha="center", va="top", fontsize=8.3, color=INK, linespacing=1.35)


def arrow(p, q, dashed=False, color=INK):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="-|>", mutation_scale=13, lw=1.4, color=color,
                                 ls=(0, (4, 3)) if dashed else "-", shrinkA=2, shrinkB=2))


# input
box(1, 31, 17, 16, "Every 15 min", "a reading arrives\n(or does not)\nlive feed only,\nno later archive values")

# rules
rx, rw, rh = 27, 33, 14
rules = [
    (48, "SILENT", "no reading for > 2x usual interval\n(at least 30 min) after a rise\nof ≥ 0.5 ft in the hour before"),
    (32, "FROZEN", "within 0.05 ft for ≥ 2 h (4+ readings),\n≥ 6 ft above the 24-h low,\nrising before or upstream rising"),
    (16, "IMPLAUSIBLE", "below −0.5 ft (sudden drop), above\nmax(op. max, record) + 2 ft,\nor a one-reading spike > 15 ft"),
]
for y, t, b in rules:
    box(rx, y, rw, rh, t, b, edge=BLUE, title_color=BLUE)
    arrow((18.6, 39), (rx - 0.6, y + rh / 2))
box(rx, 2, rw, 11, "UNDER_READ", "case study only (not locked):\nrises < 0.3x its upstream neighbour", edge=GREY,
    dashed=True, title_color=GREY)
arrow((18.6, 39), (rx - 0.6, 7.5), dashed=True, color=GREY)

# decision
dx, dy = 74, 39
ax.add_patch(plt.Polygon([(dx - 8, dy), (dx, dy + 7), (dx + 8, dy), (dx, dy - 7)], fc="white", ec=INK, lw=1.6))
ax.text(dx, dy, "any rule\nfired?", ha="center", va="center", fontsize=9.5, weight="bold", color=INK)
for y, _, _ in rules:
    arrow((rx + rw + 0.6, y + rh / 2), (dx - 6.5, dy + 1.2 if y > 40 else (dy if y > 20 else dy - 1.2)))

# outcomes
box(89, 52, 14, 9, "OK", "keep watching", edge=INK)
arrow((dx + 3, dy + 5), (89 - 0.6, 56.5))
ax.text(79.5, 49, "no", fontsize=9, color=INK)
box(89, 18, 16, 14, "ALARM", "rule + reason + time\n(same rule within 6 h\n= one episode)", edge=ORANGE,
    fill="#fdeee7", title_color=ORANGE)
arrow((dx + 3, dy - 5), (89 - 0.6, 25))
ax.text(79.5, 27.5, "yes", fontsize=9, color=INK)

# optional virtual gauge
box(108, 18, 11, 14, "Optional", "virtual-gauge\nestimate\n(Part C)", edge=GREY, dashed=True, title_color=GREY)
arrow((105.6, 25), (108 - 0.6, 25), dashed=True, color=GREY)

ax.text(1, 71, "RadioSilence real-time detector (locked 5 Dec 2026)", fontsize=12.5, weight="bold", color=INK)
ax.text(1, 67.3, "Each rule uses only readings available at that moment. Blue = locked rules; grey dashed = not part "
        "of the locked detector.", fontsize=8.8, color="#555555")

OUT.parent.mkdir(exist_ok=True)
fig.savefig(OUT, bbox_inches="tight", facecolor="white")
print(f"wrote {OUT}")