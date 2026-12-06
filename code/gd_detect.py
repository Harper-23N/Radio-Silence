"""RadioSilence real-time detector (Hours 79-84+): silent_alarm, frozen_alarm, implausible_alarm, under_read_alarm. Spec: paper/detector_spec.md.

Every rule takes (series, now) and uses ONLY readings at or before `now`, as if running live.
series: pandas Series of stage (ft), indexed by reading time (tz-aware UTC DatetimeIndex),
        from the live feed (not the later USGS archive). NaN stages are ignored.
Thresholds are LOCKED (5 Dec 2026, git tag thresholds-locked, data/thresholds.json); tuned on 7 dev floods only.
ACTIVE_RULES = SILENT, FROZEN, IMPLAUSIBLE. UNDER_READ is kept for the Center Point case study but is not used.
"""
import numpy as np
import pandas as pd

RISE_FT = 0.5          # X: rise needed in the hour before going quiet (pilot's best balance)
INTERVAL_MULT = 2      # silence = more than 2 x the usual reporting interval (spec)
MIN_GAP_MIN = 30       # silence floor, chosen on dev floods 4 Dec 2026 (data/silence_floor_dev.csv)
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


# ---------------- FROZEN (Hour 80) ----------------
FROZEN_N = 4               # at least 4 flat readings ...
FROZEN_MIN_FLAT_H = 2      # ... over at least 2 hours (chosen on dev floods 4 Dec 2026, data/frozen_tuning_dev.csv)
FROZEN_TOL_FT = 0.05       # "flat" = within 0.05 ft (Hour 85: whole-detector F1 on all 7 dev floods)
FROZEN_RISE_FT = 0.5
FROZEN_RISE_WINDOW_H = 3
FROZEN_IN_FLOOD_FT = 6.0   # flat stage at least 6 ft above the lowest reading in the 24 h before (Hour 85)
FROZEN_BASE_WINDOW_H = 24


def _rose(s, end_time, rise_ft, window_h):
    """True if stage at end_time is >= rise_ft above the lowest reading in the window_h hours before it."""
    w = s[(s.index >= end_time - pd.Timedelta(hours=window_h)) & (s.index <= end_time)]
    return len(w) >= 2 and (w.iloc[-1] - w.min()) >= rise_ft


_BAD_CACHE = {}


def _bad_readings(series, op_max, prior_record, now):
    """Times of readings up to `now` that implausible_flags marks (known at `now`). Cached per series, because
    replay calls this every 15 min on the same series; flags of past readings never change later."""
    key = (id(series), len(series), series.index[0] if len(series) else None,
           series.index[-1] if len(series) else None, op_max, prior_record)
    if key not in _BAD_CACHE:
        if len(_BAD_CACHE) > 64:
            _BAD_CACHE.clear()
        _BAD_CACHE[key] = [(f["fired_at"], f["reading_at"]) for f in implausible_flags(series, None, op_max, prior_record)]
    return [r for fired, r in _BAD_CACHE[key] if fired <= now]


