"""RadioSilence Hour 92: choose virtual-gauge pairs (upstream gauge U -> downstream gauge D).

Run from the project folder:   python code/choose_pairs.py
Reads   data/travel_times.csv  (each gauge's nearest upstream neighbour with data, from Hour 83)
        data/features.csv      (fail, rise_ft per gauge-flood), data/events.csv (flood dates)
        data/raw/_hour38_cache/<site>.json  (USGS annual peaks, cached in Hour 38; fetched if missing and
                                             USGS_API_KEY is set)
Writes  data/pairs.csv  one row per pair x flood, with keep = True/False and the reason.

Rules (decided before any virtual-gauge result):
  1. U is D's nearest upstream neighbour (data/neighbours.csv via travel_times.csv), 0 < travel time <= 12 h.
  2. Blank-out rows (role = blankout): TEST floods where BOTH gauges stayed healthy (fail = 0) and both rose
     >= MIN_RISE_FT, so there is a real rising limb to hide and a trustworthy upstream signal.
  3. Real-failure row (role = real_failure): Kerrville -> Center Point, Guadalupe 4 Jul 2025 (Hour 102).
  4. Training floods = D's dated annual peaks after IV_START (start of USGS 15-min records for most gauges)
     and at least GAP_DAYS before the flood starts (no peeking). If U's peaks are cached, U must also have a
     peak in the same water year (it was operating). Keep the pair if >= MIN_TRAIN training floods.
Hour 93 pulls the 5 highest of these and drops pairs whose data turn out to be missing.
"""
import json
import os
from datetime import date
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
CACHE = DATA / "raw" / "_hour38_cache"

MAX_TRAVEL_H = 12.0
MIN_RISE_FT = 5.0           # a rising limb worth hiding; also needed to judge the 2-ft crest target
IV_START = date(2007, 10, 1)
GAP_DAYS = 3                # training flood (3 days around its peak) must end before the test flood starts
MIN_TRAIN = 3
REAL_FAILURE = ("08166250", "08166200", "texas")   # Center Point <- Kerrville


def peaks(site, headers):
    """Annual stage peaks for a site: list of (date, value_ft). None if not cached and cannot fetch."""
    path = CACHE / f"{site}.json"
    if not path.exists():
        if headers is None:
            return None
        import sys
        sys.path.insert(0, str(CODE))
        import site_meta  # noqa: E402  (Hour 38 helper; caches the answer)
        CACHE.mkdir(parents=True, exist_ok=True)
        site_meta.site_data(site, headers)
    out = {}
    for p in json.loads(path.read_text(encoding="utf-8")).get("peaks", []):
        try:
            d = date(int(p["year"]), int(p["month"]), int(p["day"]))
            v = float(p["value"])
        except (KeyError, TypeError, ValueError):
            continue                                   # undated or missing value: cannot pull 3 days around it
        out[d] = max(v, out.get(d, v))
    return sorted(out.items())


def water_year(d):
    return d.year + (d.month >= 10)


def main():
    key = os.environ.get("USGS_API_KEY")
    headers = {"X-Api-Key": key} if key else None
    tt = pd.read_csv(DATA / "travel_times.csv", dtype={"site": str, "upstream": str})
    tt = tt[(tt.travel_h > 0) & (tt.travel_h <= MAX_TRAVEL_H)]
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    ev = pd.read_csv(DATA / "events.csv").set_index("event")

    up = f[["event", "site", "fail", "rise_ft"]].rename(columns={"site": "upstream", "fail": "u_fail",
                                                                 "rise_ft": "u_rise_ft"})
    d = f[["event", "site", "dev_test", "fail", "rise_ft"]].merge(
        tt[["site", "upstream", "distance_km", "travel_h", "source"]], on="site").merge(up, on=["event", "upstream"])
    blank = d[(d.dev_test == "test") & (d.fail == 0) & (d.u_fail == 0)
              & (d.rise_ft >= MIN_RISE_FT) & (d.u_rise_ft >= MIN_RISE_FT)].assign(role="blankout")
    real = d[(d.site == REAL_FAILURE[0]) & (d.upstream == REAL_FAILURE[1]) & (d.event == REAL_FAILURE[2])]
    rows = pd.concat([blank, real.assign(role="real_failure")], ignore_index=True)
    if real.empty:
        print("WARNING: Kerrville -> Center Point not found in travel_times.csv / features.csv")

    cache, out = {}, []
    sites = sorted(set(rows.site) | set(rows.upstream))
    print(f"{len(rows)} candidate pair-floods, {len(sites)} gauges: reading annual peaks ...", flush=True)
    for i, s in enumerate(sites, 1):
        cache[s] = peaks(s, headers)
        if i % 100 == 0:
            print(f"  {i}/{len(sites)}", flush=True)

    for r in rows.itertuples():
        start = date.fromisoformat(ev.loc[r.event, "start"])
        dp, upk = cache[r.site], cache[r.upstream]
        reason, train = "", []
        if dp is None:
            reason = "no peak data for downstream gauge"
        else:
            train = [(t, v) for t, v in dp if IV_START <= t and (start - t).days >= GAP_DAYS]
            if upk is not None:
                u_years = {water_year(t) for t, _ in upk}
                train = [(t, v) for t, v in train if water_year(t) in u_years]
            if len(train) < MIN_TRAIN:
                reason = f"only {len(train)} training floods before this flood"
        top = sorted(train, key=lambda x: -x[1])[:5]
        out.append({"pair_id": f"{r.upstream}_{r.site}", "upstream": r.upstream, "downstream": r.site,
                    "event": r.event, "role": r.role, "event_start": start.isoformat(),
                    "distance_km": r.distance_km, "travel_h": r.travel_h, "travel_source": r.source,
                    "u_rise_ft": r.u_rise_ft, "d_rise_ft": r.rise_ft, "u_peaks_checked": upk is not None,
                    "n_train_floods": len(train),
                    "top5_train_peaks": "; ".join(f"{t.isoformat()} ({v:.2f} ft)" for t, v in sorted(top)),
                    "keep": reason == "", "drop_reason": reason})

    p = pd.DataFrame(out).sort_values(["role", "event", "pair_id"])
    p.to_csv(DATA / "pairs.csv", index=False)
    k = p[p.keep]
    print(f"\nkept {len(k)} of {len(p)} pair-floods: {k.pair_id.nunique()} pairs on {k.event.nunique()} floods")
    print(f"dropped: {p[~p.keep].drop_reason.str.replace(r'only \d+', 'too few', regex=True).value_counts().to_dict()}")
    print(f"upstream peaks not cached (U operating not checked): {int((~k.u_peaks_checked).sum())} kept rows")
    print("\nkept pair-floods by flood:")
    print(k[k.role == "blankout"].event.value_counts().to_string())
    for pid in ("08166200_08166250", "08166250_08167000"):
        x = p[p.pair_id == pid]
        for r in x.itertuples():
            print(f"\n{pid} ({r.event}, {r.role}): travel {r.travel_h} h, {r.n_train_floods} training floods, "
                  f"keep={r.keep} {r.drop_reason}\n   top 5: {r.top5_train_peaks}")
    print("\nwrote data/pairs.csv")


if __name__ == "__main__":
    main()