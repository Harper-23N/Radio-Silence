"""Download the river lines for the Guadalupe map from the USGS NLDI (the same service as nldi_neighbours.py).

Run from the project folder:   python code/get_river_lines.py      (needs internet, about a minute)
Writes  data/maps/guadalupe_lines.json: main river, all tributaries and Johnson Creek upstream of Comfort, plus gauges.
No USGS key is needed. Coordinates are rounded to 0.0001 degree (about 10 m) to keep the file small.
"""
import json
import math
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://api.water.usgs.gov/nldi/linked-data/nwissite/USGS-"
OUT = ROOT / "data" / "maps" / "guadalupe_lines.json"
GAUGES = {"08165300": "North Fork", "08165500": "Hunt", "08166000": "Johnson Creek", "08166200": "Kerrville",
          "08166250": "Center Point", "08167000": "Comfort"}
MAIN = ["08165500", "08166200", "08166250", "08167000"]


def get(url, tries=5):
    for i in range(1, tries + 1):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/json",
                                                       "User-Agent": "RadioSilence student project"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            if i == tries:
                sys.exit(f"FAILED: {url}\n  {e}\nNothing was saved. Try again in a few minutes.")
            wait = 60 if getattr(e, "code", None) == 429 else 5 * i
            print(f"    {e}; waiting {wait} s", flush=True)
            time.sleep(wait)


def lines(site, mode, km):
    print(f"  {site} {mode} ...", flush=True)
    fc = get(f"{BASE}{site}/navigation/{mode}/flowlines?distance={km}&f=json")
    out = []
    for f in fc.get("features", []):
        g = f.get("geometry") or {}
        parts = [g["coordinates"]] if g.get("type") == "LineString" else g.get("coordinates", [])
        for p in parts:
            out.append({"id": str((f.get("properties") or {}).get("nhdplus_comid", "")),
                        "xy": [[round(c[0], 4), round(c[1], 4)] for c in p]})
    time.sleep(2)
    return out


def main():
    out = {"source": "USGS Network-Linked Data Index, NHDPlus flowlines", "retrieved": time.strftime("%Y-%m-%d")}
    out["main"] = lines("08167000", "UM", 120)
    out["tributaries"] = lines("08167000", "UT", 120)
    out["johnson"] = lines("08166000", "UM", 80)
    out["gauges"] = {}
    for s, name in GAUGES.items():
        fc = get(f"{BASE}{s}?f=json")
        fs = fc.get("features") or ([fc] if fc.get("geometry") else [])
        if not fs:
            sys.exit(f"FAILED: no location returned for {s}. Nothing was saved.")
        out["gauges"][s] = {"name": name, "xy": fs[0]["geometry"]["coordinates"][:2]}
        time.sleep(1)
    for k in ("main", "tributaries", "johnson"):
        if not out[k]:
            sys.exit(f"FAILED: no lines returned for {k}. Nothing was saved.")
    print("distance from each gauge to the main river line (should be well under 0.5 km):")
    pts = [c for l in out["main"] for c in l["xy"]]
    for s in MAIN:
        x, y = out["gauges"][s]["xy"]
        d = min(math.hypot((x - a) * 96.4, (y - b) * 110.9) for a, b in pts)
        print(f"  {GAUGES[s]:13s} {d:.2f} km" + ("" if d < 0.5 else "   <-- CHECK"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out['main'])} main, {len(out['tributaries'])} tributary, {len(out['johnson'])} Johnson Creek lines")
    print(f"wrote data/maps/guadalupe_lines.json ({OUT.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
