"""RadioSilence real-time detector (Hour 79+). Spec: paper/detector_spec.md.

Every rule takes (series, now) and uses ONLY readings at or before `now`, as if running live.
series: pandas Series of stage (ft), indexed by reading time (tz-aware UTC DatetimeIndex),
        from the live feed (not the later USGS archive). NaN stages are ignored.
Thresholds here are STARTING values. Tune on development floods only, then lock in thresholds.json.
"""
import pandas as pd

RISE_FT = 0.5          # X: rise needed in the hour before going quiet (pilot's best balance)
INTERVAL_MULT = 2      # silence = more than 2 x the usual reporting interval (spec)
MIN_GAP_MIN = 15       # silence floor in minutes; choose 15, 30 or 60 on development floods (Hour 79)
RISE_WINDOW_MIN = 60   # "the hour before going quiet"
MIN_SPAN_MIN = 45      # need readings covering at least 45 of those 60 min to judge a rise


def _past(series, now):
    """Readings at or before `now` only, sorted, NaNs dropped."""
    s = series.dropna().sort_index()
    return s[s.index <= now]


def usual_interval_min(series, now):
    """Median gap (minutes) between this gauge's past readings."""
    s = _past(series, now)
    if len(s) < 2:
        return None
    return s.index.to_series().diff().dropna().dt.total_seconds().median() / 60


def silent_alarm(series, now, rise_ft=RISE_FT, mult=INTERVAL_MULT, min_gap_min=MIN_GAP_MIN):
    """ALARM 'SILENT' at time `now` if both hold:
      1. no reading for more than max(mult x usual interval, min_gap_min) minutes, and
      2. the stage rose >= rise_ft in the hour before the last reading.
    Returns None (OK) or a dict: reason, fired_at (first moment the silence was knowable),
    last_reading_at, last_stage_ft, rise_ft, silent_min, threshold_min.
    """
    s = _past(series, now)
    if len(s) < 10:                       # too little history to know the usual interval
        return None
    interval = usual_interval_min(series, now)
    threshold = max(mult * interval, min_gap_min)
    last_t, last_v = s.index[-1], s.iloc[-1]
    silent_min = (now - last_t).total_seconds() / 60
    if silent_min <= threshold:           # "more than", so exactly at the threshold is still OK
        return None

    hour = s[s.index >= last_t - pd.Timedelta(minutes=RISE_WINDOW_MIN)]
    span_min = (hour.index[-1] - hour.index[0]).total_seconds() / 60
    if span_min < MIN_SPAN_MIN:           # not enough readings in that hour to call it a rise
        return None
    rise = last_v - hour.iloc[0]
    if rise < rise_ft:
        return None
    return {"reason": "SILENT",
            "fired_at": last_t + pd.Timedelta(minutes=threshold),
            "last_reading_at": last_t, "last_stage_ft": round(float(last_v), 2),
            "rise_ft": round(float(rise), 2), "silent_min": round(silent_min, 1),
            "threshold_min": round(threshold, 1)}


if __name__ == "__main__":
    # Self-test on made-up 15-minute data (the Hunt test comes next, in Hour 79 step 3).
    t0 = pd.Timestamp("2025-07-04 00:00", tz="UTC")
    q = pd.Timedelta(minutes=15)
    calm = [2.0 + 0.01 * (i % 3) for i in range(40)]
    rising = [2.0 + 1.0 * i for i in range(1, 9)]                 # +1 ft every 15 min, then silence
    s = pd.Series(calm + rising, index=[t0 + i * q for i in range(48)])
    last = s.index[-1]

    assert silent_alarm(s, last) is None                           # just reported
    assert silent_alarm(s, last + pd.Timedelta(minutes=30)) is None    # exactly 2 x 15 min: not yet
    a = silent_alarm(s, last + pd.Timedelta(minutes=45))
    assert a and a["reason"] == "SILENT" and a["fired_at"] == last + pd.Timedelta(minutes=30), a
    assert a["rise_ft"] == 4.0, a                                  # 4 readings x 1 ft in the last hour

    flat = pd.Series([2.0] * 48, index=s.index)                    # calm gauge goes quiet: no alarm
    assert silent_alarm(flat, last + pd.Timedelta(hours=3)) is None

    later = pd.concat([s, pd.Series([20.0], index=[last + pd.Timedelta(hours=2)])])
    assert silent_alarm(later, last + pd.Timedelta(minutes=45)) is not None   # future reading ignored
    assert silent_alarm(later, last + pd.Timedelta(hours=2)) is None          # reading came back: OK
    print("gd_detect self-test passed")