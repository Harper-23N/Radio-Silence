"""RadioSilence Hour 80: try frozen_alarm settings on DEVELOPMENT floods only, then pick one.

Run from the project folder:   python code/tune_frozen_dev.py
Gauges
  FROZEN  the 10 gauges I labelled FROZEN (data/my_live_labels.csv). Caught = an alarm that fires inside
          one of that gauge's archive gaps (data/census_live_dev.csv, v2_gap_results_json), allowing 1 h
          before the gap starts (the live feed can freeze before the archive goes dark).
  CALM    every dev gauge with fail = 0 (healthy) that has a live file. Every alarm on them is false.
          'calm20' = the same random 20 low-flow gauges as test_frozen_dev.py (seed 2026); must be 0.
Same logic as gd_detect.frozen_alarm (checked at each reading instead of every 15 min, which is faster
and gives the same alarms). No upstream neighbour yet.
Writes data/frozen_tuning_dev.csv (every setting) and prints the best ones.
Choose: most FROZEN caught with calm20 = 0, then fewest false alarms per 100 calm gauge-days,
then the setting closest to the guide's start (8 readings, 0.05 ft).
"""
import json
import os
import sys
from itertools import product

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_frozen_dev import calm_sample, load_live  # noqa: E402

TOLS = [0.05, 0.1, 0.25]                 # ft
DURS = [None, 1, 2, 3]                   # hours; None = guide's 8 readings
RISES = [0.5, 1.0]                       # ft in the 3 h before the flat stretch
IN_FLOOD = [0, 3]                        # ft above the lowest reading in the 24 h before (0 = off)
RISE_WINDOW_H, BASE_WINDOW_H, EARLY_H = 3, 24, 1
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def to_min(idx):
    return ((idx - EPOCH) / pd.Timedelta(minutes=1)).to_numpy(dtype=float)


def scan(s, end, tol, dur_h, rise_ft, in_flood_ft):
    """Alarm episodes (fired_at minutes, stage) for one gauge, same rules as frozen_alarm."""
    s = s[s.index <= end]
    t, v = to_min(s.index), s.to_numpy(dtype=float)
    n_min = 8 if dur_h is None else 4
    eps, on, j = [], False, 0
    maxq, minq = [], []                       # monotonic deques of indices for the window [j, i]
    for i in range(len(v)):
        while maxq and v[maxq[-1]] <= v[i]:
            maxq.pop()
        maxq.append(i)
        while minq and v[minq[-1]] >= v[i]:
            minq.pop()
        minq.append(i)
        while v[maxq[0]] - v[minq[0]] >= tol:
            j += 1
            if maxq[0] < j:
                maxq.pop(0)
            if minq[0] < j:
                minq.pop(0)
        k = i - j + 1
        ok = i >= n_min and k >= n_min and (dur_h is None or t[i] - t[j] >= dur_h * 60)
        if ok:
            w = v[(t >= t[j] - RISE_WINDOW_H * 60) & (t <= t[j])]
            ok = len(w) >= 2 and v[j] - w.min() >= rise_ft
        if ok and in_flood_ft:
            b = v[(t >= t[j] - BASE_WINDOW_H * 60) & (t <= t[j])]
            ok = len(b) >= 2 and v[j] - b.min() >= in_flood_ft
        if ok and not on:
            eps.append((t[i], v[i]))
        on = ok
    return eps


