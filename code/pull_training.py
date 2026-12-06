"""RadioSilence Hour 93: pull training floods for every virtual-gauge pair (new USGS Water Data API).

Run from the project folder:   python code/pull_training.py            (all kept pairs; resumes where it stopped)
                               python code/pull_training.py --limit 5  (first 5 pair-floods only, as a test)
Needs USGS_API_KEY in the environment (setx USGS_API_KEY ..., then reopen PowerShell).
Reads   data/pairs.csv  (Hour 92: kept rows, with the 5 highest dated annual peaks before each test flood)
Writes  data/train/<pair_id>/<site>_<peak date>.csv   gage height (00065), time_utc,value_ft,code
        data/train/train_log.csv        one line per file pulled: rows, hours covered, status
        data/train_summary.csv          one line per pair-flood: usable training floods, keep, reason

For each pair-flood (pair_id = upstream_downstream):
  1. Take the 5 highest annual peaks of the DOWNSTREAM gauge before the test flood (Hour 92, top5_train_peaks).
  2. Pull 3 days around each peak (peak day - 1 to peak day + 2, UTC) for BOTH gauges. Water reaches the
     downstream gauge within 12 h of the upstream one (Hour 92 rule), so the same window holds both crests.
  3. No peeking: every window must end before the test flood starts (checked; a violation is skipped).
  4. A training flood is usable if both gauges have readings covering >= MIN_COVER_H of the 72 h and the
     downstream gauge has a reading on the peak day. Pairs with < 3 usable training floods are dropped.
Each file is pulled once (a gauge-date shared by several pairs is copied, not downloaded again), so the
script can be stopped and re-run. About 1 request per file; a few hours for all pairs.
"""
import argparse
import csv
import shutil
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from gd_fetch import usgs_continuous  # noqa: E402

DATA = CODE.parent / "data"
TRAIN = DATA / "train"
LOG = TRAIN / "train_log.csv"
MIN_COVER_H = 36.0
MIN_USABLE = 3
LOG_COLS = ["pair_id", "site", "role", "peak_date", "rows", "cover_h", "has_peak_day", "status", "file"]


def peak_dates(text):
    """'2010-04-16 (20.95 ft); 2016-05-29 (14.92 ft)' -> [date(2010, 4, 16), date(2016, 5, 29)]"""
    if not isinstance(text, str) or not text.strip():
        return []
    return [date.fromisoformat(x.strip().split(" ")[0]) for x in text.split(";")]


def window(peak):
    a = datetime.combine(peak - timedelta(days=1), datetime.min.time(), timezone.utc)
    return a, a + timedelta(days=3)