def frozen_alarm(series, now, upstream=None, n=FROZEN_N, min_flat_h=FROZEN_MIN_FLAT_H,
                 tol_ft=FROZEN_TOL_FT, rise_ft=FROZEN_RISE_FT, window_h=FROZEN_RISE_WINDOW_H,
                 in_flood_ft=FROZEN_IN_FLOOD_FT, base_window_h=FROZEN_BASE_WINDOW_H, op_max=None, prior_record=None):
    """ALARM 'FROZEN' at time `now` if all hold:
      1. the latest readings have stayed within tol_ft (max - min) for at least n readings
         (and, if min_flat_h is set, for at least that many hours),
      2. the gauge was rising before the flat stretch began (>= rise_ft in the window_h hours before it),
         OR an upstream neighbour is rising now (>= rise_ft in the last window_h hours), and
      3. (if in_flood_ft > 0) the flat stage is >= in_flood_ft above the lowest reading in the
         base_window_h hours before the flat stretch, i.e. the river is in flood, not at low flow.
    upstream: optional Series for the nearest upstream neighbour (data/neighbours.csv), same format.
    op_max, prior_record: if given, a flat stretch at an impossible level (above max(op_max, prior_record)
      + CEILING_MARGIN_FT, or below NEG_ERROR_FT, e.g. stuck at 1310.71 ft) is not FROZEN: by the Hours 23-24
      rule it is IMPLAUSIBLE, which implausible_alarm reports (replay 5 Dec).
    Returns None (OK) or a dict: reason, fired_at (first moment the conditions were knowable),
    flat_since, stage_ft, flat_readings, flat_h, rising_before, upstream_rising.
    """
    s = _past(series, now)
    if op_max is not None or prior_record is not None:   # post-lock bug fix (5 Dec 2026, found on calm data):
        bad = _bad_readings(series, op_max, prior_record, now)   # ignore readings IMPLAUSIBLE already flags,
        if bad:                                                  # e.g. -657 ft, so they cannot fake a rise
            s = s[~s.index.isin(bad)]
    if len(s) < n + 1:
        return None
    rev = s.to_numpy()[::-1]               # the flat stretch: back as far as it stays within tol_ft
    spread = np.maximum.accumulate(rev) - np.minimum.accumulate(rev)
    k = int(len(rev)) if (spread < tol_ft).all() else int(np.argmax(spread >= tol_ft))
    if k < n:
        return None
    flat_since = s.index[-k]
    level = float(s.iloc[-1])
    known = [x for x in (op_max, prior_record) if x is not None and pd.notna(x)]
    if level < NEG_ERROR_FT or (known and level > max(known) + CEILING_MARGIN_FT):
        return None
    flat_h = (s.index[-1] - flat_since).total_seconds() / 3600
    if min_flat_h is not None and flat_h < min_flat_h:
        return None
    if in_flood_ft and not _rose(s, flat_since, in_flood_ft, base_window_h):
        return None
    rising_before = _rose(s, flat_since, rise_ft, window_h)
    upstream_rising = False
    if upstream is not None:
        u = _past(upstream, now)
        upstream_rising = _rose(u, now, rise_ft, window_h) if len(u) else False
    if not (rising_before or upstream_rising):
        return None
    fired = s.index[-k + n - 1]
    if min_flat_h is not None:
        fired = max(fired, s.index[s.index >= flat_since + pd.Timedelta(hours=min_flat_h)][0])
    return {"reason": "FROZEN", "fired_at": fired, "flat_since": flat_since,
            "stage_ft": round(float(s.iloc[-1]), 2), "flat_readings": k, "flat_h": round(flat_h, 2),
            "rising_before": bool(rising_before), "upstream_rising": bool(upstream_rising)}


# ---------------- IMPLAUSIBLE (Hour 81) ----------------
NEG_FT = -0.5            # below this = suspicious, but only counts if it is also a sudden drop ...
NEG_DROP_FT = 1.0        # ... of more than this below the last good reading (dev floods: some gauges
                         # really sit at -0.5 to -0.7 ft at low flow, e.g. BSJT2, JCIT2) ...
NEG_ERROR_FT = -50.0     # ... or below this, which is always an error code (e.g. -657.56)
CEILING_MARGIN_FT = 2.0  # ceiling = max(operational maximum, prior record) + this (pilot P9 lesson)
NO_CEILING_FT = 150.0    # no ceiling known: impossible if this far above the 24-h median
SPIKE_FT = 15.0          # one-reading jump bigger than this ...
CEILING_JUMP_FT = 15.0   # above the ceiling only counts if > this above the last good reading (dev floods:
                         # record floods climb past the ceiling gradually; errors leap there in one step)
SPIKE_BACK_FT = 5.0      # ... that comes back to within this of the reading before it ...
SPIKE_MAX_GAP_MIN = 60   # ... with the next reading arriving within this (else it is a gap, not a spike; replay 5 Dec)
CHECK_WINDOW_MIN = 15    # implausible_alarm looks at readings that arrived in the last 15 min (one replay step)


