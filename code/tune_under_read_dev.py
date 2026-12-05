"""RadioSilence Hour 83: try under_read_alarm settings on DEVELOPMENT floods only, then pick one.

Run from the project folder, after travel_times.py:   python code/tune_under_read_dev.py
Gauges: every dev gauge whose nearest upstream neighbour (data/travel_times.csv) has a live file.
  UNDER_READ  gauges I labelled UNDER_READ (data/my_live_labels.csv) or the census classed UNDER_READ
              (data/census_live_dev.csv, v2_live_class). Caught = an alarm inside one of that gauge's gaps
              (v2_gap_results_json), allowing 1 h before the gap starts.
  CALM        gauges with fail = 0. Every alarm on them is false (per 100 gauge-days of live data).
Settings tried (81): R (upstream rise) 5/10/15 ft, F (fraction) 0.2/0.3/0.5, window 1/2/3 h,
  travel-time multiplier 0.5/1/1.5 x travel_times.csv (travel times from one flood are rough).
Same logic as gd_detect.under_read_alarm, computed on a 15-min grid with arrays (checked to match).
Writes data/under_read_tuning_dev.csv. Choose: most UNDER_READ caught, then fewest false alarms per
100 calm gauge-days, then closest to the guide's start (R 10, F 0.3, 1 h, x1).
"""
import json
import os
import sys
from itertools import product

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import UR_FRESH_MIN, implausible_flags  # noqa: E402
from test_frozen_dev import load_live  # noqa: E402

RS, FS, WINDOWS, MULTS = [5, 10, 15], [0.2, 0.3, 0.5], [1, 2, 3], [0.5, 1.0, 1.5]
EARLY_H = 1
EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def mins(idx):
    return ((idx - EPOCH) / pd.Timedelta(minutes=1)).to_numpy(dtype=float)


def rises(s_t, s_v, u_t, u_v, steps, window_h, travel_h):
    """For each step (minutes): (fresh, my rise over last window, sustained upstream rise in the window
    ending travel_h ago). NaN where a window has < 2 readings. Same definitions as under_read_alarm."""
    w, lag = window_h * 60, travel_h * 60
    fresh = np.zeros(len(steps), bool)
    me = np.full(len(steps), np.nan)
    up = np.full(len(steps), np.nan)
    for k, now in enumerate(steps):
        j = np.searchsorted(s_t, now, side="right")            # readings at or before now
        if j < 2:
            continue
        fresh[k] = now - s_t[j - 1] <= UR_FRESH_MIN
        i = np.searchsorted(s_t, now - w, side="left")
        if j - i >= 2:
            me[k] = s_v[j - 1] - s_v[i:j].min()
        b = np.searchsorted(u_t, now - lag, side="right")
        a = np.searchsorted(u_t, now - lag - w, side="left")
        if b - a >= 2:
            up[k] = min(u_v[b - 1], u_v[b - 2]) - u_v[a:b].min()
    return fresh, me, up


