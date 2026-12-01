"""Hour 58 recheck: do any no_failure labels hide a live-feed gap of 60+ min on the rise or crest?

    python -I code/recheck_no_failure.py

Run from the project folder. Reads data/hand_check_150.csv plus the saved files (no downloads):
data/raw/<event>/<site>.csv and data/live/<event>/<nwsli>.csv. Changes no labels.
Writes data/recheck_no_failure.csv (one row per live gap of 60+ min that starts at or before the crest)
and prints the rows that need a look.

For every case labeled no_failure and having live data:
  - crest = highest archive value in the window (same as the plot)
  - live gap = two live readings 60+ min apart (or the last live reading to the window end, if that is before the crest)
  - pct_of_rise = where the archive stood at the gap start, 0% = lowest archive value before the crest, 100% = crest
  - in_reason = the gap's start date (m/d, UTC) already appears in the case's reason (so I considered it before)
  - x_cadence = gap length divided by the usual live spacing (about 5 for a 15-min gauge, 1-2 for an hourly gauge)
Priority is a screen, not a rule. The rise start is still judged by eye on the plot.
  CHECK  = gap overlaps the crest, or starts at 20%+ of the rise, and its date is not in the reason
  LOOK   = same, but its date is already in the reason (confirm the reason's call)
  low    = starts under 20% of the rise (likely before the climb)
"""
import csv
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from census_archive import events, window_end
from plot_gauge import read_series

OUT = "data/recheck_no_failure.csv"
GAP = pd.Timedelta(minutes=60)


def live_gaps(a, v, t1):
    """Live gaps >= 60 min that start at or before the archive crest. a, v: UTC-indexed Series."""
    crest_t, crest, low = a.idxmax(), a.max(), a[a.index <= a.idxmax()].min()
    cadence = v.index.to_series().diff().median()
    step = v.index.to_series().diff()
    gaps = [(t - g, t) for t, g in step[step >= GAP].items()]
    if t1 - v.index[-1] >= GAP and v.index[-1] < crest_t:
        gaps.append((v.index[-1], t1))
    rows = []
    for g0, g1 in gaps:
        if g0 > crest_t:
            continue
        s = a.asof(g0)
        pct = 100 * (s - low) / (crest - low) if pd.notna(s) and crest > low else float("nan")
        rows.append(dict(gap_start=g0, gap_end=g1, minutes=(g1 - g0).total_seconds() / 60,
                         x_cadence=(g1 - g0) / cadence, hours_before_crest=(crest_t - g0).total_seconds() / 3600,
                         overlaps_crest=bool(g1 >= crest_t), pct_of_rise=pct,
                         crest_t=crest_t, crest_ft=crest))
    return rows


def priority(r, in_reason):
    steep = r["overlaps_crest"] or (pd.notna(r["pct_of_rise"]) and r["pct_of_rise"] >= 20)
    return ("LOOK" if in_reason else "CHECK") if steep else "low"


def main():
    if not os.path.isdir("data/live") or not os.path.isdir("data/raw"):
        sys.exit("data/raw or data/live not found: run this from the project folder (nothing checked)")
    with open("data/hand_check_150.csv", newline="", encoding="utf-8-sig") as f:
        cases = [r for r in csv.DictReader(f) if r["label"] == "no_failure"]
    ev = {e["event"]: e for e in events()}
    out, skipped, clean = [], [], []
    for c in cases:
        e = ev[c["event"]]
        t0, t1 = pd.Timestamp(f"{e['start']}T00:00:00Z"), pd.Timestamp(window_end(e))
        arch, live = f"data/raw/{c['event']}/{c['site']}.csv", f"data/live/{c['event']}/{c['nwsli']}.csv"
        if not c["nwsli"] or not os.path.exists(arch) or not os.path.exists(live):
            skipped.append(c["case"])
            continue
        a, v = read_series(arch), read_series(live)
        a, v = a[(a.index >= t0) & (a.index <= t1)], v[(v.index >= t0) & (v.index <= t1)]
        if a.empty or v.empty:
            skipped.append(c["case"])
            continue
        rows = live_gaps(a, v, t1)
        if not rows:
            clean.append(c["case"])
        for r in rows:
            key = f"{r['gap_start'].month}/{r['gap_start'].day}"
            in_reason = key in c["reason"]
            out.append({"case": c["case"], "group": c["group"], "event": c["event"], "site": c["site"],
                        "gap_start_utc": f"{r['gap_start']:%Y-%m-%d %H:%M}", "gap_end_utc": f"{r['gap_end']:%Y-%m-%d %H:%M}",
                        "minutes": f"{r['minutes']:.0f}", "x_cadence": f"{r['x_cadence']:.1f}",
                        "hours_before_crest": f"{r['hours_before_crest']:.1f}", "overlaps_crest": r["overlaps_crest"],
                        "pct_of_rise": f"{r['pct_of_rise']:.0f}", "crest_utc": f"{r['crest_t']:%Y-%m-%d %H:%M}",
                        "in_reason": in_reason, "priority": priority(r, in_reason), "unsure": c["unsure"]})
    cols = ["case", "group", "event", "site", "gap_start_utc", "gap_end_utc", "minutes", "x_cadence",
            "hours_before_crest", "overlaps_crest", "pct_of_rise", "crest_utc", "in_reason", "priority", "unsure"]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(out)
    print(f"{len(cases)} no_failure cases: {len(clean)} have no live gap of 60+ min before the crest, "
          f"{len({r['case'] for r in out})} have at least one, {len(skipped)} skipped (no live file/values): {' '.join(skipped)}")
    for p in ("CHECK", "LOOK", "low"):
        n = [r for r in out if r["priority"] == p]
        print(f"{p}: {len(n)} gaps in {len({r['case'] for r in n})} cases")
    print("\nNeed a look (CHECK first, then LOOK):")
    for p in ("CHECK", "LOOK"):
        for r in out:
            if r["priority"] == p:
                print(f"  {p:5} {r['case']}  {r['gap_start_utc']} -> {r['gap_end_utc']} ({r['minutes']} min, "
                      f"{r['x_cadence']}x usual spacing, {r['pct_of_rise']}% of rise, crest {r['crest_utc']})")
    print(f"\nwrote {OUT}")


if __name__ == "__main__":
    main()