def implausible_flags(series, now=None, op_max=None, prior_record=None):
    """Every impossible reading up to `now`, each timed at the first moment it was knowable.
    why: 'negative' (< NEG_FT AND > NEG_DROP_FT below the last good reading, or < NEG_ERROR_FT), 'above_ceiling' (> max(op_max, prior_record) + CEILING_MARGIN_FT AND
    > CEILING_JUMP_FT above the last good reading),
    'far_above_normal' (no ceiling known: > 24-h median + NO_CEILING_FT), or 'spike' (jump > SPIKE_FT
    that comes straight back; only known when the next reading arrives, so timed at that reading).
    Returns a list of dicts: reason, why, fired_at, reading_at, stage_ft, ceiling_ft."""
    s = series.dropna().sort_index() if now is None else _past(series, now)
    known = [x for x in (op_max, prior_record) if x is not None and pd.notna(x)]
    ceiling = max(known) + CEILING_MARGIN_FT if known else None
    t, v, out = s.index, s.to_numpy(dtype=float), []
    last_ok = None                                      # last reading that was not flagged
    for i in range(len(v)):
        why = None
        if v[i] < NEG_FT and (v[i] < NEG_ERROR_FT or (last_ok is not None and last_ok - v[i] > NEG_DROP_FT)):
            why = "negative"
        elif ceiling is not None and v[i] > ceiling and (last_ok is None or v[i] - last_ok > CEILING_JUMP_FT):
            why = "above_ceiling"
        elif ceiling is None:
            day = v[(t >= t[i] - pd.Timedelta(hours=24)) & (t < t[i])]
            if len(day) >= 4 and v[i] > np.median(day) + NO_CEILING_FT:
                why = "far_above_normal"
        if why:
            out.append({"reason": "IMPLAUSIBLE", "why": why, "fired_at": t[i], "reading_at": t[i],
                        "stage_ft": round(float(v[i]), 2), "ceiling_ft": ceiling})
        elif (0 < i < len(v) - 1 and abs(v[i] - v[i - 1]) > SPIKE_FT and abs(v[i + 1] - v[i - 1]) < SPIKE_BACK_FT
              and (t[i + 1] - t[i]).total_seconds() / 60 <= SPIKE_MAX_GAP_MIN):
            out.append({"reason": "IMPLAUSIBLE", "why": "spike", "fired_at": t[i + 1], "reading_at": t[i],
                        "stage_ft": round(float(v[i]), 2), "ceiling_ft": ceiling})
        else:
            last_ok = v[i]
    return out


def implausible_alarm(series, now, op_max=None, prior_record=None, window_min=CHECK_WINDOW_MIN):
    """ALARM 'IMPLAUSIBLE' at time `now` if an impossible reading became knowable in the last window_min
    minutes (see implausible_flags). Returns None (OK) or the earliest such flag."""
    since = now - pd.Timedelta(minutes=window_min)
    hits = [f for f in implausible_flags(series, now, op_max, prior_record) if since < f["fired_at"] <= now]
    return hits[0] if hits else None


# ---------------- UNDER_READ (Hour 83) ----------------
UR_RISE_FT = 15.0     # R: upstream neighbour rose more than this ...
UR_WINDOW_H = 1.0     # ... within a window this long ...
UR_TRAVEL_H = 1.0     # ... ending one travel time ago (fallback when a pair has no travel time; 0 = guide's literal rule)
UR_TRAVEL_MULT = 1.0  # use travel_h from data/travel_times.csv x this (x0.5 = sensitivity check only)
UR_FRACTION = 0.3     # F: this gauge rose less than this fraction of the upstream rise over the last window
                      # Only R changed from the guide (10 -> 15 ft), on false alarms over 96 healthy dev gauges,
                      # 5 Dec 2026 (data/under_read_tuning_dev.csv)
UR_FRESH_MIN = 30     # this gauge must have reported in the last 30 min (if not, that is the silence rule's job)


