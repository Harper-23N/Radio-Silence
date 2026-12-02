"""Hour 61 step 3: plot 3 live-only outages and 3 archive-only gaps, picked with a fixed seed.

Run from the project folder (needs the saved files data/raw/ and data/live/, so run it on your own computer):
    python -I code/plot_six_cases.py            # picks the cases, plots them, prints a facts line for each
    python -I code/plot_six_cases.py --checks   # also plots 2 gaps from small "ingest" clusters (to check the removal)

Cases (SEED = 2026, same seed as the hand check):
  L1-L3  LIVE_ONLY gaps >= 60 min that are NOT inside a flagged shared ingest cluster (data/ingest_clusters.csv),
         from three different events where possible.
  A1-A3  archive-dark gauge-events (dark1h == 1) whose live_class is LIVE_PRESENT: the archive has a gap,
         the live feed kept sending plausible values. Screen (set 1 Dec, after seeing 02135200 Ian): skip any
         row where a live gap of 60+ min covers at least 50% of the archive gap. The same shuffle is used, so
         cases that pass the screen keep their order.
  K1-K2  (--checks only) one gap from each of the two small Ida clusters with the lowest Hour 42 silent share.

Writes figs/six_cases/<label>.png and data/six_cases.csv. Does not change any other file.
Blue = archive, orange dashed = live feed. Times on the plots are UTC.
"""
import json
import os
import subprocess
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from plot_gauge import read_series

SEED, PAD_H, OUT = 2026, 12, "figs/six_cases"
check = "--checks" in sys.argv

d = pd.read_csv("data/census_live.csv", dtype={"site": str})
gaps = pd.DataFrame([dict(g, event=e, site=s, nwsli=n)
                     for e, s, n, v in zip(d.event, d.site, d.nwsli, d.live_gap_results_json)
                     if isinstance(v, str) for g in json.loads(v)])
gaps["t0"] = pd.to_datetime(gaps.start_utc, utc=True)
gaps = gaps[gaps.hours >= 1.0]

cl = pd.read_csv("data/ingest_clusters.csv")
cl["start"], cl["last_start"] = pd.to_datetime(cl.start, utc=True), pd.to_datetime(cl.last_start, utc=True)
in_cluster = pd.Series(False, index=gaps.index)
for c in cl.itertuples():
    in_cluster |= (gaps.event == c.event) & gaps.t0.between(c.start, c.last_start)

picked = []


def live_overlap(r):
    """Largest share of the archive gap that is covered by a live gap of 60 min or more."""
    g0 = pd.Timestamp(r.gap_start_utc, tz="UTC"); g1 = g0 + pd.Timedelta(hours=float(r.gap_h))
    best = 0.0
    if isinstance(r.live_gap_results_json, str):
        for x in json.loads(r.live_gap_results_json):
            a, b = pd.Timestamp(x["start_utc"]), pd.Timestamp(x["end_utc"])
            best = max(best, (min(b, g1) - max(a, g0)).total_seconds() / (g1 - g0).total_seconds())
    return best


def pick_unique_events(pool, n, label, skip=None):
    pool = pool.sample(frac=1, random_state=SEED)            # fixed-seed shuffle (of the FULL pool)
    seen, out = set(), []
    for r in pool.itertuples():
        if skip is not None and skip(r):                     # pre-set screen; the shuffle itself is not changed
            print(f"  screened out {r.event} {r.site}: a live gap of 60+ min covers "
                  f"{live_overlap(r):.0%} of the archive gap, so LIVE_PRESENT is doubtful (report as a caveat)")
            continue
        if r.event not in seen:
            seen.add(r.event); out.append(r)
        if len(out) == n:
            break
    for i, r in enumerate(out, 1):
        picked.append(dict(label=f"{label}{i}", kind=r.kind, event=r.event, site=r.site, nwsli=r.nwsli,
                           gap_start=r.gap_start, gap_h=r.gap_h, note=r.note))


