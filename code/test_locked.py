"""RadioSilence Hour 91: the code must match the lock (data/thresholds.json) and reproduce the poster timeline.

Run from the project folder:   python -I -m pytest
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gd_detect as gd  # noqa: E402
import replay  # noqa: E402

UTC = "UTC"


def test_code_matches_thresholds_json():
    assert replay.check_locked() is None, replay.check_locked()


def test_active_rules_are_the_locked_three():
    assert tuple(gd.ACTIVE_RULES) == ("SILENT", "FROZEN", "IMPLAUSIBLE")


def test_hunt_silent_at_0505_cdt_with_locked_defaults():
    d = pd.read_csv(os.path.join("data", "p9_check", "live", "HNTT2.csv"))
    s = pd.Series(d.value_ft.values, index=pd.to_datetime(d.time_utc, utc=True)).dropna()
    s = s[s.index != pd.Timestamp("2025-07-04 10:10", tz=UTC)]          # inserted survey crest
    first = next(a for now in pd.date_range("2025-07-04 08:00", "2025-07-04 14:00", freq="5min", tz=UTC)
                 if (a := gd.silent_alarm(s, now)))
    assert first["fired_at"] == pd.Timestamp("2025-07-04 10:05", tz=UTC), first   # 5:05 am CDT