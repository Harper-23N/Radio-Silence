"""RadioSilence: Hunt unit test for silent_alarm (Hour 79).

Run from the project folder:   python code/test_gd_detect.py      (or: python -m pytest code/test_gd_detect.py)
Data: data/p9_check/live/HNTT2.csv, Iowa State live feed for Hunt (08165500), 3-8 Jul 2025, UTC.
Hunt reported every 5 min; last real reading 29.45 ft at 09:35 UTC 4 Jul 2025, then silent.
The 37.52 ft reading at 10:10 UTC is the survey crest Iowa State inserted later, not sent by the
gauge, so it is removed: a real-time detector could not have seen it (decision from Hour 26).
Expected alarm = 09:35 + max(2 x 5 min, floor):
  15-min floor -> 09:50 UTC (4:50 am CDT, ~20 min before the estimated crest)
  30-min floor -> 10:05 UTC;  60-min floor -> 10:35 UTC
(The guide's 09:45 is the no-floor value, 09:35 + 2 x 5 min.)
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import silent_alarm  # noqa: E402

UTC = "UTC"
INSERTED_CREST = pd.Timestamp("2025-07-04 10:10", tz=UTC)
LAST_REAL = pd.Timestamp("2025-07-04 09:35", tz=UTC)


def load_hunt():
    d = pd.read_csv("data/p9_check/live/HNTT2.csv")
    s = pd.Series(d.value_ft.values, index=pd.to_datetime(d.time_utc, utc=True)).dropna()
    return s[s.index != INSERTED_CREST]


def first_alarm(series, floor_min):
    """Step through 4 Jul 08:00-14:00 UTC every 5 min, as if live; return the first alarm."""
    for now in pd.date_range("2025-07-04 08:00", "2025-07-04 14:00", freq="5min", tz=UTC):
        a = silent_alarm(series, now, min_gap_min=floor_min)
        if a:
            return a
    return None


def test_hunt_fires_at_0950_with_15min_floor():
    a = first_alarm(load_hunt(), 15)
    assert a is not None
    assert a["fired_at"] == pd.Timestamp("2025-07-04 09:50", tz=UTC), a
    assert a["last_reading_at"] == LAST_REAL and a["last_stage_ft"] == 29.45, a


def test_hunt_floors_30_and_60():
    s = load_hunt()
    assert first_alarm(s, 30)["fired_at"] == pd.Timestamp("2025-07-04 10:05", tz=UTC)
    assert first_alarm(s, 60)["fired_at"] == pd.Timestamp("2025-07-04 10:35", tz=UTC)


def test_hunt_quiet_until_threshold_passed():
    s = load_hunt()
    assert silent_alarm(s, pd.Timestamp("2025-07-04 09:45", tz=UTC), min_gap_min=15) is None
    assert silent_alarm(s, pd.Timestamp("2025-07-04 09:50", tz=UTC), min_gap_min=15) is None  # "more than"
    assert silent_alarm(s, pd.Timestamp("2025-07-04 09:55", tz=UTC), min_gap_min=15) is not None


def test_hunt_no_alarm_while_reporting():
    s = load_hunt()
    for now in pd.date_range("2025-07-03 12:00", "2025-07-04 09:35", freq="5min", tz=UTC):
        assert silent_alarm(s, now, min_gap_min=15) is None, now


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("passed:", name)
    print("all Hunt tests passed")