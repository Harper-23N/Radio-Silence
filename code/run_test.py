"""RadioSilence Hour 101: run the LOCKED detector and the three baselines on the TEST floods, once.

This is the H3 result. It is run ONE time. It writes the alarms and stops: no scores are printed, so you
commit the output before seeing any summary number (Hour 102 scores it with code/score_test.py).

Practice run on a DEVELOPMENT flood first (same code path, touches no test data):
    python code/run_test.py --dry-run texas
The real run (about 1-3 h on a laptop; leave it plugged in):
    python code/run_test.py --run-once

Methods (exactly as on development floods, Hour 86; paper/test_analysis_plan.md):
  DETECTOR      gd_detect.ACTIVE_RULES (SILENT, FROZEN, IMPLAUSIBLE) with the locked thresholds, via
                replay.replay_gauge: every 15 min, only readings available at that moment
  PLAIN_FLAG    any live-feed gap of 1 h or more (fires 60 min after the last reading)
  RANGE_CHECK   a reading below the USGS operational minimum (or -0.5 ft) or above the prior record stage
                (or the operational maximum)
  SILENCE_ONLY  the detector's SILENT alarms alone
Event window = the window the live census used to label failures (run_live_census.py): events.csv start
00:00 UTC to end + 1 day, for every gauge-flood with an archive file. Saved to results/test_windows.csv so
Hour 102 scores with exactly the same windows.
Safety checks before anything runs:
  * thresholds.json must say locked and match gd_detect.py exactly (replay.check_locked)
  * results/test_alarms.csv must not exist (one run only)
  * the git commit and a hash of thresholds.json are saved in results/test_run_info.json
Writes  results/test_alarms.csv     method, event, site, nwsli, rule, episode, new_episode, fired_at_utc,
                                    silence_start_utc (last live reading before a silence alarm), detail
        results/test_run_info.json  when, git commit, thresholds hash, gauge-floods replayed / skipped
"""
import argparse
import hashlib
import json
import multiprocessing as mp
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import baselines  # noqa: E402
import gd_detect as gd  # noqa: E402
import replay  # noqa: E402

ROOT = CODE.parent
DATA = ROOT / "data"
RESULTS = ROOT / "results"
COLS = ["method", "event", "site", "nwsli", "rule", "episode", "new_episode", "fired_at_utc",
        "silence_start_utc", "detail"]
_CTX = None


def flood_window(ev, events):
    """(start, end) = the window the live census classified with (run_live_census.py): event start 00:00 UTC
    to event end + 1 day, from data/events.csv. The live feed was pulled for the same dates
    (pull_live_batch1.py), so the replay never runs past the end of the live data. Same window for every
    gauge of a flood; NOT the span of the readings, which would end a dark gauge's window at its last reading."""
    e = events.loc[ev]
    return (pd.Timestamp(e.start, tz="UTC"), pd.Timestamp(e.end, tz="UTC") + pd.Timedelta(days=1),
            "events.csv start to end + 1 day (live census window)")


def windows(floods, fi):
    """{(event, site): (start, end)} for gauge-floods with an archive file (the census set)."""
    events = pd.read_csv(DATA / "events.csv").set_index("event")
    fw = {ev: flood_window(ev, events) for ev in floods}
    for ev, (a, b, src) in sorted(fw.items()):
        print(f"  window {ev}: {a:%Y-%m-%d %H:%M} to {b:%Y-%m-%d %H:%M} UTC ({src})", flush=True)
    out = {}
    for ev, site in fi.index:
        if ev in floods and (DATA / "raw" / ev / f"{site}.csv").is_file():
            out[(ev, site)] = fw[ev][:2]
    return out


def _init(floods, win):
    global _CTX
    _CTX = replay.build_context(floods)
    w = pd.DataFrame([{"event": e, "site": s, "start_utc": a, "end_utc": b} for (e, s), (a, b) in win.items()])
    _CTX["win"] = w.set_index(["event", "site"])


def last_before(s, t):
    x = s[s.index <= t]
    return x.index[-1] if len(x) else pd.NaT


def _one(job):
    """All four methods for one gauge-flood. Returns (rows, status)."""
    ev, site, meta = job
    ctx = _CTX
    if (ev, site) not in ctx["win"].index:
        return [], "no archive window"
    s = replay.series(ctx, ev, site)
    if s is None or len(s) < 10:
        return [], "no live data"
    out = []
    for a in replay.replay_gauge(ctx, ev, site, rules=gd.ACTIVE_RULES):
        fired = pd.Timestamp(a["fired_at_utc"])
        sil = last_before(s, fired) if a["rule"] == "SILENT" else pd.NaT
        out.append({"method": "DETECTOR", **{k: a[k] for k in ("event", "site", "nwsli", "rule", "episode",
                                                                 "new_episode", "detail")},
                    "fired_at_utc": fired, "silence_start_utc": sil})
        if a["rule"] == "SILENT":
            out.append({**out[-1], "method": "SILENCE_ONLY"})
    w = ctx["win"].loc[(ev, site)]
    start, end = pd.Timestamp(w.start_utc), pd.Timestamp(w.end_utc)
    raw = []
    for fire, until in baselines.plain_flag(s, start, end):
        raw.append((ev, site, "PLAIN_FLAG", fire, until))
    low, high = meta
    for fire, until in baselines.range_check(s, low, high, start, end):
        raw.append((ev, site, "RANGE_CHECK", fire, until))
    if raw:
        e = baselines.episodes_from(raw)
        nwsli = replay.nwsli(ctx, ev, site)
        for r in e.itertuples():
            sil = r.fired_at_utc - pd.Timedelta(minutes=baselines.GAP_MIN) if r.rule == "PLAIN_FLAG" else pd.NaT
            out.append({"method": r.rule, "event": ev, "site": site, "nwsli": nwsli, "rule": r.rule,
                        "episode": r.episode, "new_episode": r.new_episode, "fired_at_utc": r.fired_at_utc,
                        "silence_start_utc": sil, "detail": ""})
    return out, "ok"


