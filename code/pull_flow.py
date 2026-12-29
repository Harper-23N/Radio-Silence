"""Unit flow, step 1: download peak flow (USGS 00060) for every gauge-flood in data/features.csv.

Run from the project folder (needs USGS_API_KEY). Safe to stop and re-run: finished pieces are kept.
    python code/pull_flow.py --test     4 Texas gauges only (development flood): checks the service, saves nothing
    python code/pull_flow.py --peaks    annual peaks for every gauge        -> data/flow_annual_peaks.csv
    python code/pull_flow.py --flow     highest 15-minute flow per flood    -> data/flow_15min_max.csv

It never reads the "fail" column, so nothing here can be tuned to the result.
Windows are the census ones: start 00:00 UTC to the day after the end date, 00:00 UTC.
Raw replies are not kept, only each series' highest flow, its time and flag, how complete the record is, and
its gaps. "weak" = 1 when the record goes silent right before or after its highest flow, for longer than
max(60 min, 3.5 x the usual interval), so the real crest was probably missed. A crest USGS inserted later
(flag DAYUNKNOWN) is never weak. The same rule is used for every gauge.
"""
import argparse
import csv
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from gd_fetch import OGC, _get  # noqa: E402  (retries on rate limits and network drops)

DATA = CODE.parent / "data"
CACHE = DATA / "raw_q"
BASE = OGC.rsplit("/continuous/", 1)[0]
LIMIT = 50000                       # most rows USGS allows per page
SITES = 50                          # gauges per request
TEST = ["08165500", "08166200", "08166250", "08167000"]      # Hunt, Kerrville, Center Point, Comfort
PEAK_COLS = ["site", "time_series_id", "year", "month", "day", "water_year", "value", "unit", "qualifier"]
FLOW_COLS = ["event", "site", "time_series_id", "max_cfs", "max_time_utc", "max_code", "n_readings", "first_utc",
             "last_utc", "longest_gap_h", "gap_start_utc", "gap_end_utc", "unit", "usual_min", "gap_before_max_h",
             "gap_after_max_h", "weak"]


def read(name):
    with open(DATA / name, encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def items(collection, **params):
    """Every feature's properties, following 'next' links. Stops if pages repeat or rows go missing."""
    key = os.environ.get("USGS_API_KEY")
    if not key:
        sys.exit("USGS_API_KEY is not set in this window")
    q = {"f": "json", "limit": LIMIT, "skipGeometry": "true", **params}
    url, seen, total, n = f"{BASE}/{collection}/items?{urllib.parse.urlencode(q)}", set(), None, 0
    while url:
        if url in seen:
            raise RuntimeError("USGS repeated a page")
        seen.add(url)
        j = json.loads(_get(url, {"X-Api-Key": key}))
        total = j.get("numberMatched", total)
        for f in j.get("features", []):
            n += 1
            yield f["properties"]
        url = next((x["href"] for x in j.get("links", []) if x.get("rel") == "next"), None)
        time.sleep(0.5)
    if isinstance(total, int) and total != n:
        raise RuntimeError(f"expected {total} rows, got {n}")


def ids(sites):
    return ",".join(f"USGS-{s}" for s in sites)


def text(q):
    return "+".join(map(str, q)) if isinstance(q, list) else str(q or "")


def when(t):
    return datetime.fromisoformat(str(t).replace("Z", "+00:00")).astimezone(timezone.utc)


def peak_rows(sites):
    want, out = set(sites), []
    for p in items("peaks", monitoring_location_id=ids(sites), parameter_code="00060"):
        s = p["monitoring_location_id"].replace("USGS-", "")
        if s not in want:
            raise RuntimeError(f"USGS returned a gauge that was not asked for: {s}")
        y, m = p.get("year"), p.get("month")
        wy = int(y) + (int(m) >= 10) if y and m else y
        out.append([s, p.get("time_series_id"), y, m, p.get("day"), wy, p.get("value"), p.get("unit_of_measure"),
                    text(p.get("qualifier"))])
    return out


def flow_rows(event, sites, a, b):
    """One row per gauge and flow series: the highest value and how complete the record is."""
    want, got = set(sites), {}
    for p in items("continuous", monitoring_location_id=ids(sites), parameter_code="00060", time=f"{a}/{b}"):
        s = p["monitoring_location_id"].replace("USGS-", "")
        if s not in want:
            raise RuntimeError(f"USGS returned a gauge that was not asked for: {s}")
        if p.get("value") in (None, ""):
            continue
        code = (p.get("approval_status") or "") + ("|" + text(p["qualifier"]) if p.get("qualifier") else "")
        got.setdefault((s, p.get("time_series_id")), []).append((when(p["time"]), float(p["value"]), code, p.get("unit_of_measure")))
    start, end, out = when(a), when(b), []
    for (s, ts), r in sorted(got.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
        r.sort(key=lambda x: x[0])
        k = max(range(len(r)), key=lambda i: r[i][1])
        top, edge = r[k], [start] + [x[0] for x in r] + [end]
        usual = median((r[i + 1][0] - r[i][0]).total_seconds() / 60 for i in range(len(r) - 1)) if len(r) > 1 else 0
        before, after = ((edge[k + 1 + i] - edge[k + i]).total_seconds() / 3600 for i in (0, 1))
        weak = int(max(before, after) > max(1, 3.5 * usual / 60) and "DAYUNKNOWN" not in top[2])
        g = max(range(len(edge) - 1), key=lambda i: edge[i + 1] - edge[i])
        iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
        out.append([event, s, ts, top[1], iso(top[0]), top[2], len(r), iso(r[0][0]), iso(r[-1][0]),
                    round((edge[g + 1] - edge[g]).total_seconds() / 3600, 2), iso(edge[g]), iso(edge[g + 1]), top[3],
                    round(usual, 1), round(before, 2), round(after, 2), weak])
    return out


def cached(name, make):
    """Keep each finished piece, so a crash or a closed laptop only loses the piece in progress."""
    p = CACHE / name
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8"))["rows"], True
    rows = make()
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps({"pulled_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"), "rows": rows}), encoding="utf-8")
    tmp.replace(p)
    return rows, False