def _rise(s, start, end, sustained=False):
    """Rise within [start, end]: last reading minus the lowest reading in that window (None if < 2 readings).
    sustained=True uses the lower of the last two readings, so a single bad reading cannot make a rise
    (Kerrville's live feed went 1.74 -> 94.5 -> 12.59 -> 1.82 ft on 4 Jul 2025)."""
    w = s[(s.index >= start) & (s.index <= end)]
    if len(w) < 2:
        return None
    top = min(w.iloc[-1], w.iloc[-2]) if sustained else w.iloc[-1]
    return float(top - w.min())


def under_read_alarm(series, now, upstream, travel_h=UR_TRAVEL_H, window_h=UR_WINDOW_H, rise_ft=UR_RISE_FT,
                     fraction=UR_FRACTION, upstream_op_max=None, upstream_prior_record=None):
    """ALARM 'UNDER_READ' at time `now` if all hold:
      1. the upstream neighbour rose > rise_ft within the window_h hours ending travel_h hours ago
         (sustained over its last two readings; readings flagged by implausible_flags are ignored),
      2. this gauge is still reporting (a reading in the last UR_FRESH_MIN minutes), and
      3. this gauge rose < fraction x that upstream rise within the last window_h hours.
    travel_h = time for water to go from the upstream gauge to this one (per gauge pair; from dev floods).
    travel_h = 0 is the guide's literal rule (same window for both), which fires early in fast floods.
    Returns None (OK) or a dict: reason, fired_at, stage_ft, upstream_rise_ft, rise_ft, ratio.
    """
    s = _past(series, now)
    u = _past(upstream, now) if upstream is not None else None
    if u is None or len(s) < 2 or len(u) < 2:
        return None
    if (now - s.index[-1]).total_seconds() / 60 > UR_FRESH_MIN:
        return None
    bad = {f["reading_at"] for f in implausible_flags(u, None, upstream_op_max, upstream_prior_record)}
    u = u[~u.index.isin(list(bad))]
    lag, win = pd.Timedelta(hours=travel_h), pd.Timedelta(hours=window_h)
    up = _rise(u, now - lag - win, now - lag, sustained=True)
    if up is None or up <= rise_ft:
        return None
    me = _rise(s, now - win, now)
    if me is None or me >= fraction * up:
        return None
    return {"reason": "UNDER_READ", "fired_at": now, "stage_ft": round(float(s.iloc[-1]), 2),
            "upstream_rise_ft": round(up, 2), "rise_ft": round(me, 2), "ratio": round(me / up, 2)}


# ---------------- LOCKED DETECTOR (Hour 85) ----------------
ACTIVE_RULES = ("SILENT", "FROZEN", "IMPLAUSIBLE")   # UNDER_READ left out: no hits on dev floods, F1 tie -> simpler


def current_thresholds():
    """Every setting the detector uses, as written to data/thresholds.json (write_thresholds.py)."""
    names = ["RISE_FT", "INTERVAL_MULT", "MIN_GAP_MIN", "RISE_WINDOW_MIN", "MIN_SPAN_MIN",
             "FROZEN_N", "FROZEN_MIN_FLAT_H", "FROZEN_TOL_FT", "FROZEN_RISE_FT", "FROZEN_RISE_WINDOW_H",
             "FROZEN_IN_FLOOD_FT", "FROZEN_BASE_WINDOW_H",
             "NEG_FT", "NEG_DROP_FT", "NEG_ERROR_FT", "CEILING_MARGIN_FT", "CEILING_JUMP_FT", "NO_CEILING_FT",
             "SPIKE_FT", "SPIKE_BACK_FT", "SPIKE_MAX_GAP_MIN", "CHECK_WINDOW_MIN",
             "UR_RISE_FT", "UR_WINDOW_H", "UR_TRAVEL_H", "UR_TRAVEL_MULT", "UR_FRACTION", "UR_FRESH_MIN"]
    return {"active_rules": list(ACTIVE_RULES), **{n: globals()[n] for n in names}}


if __name__ == "__main__":
    # Self-test on made-up 15-minute data (real-gauge tests: code/test_*.py, run with python -I -m pytest).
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