# L: live-only, outside ingest clusters
lo = gaps[(gaps.archive_relation == "LIVE_ONLY") & ~in_cluster]
lo = lo.assign(kind="live-only outage", gap_start=lo.start_utc, gap_h=lo.hours, note="LIVE_ONLY, not in a shared cluster")
pick_unique_events(lo, 3, "L")

# A: archive-only gaps (archive dark, live present)
a = d[(d.dark1h == 1) & (d.live_class == "LIVE_PRESENT")]
a = a.assign(kind="archive-only gap", gap_start=a.gap_start_utc, gap_h=a.gap_h, note="dark1h=1, live_class=LIVE_PRESENT")
pick_unique_events(a, 3, "A", skip=lambda r: live_overlap(r) >= 0.5)

# K: spot-check of removed small clusters
if check:
    small = cl[cl.event == "2021_ida"].sort_values("h42_peak_share").head(2)
    for i, c in enumerate(small.itertuples(), 1):
        x = gaps[(gaps.event == c.event) & (gaps.archive_relation == "LIVE_ONLY")
                 & gaps.t0.between(c.start, c.last_start)].sample(1, random_state=SEED).iloc[0]
        picked.append(dict(label=f"K{i}", kind="removed small cluster", event=x.event, site=x.site, nwsli=x.nwsli,
                           gap_start=x.start_utc, gap_h=x.hours,
                           note=f"cluster {c.start:%m-%d %H:%M} UTC, {c.gauges} gauges, Hour 42 silent share {c.h42_peak_share}"))

os.makedirs(OUT, exist_ok=True)
rows = []
for c in picked:
    t0 = pd.Timestamp(c["gap_start"]); t0 = t0 if t0.tzinfo else t0.tz_localize("UTC")
    t1 = t0 + pd.Timedelta(hours=float(c["gap_h"]))
    w0, w1 = t0 - pd.Timedelta(hours=PAD_H), t1 + pd.Timedelta(hours=PAD_H)
    arch = f"data/raw/{c['event']}/{c['site']}.csv"
    live = f"data/live/{c['event']}/{c['nwsli']}.csv" if isinstance(c["nwsli"], str) else ""
    head = f"{c['label']}  {c['kind']}  {c['event']}  {c['site']} ({c['nwsli']})  gap {t0:%Y-%m-%d %H:%M} to {t1:%H:%M} UTC ({float(c['gap_h']):g} h)"
    print("\n" + head + f"\n    {c['note']}")
    if not os.path.exists(arch):
        print(f"    PROBLEM: missing {arch} (run from the project folder on your computer)")
        continue
    A = read_series(arch)
    a_in = A[(A.index > t0) & (A.index < t1)]
    a_before = A[A.index <= t0]
    print(f"    archive: {len(a_in)} readings inside the gap"
          + (f"; last before {a_before.index[-1]:%m-%d %H:%M} = {a_before.iloc[-1]:.2f} ft" if len(a_before) else ""))
    cmd = [sys.executable, "-I", "code/plot_gauge.py", "--archive", arch, "--out", f"{OUT}/{c['label']}.png",
           "--title", head, "--start", w0.strftime("%Y-%m-%dT%H:%MZ"), "--end", w1.strftime("%Y-%m-%dT%H:%MZ"),
           "--gap-min", "20", "--tz", "UTC", "--ymin", f"{max(0, float(A[(A.index >= w0) & (A.index <= w1)].min()) - 2):.2f}"]
    if live and os.path.exists(live):
        L = read_series(live)
        l_in = L[(L.index > t0) & (L.index < t1)]
        print(f"    live: {len(l_in)} readings inside the gap"
              + (f", {l_in.min():.2f} to {l_in.max():.2f} ft" if len(l_in) else ""))
        cmd += ["--live", live]
    else:
        print("    live: no saved live file")
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        print("    PLOT FAILED:", r.stderr.strip().splitlines()[-1:])
    rows.append(c)

pd.DataFrame(picked).to_csv("data/six_cases.csv", index=False)
print(f"\nwrote {OUT}/*.png and data/six_cases.csv")