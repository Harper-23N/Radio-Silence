"""RadioSilence Hour 81: unit tests for implausible_alarm (guide: 3 series, only the first two may alarm; plus 2 dev-flood lessons).

Run from the project folder:   python code/test_implausible.py   (or: python -m pytest code/test_implausible.py)
  1. Buffalo Bayou (08072600, BAHT2), Harvey: live feed sent the error code 1310.71 ft for days. Must alarm.
  2. Made-up series with one negative reading (-631.96 ft, like the error values seen in the live feed). Must alarm.
  3. Kerrville (08166200, KRRT2), 4 Jul 2025: real flash rise 14.61 -> 26.09 ft in 15 min (11:00 -> 11:15 UTC
     in the live feed). Must NOT alarm during the rise. Kerrville's live feed also sent one impossible
     94.5 ft reading at 09:30 UTC, before the rise (the archive later removed it): that one SHOULD alarm.
  4. A record flood that climbs past the ceiling reading by reading must NOT alarm (dev-flood lesson).
  5. A gauge sitting steadily just below 0 ft must NOT alarm; a sudden drop below 0 must (dev-flood lesson).
Ceilings use features.csv: op_max_ft and prior_record_ft (Hour 38); ceiling = max of the two + 2 ft.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import implausible_alarm, implausible_flags  # noqa: E402

UTC = "UTC"


def load(name):
    d = pd.read_csv(os.path.join("data", "p9_check", "live", f"{name}.csv"))
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values, index=pd.to_datetime(d.time_utc, utc=True))
    return s.dropna()


def test_1310_error_code_alarms():
    s = load("BAHT2")                                   # op max 90 ft, prior record 76.63 ft -> ceiling 92 ft
    f = implausible_flags(s, op_max=90.0, prior_record=76.63)
    assert f, "1310.71 ft must alarm"
    assert f[0]["why"] == "above_ceiling" and f[0]["stage_ft"] == 1310.71, f[0]
    assert f[0]["fired_at"] == pd.Timestamp("2017-08-28 03:45", tz=UTC), f[0]
    assert all(x["stage_ft"] == 1310.71 for x in f if x["why"] == "above_ceiling")


def test_negative_alarms():
    t0 = pd.Timestamp("2024-09-27 00:00", tz=UTC)
    vals = [5.0 + 0.1 * i for i in range(20)] + [-631.96] + [7.1, 7.2]
    s = pd.Series(vals, index=[t0 + pd.Timedelta(minutes=15 * i) for i in range(len(vals))])
    a = implausible_alarm(s, t0 + pd.Timedelta(minutes=15 * 20), op_max=40.0, prior_record=30.0)
    assert a and a["why"] == "negative" and a["stage_ft"] == -631.96, a


def test_kerrville_flash_rise_does_not_alarm():
    s = load("KRRT2")                                   # op max 60 ft, prior record 39 ft -> ceiling 62 ft
    f = implausible_flags(s, op_max=60.0, prior_record=39.0)
    assert [(x["reading_at"], x["why"]) for x in f] == [(pd.Timestamp("2025-07-04 09:30", tz=UTC), "above_ceiling")], f
    for now in pd.date_range("2025-07-04 10:00", "2025-07-04 14:00", freq="15min", tz=UTC):
        assert implausible_alarm(s, now, op_max=60.0, prior_record=39.0) is None, now


def test_record_flood_climbing_past_ceiling_does_not_alarm():
    # Dev-flood lesson (WCAN7, Helene): real water climbed past max(op max, prior record) + 2 ft gradually.
    t0 = pd.Timestamp("2024-09-27 00:00", tz=UTC)
    vals = [3.0 + 0.5 * i for i in range(40)]           # 3 -> 22.5 ft in 0.5 ft steps; ceiling 11.03 ft
    s = pd.Series(vals, index=[t0 + pd.Timedelta(minutes=15 * i) for i in range(len(vals))])
    assert implausible_flags(s, op_max=9.03, prior_record=8.0) == []


def test_steady_low_flow_below_zero_does_not_alarm_but_sudden_drop_does():
    # Dev-flood lesson: BSJT2 / JCIT2 sat steadily at -0.5 to -0.7 ft (real low water);
    # SSLS1 dropped from 1.80 to -0.60 ft for one reading (a glitch).
    t0 = pd.Timestamp("2025-07-03 00:00", tz=UTC)
    idx = [t0 + pd.Timedelta(minutes=5 * i) for i in range(30)]
    steady = pd.Series([-0.71] * 15 + [-0.52] * 15, index=idx)
    assert implausible_flags(steady, op_max=20.0, prior_record=15.0) == []
    glitch = pd.Series([1.80] * 15 + [-0.60] + [1.80] * 14, index=idx)
    f = implausible_flags(glitch, op_max=20.0, prior_record=15.0)
    assert [x["why"] for x in f] == ["negative"] and f[0]["stage_ft"] == -0.6, f


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("passed:", name)
    print("all implausible tests passed")