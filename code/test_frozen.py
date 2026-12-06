"""RadioSilence: tests for frozen_alarm with the LOCKED settings (0.05 ft, 2 h, 6 ft above the 24-h low).

Run from the project folder:   python code/test_frozen.py   (or: python -m pytest code/test_frozen.py)
  1. Post-lock bug fix (5 Dec 2026, found by the calm-data stress test): one impossible reading (-657.5 ft) in a
     calm series must NOT make the following flat readings look like a flood. Before the fix: 191 false alarms.
  2. Cypress Creek (08068800, CCGT2, Harvey) is a real frozen sensor (live feed stuck near 128.05 ft while the
     river rose to 129.97 ft). It must still alarm, stuck near 128.0 ft, on 28 Aug 2017.
  3. A calm gauge at low flow (flat, never rising) must not alarm.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import frozen_alarm  # noqa: E402

UTC = "UTC"


def calm(n=400, glitch=None):
    idx = pd.date_range("2026-10-01", periods=n, freq="15min", tz=UTC)
    v = [2.0 + 0.01 * (i % 3) for i in range(n)]
    if glitch is not None:
        v[glitch] = -657.5
    return pd.Series(v, index=idx)


def test_error_reading_does_not_fake_a_flood():
    s = calm(glitch=200)
    assert [t for t in s.index if frozen_alarm(s, t, op_max=30.0, prior_record=25.0)] == []


def test_cypress_creek_still_caught():
    d = pd.read_csv(os.path.join("data", "p9_check", "live", "CCGT2.csv"))
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values, index=pd.to_datetime(d.time_utc, utc=True)).dropna()
    hits = [frozen_alarm(s, t, op_max=200.0, prior_record=127.52)
            for t in pd.date_range("2017-08-27 18:00", "2017-08-28 06:00", freq="15min", tz=UTC)]
    hits = [a for a in hits if a]
    assert hits and 127.9 <= hits[0]["stage_ft"] <= 128.1, hits[:1]


def test_calm_low_flow_quiet():
    s = calm()
    assert [t for t in s.index if frozen_alarm(s, t, op_max=30.0, prior_record=25.0)] == []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("passed:", name)
    print("all frozen tests passed")