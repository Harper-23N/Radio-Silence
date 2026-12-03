"""Hour 65 (AI-written, Claude, 3 Dec 2026): gauge metadata for the 7 development floods.

Run from the project folder, with USGS_API_KEY set:   python code/site_meta_dev.py
Writes data/site_meta_dev.csv. Does NOT touch data/site_meta.csv.
Uses the same threshold and prior-peak rules as site_meta.py (test floods).

Which stage series: test floods use series_kept from the census log. Development floods have no
census log, so:
  - gauges with more than one series: the series bbox_pull.py kept (data/raw/<event>/_pull_summary.json)
  - all others: the only series with gage-height readings in the census window (asked from USGS,
    the same source the census used). Answers are cached in data/raw/_hour38_cache/_dev_series_ids.json.
If neither gives exactly one series, the gauge gets a note and blank limits and prior record.
"""
import json
import os
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import site_meta as h
from gd_fetch import OGC, _get

OUT = h.DATA / "site_meta_dev.csv"
IDS = h.CACHE / "_dev_series_ids.json"


def multi_series_choice(event, site):
    """The series bbox_pull.py kept, for gauges that had more than one."""
    path = h.DATA / "raw" / event / "_pull_summary.json"
    if not path.exists():
        raise SystemExit(f"Missing {path}; run this on the computer that holds data/raw.")
    info = json.loads(path.read_text(encoding="utf-8")).get("multi_series_sites", {}).get(site)
    return info["chosen"] if info else None


def ids_in_window(site, start, end, headers, cache):
    """time_series_id values of the gage-height readings in the census window."""
    key = f"{site}|{start}|{end}"
    if key not in cache:
        q = {"monitoring_location_id": f"USGS-{site}", "parameter_code": "00065",
             "time": f"{start}/{end}", "f": "json", "limit": "10000"}
        url, ids = OGC + "?" + urlencode(q), set()
        while url:
            page = json.loads(_get(url, headers))
            ids |= {f["properties"].get("time_series_id") for f in page.get("features", [])}
            url = next((l["href"] for l in page.get("links", []) if l.get("rel") == "next"), None)
        cache[key] = sorted(i for i in ids if i)
        IDS.write_text(json.dumps(cache), encoding="utf-8")
    return cache[key]


def pick_series(payload, row, headers, cache, notes):
    chosen = multi_series_choice(row["event"], row["site"])
    if not chosen:
        ids = ids_in_window(row["site"], row["start_utc"], row["end_utc"], headers, cache)
        if len(ids) != 1:
            notes.add(f"stage series not identified ({len(ids)} series with readings)")
            return ""
        chosen = ids[0]
    if chosen not in payload["series"]:
        notes.add("stage series not identified (not in time-series metadata)")
        return ""
    return chosen


def main():
    key = os.environ.get("USGS_API_KEY")
    if not key:
        raise SystemExit("USGS_API_KEY is missing in this PowerShell session.")
    headers = {"X-Api-Key": key}
    h.CACHE.mkdir(parents=True, exist_ok=True)

    events = {r["event"]: r for r in h.read_csv(h.DATA / "events.csv") if r["dev_or_test"] == "dev"}
    pairs = [r for r in h.read_csv(h.DATA / "census_dev_merged.csv") if r["archive_status"] == "ok"]
    cache = json.loads(IDS.read_text(encoding="utf-8")) if IDS.exists() else {}

    rows = []
    for i, row in enumerate(pairs, 1):
        event, site = row["event"], row["site"]
        if i == 1 or i % 25 == 0:
            print(f"Gauge-event {i}/{len(pairs)}: {site}", flush=True)
        payload = h.site_data(site, headers)
        location = payload["location"]
        props = location.get("properties") or {}
        coords = (location.get("geometry") or {}).get("coordinates") or [None, None]
        cutoff = date.fromisoformat(events[event]["start"])
        start = datetime.combine(cutoff, time.min, timezone.utc)
        stop = datetime.combine(date.fromisoformat(events[event]["end"]) + timedelta(days=1),
                                time.min, timezone.utc)
        notes = set()
        if not location:
            notes.add("missing monitoring location")
        selected = pick_series(payload, row, headers, cache, notes)
        limits = h.thresholds(payload["series"].get(selected), start, stop, notes)
        peak = h.prior_peak(payload, selected, cutoff, notes) if selected else {}
        rows.append({"event": event, "site": site, "event_start": cutoff, "stage_series": selected,
                     "state": props.get("state_name"), "huc": props.get("hydrologic_unit_code"),
                     "latitude": coords[1], "longitude": coords[0],
                     "drainage_area_sqmi": props.get("drainage_area"), **limits, **peak,
                     "notes": " | ".join(sorted(notes))})

    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = h.csv.DictWriter(f, fieldnames=h.FIELDS)
        w.writeheader()
        w.writerows(rows)

    print(f"\nSaved {OUT}: {len(rows)} gauge-events")
    for col in ["drainage_area_sqmi", "prior_record_ft", "op_max_ft", "flood_stage_ft"]:
        n = sum(r.get(col) not in (None, "") for r in rows)
        print(f"  {col}: filled {n}/{len(rows)}")
    bad = [f"{r['event']} {r['site']}: {r['notes']}" for r in rows if "stage series not identified" in r["notes"]]
    print(f"  stage series not identified: {len(bad)}")
    for b in bad[:15]:
        print("    " + b)


if __name__ == "__main__":
    main()