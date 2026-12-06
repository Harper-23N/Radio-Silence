"""RadioSilence Hour 87: test metrics.score on a tiny made-up example where the answer is known by hand.

Run:   python code/test_metrics.py      (or: python -m pytest code/test_metrics.py)

Made-up dev flood "demo":
  Gauge A failed (fail = 1): failure episode 10:00-14:00, USGS crest at 12:00.
  Gauge B failed (fail = 1): failure episode 20:00-21:00, crest at 22:00.
  Gauge C healthy (fail = 0): 10 days of live data.
Alarms:
  A SILENT  09:30  -> 30 min before the episode: a hit (within 1 h before) and a true alarm.
  A FROZEN  13:30  -> inside the episode but 3.5 h after it started: a true alarm, NOT a hit.
  B SILENT  23:30  -> after B's episode ended: false; B is missed (no alarm 19:00-22:00).
  C FROZEN  05:00  -> healthy gauge: false.
By hand, ALL rules: 4 alarm episodes, 2 true -> precision 0.5; 2 failure episodes, 1 hit -> recall 0.5;
F1 0.5; false alarms on the healthy gauge: 1 per 10 days = 10 per 100 gauge-days;
delay = 09:30 - 10:00 = -0.5 h; lead = 12:00 - 09:30 = 2.5 h.
SILENT only: 2 episodes, 1 true -> 0.5; recall 1/2; FROZEN only: 2 episodes, 1 true; recall 0/2 (13:30 too late).
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from metrics import score  # noqa: E402


def T(hhmm):
    return pd.Timestamp(f"2025-01-01 {hhmm}", tz="UTC")


ALARMS = pd.DataFrame([
    ("demo", "A", "SILENT", 1, T("09:30"), 1),
    ("demo", "A", "FROZEN", 1, T("13:30"), 1),
    ("demo", "B", "SILENT", 1, T("23:30"), 1),
    ("demo", "C", "FROZEN", 1, T("05:00"), 0),
], columns=["event", "site", "rule", "episode", "fired_at_utc", "fail"])
EPISODES = pd.DataFrame([
    ("demo", "A", T("10:00"), T("14:00")),
    ("demo", "B", T("20:00"), T("21:00")),
], columns=["event", "site", "start", "end"])
CREST = {("demo", "A"): T("12:00"), ("demo", "B"): T("22:00")}


def test_all_rules():
    m = score(ALARMS, EPISODES, calm_days=10.0, crest=CREST)["ALL"]
    assert (m["alarm_episodes"], m["true_alarms"], m["hits"], m["failure_episodes"]) == (4, 2, 1, 2), m
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["f1"] == 0.5, m
    assert m["false_per_100_calm_gauge_days"] == 10.0, m
    assert m["median_delay_h"] == -0.5 and m["median_lead_h"] == 2.5, m


def test_per_rule():
    r = score(ALARMS, EPISODES, calm_days=10.0, crest=CREST)
    assert r["SILENT"]["precision"] == 0.5 and r["SILENT"]["recall"] == 0.5, r["SILENT"]
    assert r["FROZEN"]["precision"] == 0.5 and r["FROZEN"]["recall"] == 0.0 and r["FROZEN"]["f1"] == 0.0, r["FROZEN"]


def test_repeats_in_one_episode_count_once():
    extra = pd.concat([ALARMS, pd.DataFrame([("demo", "C", "FROZEN", 1, T("06:00"), 0)], columns=ALARMS.columns)])
    m = score(extra, EPISODES, calm_days=10.0, crest=CREST)["ALL"]
    assert m["alarm_episodes"] == 4 and m["false_per_100_calm_gauge_days"] == 10.0, m


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("passed:", name)
    print("all metrics tests passed")