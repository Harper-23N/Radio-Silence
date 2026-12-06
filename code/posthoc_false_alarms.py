"""RadioSilence Hour 104 (POST-HOC, exploratory): were the detector's "false" alarms on test floods real live-feed problems?

Run from the project folder, after score_test.py and error_analysis.py:   python code/posthoc_false_alarms.py
Reads   results/test_alarms.csv, results/test_episodes.csv  (Hours 101-102; nothing is re-run or re-scored)
        data/features.csv (fail), data/census_live.csv (NWS IDs)
        data/raw/<event>/<site>.csv (USGS archive), data/live/<event>/<nwsli>.csv (live feed)
Writes  results/posthoc_false_alarms.csv   one row per false alarm episode, with what the archive shows

THIS DOES NOT CHANGE K4 OR ANY SCORE. The pre-registered definition (metrics.py, Hour 87) counts a failure only
as an ARCHIVE dark gap in the rise or crest. Error analysis (Hour 104) suggested many "false" alarms flagged real
bad live readings that USGS later removed. This measures that on every false alarm episode, after the scores
were committed, and must be reported as post-hoc.

False alarm episode: the same definition as error_analysis.py (a DETECTOR alarm episode on a scored gauge-flood
that is not from 1 h before to the end of one of that gauge's failure episodes).
Each one is checked against the USGS archive:
  IMPLAUSIBLE  REAL_BAD_READING   the flagged value is missing from the archive within 7 min, or more than 1 ft off
               ARCHIVE_AGREES     the archive kept the value (genuinely false, or a real extreme)
  FROZEN       REAL_STUCK_FEED    the archive moved >= 0.2 ft over the flat stretch while the feed stayed flat
               ARCHIVE_AGREES     the archive was flat too (<= 0.1 ft): the river really was flat
               UNCLEAR            in between, or no archive for the stretch
  SILENT       REAL_LIVE_SILENCE  the live feed really sent nothing (always true by construction); the note says
                                  whether the archive has readings in the gap (transmission) or not (gauge gap)
  any rule     NO_FILE            the archive or live file is missing on this computer
"""
import re
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
ROOT = CODE.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
EARLY = pd.Timedelta(hours=1)                      # as error_analysis.py / metrics.py
NEAR = pd.Timedelta(minutes=7)
_cache = {}


def read(path, live):
    if path not in _cache:
        if not path.is_file():
            _cache[path] = None
        else:
            d = pd.read_csv(path)
            t = pd.to_datetime(d.time_utc, utc=True, format="ISO8601", errors="coerce")
            s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values, index=t)
            _cache[path] = s[s.index.notna()].dropna().sort_index()
    return _cache[path]


def false_alarms():
    ep = pd.read_csv(RESULTS / "test_episodes.csv", dtype={"site": str})
    for c in ("start", "end"):
        ep[c] = pd.to_datetime(ep[c], utc=True, format="ISO8601")
    al = pd.read_csv(RESULTS / "test_alarms.csv", dtype={"site": str}, low_memory=False)
    al = al[(al.method == "DETECTOR") & al.new_episode.astype(bool)].copy()
    al["fired_at_utc"] = pd.to_datetime(al.fired_at_utc, utc=True, format="ISO8601")
    al["silence_start_utc"] = pd.to_datetime(al.silence_start_utc, utc=True, format="ISO8601", errors="coerce")
    fail = pd.read_csv(DATA / "features.csv", dtype={"site": str}).set_index(["event", "site"]).fail.to_dict()
    eps = {k: list(zip(g.start, g.end)) for k, g in ep.groupby(["event", "site"])}
    keep = []
    for r in al.itertuples():
        f = fail.get((r.event, r.site))
        true = f == 1 and any(s - EARLY <= r.fired_at_utc <= t for s, t in eps.get((r.event, r.site), []))
        keep.append(not true and f in (0, 1))
    return al[keep]


def reading_time(fired, hhmm):
    """The flagged reading's time: 'HH:MM' on the alarm's day, or the day before if that is after the alarm."""
    h, m = map(int, hhmm.split(":"))
    t = fired.normalize() + pd.Timedelta(hours=h, minutes=m)
    return t - pd.Timedelta(days=1) if t > fired else t


