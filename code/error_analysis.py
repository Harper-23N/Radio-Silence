"""RadioSilence Hour 104: error analysis of the locked detector on test floods.

Run from the project folder, after score_test.py:   python code/error_analysis.py
Reads   results/test_episodes.csv  (score_test.py: every failure episode, hit_DETECTOR True/False)
        results/test_alarms.csv, results/test_windows.csv  (Hour 101)
        data/features.csv (fail, rise, region, reporting interval), data/census_live.csv (NWS ID, live class)
        data/live/<event>/<nwsli>.csv and data/raw/<event>/<site>.csv  (to draw each case)
Writes  figs/error_missed.png, figs/error_false.png   10 missed failures and 10 false alarms, one panel each
        results/error_cases.csv   one row per case with context columns and an empty 'cause' column to fill in
Cases are drawn at random (seed 2026) so they are not hand-picked; if there are fewer than 10, all are shown.
  Missed failure  a failure episode with no detector alarm from 1 h before to 2 h after it started (metrics.py).
  False alarm     a detector alarm episode that is not a true alarm: on a healthy gauge (fail = 0), or on a
                  failed gauge but outside every failure episode (1 h before its start to its end).
Each panel: USGS archive (grey), live feed (blue), the failure episode (shaded), detector alarms (red lines,
labelled by rule). Group the causes yourself in error_cases.csv (for example: failed before rising, slow river,
tidal gauge, ice, archive gap only) and write what a version 2 would change.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
N, SEED, PAD = 10, 2026, pd.Timedelta(hours=18)
EARLY = pd.Timedelta(hours=1)
BLUE, RED, GREY, INK2, GRID = "#0072B2", "#C0262D", "#9a9a96", "#52514e", "#e4e3df"
plt.rcParams.update({"font.size": 7.5, "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True})


def series(path, a, b):
    if not path.is_file():
        return None
    d = pd.read_csv(path, usecols=["time_utc", "value_ft"], encoding="utf-8-sig")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values,
                  index=pd.to_datetime(d.time_utc, utc=True, format="ISO8601", errors="coerce"))
    s = s[s.index.notna()].dropna().sort_index()
    return s[(s.index >= a) & (s.index <= b)]


def panel(ax, case, live_ids, win, alarms):
    ev, site = case["event"], case["site"]
    w0, w1 = win[(ev, site)]
    anchor = pd.Timestamp(case["time_utc"])
    a, b = max(w0, anchor - PAD), min(w1, anchor + PAD)
    arch = series(DATA / "raw" / ev / f"{site}.csv", a, b)
    nwsli = live_ids.get((ev, site))
    live = series(DATA / "live" / ev / f"{nwsli}.csv", a, b) if isinstance(nwsli, str) else None
    hrs = lambda idx: (idx - anchor).total_seconds() / 3600
    if case.get("ep_start") is not None:
        ax.axvspan(hrs(case["ep_start"]), hrs(case["ep_end"]), color=GRID, lw=0, zorder=0)
    if arch is not None and len(arch):
        ax.plot(hrs(arch.index), arch.values, color=GREY, lw=1.6, label="USGS archive")
    if live is not None and len(live):
        ax.plot(hrs(live.index), live.values, color=BLUE, lw=0.9, marker=".", ms=1.6, label="live feed")
        if arch is not None and len(arch):                 # keep real peaks; only error spikes (> 15 ft above the
            cap = arch.max() + 15                           # archive maximum) may run off the top of the panel
            lo = min(arch.min(), live[live > arch.min() - 15].min() if (live > arch.min() - 15).any() else arch.min())
            ax.set_ylim(lo - 1, max(arch.max(), min(live.max(), cap)) + 2)
            if live.max() > cap or live.min() < arch.min() - 15:
                ax.text(0.99, 0.02, "error readings off the panel", transform=ax.transAxes, ha="right", fontsize=6.5, color=INK2)
    al = alarms[(alarms.event == ev) & (alarms.site == site) & (alarms.fired_at_utc >= a) & (alarms.fired_at_utc <= b)]
    for r in al.itertuples():
        ax.axvline(hrs(r.fired_at_utc), color=RED, lw=1)
        ax.text(hrs(r.fired_at_utc), 0.98, f" {r.rule}", transform=ax.get_xaxis_transform(), color=RED,
                fontsize=6.5, va="top", rotation=90)
    ax.set_title(f"{ev}, {site} ({nwsli if isinstance(nwsli, str) else 'no NWS ID'})\n{case['what']}", fontsize=7.5, loc="left")
    ax.set_xlim(hrs(a), hrs(b))


def grid_plot(cases, live_ids, win, alarms, name, title):
    if not cases:
        print(f"{name}: no cases")
        return
    rows = int(np.ceil(len(cases) / 2))
    fig, axes = plt.subplots(rows, 2, figsize=(7.4, 1.95 * rows + 0.4), squeeze=False)
    for ax, c in zip(axes.flat, cases):
        panel(ax, c, live_ids, win, alarms)
    for ax in axes.flat[len(cases):]:
        ax.axis("off")
    axes.flat[0].legend(frameon=False, fontsize=6.5, loc="upper left")
    for ax in axes[-1]:
        ax.set_xlabel("hours from the episode start / alarm")
    fig.suptitle(title, x=0.01, ha="left", fontsize=9, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    (ROOT / "figs").mkdir(exist_ok=True)
    fig.savefig(ROOT / "figs" / f"{name}.png", dpi=220)
    plt.close(fig)
    print(f"wrote figs/{name}.png ({len(cases)} cases)")


def main():
    ep = pd.read_csv(RESULTS / "test_episodes.csv", dtype={"site": str})
    for c in ("start", "end"):
        ep[c] = pd.to_datetime(ep[c], utc=True, format="ISO8601")
    al = pd.read_csv(RESULTS / "test_alarms.csv", dtype={"site": str})
    al = al[al.method == "DETECTOR"].copy()
    al["fired_at_utc"] = pd.to_datetime(al.fired_at_utc, utc=True, format="ISO8601")
    w = pd.read_csv(RESULTS / "test_windows.csv", dtype={"site": str})
    win = {(r.event, r.site): (pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)) for r in w.itertuples()}
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str}).set_index(["event", "site"])
    live = pd.read_csv(DATA / "census_live.csv", dtype={"site": str}).set_index(["event", "site"])
    live_ids = live.nwsli.to_dict()
    rng = np.random.default_rng(SEED)

    missed = ep[~ep.hit_DETECTOR.astype(bool)]
    pick = missed.iloc[sorted(rng.choice(len(missed), size=min(N, len(missed)), replace=False))] if len(missed) else missed
    m_cases = []
    for _, r in pick.iterrows():                       # 'class' is a Python keyword, so read it by name
        gap_h = (r["end"] - r["start"]).total_seconds() / 3600
        m_cases.append({"type": "missed failure", "event": r["event"], "site": r["site"], "time_utc": r["start"],
                        "ep_start": r["start"], "ep_end": r["end"], "label": r["class"],
                        "what": f"missed: live class {r['class']}, archive gap {gap_h:.1f} h"})

    first = al[al.new_episode.astype(bool)]
    fail = {k: v for k, v in f.fail.items()}
    false_rows = []
    for r in first.itertuples():
        e = ep[(ep.event == r.event) & (ep.site == r.site)]
        true = fail.get((r.event, r.site)) == 1 and any((r.fired_at_utc >= s - EARLY) and (r.fired_at_utc <= t)
                                                       for s, t in zip(e.start, e.end))
        if not true and fail.get((r.event, r.site)) in (0, 1):
            false_rows.append(r)
    fp = [false_rows[i] for i in sorted(rng.choice(len(false_rows), size=min(N, len(false_rows)), replace=False))] if false_rows else []
    f_cases = [{"type": "false alarm", "event": r.event, "site": r.site, "time_utc": r.fired_at_utc, "ep_start": None,
                "ep_end": None, "label": r.rule,
                "what": f"false {r.rule} alarm ({'healthy gauge' if fail.get((r.event, r.site)) == 0 else 'outside the failure'})"}
               for r in fp]

    grid_plot(m_cases, live_ids, win, al, "error_missed", f"Missed failures ({len(m_cases)} of {len(missed)}, random, seed {SEED})")
    grid_plot(f_cases, live_ids, win, al, "error_false", f"False alarms ({len(f_cases)} of {len(false_rows)}, random, seed {SEED})")

    out = []
    for c in m_cases + f_cases:
        k = (c["event"], c["site"])
        g = f.loc[k] if k in f.index else None
        out.append({"type": c["type"], "event": c["event"], "site": c["site"], "nwsli": live_ids.get(k),
                    "time_utc": c["time_utc"], "rule_or_class": c["label"],
                    "rise_ft": None if g is None else g.rise_ft, "report_interval_min": None if g is None else g.report_interval_min,
                    "region": None if g is None else g.region, "live_class": None if g is None else g.live_class,
                    "cause": "", "note": ""})
    pd.DataFrame(out).to_csv(RESULTS / "error_cases.csv", index=False)
    print(f"wrote results/error_cases.csv: fill in 'cause' for each row, then group them (Hour 104 step 2)")
    print(f"missed failures: {len(missed)} of {len(ep)} episodes; false alarm episodes: {len(false_rows)} of {len(first)}")


if __name__ == "__main__":
    main()