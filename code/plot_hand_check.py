"""Hour 51+: plot hand-check cases (AI-written, Claude).

    python -I code/plot_hand_check.py 1 25
Zoom into one case (times in UTC; writes c006_zoom.png, same crest as the full plot):
    python -I code/plot_hand_check.py 6 6 2024-08-03T00:00Z 2024-08-09T00:00Z

Uses the saved files only (no downloads): data/raw/<event>/<site>.csv and data/live/<event>/<nwsli>.csv.
Writes figs/hand_check/c001.png ... and figs/hand_check/gaps_c001_c025.txt: every gap >= 60 min, what the
live feed did inside each archive gap, the live range, and readings that fall off the chart.
Does not touch data/hand_check_150.csv.
"""
import csv
import os
import subprocess
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from census_archive import events, window_end
from gd_gaps import is_estimated
from plot_gauge import read_series

OUTDIR = "figs/hand_check"


def time_zone(state, lon):
    """Local zone from state; split states are divided approximately by longitude."""
    if state == "California":
        return "America/Los_Angeles"
    if state == "New Mexico":
        return "America/Denver"
    if state in ("Alabama", "Illinois", "Iowa", "Mississippi", "South Dakota", "Texas"):
        return "America/Chicago"
    west_of = {"Florida": -85.0, "Kentucky": -86.0, "Tennessee": -85.2}
    if state in west_of and lon < west_of[state]:
        return "America/Chicago"
    return "America/New_York"


def read_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def gap_lines(series, name):
    step = series.index.to_series().diff()
    found = [f"  {name}: {t - g:%Y-%m-%d %H:%M} -> {t:%Y-%m-%d %H:%M} UTC ({g.total_seconds() / 60:.0f} min)"
             for t, g in step[step >= pd.Timedelta(minutes=60)].items()]
    if len(series):
        found.append(f"  {name}: first reading {series.index[0]:%Y-%m-%d %H:%M}, "
                     f"last reading {series.index[-1]:%Y-%m-%d %H:%M} UTC")
    return found


def inside_gaps(a, v, t1):
    """For each archive gap >= 60 min: the live readings inside it. Coverage as in gd_live.py:
    readings x usual live interval / gap length (usual interval = median spacing of the whole live record)."""
    cadence = v.index.to_series().diff().median()
    out = []
    step = a.index.to_series().diff()
    gaps = [(t - g, t) for t, g in step[step >= pd.Timedelta(minutes=60)].items()]
    if t1 - a.index[-1] >= pd.Timedelta(minutes=60):
        gaps.append((a.index[-1], t1))  # archive stops and never comes back
    for g0, g1 in gaps:
        g = g1 - g0
        x = v[(v.index > g0) & (v.index < g1)]
        text = f"  live inside archive gap starting {g0:%Y-%m-%d %H:%M}: {len(x)} readings"
        if len(x) and pd.notna(cadence):
            text += (f", about {100 * len(x) * cadence / g:.0f}% coverage, {x.min():.2f} to {x.max():.2f} ft"
                     f" (highest at {x.idxmax():%Y-%m-%d %H:%M})")
        elif not len(x):
            text += ", 0% coverage"
        out.append(text)
    return out


def lone_lines(a, v, t1):
    """Protocol lone-reading rule: break >= 20 min before, and >= 20 min after (or no later reading),
    with the whole break around it >= 60 min. v is the live series or None."""
    cadence = v.index.to_series().diff().median() if v is not None else None
    t, short, whole = a.index, pd.Timedelta(minutes=20), pd.Timedelta(minutes=60)
    out = []
    for i in range(1, len(t)):
        last = i == len(t) - 1
        end = t1 if last else t[i + 1]
        if t[i] - t[i - 1] < short or (not last and end - t[i] < short) or end - t[i - 1] < whole:
            continue
        text = (f"  LONE reading {t[i]:%Y-%m-%d %H:%M} ({a.iloc[i]:.2f} ft): whole break "
                f"{t[i - 1]:%m-%d %H:%M} -> {end:%m-%d %H:%M} ({(end - t[i - 1]).total_seconds() / 60:.0f} min)")
        if v is not None:
            x = v[(v.index > t[i - 1]) & (v.index < end)]
            text += f"; live inside: {len(x)} readings"
            if len(x) and pd.notna(cadence):
                text += (f", about {100 * len(x) * cadence / (end - t[i - 1]):.0f}% coverage, "
                         f"{x.min():.2f} to {x.max():.2f} ft")
        out.append(text)
    return out


def estimated_count(path, t0, t1):
    rows = [r for r in read_rows(path) if r["value_ft"] and is_estimated(r.get("code") or "")]
    if not rows:
        return 0
    t = pd.to_datetime([r["time_utc"] for r in rows], utc=True, format="ISO8601")
    return int(((t >= t0) & (t <= t1)).sum())