def main():
    tt = pd.read_csv("data/travel_times.csv", dtype={"site": str, "upstream": str})
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    f = f[f.dev_test == "dev"].set_index(["event", "site"])
    win = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str}).set_index(["event", "site"])
    live = pd.read_csv("data/census_live_dev.csv", dtype={"site": str}).set_index(["event", "site"])
    lab = pd.read_csv("data/my_live_labels.csv", dtype={"site": str})
    positives = set(zip(lab[lab.my_class == "UNDER_READ"].event, lab[lab.my_class == "UNDER_READ"].site))
    positives |= set(live[live.v2_live_class == "UNDER_READ"].index)

    gauges = []
    for r in tt.dropna(subset=["travel_h"]).itertuples():
        for event in [e for e, s in f.index if s == r.site]:
            if (event, r.upstream) not in f.index or (event, r.site) not in win.index:
                continue
            me_id, up_id = live.nwsli.get((event, r.site)), live.nwsli.get((event, r.upstream))
            s, u = load_live(event, me_id), load_live(event, up_id)
            if s is None or u is None or len(s) < 10 or len(u) < 10:
                continue
            start, end = pd.Timestamp(win.loc[(event, r.site), "start_utc"]), pd.Timestamp(win.loc[(event, r.site), "end_utc"])
            s, u = s[(s.index >= start) & (s.index <= end)], u[(u.index >= start - pd.Timedelta(hours=12)) & (u.index <= end)]
            uf = f.loc[(event, r.upstream)]
            bad = {x["reading_at"] for x in implausible_flags(u, None, uf.op_max_ft, uf.prior_record_ft)}
            u = u[~u.index.isin(list(bad))]
            fail = f.loc[(event, r.site), "fail"]
            group = "UNDER_READ" if (event, r.site) in positives else ("CALM" if fail == 0 else "other")
            if group == "other" or len(s) < 2 or len(u) < 2:
                continue
            gaps = []
            js = live.v2_gap_results_json.get((event, r.site))
            if group == "UNDER_READ" and isinstance(js, str):
                gaps = [(mins(pd.DatetimeIndex([pd.Timestamp(x["start_utc"])]))[0] - EARLY_H * 60,
                         mins(pd.DatetimeIndex([pd.Timestamp(x["end_utc"])]))[0]) for x in json.loads(js)]
            steps = mins(pd.date_range(start, end, freq="15min"))
            gauges.append({"event": event, "site": r.site, "group": group, "travel_h": r.travel_h, "gaps": gaps,
                           "s_t": mins(s.index), "s_v": s.to_numpy(float), "u_t": mins(u.index),
                           "u_v": u.to_numpy(float), "steps": steps,
                           "days": (s.index[-1] - s.index[0]).total_seconds() / 86400})
    pos = [g for g in gauges if g["group"] == "UNDER_READ"]
    calm = [g for g in gauges if g["group"] == "CALM"]
    calm_days = sum(g["days"] for g in calm)
    print(f"UNDER_READ gauges with an upstream neighbour's data: {len(pos)} "
          f"({', '.join(g['site'] for g in pos) or 'none'}); calm gauges: {len(calm)} ({calm_days:.0f} gauge-days)")
    if not calm:
        sys.exit("No calm gauges with upstream data: run nldi_neighbours.py --dev and travel_times.py first.")

    rows = []
    for w, mult in product(WINDOWS, MULTS):
        pre = [(g, *rises(g["s_t"], g["s_v"], g["u_t"], g["u_v"], g["steps"], w, g["travel_h"] * mult)) for g in gauges]
        for R, F in product(RS, FS):
            caught, false, calm_fired, first = 0, 0, 0, {}
            for g, fresh, me, up in pre:
                with np.errstate(invalid="ignore"):
                    on = fresh & (up > R) & (me < F * up)
                starts = g["steps"][on & ~np.r_[False, on[:-1]]]
                if g["group"] == "UNDER_READ":
                    hit = [t for t in g["steps"][on] if any(a <= t <= b for a, b in g["gaps"])]
                    caught += bool(hit)
                    if hit:
                        first[g["site"]] = (EPOCH + pd.Timedelta(minutes=hit[0])).strftime("%d %H:%M")
                else:
                    false += len(starts)
                    calm_fired += bool(len(starts))
            rows.append({"R_ft": R, "F": F, "window_h": w, "travel_x": mult, "caught": caught, "of": len(pos),
                         "first_catch_utc": "; ".join(f"{k} {v}" for k, v in first.items()),
                         "calm_gauges_fired": calm_fired, "false_alarms": false,
                         "false_per_100_gauge_days": round(100 * false / calm_days, 2)})
    d = pd.DataFrame(rows)
    d.to_csv("data/under_read_tuning_dev.csv", index=False)
    d["guide_dist"] = (d.R_ft != 10).astype(int) + (d.F != 0.3).astype(int) + (d.window_h != 1).astype(int) \
        + (d.travel_x != 1.0).astype(int)
    print("\nGuide-like start (R 10, F 0.3, 1 h window, travel x1):")
    print(d[(d.R_ft == 10) & (d.F == 0.3) & (d.window_h == 1) & (d.travel_x == 1.0)].drop(columns="guide_dist").to_string(index=False))
    best = d.sort_values(["caught", "false_per_100_gauge_days", "guide_dist"], ascending=[False, True, True])
    print("\nBest 10:")
    print(best.head(10).drop(columns="guide_dist").to_string(index=False))
    print("\nwrote data/under_read_tuning_dev.csv (all", len(d), "settings)")


if __name__ == "__main__":
    main()