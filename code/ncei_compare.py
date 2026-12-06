"""RadioSilence Hour 105 step 4: compare Iowa State's live feed with a second copy (NOAA NCEI HADS archive).

Run from the project folder:   python code/ncei_compare.py
Reads   data/ncei_hads/HADS-Data-6328_<year>-<day of year>.dat.gz   (downloaded by hand from
            https://www.ncei.noaa.gov/data/nws-hydrometeorological-automated-data-system/archive/<year>/)
        data/source_check_silences.csv   (which live-feed silences were flagged network-wide)
        data/live/<event>/<nwsli>.csv    (Iowa State's copy)
Writes  data/ncei_compare.csv            one row per Iowa State silence covered by the NCEI files

NCEI files are raw SHEF messages, e.g.
    .E PINN4 20210826 DH0030/HGIRG/DIN15/20.08/20.07/20.07/20.07
  = gage height (HG..) at PINN4 starting 26 Aug 2021 00:30 UTC, one value every 15 min (DIN15).
    .A BRCQ1 20210825 DH2300/HGIRG 5.82    = one value.
For every Iowa State silence in the NCEI time range this asks: does NCEI have gage-height readings
INSIDE the silence (more than 5 min after it started and before it ended)?
  NCEI has readings  -> the gap was in Iowa State's copy, not at the gauge.
  NCEI silent too    -> the gauge, its radio/satellite link, or NWS itself sent nothing.
It also checks that NCEI and Iowa State agree where both have a reading (same feed, same values).
"""
import gzip
import re
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
MARGIN = pd.Timedelta(minutes=5)
LINE = re.compile(r"^\.(E|A)\s+(\w+)\s+(\d{8})\s+DH(\d{2})(\d{2})?(.*)$")


def parse(path, want):
    """{nwsli: {time: value}} of gage-height (HG*) readings in one NCEI file, for the wanted gauges."""
    out = {}
    with gzip.open(path, "rt", errors="replace") as f:
        for line in f:
            if not line.startswith((".E ", ".A ")):
                continue
            m = LINE.match(line.strip())
            if not m or m.group(2).upper() not in want:
                continue
            kind, sid, ymd, hh, mm, rest = m.groups()
            t0 = pd.Timestamp(f"{ymd} {hh}:{mm or '00'}", tz="UTC")
            parts = [p.strip() for p in rest.strip().lstrip("/").split("/") if p.strip()]
            if kind == "E":
                if len(parts) < 3 or not parts[0].upper().startswith("HG") or not parts[1].upper().startswith("DIN"):
                    continue
                step = pd.Timedelta(minutes=int(re.sub(r"\D", "", parts[1]) or 15))
                for k, v in enumerate(parts[2:]):
                    try:
                        out.setdefault(sid.upper(), {})[t0 + k * step] = float(v)
                    except ValueError:
                        pass                                    # M = missing
            else:
                for p in parts:                                 # .A ... /HGIRG 5.82 /VBIRG 13.4
                    bits = p.split()
                    if len(bits) == 2 and bits[0].upper().startswith("HG"):
                        try:
                            out.setdefault(sid.upper(), {})[t0] = float(bits[1])
                        except ValueError:
                            pass
    return out


def iowa(event, nwsli):
    p = DATA / "live" / event / f"{nwsli}.csv"
    if not p.is_file():
        return None
    d = pd.read_csv(p, usecols=["time_utc", "value_ft"], encoding="utf-8-sig")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values,
                  index=pd.to_datetime(d.time_utc, utc=True, errors="coerce"))
    return s[s.index.notna()].dropna().groupby(level=0).first()


def main():
    files = sorted((DATA / "ncei_hads").glob("HADS-Data-6328_*.dat.gz"))
    if not files:
        raise SystemExit("no files in data/ncei_hads/")
    s = pd.read_csv(DATA / "source_check_silences.csv", dtype={"site": str})
    s = s[(s.set == "test_census") & s.nwsli.notna()].copy()
    s["start"] = pd.to_datetime(s.silence_start_utc, utc=True, format="mixed")
    s["end"] = s.start + pd.to_timedelta(s.hours.astype(float), unit="h")
    years = {int(re.search(r"_(\d{4})-", f.name).group(1)) for f in files}
    s = s[s.start.dt.year.isin(years)]
    want = set(s.nwsli.str.upper())

    ncei, ranges = {}, []
    for f in files:
        print(f"reading {f.name} ...", flush=True)
        part = parse(f, want)
        times = [t for v in part.values() for t in v]
        if times:
            ranges.append((min(times), max(times)))
            print(f"   readings for {len(part)} of the {len(want)} gauges, {min(times):%d %b %H:%M} - "
                  f"{max(times):%d %b %H:%M} UTC", flush=True)
        for k, v in part.items():
            ncei.setdefault(k, {}).update(v)
    if not ranges:
        raise SystemExit("no gage-height readings for these gauges in the NCEI files")

    rows = []
    for r in s.itertuples():
        covered = any(a <= r.start - MARGIN and r.end + MARGIN <= b for a, b in ranges)
        if not covered:
            continue
        got = ncei.get(r.nwsli.upper(), {})
        n = pd.Series(list(got.values()), index=pd.DatetimeIndex(list(got.keys()), tz="UTC") if got
                      else pd.DatetimeIndex([], tz="UTC"), dtype=float).sort_index()   # empty stays a time index
        inside = n[(n.index > r.start + MARGIN) & (n.index < r.end - MARGIN)]
        ia = iowa(r.event, r.nwsli)
        both = n.index.intersection(ia.index) if ia is not None else []
        agree = float(np.mean(np.abs(n[both].values - ia[both].values) <= 0.01)) if len(both) else np.nan
        rows.append({"event": r.event, "site": r.site, "nwsli": r.nwsli, "network_wide": r.network_wide,
                     "archive_relation": r.archive_relation, "silence_start_utc": r.start, "hours": r.hours,
                     "ncei_readings_in_silence": len(inside), "ncei_readings_total": len(n),
                     "readings_in_both": len(both), "share_equal_within_0.01ft": round(agree, 3) if agree == agree else np.nan})
    d = pd.DataFrame(rows)
    d.to_csv(DATA / "ncei_compare.csv", index=False)
    if d.empty:
        raise SystemExit("no Iowa State silence falls inside the NCEI files' time range: download the days around it")
    d["ncei_had_data"] = d.ncei_readings_in_silence > 0
    print(f"\n{len(d)} Iowa State silences inside the NCEI time range")
    for flag, g in d.groupby("network_wide"):
        label = "flagged network-wide" if flag else "single-gauge (not flagged)"
        print(f"  {label:28s}: NCEI had readings during {int(g.ncei_had_data.sum())} of {len(g)} "
              f"({g.ncei_had_data.mean():.0%})")
    ok = d[d.readings_in_both > 0]
    print(f"same values where both copies have a reading: {ok['share_equal_within_0.01ft'].mean():.1%} "
          f"(over {int(ok.readings_in_both.sum())} readings, {len(ok)} gauges)")
    print("wrote data/ncei_compare.csv")


if __name__ == "__main__":
    main()