def summarize(path, peak):
    """(rows, hours covered, has a reading on the peak day) for a saved file."""
    d = pd.read_csv(path)
    d = d[pd.to_numeric(d.value_ft, errors="coerce").notna()]
    if d.empty:
        return 0, 0.0, False
    t = pd.to_datetime(d.time_utc, utc=True, format="ISO8601", errors="coerce").dropna().sort_values()
    gaps = t.diff().dt.total_seconds().fillna(0) / 3600
    cover = float(gaps[gaps <= 2].sum())           # count only gaps of 2 h or less as covered time
    return len(d), round(cover, 1), bool((t.dt.date == peak).any())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, help="only the first N pair-floods (test run)")
    a = ap.parse_args()

    p = pd.read_csv(DATA / "pairs.csv", dtype={"upstream": str, "downstream": str})
    p = p[p.keep].reset_index(drop=True)
    if a.limit:
        p = p.head(a.limit)
    TRAIN.mkdir(parents=True, exist_ok=True)

    done = {}                                       # (site, peak date) -> existing file, to copy not re-pull
    for f in TRAIN.glob("*/*.csv"):
        done.setdefault(f.stem, f)
    logged = set()
    if LOG.exists():
        logged = {(r["pair_id"], r["site"], r["peak_date"]) for r in csv.DictReader(LOG.open(encoding="utf-8"))}
    new_log = not LOG.exists()
    log = LOG.open("a", newline="", encoding="utf-8")
    w = csv.DictWriter(log, fieldnames=LOG_COLS)
    if new_log:
        w.writeheader()

    jobs = []
    for r in p.itertuples():
        start = datetime.combine(date.fromisoformat(r.event_start), datetime.min.time(), timezone.utc)
        for pk in peak_dates(r.top5_train_peaks):
            if window(pk)[1] > start:
                print(f"SKIPPED (would peek into the test flood): {r.pair_id} {pk} vs {r.event_start}")
                continue
            for role, site in (("U", r.upstream), ("D", r.downstream)):
                jobs.append((r.pair_id, role, site, pk))
    jobs = list(dict.fromkeys(jobs))
    print(f"{len(p)} pair-floods -> {len(jobs)} gauge-flood files "
          f"({len({(s, d) for _, _, s, d in jobs})} distinct gauge-dates)", flush=True)

    pulled = copied = 0
    for i, (pair, role, site, pk) in enumerate(jobs, 1):
        stem = f"{site}_{pk.isoformat()}"
        dest = TRAIN / pair / f"{stem}.csv"
        if (pair, site, pk.isoformat()) in logged and dest.exists():
            continue
        dest.parent.mkdir(exist_ok=True)
        status = "ok"
        if stem in done and done[stem] != dest:
            shutil.copyfile(done[stem], dest)
            copied += 1
        elif not dest.exists():
            a0, a1 = window(pk)
            try:
                rows = usgs_continuous(site, a0.strftime("%Y-%m-%dT%H:%M:%SZ"), a1.strftime("%Y-%m-%dT%H:%M:%SZ"))
            except Exception as e:                       # one bad request should not stop a long run
                print(f"  ERROR {site} {pk}: {e!r} (will retry next run)", flush=True)
                continue
            tmp = dest.with_suffix(".part")
            with tmp.open("w", newline="", encoding="utf-8") as f:
                cw = csv.writer(f)
                cw.writerow(["time_utc", "value_ft", "code"])
                cw.writerows(rows)
            tmp.replace(dest)
            pulled += 1
        done.setdefault(stem, dest)
        n, cover, has_peak = summarize(dest, pk)
        if n == 0:
            status = "empty"
        w.writerow({"pair_id": pair, "site": site, "role": role, "peak_date": pk.isoformat(), "rows": n,
                    "cover_h": cover, "has_peak_day": has_peak, "status": status,
                    "file": dest.relative_to(DATA.parent).as_posix()})
        log.flush()
        if i % 50 == 0:
            print(f"  {i}/{len(jobs)} files  (pulled {pulled}, copied {copied})", flush=True)
    log.close()

    # usable training floods per pair-flood
    lg = pd.read_csv(LOG, dtype={"site": str}).drop_duplicates(["pair_id", "site", "peak_date"], keep="last")
    lg = lg.set_index(["pair_id", "site", "peak_date"])
    out = []
    for r in p.itertuples():
        usable, notes = [], []
        for pk in peak_dates(r.top5_train_peaks):
            k = pk.isoformat()
            u, d = (r.pair_id, r.upstream, k), (r.pair_id, r.downstream, k)
            if u not in lg.index or d not in lg.index:
                notes.append(f"{k}: not pulled")
                continue
            uu, dd = lg.loc[u], lg.loc[d]
            if uu.cover_h >= MIN_COVER_H and dd.cover_h >= MIN_COVER_H and bool(dd.has_peak_day):
                usable.append(k)
            else:
                notes.append(f"{k}: U {uu.cover_h} h, D {dd.cover_h} h, D peak day {'yes' if dd.has_peak_day else 'no'}")
        keep = len(usable) >= MIN_USABLE
        out.append({"pair_id": r.pair_id, "upstream": r.upstream, "downstream": r.downstream, "event": r.event,
                    "role": r.role, "event_start": r.event_start, "travel_h": r.travel_h,
                    "n_usable_train": len(usable), "usable_peaks": "; ".join(usable), "keep": keep,
                    "drop_reason": "" if keep else f"only {len(usable)} usable training floods",
                    "notes": " | ".join(notes)})
    s = pd.DataFrame(out)
    s.to_csv(DATA / "train_summary.csv", index=False)
    k = s[s.keep]
    print(f"\npulled {pulled} files, copied {copied}")
    print(f"kept {len(k)} of {len(s)} pair-floods ({k.pair_id.nunique()} pairs, {k.event.nunique()} floods) "
          f"with >= {MIN_USABLE} usable training floods; dropped {len(s) - len(k)}")
    print(f"empty files (no 15-min data that year): {int((lg.status == 'empty').sum())}")
    cp = s[s.pair_id == "08166200_08166250"]
    if len(cp):
        c = cp.iloc[0]
        print(f"Kerrville -> Center Point: {c.n_usable_train} usable ({c.usable_peaks}) keep={c.keep}")
    print("wrote data/train/, data/train/train_log.csv, data/train_summary.csv")


if __name__ == "__main__":
    main()