def main():
    win = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})[["event", "site", "start_utc", "end_utc"]]
    live = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})[["event", "site", "nwsli", "v2_gap_results_json"]]
    lab = pd.read_csv("data/my_live_labels.csv", dtype={"site": str})
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    g = f[f.dev_test == "dev"][["event", "site", "fail", "rise_ft"]].merge(win, on=["event", "site"]).merge(
        live, on=["event", "site"], how="left")
    frozen_keys = set(zip(lab[lab.my_class == "FROZEN"].event, lab[lab.my_class == "FROZEN"].site))
    g["group"] = np.where([k in frozen_keys for k in zip(g.event, g.site)], "FROZEN",
                          np.where(g.fail == 0, "CALM", "other"))
    g = g[g.group != "other"]

    data = []
    for r in g.itertuples():
        s = load_live(r.event, r.nwsli)
        if s is None or len(s) < 10:
            continue
        start, end = pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)
        s = s[(s.index >= start) & (s.index <= end)]
        gaps = []
        if r.group == "FROZEN" and isinstance(r.v2_gap_results_json, str):
            gaps = [(to_min(pd.DatetimeIndex([pd.Timestamp(x["start_utc"])]))[0] - EARLY_H * 60,
                     to_min(pd.DatetimeIndex([pd.Timestamp(x["end_utc"])]))[0])
                    for x in json.loads(r.v2_gap_results_json)]
        days = (s.index[-1] - s.index[0]).total_seconds() / 86400 if len(s) > 1 else 0
        data.append((r.group, r.event, r.site, s, end, gaps, days, r.rise_ft))
    calm20 = set(map(tuple, calm_sample(live[["event", "site", "nwsli"]]).to_numpy()))
    n_frozen = sum(d[0] == "FROZEN" for d in data)
    calm = [d for d in data if d[0] == "CALM"]
    print(f"FROZEN gauges with live data: {n_frozen}; calm gauges: {len(calm)} "
          f"({sum(d[6] for d in calm):.0f} gauge-days); calm20 sample: {len(calm20)}")
    if not calm or not n_frozen:
        sys.exit("Need live files for the FROZEN and calm dev gauges in data/live/<event>/ (run pull_live_dev.py).")

    rows = []
    for tol, dur, rise, flood in product(TOLS, DURS, RISES, IN_FLOOD):
        caught, calm_alarms, calm_gauges, c20, frozen_outside = 0, 0, 0, 0, 0
        for grp, ev, site, s, end, gaps, days, _ in data:
            eps = scan(s, end, tol, dur, rise, flood)
            if grp == "FROZEN":
                inside = [e for e in eps if any(a <= e[0] <= b for a, b in gaps)]
                caught += bool(inside)
                frozen_outside += len(eps) - len(inside)
            else:
                calm_alarms += len(eps)
                calm_gauges += bool(eps)
                c20 += bool(eps) and (ev, site) in calm20
        rows.append({"tol_ft": tol, "min_flat_h": dur if dur else "8 readings", "rise_ft": rise,
                     "in_flood_ft": flood, "frozen_caught": caught, "of": n_frozen,
                     "calm20_fired": c20, "calm_gauges_fired": calm_gauges, "calm_alarms": calm_alarms,
                     "false_per_100_gauge_days": round(100 * calm_alarms / sum(d[6] for d in calm), 2),
                     "frozen_alarms_outside_gap": frozen_outside})
    d = pd.DataFrame(rows)
    d.to_csv("data/frozen_tuning_dev.csv", index=False)
    d["guide_dist"] = (d.tol_ft != 0.05).astype(int) + (d.min_flat_h != "8 readings").astype(int) \
        + (d.rise_ft != 0.5).astype(int) + (d.in_flood_ft != 0).astype(int)
    ok = d[d.calm20_fired == 0].sort_values(["frozen_caught", "false_per_100_gauge_days", "guide_dist"],
                                            ascending=[False, True, True])
    print("\nGuide's starting setting:")
    print(d[(d.tol_ft == 0.05) & (d.min_flat_h == "8 readings") & (d.rise_ft == 0.5) & (d.in_flood_ft == 0)]
          .drop(columns="guide_dist").to_string(index=False))
    print("\nBest 10 settings with calm20 = 0:")
    print(ok.head(10).drop(columns="guide_dist").to_string(index=False))
    print("\nwrote data/frozen_tuning_dev.csv (all", len(d), "settings)")


if __name__ == "__main__":
    main()