def write(name, cols, rows):
    with open(DATA / name, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(cols)
        w.writerows(rows)
    print(f"wrote data/{name}: {len(rows):,} rows, {len({r[cols.index('site')] for r in rows}):,} gauges")


def window(e):
    end = datetime.strptime(e["end"], "%Y-%m-%d") + timedelta(days=1)
    return f"{e['start']}T00:00:00Z", f"{end:%Y-%m-%d}T00:00:00Z"


def run(jobs, label):
    rows, t0 = [], time.time()
    for i, (name, make) in enumerate(jobs, 1):
        r, old = cached(name, make)
        rows += r
        print(f"  {label} {i}/{len(jobs)}: {len(r):,} rows{' (already done)' if old else ''}  [{(time.time() - t0) / 60:.1f} min]", flush=True)
    return rows


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    for x in ("test", "peaks", "flow"):
        g.add_argument("--" + x, action="store_true")
    a = ap.parse_args()
    events = {e["event"]: e for e in read("events.csv")}

    if a.test:
        s, e = window(events["texas"])
        pk = peak_rows(TEST)
        print(f"annual peaks: {len(pk)} rows, units {sorted({str(r[7]) for r in pk})}")
        for site in TEST:
            r = [x for x in pk if x[0] == site]
            for x in sorted(r, key=lambda x: (int(x[5] or 0), int(x[3] or 0)))[-2:]:
                print(f"  {site}  {x[2]}-{x[3]}-{x[4]}  {x[6]} {x[7]}  flags: {x[8] or 'none'}")
            print(f"  {site}  {len({x[5] for x in r})} water years, {len(r)} rows")
        fl = flow_rows("texas", TEST, s, e)
        print(f"15-minute flow {s} to {e}: {len(fl)} series")
        for x in fl:
            print(f"  {x[1]}  max {x[3]:,.0f} {x[12]} at {x[4]} ({x[5]}), {x[6]} readings, silent {x[14]} h before / "
                  f"{x[15]} h after the highest flow -> {'WEAK' if x[16] else 'ok'}")
        return

    CACHE.mkdir(parents=True, exist_ok=True)
    pairs = sorted({(r["event"], r["site"]) for r in read("features.csv")})
    if a.peaks:
        sites = sorted({s for _, s in pairs})
        jobs = [(f"peaks_{i // SITES:03d}.json", lambda c=sites[i:i + SITES]: peak_rows(c)) for i in range(0, len(sites), SITES)]
        write("flow_annual_peaks.csv", PEAK_COLS, run(jobs, "peaks"))
    else:
        jobs = []
        for ev in sorted({e for e, _ in pairs}):
            s, e = window(events[ev])
            sites = [x for k, x in pairs if k == ev]
            jobs += [(f"flow_{ev}_{i // SITES:03d}.json", lambda ev=ev, c=sites[i:i + SITES], s=s, e=e: flow_rows(ev, c, s, e))
                     for i in range(0, len(sites), SITES)]
        write("flow_15min_max.csv", FLOW_COLS, run(jobs, "flow"))


if __name__ == "__main__":
    main()