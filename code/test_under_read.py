"""RadioSilence Hour 83: tests for under_read_alarm on the Guadalupe, 4 Jul 2025 (live feed, UTC).

Run from the project folder:   python code/test_under_read.py   (or: python -m pytest code/test_under_read.py)
Center Point (GCTT2) read about 21 ft near the 39.61 ft crest (12:30 UTC) while Kerrville (KRRT2) upstream had
just crested at 34.29 ft. Kerrville's ceiling: op max 60 ft, prior record 39 ft (features.csv).
  1. Travel time 1 h: fires at 12:45 and 13:00 UTC (7:45-8:00 am CDT), Center Point stuck at ~21 ft. Not before.
  2. Guide's literal rule (travel time 0): fires once at 11:15 UTC, while Center Point was still fine and the
     wave simply had not arrived yet. That is why the rule uses a travel time.
  3. Kerrville's 94.5 ft error (09:30) must not count as an upstream rise once its ceiling is given.
  4. Healthy pair: Kerrville with Hunt upstream (Hunt's inserted crest removed). Travel 1 h gives a false
     alarm at 10:00; 1.5 h gives none, so travel time must be set per gauge pair.
  Tests 1-4 use the guide's starting values (R 10 ft, F 0.3, 1 h). Test 5 uses the setting chosen on dev
  floods (R 15 ft, F 0.3, 1 h, travel x 1): Center Point fires at 14:00 and 14:15 UTC (12:45 with travel x 0.5,
  a sensitivity check); healthy Kerrville stays quiet.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import under_read_alarm  # noqa: E402

UTC = "UTC"
STEPS = pd.date_range("2025-07-03 00:00", "2025-07-08 06:00", freq="15min", tz=UTC)
KERR = {"upstream_op_max": 60.0, "upstream_prior_record": 39.0}
GUIDE = {"rise_ft": 10.0, "fraction": 0.3, "window_h": 1.0}       # guide's starting values (tests 1-4)


def load(name):
    d = pd.read_csv(os.path.join("data", "p9_check", "live", f"{name}.csv"))
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values, index=pd.to_datetime(d.time_utc, utc=True))
    s = s.dropna()
    return s[~s.index.duplicated()].sort_index()


def fired(series, upstream, **kw):
    return [now for now in STEPS if under_read_alarm(series, now, upstream, **kw)]


def test_center_point_fires_after_crest_with_1h_travel():
    f = fired(load("GCTT2"), load("KRRT2"), travel_h=1.0, **KERR, **GUIDE)
    assert f == [pd.Timestamp("2025-07-04 12:45", tz=UTC), pd.Timestamp("2025-07-04 13:00", tz=UTC)], f
    a = under_read_alarm(load("GCTT2"), f[0], load("KRRT2"), travel_h=1.0, **KERR, **GUIDE)
    assert 20 < a["stage_ft"] < 22 and a["ratio"] < 0.3, a


def test_guide_literal_rule_fires_too_early():
    f = fired(load("GCTT2"), load("KRRT2"), travel_h=0.0, **KERR, **GUIDE)
    assert f == [pd.Timestamp("2025-07-04 11:15", tz=UTC)], f


def test_kerrville_error_reading_ignored():
    early = [t for t in fired(load("GCTT2"), load("KRRT2"), travel_h=1.0, **KERR, **GUIDE)
             if t < pd.Timestamp("2025-07-04 11:00", tz=UTC)]
    assert early == [], early


def test_healthy_kerrville_needs_pair_travel_time():
    hunt = load("HNTT2")
    hunt = hunt[hunt.index != pd.Timestamp("2025-07-04 10:10", tz=UTC)]          # inserted survey crest
    kerr = load("KRRT2")
    assert fired(kerr, hunt, travel_h=1.0, upstream_prior_record=36.6, **GUIDE) == [pd.Timestamp("2025-07-04 10:00", tz=UTC)]
    assert fired(kerr, hunt, travel_h=1.5, upstream_prior_record=36.6, **GUIDE) == []


def test_chosen_setting():
    # Chosen on dev floods: R 15 ft (only change from the guide), F 0.3, 1 h window, travel_times.csv x 1.
    # Center Point's travel time in travel_times.csv is 2.33 h (estimated): fires at 14:00 and 14:15 UTC.
    f = fired(load("GCTT2"), load("KRRT2"), travel_h=2.33, **KERR)
    assert f == [pd.Timestamp("2025-07-04 14:00", tz=UTC), pd.Timestamp("2025-07-04 14:15", tz=UTC)], f
    # Sensitivity: with travel x 0.5 (1.165 h) it would fire at 12:45 and 13:00.
    f = fired(load("GCTT2"), load("KRRT2"), travel_h=2.33 * 0.5, **KERR)
    assert f == [pd.Timestamp("2025-07-04 12:45", tz=UTC), pd.Timestamp("2025-07-04 13:00", tz=UTC)], f
    hunt = load("HNTT2")
    hunt = hunt[hunt.index != pd.Timestamp("2025-07-04 10:10", tz=UTC)]
    for tr in (0.5, 1.0, 1.5):                                                   # healthy Kerrville stays quiet
        assert fired(load("KRRT2"), hunt, travel_h=tr, upstream_prior_record=36.6) == [], tr


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("passed:", name)
    print("all under-read tests passed")