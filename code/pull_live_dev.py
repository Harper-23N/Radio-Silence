"""RadioSilence: download the Iowa State live feed (IEM HADS) for the 7 DEVELOPMENT floods.

pull_live_batch1.py only selects test floods, so the dev live files were never saved.
This uses the same download code (gd_fetch.iem_hads, one stage column per station) and the same
file layout:  data/live/<event>/<nwsli>.csv  (time_utc, value_ft).

Run from the project folder:
    python code/pull_live_dev.py --dry-run     # list what it would download, no internet
    python code/pull_live_dev.py               # download (about 360 stations; roughly 15-30 min)
Stations come from data/census_live_dev.csv (nwsli column); windows from data/events.csv (dev rows).
Files already saved are skipped, so you can stop and rerun it safely.
"""
import argparse
import csv
import sys
from collections import Counter
from pathlib import Path
from time import sleep
from urllib.error import HTTPError
from http.client import HTTPException

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
sys.path.insert(0, str(CODE))
from gd_fetch import iem_hads  # noqa: E402
from pull_live_batch1 import (PAUSE_SECONDS, log_stage_cols, rate_limit_pause,  # noqa: E402
                              read_csv, save_csv, utc_bound)


def jobs(data):
    windows = {}
    for row in read_csv(data / "events.csv", ("event", "start", "end", "dev_or_test")):
        if row["dev_or_test"].strip() == "dev":
            windows[row["event"].strip()] = utc_bound(row["start"]), utc_bound(row["end"], end=True)
    todo = set()
    for row in read_csv(data / "census_live_dev.csv", ("event", "site", "nwsli")):
        event, station = row["event"].strip(), (row["nwsli"] or "").strip().upper()
        if station and event in windows:
            todo.add((event, station))
    return [(e, s, *windows[e]) for e, s in sorted(todo)]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dry-run", action="store_true", help="list files without contacting Iowa State")
    args = p.parse_args()
    work = jobs(DATA)
    print(f"{len(work)} development stations across {len({j[0] for j in work})} floods", flush=True)
    counts, pause = Counter(), 0
    for i, (event, station, start, end) in enumerate(work, 1):
        rel = Path("live") / event / f"{station}.csv"
        dest = DATA / rel
        prefix = f"[{i}/{len(work)}] {rel.as_posix()}"
        if args.dry_run:
            print(prefix)
            continue
        if dest.is_file() and dest.stat().st_size > 0:
            counts["existing"] += 1
            continue
        if pause:
            sleep(pause)
        pause = PAUSE_SECONDS
        try:
            info = {}
            rows = iem_hads(station, start.isoformat().replace("+00:00", "Z"),
                            end.isoformat().replace("+00:00", "Z"), info=info)
            if not rows:
                counts["no record"] += 1
                print(f"{prefix}: no live record", flush=True)
                continue
            pause = 0
            save_csv(dest, rows)
            flagged = log_stage_cols(DATA, event, station, info)
        except (OSError, ValueError, HTTPException) as exc:
            if isinstance(exc, HTTPError) and exc.code == 429:
                pause = rate_limit_pause(exc)
            counts["failed"] += 1
            print(f"{prefix}: failed ({exc})", file=sys.stderr, flush=True)
        else:
            counts["saved"] += 1
            print(f"{prefix}: saved" + ("   NOTE: more than one stage column" if flagged else ""), flush=True)
    if not args.dry_run:
        print(f"done: {counts['saved']} saved, {counts['existing']} already saved, "
              f"{counts['no record']} no live record, {counts['failed']} failed", flush=True)
    return int(counts["failed"] > 0)


if __name__ == "__main__":
    sys.exit(main())