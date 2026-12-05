"""RadioSilence Hour 79, step 4: choose the silence floor (15, 30 or 60 min) on DEVELOPMENT floods only.

Run from the project folder:   python code/choose_silence_floor.py
Reads   data/features.csv            dev/test split and fail (live or archive failure during rise/crest)
        data/census_archive_dev.csv  event window (start_utc, end_utc) per gauge
        data/census_live_dev.csv     NWS id (nwsli) per gauge
        data/live/<event>/<nwsli>.csv  live feed (time_utc, value_ft)
Writes  data/silence_floor_dev.csv   one row per floor

Same rule as gd_detect.silent_alarm (2 x usual interval, floor, >= 0.5 ft rise in the hour before going
quiet), computed gap by gap instead of stepping every 5 min, so it runs fast. A gap counts once (one alarm
per episode); a silence still running at the window end counts if it already passed the threshold.
  calm gauges     dev gauge-events with fail = 0. Every alarm on them is a false alarm.
                  Rate = alarms per 100 gauge-days of live data (first to last reading in the window).
  failed gauges   dev gauge-events with fail = 1. Caught = at least one silence alarm in the window.
                  (Many failures are FROZEN / UNDER_READ / IMPLAUSIBLE, which this rule is not meant to catch.)
Pick the floor before looking at any test flood, and log the choice and the reason.
"""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import INTERVAL_MULT, MIN_SPAN_MIN, RISE_FT, RISE_WINDOW_MIN  # noqa: E402

FLOORS = [15, 30, 60]


def load_live(event, nwsli, start, end):
    path = os.path.join("data", "live", event, f"{nwsli}.csv")
    if not os.path.isfile(path):
        return None
    d = pd.read_csv(path, encoding="utf-8-sig")
    t = pd.to_datetime(d.time_utc, utc=True, errors="coerce")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values, index=t)
    s = s[s.index.notna() & s.notna() & np.isfinite(s)]
    s = s[~s.index.duplicated()].sort_index()
    return s[(s.index >= start) & (s.index <= end)]


EPOCH = pd.Timestamp("1970-01-01", tz="UTC")


def _minutes(idx):
    """UTC times -> float minutes since 1970 (works whatever time resolution pandas uses)."""
    return ((idx - EPOCH) / pd.Timedelta(minutes=1)).to_numpy(dtype=float)


def silence_alarms(s, end, floor_min):
    """Every silence alarm in series s up to `end`, same logic as gd_detect.silent_alarm."""
    out = []
    if len(s) < 10:
        return out
    t = _minutes(s.index)                       # minutes since 1970
    v = s.values
    gaps = np.diff(t)
    end_min = _minutes(pd.DatetimeIndex([end]))[0]
    for i in range(9, len(t)):                  # silent_alarm needs >= 10 readings before it judges
        quiet = (t[i + 1] if i + 1 < len(t) else end_min) - t[i]
        interval = np.median(gaps[:i])          # usual interval from readings up to the last one
        thr = max(INTERVAL_MULT * interval, floor_min)
        if quiet <= thr:
            continue
        j = np.searchsorted(t, t[i] - RISE_WINDOW_MIN, side="left")
        if t[i] - t[j] < MIN_SPAN_MIN:
            continue
        rise = v[i] - v[j]
        if rise >= RISE_FT:
            out.append({"fired_min": t[i] + thr, "last_min": t[i], "rise_ft": rise})
    return out


def main():
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    f = f[(f.dev_test == "dev") & f.fail.notna()][["event", "site", "fail"]]
    a = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})[["event", "site", "start_utc", "end_utc"]]
    l = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})[["event", "site", "nwsli"]]
    g = f.merge(a, on=["event", "site"]).merge(l, on=["event", "site"], how="left")
    print(f"development gauge-events: {len(g)} ({g.event.nunique()} floods)")

    rows, missing = [], 0
    for r in g.itertuples():
        if not isinstance(r.nwsli, str) or not r.nwsli.strip():
            missing += 1
            continue
        start, end = pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)
        s = load_live(r.event, r.nwsli.strip().upper(), start, end)
        if s is None or len(s) < 10:
            missing += 1
            continue
        days = (s.index[-1] - s.index[0]).total_seconds() / 86400
        for fl in FLOORS:
            rows.append({"floor_min": fl, "event": r.event, "site": r.site, "fail": int(r.fail),
                         "days": days, "alarms": len(silence_alarms(s, end, fl))})
    print(f"skipped (no NWS id, no live file or < 10 readings): {missing}")
    if not rows:
        sys.exit("No live files found under data/live/<event>/. Run this from the project folder on your computer.")
    d = pd.DataFrame(rows)

    out = []
    for fl, x in d.groupby("floor_min"):
        calm, bad = x[x.fail == 0], x[x.fail == 1]
        out.append({"floor_min": fl,
                    "calm_gauges": len(calm), "calm_gauge_days": round(calm.days.sum(), 1),
                    "false_alarms": int(calm.alarms.sum()),
                    "false_per_100_gauge_days": round(100 * calm.alarms.sum() / calm.days.sum(), 2),
                    "calm_gauges_with_alarm": int((calm.alarms > 0).sum()),
                    "failed_gauges": len(bad), "failed_caught": int((bad.alarms > 0).sum())})
    out = pd.DataFrame(out)
    print(out.to_string(index=False))
    out.to_csv("data/silence_floor_dev.csv", index=False)
    print("wrote data/silence_floor_dev.csv")


if __name__ == "__main__":
    main()