def git(*args):
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception as e:                                 # git missing: record why
        return f"unavailable ({e!r})"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run-once", action="store_true", help="the real, one-time test-flood run")
    g.add_argument("--dry-run", nargs="+", metavar="DEV_FLOOD", help="practice on development floods")
    a = ap.parse_args()

    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    split = dict(zip(f.event, f.dev_test))
    if a.run_once:
        problem = replay.check_locked()
        if problem:
            sys.exit(f"STOP: {problem}")
        out_csv, out_info = RESULTS / "test_alarms.csv", RESULTS / "test_run_info.json"
        if out_csv.exists():
            sys.exit(f"STOP: {out_csv.relative_to(ROOT)} already exists. The test run happens once.")
        floods = sorted({e for e, d in split.items() if d == "test"})
        dirty = git("status", "--porcelain", "code", "data/thresholds.json")
        if dirty:
            sys.exit("STOP: commit your code first (uncommitted changes in code/ or thresholds.json):\n" + dirty)
    else:
        bad = [e for e in a.dry_run if split.get(e) != "dev"]
        if bad:
            sys.exit(f"--dry-run takes development floods only, not: {', '.join(bad)}")
        floods = a.dry_run
        out_csv, out_info = RESULTS / f"dryrun_{'_'.join(floods)}_alarms.csv", None
    RESULTS.mkdir(exist_ok=True)

    t0 = time.time()
    fi = f.set_index(["event", "site"])
    win = windows(set(floods), fi)
    pd.DataFrame([{"event": e, "site": s_, "start_utc": a_, "end_utc": b_} for (e, s_), (a_, b_) in win.items()]
                 ).to_csv(RESULTS / ("test_windows.csv" if a.run_once else f"dryrun_{'_'.join(floods)}_windows.csv"),
                          index=False)
    meta = pd.concat([pd.read_csv(DATA / n, dtype={"site": str}) for n in ("site_meta_dev.csv", "site_meta.csv")
                      if (DATA / n).is_file()]).drop_duplicates(["event", "site"]).set_index(["event", "site"])
    jobs = []
    for ev, site in fi.index:
        if ev not in floods:
            continue
        r = fi.loc[(ev, site)]
        m = meta.loc[(ev, site)] if (ev, site) in meta.index else None
        low = m.op_min_ft if m is not None and pd.notna(m.op_min_ft) else gd.NEG_FT
        high = r.prior_record_ft if pd.notna(r.prior_record_ft) else (r.op_max_ft if pd.notna(r.op_max_ft) else None)
        jobs.append((ev, site, (low, high)))
    print(f"{'TEST RUN' if a.run_once else 'dry run'}: {len(floods)} floods, {len(jobs)} gauge-floods, "
          f"{len(win)} with an archive window  [{time.time() - t0:.0f} s]", flush=True)

    rows, status = [], {}
    with mp.Pool(processes=max(1, (os.cpu_count() or 2) - 1), initializer=_init, initargs=(floods, win)) as pool:
        for i, (part, st) in enumerate(pool.imap_unordered(_one, jobs, chunksize=4), 1):
            rows.extend(part)
            status[st] = status.get(st, 0) + 1
            if i % 250 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)} gauge-floods  [{(time.time() - t0) / 60:.0f} min]", flush=True)

    d = pd.DataFrame(rows, columns=COLS).sort_values(["method", "event", "site", "fired_at_utc"])
    d.to_csv(out_csv, index=False)
    print(f"\nwrote {out_csv.relative_to(ROOT)} ({len(d)} rows); gauge-floods: {status}")
    if out_info:
        info = {"run_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "git_commit": git("rev-parse", "HEAD"), "git_tag_thresholds_locked": git("rev-parse", "thresholds-locked"),
                "thresholds_json_sha256": hashlib.sha256((DATA / "thresholds.json").read_bytes()).hexdigest(),
                "active_rules": list(gd.ACTIVE_RULES), "floods": floods, "gauge_floods": len(jobs),
                "status": status, "minutes": round((time.time() - t0) / 60, 1)}
        out_info.write_text(json.dumps(info, indent=1), encoding="utf-8")
        print(f"wrote {out_info.relative_to(ROOT)}")
        print("\nNEXT: commit these two files NOW, before scoring (Hour 101 step 3):")
        print("  git add results/test_alarms.csv results/test_run_info.json results/test_windows.csv")
        print('  git commit -m "Hour 101: locked detector + baselines on test floods (one run, unscored)"')


if __name__ == "__main__":
    mp.freeze_support()
    main()