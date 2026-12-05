"""RadioSilence Hour 83: travel time from each gauge's nearest upstream neighbour, from DEVELOPMENT floods only.

Run from the project folder, after nldi_neighbours.py:   python code/travel_times.py
Reads   data/neighbours.csv, data/features.csv, data/census_archive_dev.csv, data/census_live_dev.csv,
        data/live/<event>/<nwsli>.csv
Writes  data/travel_times.csv   site, upstream, event, distance_km, travel_h, n_floods, dropped_slow, source,
                                speed_kmh_used

For each gauge and its nearest upstream neighbour that I have data for (lowest rank with in_census):
  measured   = median, over dev floods where BOTH gauges stayed healthy (fail = 0) and both rose >= 3 ft,
               of (crest time here - crest time upstream), keeping lags between 0 and 24 h.
               Crest = highest live reading after removing readings flagged by implausible_flags.
             Lags slower than MIN_SPEED_KMH (straight-line km/h) are dropped as mismatched peaks.
  estimated  = no usable flood: distance_km / median speed of the measured pairs IN THE SAME FLOOD
             (floods differ: Hill Country flash floods vs Harvey's flat bayous); the median of all
             measured pairs if that flood has none.
Straight-line distance understates river distance, so estimated times are rough; say so in the methods.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import implausible_flags  # noqa: E402
from test_frozen_dev import load_live  # noqa: E402

MIN_RISE_FT, MAX_LAG_H = 3.0, 24.0
MIN_SPEED_KMH = 1.0   # slower than this = two different peaks matched up (e.g. 6 km in 18 h in Harvey); dropped


def crest(s, op_max, prior):
    """(crest time, rise ft) of a live series after dropping implausible readings, or (None, 0)."""
    if s is None or len(s) < 10:
        return None, 0.0
    bad = {f["reading_at"] for f in implausible_flags(s, None, op_max, prior)}
    s = s[~s.index.isin(list(bad))]
    if len(s) < 10:
        return None, 0.0
    return s.idxmax(), float(s.max() - s.min())


def main():
    nb = pd.read_csv("data/neighbours.csv", dtype={"site": str, "neighbour": str})
    up = nb[(nb.direction == "upstream") & nb.in_census].sort_values(["site", "rank"]).drop_duplicates("site")
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    f = f[f.dev_test == "dev"][["event", "site", "fail", "op_max_ft", "prior_record_ft"]]
    win = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})[["event", "site", "start_utc", "end_utc"]]
    ids = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})[["event", "site", "nwsli"]]
    g = f.merge(win, on=["event", "site"]).merge(ids, on=["event", "site"], how="left").set_index(["event", "site"])

    cache = {}

    def gauge(event, site):
        if (event, site) not in cache:
            if (event, site) not in g.index:
                cache[event, site] = None
            else:
                r = g.loc[(event, site)]
                s = load_live(event, r.nwsli)
                if s is not None:
                    s = s[(s.index >= pd.Timestamp(r.start_utc)) & (s.index <= pd.Timestamp(r.end_utc))]
                t, rise = crest(s, r.op_max_ft, r.prior_record_ft)
                cache[event, site] = (t, rise, r.fail)
        return cache[event, site]

    rows = []
    for r in up.itertuples():
        lags, dropped = [], 0
        events = sorted(set(g.loc[g.index.get_level_values(1) == r.site].index.get_level_values(0)))
        for event in events:
            a, b = gauge(event, r.site), gauge(event, r.neighbour)
            if not a or not b or a[0] is None or b[0] is None:
                continue
            if a[2] != 0 or b[2] != 0 or a[1] < MIN_RISE_FT or b[1] < MIN_RISE_FT:
                continue
            lag = (a[0] - b[0]).total_seconds() / 3600
            if not 0 <= lag <= MAX_LAG_H:
                continue
            if lag > 0 and r.distance_km / lag < MIN_SPEED_KMH:
                dropped += 1
                continue
            lags.append(lag)
        rows.append({"site": r.site, "upstream": r.neighbour, "event": events[0] if events else "",
                     "distance_km": r.distance_km,
                     "travel_h": round(float(np.median(lags)), 2) if lags else np.nan,
                     "n_floods": len(lags), "dropped_slow": dropped,
                     "source": "measured" if lags else "estimated"})
    d = pd.DataFrame(rows)
    m = d[(d.source == "measured") & (d.travel_h > 0) & (d.distance_km > 0)].copy()
    m["speed"] = m.distance_km / m.travel_h
    speed = float(m.speed.median()) if len(m) else np.nan
    by_flood = m.groupby("event").speed.median()
    est = d.source == "estimated"
    d["speed_kmh_used"] = np.where(est, d.event.map(by_flood).fillna(speed), np.nan)
    d.loc[est, "source"] = np.where(d.loc[est, "event"].isin(by_flood.index), "estimated_flood_speed",
                                    "estimated_overall_speed")
    d.loc[est, "travel_h"] = (d.loc[est, "distance_km"] / d.loc[est, "speed_kmh_used"]).round(2)
    d.to_csv("data/travel_times.csv", index=False)
    print(f"gauges with an upstream neighbour I have data for: {len(d)}")
    print(f"measured from dev floods: {int((d.source == 'measured').sum())}; "
          f"estimated from distance: {int(est.sum())}; lags dropped as too slow: {int(d.dropped_slow.sum())}")
    print(f"median speed of measured pairs: {speed:.1f} km/h overall (straight-line km); by flood:")
    for ev, v in by_flood.items():
        print(f"    {ev:12s} {v:5.1f} km/h  ({int((m.event == ev).sum())} measured pairs)")
    for site, name in [("08166200", "Kerrville <- upstream"), ("08166250", "Center Point <- upstream")]:
        x = d[d.site == site]
        if len(x):
            x = x.iloc[0]
            print(f"  {name} {x.upstream}: {x.distance_km} km, {x.travel_h} h ({x.source}, {x.n_floods} floods)")
    print("wrote data/travel_times.csv")


if __name__ == "__main__":
    main()