def check(r, arch, live):
    if arch is None:
        return "NO_FILE", "no archive file"
    if r.rule == "IMPLAUSIBLE":
        m = re.match(r"(\w+): (-?[\d.]+) ft at (\d\d:\d\d)", str(r.detail))
        if not m:
            return "UNCLEAR", "could not read the alarm detail"
        why, v, t = m.group(1), float(m.group(2)), reading_time(r.fired_at_utc, m.group(3))
        near = arch[(arch.index >= t - NEAR) & (arch.index <= t + NEAR)]
        if not len(near):
            return "REAL_BAD_READING", f"{why} {v} ft: archive has no value then (removed)"
        d = float((near - v).abs().min())
        if d > 1:
            return "REAL_BAD_READING", f"{why} {v} ft: archive reads {float(near.iloc[(near - v).abs().argmin()]):.2f} ft"
        return "ARCHIVE_AGREES", f"{why} {v} ft: archive kept it"
    if r.rule == "FROZEN":
        m = re.match(r"stuck near (-?[\d.]+) ft for ([\d.]+) h", str(r.detail))
        if not m:
            return "UNCLEAR", "could not read the alarm detail"
        a = r.fired_at_utc - pd.Timedelta(hours=float(m.group(2)))
        w = arch[(arch.index >= a) & (arch.index <= r.fired_at_utc)]
        if len(w) < 2:
            return "UNCLEAR", "archive has no record for the flat stretch"
        rng = float(w.max() - w.min())
        if rng >= 0.2:
            return "REAL_STUCK_FEED", f"archive moved {rng:.2f} ft while the feed stayed flat"
        if rng <= 0.1:
            return "ARCHIVE_AGREES", f"archive flat too ({rng:.2f} ft)"
        return "UNCLEAR", f"archive moved {rng:.2f} ft"
    if pd.isna(r.silence_start_utc):
        return "UNCLEAR", "no silence start recorded"
    inside = arch[(arch.index > r.silence_start_utc) & (arch.index < r.fired_at_utc)]
    return "REAL_LIVE_SILENCE", ("archive has readings in the gap: transmission" if len(inside)
                                 else "archive also empty: gauge gap outside the rise/crest")


def main():
    fa = false_alarms()
    ids = pd.read_csv(DATA / "census_live.csv", dtype={"site": str}).set_index(["event", "site"]).nwsli.to_dict()
    rows = []
    for i, r in enumerate(fa.itertuples(), 1):
        arch = read(DATA / "raw" / r.event / f"{r.site}.csv", False)
        nws = ids.get((r.event, r.site)) if isinstance(ids.get((r.event, r.site)), str) else r.nwsli
        live = read(DATA / "live" / r.event / f"{nws}.csv", True) if isinstance(nws, str) else None
        verdict, note = check(r, arch, live)
        rows.append({"event": r.event, "site": r.site, "nwsli": nws, "rule": r.rule, "fired_at_utc": r.fired_at_utc,
                     "detail": r.detail, "verdict": verdict, "note": note})
        if i % 200 == 0:
            print(f"  {i}/{len(fa)}", flush=True)
    out = pd.DataFrame(rows)
    RESULTS.mkdir(exist_ok=True)
    out.to_csv(RESULTS / "posthoc_false_alarms.csv", index=False)

    print(f"\nPOST-HOC (does not change K4): {len(out)} false alarm episodes on test floods")
    print(pd.crosstab(out.rule, out.verdict, margins=True).to_string())
    real = out.verdict.str.startswith("REAL")
    checked = ~out.verdict.isin(["NO_FILE", "UNCLEAR"])
    print(f"\nflagged a real live-feed problem the archive does not count: {int(real.sum())} of {int(checked.sum())} "
          f"checkable ({real.sum() / max(checked.sum(), 1):.0%}); not checkable: {int((~checked).sum())}")
    g = out[real].groupby(["event", "site"]).size()
    print(f"gauges behind them: {len(g)}; the 5 with most episodes: "
          + ", ".join(f"{e} {s} ({n})" for (e, s), n in g.sort_values(ascending=False).head(5).items()))
    print("wrote results/posthoc_false_alarms.csv")


if __name__ == "__main__":
    main()