"""RadioSilence Hour 82: find each gauge's upstream and downstream neighbours with the USGS NLDI.

Run from the project folder:
    python code/nldi_neighbours.py --dev     # development-flood gauges only (387 gauges, about 20 min)
    python code/nldi_neighbours.py           # all gauges in features.csv (4,215, about 3.5 h; resumable)
    python code/nldi_neighbours.py --check   # no internet: just print the Guadalupe check from the cache
    python code/nldi_neighbours.py --fast    # all gauges, but far fewer requests (see below)

--fast (added 5 Dec 2026 after long HTTP 429 waits): about 1 request per gauge instead of 3.
  - Gauge coordinates come from data/site_meta.csv / site_meta_dev.csv instead of an NLDI request.
  - Only upstream (UM) is requested. Downstream neighbours among my gauges are found by reversing the
    upstream lists (if A lists B upstream, B has A downstream). Downstream replies already cached are used.
  - Only gauges with a live-feed file in data/live/ are requested (the detector cannot run on the others).

For each gauge it asks the Network-Linked Data Index (NLDI) for NWIS sites within 100 km along the river:
    https://api.water.usgs.gov/nldi/linked-data/nwissite/USGS-<site>/navigation/UM/nwissite?distance=100  (upstream mainstem)
    .../navigation/DM/nwissite?distance=100                                                               (downstream mainstem)
plus the gauge itself (for its coordinates). Every reply is cached in data/nldi_cache/ (one JSON file per
request), so a stopped run picks up where it left off and reruns cost nothing.

Writes data/neighbours.csv: site, neighbour, neighbour_name, direction (upstream/downstream),
    distance_km (STRAIGHT-LINE between the two gauges; the NLDI does not return river distance),
    rank (1 = nearest in that direction), in_census (neighbour is one of my gauges, so I have its data).
Mainstem only (UM/DM): tributary gauges are not neighbours.
"""
import argparse
import json
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
CACHE = DATA / "nldi_cache"
BASE = "https://api.water.usgs.gov/nldi/linked-data/nwissite/USGS-{site}"
DISTANCE_KM = 100
PAUSE_S = 2.0            # between new requests (raised after HTTP 429 on 5 Dec 2026)
MAX_TRIES = 6
GUADALUPE = [("08165500", "Hunt"), ("08166140", "Kerrville abv Bear Ck"), ("08166200", "Kerrville"),
             ("08166250", "Center Point"), ("08167000", "Comfort")]


def fetch(site, mode, cached_only=False):
    """mode 'self', 'UM' or 'DM'. Returns the GeoJSON dict (cached), or None if cached_only and not cached."""
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / f"{site}_{mode}.json"
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    if cached_only:
        return None
    url = BASE.format(site=site) + ("?f=json" if mode == "self" else
                                    f"/navigation/{mode}/nwissite?distance={DISTANCE_KM}&f=json")
    req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "RadioSilence student project"})
    for attempt in range(1, MAX_TRIES + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read().decode("utf-8"))
            break
        except urllib.error.HTTPError as e:
            if e.code == 404:                      # site not indexed in the NLDI: remember that
                data = {"type": "FeatureCollection", "features": [], "not_found": True}
                break
            if attempt == MAX_TRIES:
                raise
            wait = 5 * attempt
            if e.code == 429:                      # too many requests: wait as long as the server asks, or longer
                ra = e.headers.get("Retry-After", "") if e.headers else ""
                wait = max(int(ra) if ra.isdecimal() else 0, 60 * attempt)
                print(f"    rate limited (HTTP 429); waiting {wait} s (try {attempt}/{MAX_TRIES})", flush=True)
            time.sleep(wait)
        except (urllib.error.URLError, TimeoutError):
            if attempt == MAX_TRIES:
                raise
            time.sleep(5 * attempt)
    path.write_text(json.dumps(data), encoding="utf-8")
    time.sleep(PAUSE_S)
    return data


def points(fc):
    """{site_number: (lon, lat, name)} from a GeoJSON FeatureCollection."""
    out = {}
    for f in (fc or {}).get("features", []):
        ident = str(f.get("properties", {}).get("identifier", ""))
        geom = f.get("geometry") or {}
        if not ident.startswith("USGS-") or geom.get("type") != "Point":
            continue
        lon, lat = geom["coordinates"][:2]
        out[ident[5:]] = (float(lon), float(lat), f["properties"].get("name", ""))
    return out


def km(a, b):
    """Straight-line (great-circle) distance in km between (lon, lat) points."""
    lon1, lat1, lon2, lat2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * math.asin(math.sqrt(h))


def local_coords():
    """{site: (lon, lat, '')} from site_meta files (no NLDI request needed)."""
    out = {}
    for name in ("site_meta.csv", "site_meta_dev.csv"):
        p = DATA / name
        if p.is_file():
            m = pd.read_csv(p, dtype={"site": str}).dropna(subset=["latitude", "longitude"])
            for site, lat, lon in zip(m.site, m.latitude, m.longitude):
                out[site] = (float(lon), float(lat), "")
    return out


