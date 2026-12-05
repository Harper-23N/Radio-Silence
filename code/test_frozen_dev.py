"""RadioSilence Hour 80: test frozen_alarm on development floods only.

Run from the project folder:   python code/test_frozen_dev.py
  A. The 10 gauges I labelled FROZEN (data/my_live_labels.csv, my_class == FROZEN). It should catch most.
  B. 20 calm, healthy gauges at low flow: dev, fail = 0, rise under 1 ft, drawn at random (seed 2026).
     It must NOT fire on these (low flow is naturally flat; the 'rising' condition should stop it).
Steps through each event window every 15 min, using only past readings (as if live). No upstream
neighbour yet (neighbours.csv comes later), so only the 'rising before' condition is used.
Writes data/frozen_test_dev.csv.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import frozen_alarm  # noqa: E402

SEED, N_CALM = 2026, 20


def load_live(event, nwsli):
    path = os.path.join("data", "live", event, f"{nwsli}.csv")
    if not isinstance(nwsli, str) or not os.path.isfile(path):
        return None
    d = pd.read_csv(path, encoding="utf-8-sig")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values,
                  index=pd.to_datetime(d.time_utc, utc=True, errors="coerce"))
    s = s[s.index.notna()].dropna()
    return s[~s.index.duplicated()].sort_index()


def calm_sample(ids):
    """The 20 calm, healthy, low-flow dev gauges (dev, fail = 0, rise < 1 ft, live file exists), seed 2026."""
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    pool = f[(f.dev_test == "dev") & (f.fail == 0) & (f.rise_ft < 1)][["event", "site"]]
    pool = pool.merge(ids, on=["event", "site"])
    pool = pool[[load_live(e, n) is not None for e, n in zip(pool.event, pool.nwsli)]]
    return pool.sample(n=min(N_CALM, len(pool)), random_state=SEED)[["event", "site"]]


def scan(s, start, end):
    """Every alarm episode (a new alarm after an OK step) while stepping every 15 min."""
    eps, on = [], False
    for now in pd.date_range(start, end, freq="15min"):
        a = frozen_alarm(s, now)
        if a and not on:
            eps.append(a)
        on = bool(a)
    return eps


def main():
    win = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})[["event", "site", "start_utc", "end_utc"]]
    ids = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})[["event", "site", "nwsli"]]
    lab = pd.read_csv("data/my_live_labels.csv", dtype={"site": str})
    frozen = lab[lab.my_class == "FROZEN"][["event", "site"]].assign(group="A_frozen")
    calm = calm_sample(ids).assign(group="B_calm")

    rows = []
    for r in pd.concat([frozen, calm]).merge(win, on=["event", "site"]).merge(ids, on=["event", "site"]).itertuples():
        s = load_live(r.event, r.nwsli)
        if s is None or s.empty:
            rows.append({"group": r.group, "event": r.event, "site": r.site, "nwsli": r.nwsli, "note": "no live file"})
            continue
        eps = scan(s, pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc))
        first = eps[0] if eps else {}
        rows.append({"group": r.group, "event": r.event, "site": r.site, "nwsli": r.nwsli,
                     "alarms": len(eps), "first_fired_utc": first.get("fired_at"),
                     "first_stage_ft": first.get("stage_ft"), "note": ""})
    d = pd.DataFrame(rows)
    d.to_csv("data/frozen_test_dev.csv", index=False)
    print(d.to_string(index=False))
    a, b = d[d.group == "A_frozen"], d[d.group == "B_calm"]
    print(f"\nA. FROZEN gauges caught: {int((a.alarms > 0).sum())} of {len(a)}")
    print(f"B. calm low-flow gauges that fired: {int((b.alarms > 0).sum())} of {len(b)} (must be 0)")
    print("Check each caught gauge: does first_stage_ft match the stuck value in your label?")


if __name__ == "__main__":
    main()