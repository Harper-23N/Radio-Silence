"""RadioSilence Figure 6: the Guadalupe, 4 July 2025, as the forecaster saw it, with the locked detector's alarms.

Run from the project folder:   python code/make_fig6.py
Reads   data/live/texas/HNTT2.csv, KRRT2.csv, GCTT2.csv   (Iowa State live feed: what the forecaster saw)
        data/guadalupe_4jul2025_hydrographs.json         (USGS record: survey crests, Kerrville for the estimate)
        data/replay_dev_locked.csv                       (locked detector alarms, Hour 85 replay)
        data/vg_models.json                              (Kerrville -> Center Point model, Hour 94)
        data/known_inserted_live.csv                     (values added to the live archive later: left out)
Writes  figs/fig6_guadalupe.png and .pdf, figs/fig6_guadalupe_caption.txt
Nothing is refitted or re-run: the alarms are the locked replay's, the estimate is the Hour 96 model.
Colours: Okabe-Ito (colour-blind safe), as in Figures 2, 3 and 5. Times are CDT (UTC-5).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA, FIGS = ROOT / "data", ROOT / "figs"
BLUE, VERM, GREEN, RED = "#0072B2", "#D55E00", "#009E73", "#B2182B"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
T0, T1 = pd.Timestamp("2025-07-04 06:00", tz="UTC"), pd.Timestamp("2025-07-04 15:00", tz="UTC")
YMAX = 45
# marker shape as well as colour, so the lines can be told apart without colour
MARK = {"Hunt": "o", "Kerrville": "s", "Center Point": "^"}
DIRECT = {"Hunt": (2.95, 13.2, "right"), "Kerrville": (6.12, 31.5, "right"), "Center Point": (9.6, 16.0, "right")}
GAUGES = [("08165500", "HNTT2", "Hunt", BLUE), ("08166200", "KRRT2", "Kerrville", VERM),
          ("08166250", "GCTT2", "Center Point", GREEN)]
CP_KEY = "08166200_08166250|texas"


def h(t):
    """UTC timestamps -> hours after midnight CDT."""
    return (pd.DatetimeIndex(t) - pd.Timestamp("2025-07-04 05:00", tz="UTC")).total_seconds() / 3600


def live(nwsli):
    d = pd.read_csv(DATA / "live" / "texas" / f"{nwsli}.csv")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values,
                  index=pd.to_datetime(d.time_utc, utc=True, format="ISO8601")).dropna().sort_index()
    ins = pd.read_csv(DATA / "known_inserted_live.csv")
    ins = pd.to_datetime(ins[ins.nwsli == nwsli].time_utc, utc=True, format="ISO8601")
    s = s[~s.index.isin(ins)]                                   # never sent by the gauge
    return s[(s.index >= T0 - pd.Timedelta(hours=1)) & (s.index <= T1)]


def clock(t):
    """UTC timestamp -> '4:30 am' CDT (portable: no %-I, which Windows lacks)."""
    c = t - pd.Timedelta(hours=5)
    return f"{c.hour % 12 or 12}:{c.minute:02d} {'am' if c.hour < 12 else 'pm'}"


BOX = dict(fc=SURF, ec="none", pad=0.6, alpha=0.85)


def main():
    hyd = json.loads((DATA / "guadalupe_4jul2025_hydrographs.json").read_text(encoding="utf-8"))
    alarms = pd.read_csv(DATA / "replay_dev_locked.csv", dtype={"site": str})
    alarms = alarms[(alarms.event == "texas") & alarms.new_episode & alarms.site.isin([g[0] for g in GAUGES])].copy()
    alarms["t"] = pd.to_datetime(alarms.fired_at_utc, utc=True)
    alarms = alarms[(alarms.t >= T0) & (alarms.t <= T1)].sort_values("t")
    cp = json.loads((DATA / "vg_models.json").read_text(encoding="utf-8"))[CP_KEY]
    lin = cp["linear"]

    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    x0, x1 = h([T0])[0], h([T1])[0]

    # virtual gauge for Center Point from Kerrville's USGS record (the Hour 96 estimate)
    k = pd.Series({pd.Timestamp(f"2025-07-04 {a}", tz="UTC"): v for a, v in hyd["kerrville_08166200"]})
    vt = k.index + pd.Timedelta(hours=cp["lag_h"])
    vg = lin["coef"][0] + lin["coef"][1] * k.to_numpy()
    keep = (vt >= T0) & (vt <= T1)
    hv, vv = h(vt[keep]), vg[keep]
    ax.fill_between(hv, np.clip(vv + lin["resid_p05_ft"], 0, YMAX), np.clip(vv + lin["resid_p95_ft"], 0, YMAX),
                    color=GREEN, alpha=0.12, lw=0, zorder=1)
    ax.plot(hv, np.clip(vv, 0, YMAX), color=GREEN, lw=1.5, ls=(0, (5, 3)), zorder=2,
            label="Center Point, virtual gauge from Kerrville (90% range shaded)")
    i = int(np.argmax(vv))
    top = np.asarray(hv)[vv >= YMAX]
    ax.text(top.mean() if len(top) else hv[i], YMAX + 0.8, f"virtual gauge peaks at {vv[i]:.1f} ft (off scale)",
            fontsize=7.5, color=GREEN, ha="center", va="bottom", clip_on=False)

    # live feed: what the forecaster saw; values above the axis are marked, not drawn off the page
    last = {}
    for site, nws, name, col in GAUGES:
        s = live(nws)
        ax.plot(h(s.index), s.to_numpy(), color=col, lw=1.6, zorder=3, label=f"{name} (live feed)",
                marker=MARK[name], ms=3.6, mec=SURF, mew=0.4)
        dx, dy, ha = DIRECT[name]
        ax.text(dx, dy, name, fontsize=8.5, color=col, fontweight="bold", ha=ha, va="center", bbox=BOX, zorder=7)
        for t, v in s[s > YMAX].items():
            ax.plot(h([t])[0], YMAX, marker="^", color=col, ms=6, clip_on=False, zorder=4)
            ax.text(h([t])[0] - 0.1, YMAX + 0.8, f"{name} sent {v:.1f} ft", fontsize=7.5, color=col, ha="right",
                    va="bottom", clip_on=False)
        last[name] = s.index.max()
        gap = s.index.to_series().diff() > pd.Timedelta(minutes=30)
        for t in list(s.index[gap.to_numpy()]) + ([T1] if T1 - s.index.max() > pd.Timedelta(minutes=30) else []):
            a = s.index[s.index < t].max()
            ax.axvspan(h([a])[0], h([t])[0], color=col, alpha=0.07, lw=0, zorder=0)
            ax.text(h([t])[0] - 0.08, 1.0, f"{name}: no reports after {clock(a)}", fontsize=7.5, color=col,
                    ha="right", va="bottom", bbox=BOX, zorder=6)

    # USGS survey crests (never sent by the gauges)
    for key, name, col in [("hunt_08165500", "Hunt", BLUE), ("centerpoint_08166250", "Center Point", GREEN)]:
        t, v = hyd[key][-1]
        ht = h([pd.Timestamp(f"2025-07-04 {t}", tz="UTC")])[0]
        ax.plot(ht, v, "o", mfc=SURF, mec=col, mew=1.6, ms=6.5, zorder=5)
        right = name == "Hunt"                                    # Hunt's label goes right, clear of Kerrville's spike
        ax.text(ht + (0.14 if right else -0.14), v, f"{name} crest {v:.2f} ft (survey)", fontsize=7.5, color=col,
                ha="left" if right else "right", va="center", bbox=BOX, zorder=6)

    # locked detector alarms
    for j, a in enumerate(alarms.itertuples()):
        ht = h([a.t])[0]
        name = dict((g[0], g[2]) for g in GAUGES)[a.site]
        ax.axvline(ht, color=RED, lw=0.9, ls=(0, (2, 2)), zorder=2)
        left = j % 2 == 0                                         # alternate sides so labels never meet
        ax.text(ht + (-0.06 if left else 0.06), 43.5, f"{a.rule} \u00b7 {name} {clock(a.t)}", fontsize=7.5,
                color=RED, fontweight="bold", ha="right" if left else "left", va="top", bbox=BOX, zorder=6)

    ax.set_xlim(x0, x1)
    ax.set_ylim(0, YMAX)
    ticks = np.arange(np.ceil(x0), x1 + 0.01, 1)
    ax.set_xticks(ticks, [f"{int(t) % 12 or 12} am" for t in ticks])
    ax.set_xlabel("4 July 2025, Central Daylight Time")
    ax.set_ylabel("Gage height (ft)")
    ax.legend(frameon=False, fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.17), ncol=2)
    FIGS.mkdir(exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(FIGS / f"fig6_guadalupe.{ext}", dpi=300, bbox_inches="tight")
    (ROOT / "paper" / "figs_paper").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "paper" / "figs_paper" / "fig6_guadalupe.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    rows = [f"{a.rule} at {name_of(a.site)} {clock(a.t)}" for a in alarms.itertuples()]
    cap = (f"Figure 6. The Guadalupe River on 4 July 2025 as received on the live NWS feed (archived by Iowa State), "
           f"with the alarms of the detector locked on 5 December 2026 ({'; '.join(rows)}). Shading: no reports for "
           f"over 30 min. Open circles: crests USGS added later from surveys; no gauge sent them. The locked detector "
           f"raised no alarm at Center Point, whose feed showed about 21 ft while the river crested at 39.61 ft. Dashed: "
           f"the virtual gauge for Center Point from Kerrville's USGS record {cp['lag_h']:.2f} h earlier, fitted on "
           f"{len(cp['train_peaks'])} earlier floods ({cp['train_peaks'][0][:4]}-{cp['train_peaks'][-1][:4]}); it peaked "
           f"at {vv.max():.1f} ft, {vv.max() - 39.61:.1f} ft too high, because Kerrville rose far beyond its training "
           f"floods.")
    (FIGS / "fig6_guadalupe_caption.txt").write_text(cap, encoding="utf-8")
    print("wrote figs/fig6_guadalupe.png and .pdf, figs/fig6_guadalupe_caption.txt\n\n" + cap)


def name_of(site):
    return dict((g[0], g[2]) for g in GAUGES)[site]


if __name__ == "__main__":
    main()