def main():
    if len(sys.argv) not in (3, 5):
        sys.exit(__doc__)
    first, last = int(sys.argv[1]), int(sys.argv[2])
    zoom = sys.argv[3:5]
    if zoom and first != last:
        sys.exit("zoom one case at a time")
    if not os.path.isdir("data/live") or not os.path.isdir("data/raw"):
        sys.exit("data/raw or data/live not found: run this from the project folder (nothing plotted)")
    cases = read_rows("data/hand_check_150.csv")[first - 1:last]
    ev = {e["event"]: e for e in events()}
    meta = {(r["event"], r["site"]): r for r in read_rows("data/site_meta.csv")}
    os.makedirs(OUTDIR, exist_ok=True)
    report, failed = [], []
    for c in cases:
        e = ev[c["event"]]
        start, end = f"{e['start']}T00:00:00Z", window_end(e)
        t0, t1 = pd.Timestamp(start), pd.Timestamp(end)
        archive = f"data/raw/{c['event']}/{c['site']}.csv"
        live = f"data/live/{c['event']}/{c['nwsli']}.csv" if c["nwsli"] else ""
        report.append(f"{c['case']}  {c['event']}  {c['site']}")
        if not os.path.exists(archive):
            failed.append(f"{c['case']}: missing {archive}")
            continue
        a = read_series(archive)
        a = a[(a.index >= t0) & (a.index <= t1)]
        if a.empty:
            failed.append(f"{c['case']}: no archive values in the window")
            continue
        report += gap_lines(a, "archive")
        if t1 - a.index[-1] >= pd.Timedelta(minutes=60):
            report.append(f"  archive: NO readings after {a.index[-1]:%Y-%m-%d %H:%M} until the window ends "
                          f"{t1:%Y-%m-%d %H:%M} UTC")
        n_est = estimated_count(archive, t0, t1)
        if n_est:
            report.append(f"  archive: {n_est} values are marked ESTIMATED; the plot draws them like measured values")
        has_live = False
        why = "no NWS ID" if not live else "no saved live file"
        if live and os.path.exists(live):
            why = "saved live file has no values in the window"
            v = read_series(live)
            v = v[(v.index >= t0) & (v.index <= t1)]
            has_live = not v.empty
            if has_live:
                report += gap_lines(v, "live   ")
                report += inside_gaps(a, v, t1)
                report.append(f"  live   : range {v.min():.2f} to {v.max():.2f} ft (highest at "
                              f"{v.idxmax():%Y-%m-%d %H:%M} UTC); archive max {a.max():.2f} ft")
        report += lone_lines(a, v if has_live else None, t1)
        if not has_live:
            report.append(f"  live   : NO LIVE VALUES ({why})")
        m = meta[(c["event"], c["site"])]
        # fit the y axis to the archive, with at least 4 ft of room so readings 3 ft too high stay visible
        pad = max(4.0, 0.15 * (a.max() - a.min()))
        name = c["case"]
        if zoom:
            start, end = zoom
            z0, z1 = pd.Timestamp(start), pd.Timestamp(end)
            seen = a[(a.index >= z0) & (a.index <= z1)]
            if seen.empty:
                sys.exit("no archive values inside that zoom; widen it so it includes some")
            pad = max(4.0, 0.15 * (seen.max() - seen.min()))
            name += "_zoom"
        else:
            seen = a
        cmd = [sys.executable, "-I", "code/plot_gauge.py", "--archive", archive,
               "--title", f"{c['case']}  gauge {c['site']}" + ("" if has_live else "  (no live values)"),
               "--start", start, "--end", end, "--gap-min", "20",
               "--tz", time_zone(m["state"], float(m["longitude"])),
               f"--ymin={seen.min() - pad:.2f}", f"--ymax={seen.max() + pad:.2f}",
               "--out", f"{OUTDIR}/{name}.png"]
        if has_live:
            cmd += ["--live", live]
        print(f"--- {c['case']}", flush=True)
        run = subprocess.run(cmd, capture_output=True, text=True)
        report += [f"  off chart: {line[6:]}" for line in run.stdout.splitlines() if line.startswith("note: ")]
        if run.returncode:
            failed.append(f"{c['case']}: plot_gauge.py failed: {run.stderr.strip().splitlines()[-1:]}")
    if zoom:
        for line in failed:
            print("PROBLEM", line)
        if not failed:
            print(f"wrote {OUTDIR}/{name}.png")
        return
    path = f"{OUTDIR}/gaps_c{first:03d}_c{last:03d}.txt"
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(report) + "\n")
    print(f"\n{len(cases) - len(failed)} of {len(cases)} plots made in {OUTDIR}; gap list: {path}")
    for line in failed:
        print("PROBLEM", line)


if __name__ == "__main__":
    main()