def build(sites, census, offline=False, fast=False):
    rows, missing, failed = [], [], []
    coords = local_coords() if fast else {}
    for i, site in enumerate(sites, 1):
        if offline and not (fast and site in coords) and not (CACHE / f"{site}_self.json").is_file():
            continue
        try:
            me = coords.get(site) if fast else None
            if me is None:
                me = points(fetch(site, "self", cached_only=offline)).get(site)
            replies = {}
            if me is not None:
                for mode in ("UM", "DM"):
                    only_cache = offline or (fast and mode == "DM")
                    r = fetch(site, mode, cached_only=only_cache)
                    if r is not None:
                        replies[mode] = r
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            failed.append(site)
            print(f"  {site}: failed after {MAX_TRIES} tries ({e}); rerun later to fill it in", flush=True)
            continue
        if me is None:
            missing.append(site)
            continue
        for mode, direction in (("UM", "upstream"), ("DM", "downstream")):
            if mode not in replies:
                continue
            found = [(n, p) for n, p in points(replies[mode]).items() if n != site]
            found.sort(key=lambda x: km(me, x[1]))
            for rank, (n, p) in enumerate(found, 1):
                rows.append({"site": site, "neighbour": n, "neighbour_name": p[2], "direction": direction,
                             "distance_km": round(km(me, p), 2), "rank": rank, "in_census": n in census})
        if not offline and i % 25 == 0:
            print(f"  {i}/{len(sites)} gauges done", flush=True)
    if failed:
        print(f"{len(failed)} gauges failed (server busy); rerun the same command to fill them in", flush=True)
    d = pd.DataFrame(rows, columns=["site", "neighbour", "neighbour_name", "direction", "distance_km",
                                    "rank", "in_census"])
    if fast and len(d):
        d = add_reversed_downstream(d)
    return d, missing


def add_reversed_downstream(d):
    """Add downstream rows among my gauges by reversing upstream rows, where no DM reply gave them."""
    up = d[(d.direction == "upstream") & d.in_census]
    rev = pd.DataFrame({"site": up.neighbour, "neighbour": up.site, "neighbour_name": "", "direction": "downstream",
                        "distance_km": up.distance_km, "rank": 0, "in_census": True})
    have = set(zip(d[d.direction == "downstream"].site, d[d.direction == "downstream"].neighbour))
    rev = rev[[(a, b) not in have for a, b in zip(rev.site, rev.neighbour)]]
    d = pd.concat([d, rev], ignore_index=True).sort_values(["site", "direction", "distance_km"])
    d["rank"] = d.groupby(["site", "direction"]).cumcount() + 1
    return d.reset_index(drop=True)


def guadalupe_check(d):
    print("\nGuadalupe check (expected order: Hunt -> Kerrville abv Bear Ck -> Kerrville -> Center Point -> Comfort)")
    names = dict(GUADALUPE)
    for site, name in GUADALUPE:
        x = d[(d.site == site) & d.neighbour.isin(names)]
        up = ", ".join(f"{names[n]} ({k:.0f} km)" for n, k in x[x.direction == "upstream"][["neighbour", "distance_km"]].values)
        dn = ", ".join(f"{names[n]} ({k:.0f} km)" for n, k in x[x.direction == "downstream"][["neighbour", "distance_km"]].values)
        print(f"  {name:22s} upstream: {up or '-'}\n  {'':22s} downstream: {dn or '-'}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dev", action="store_true", help="development-flood gauges only")
    p.add_argument("--check", action="store_true", help="no internet: build from the cache and print the check")
    p.add_argument("--fast", action="store_true", help="1 request per gauge: local coordinates, upstream only, "
                                                        "only gauges with a live file")
    a = p.parse_args()
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    census = set(f.site)
    sites = sorted(set(f[f.dev_test == "dev"].site) if a.dev else census)
    if a.fast:
        ids = {}
        for name in ("census_nwsli.csv", "census_live_dev.csv"):
            if (DATA / name).is_file():
                m = pd.read_csv(DATA / name, dtype=str)
                ids.update({s_: n for s_, n in zip(m.site, m.nwsli) if isinstance(n, str) and n.strip()})
        live = {s_ for e, s_ in zip(f.event, f.site)
                if s_ in ids and (DATA / "live" / e / f"{ids[s_].strip().upper()}.csv").is_file()}
        print(f"--fast: {len(live & set(sites))} of {len(sites)} gauges have a live file; only those are requested",
              flush=True)
        sites = sorted(live & set(sites))
    if not a.check:
        per = 1 if a.fast else 3
        print(f"{len(sites)} gauges; cached replies are reused; about {per * PAUSE_S:.0f} s per new gauge", flush=True)
    d, missing = build(sites, census, offline=a.check, fast=a.fast)
    d.to_csv(DATA / "neighbours.csv", index=False)
    print(f"\nwrote data/neighbours.csv: {len(d)} rows, {d.site.nunique()} gauges with at least one neighbour")
    if missing:
        print(f"{len(missing)} gauges not found in the NLDI (no neighbours): {', '.join(missing[:10])}"
              + (" ..." if len(missing) > 10 else ""))
    near = d[d["rank"] == 1]
    print(f"nearest upstream neighbour found for {int((near.direction == 'upstream').sum())} gauges, "
          f"downstream for {int((near.direction == 'downstream').sum())}")
    guadalupe_check(d)


if __name__ == "__main__":
    sys.exit(main())