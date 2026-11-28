"""Re-run the live-feed classifier (gd_live.classify) on the 36 dev-flood rows using the refreshed caches.

Run from the RadioSilence folder AFTER plot_dark_rows.py --rows 1-36 --refresh:
    python -I code/reclassify_36.py
For each row in data/live_feed_dark_gauges_classified.csv it uses
  gap  = gap_start_utc and gap_h from data/stations_7floods_v3.csv (same as plot_dark_rows.py)
  live = data/dark_rows/<NN>_<site>_<event>_iem.csv
  crest = highest archive reading in data/dark_rows/<NN>_<site>_<event>_usgs.csv (the gap +/- 12 h window,
          which holds the inserted crest)
Prints old class, new class, and your class (from data/my_live_labels.csv, column my_class). Writes
data/live_classes_recheck.csv. Rows whose old and new class differ are marked CHANGED.
"""
import sys, types
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from gd_live import classify, NoLiveData        # noqa: E402

ROOT = CODE.parent
CACHE = ROOT / "data" / "dark_rows"


def read_series(path):
    d = pd.read_csv(path, encoding="utf-8-sig")
    t = pd.to_datetime(d["time_utc"], utc=True, format="ISO8601")   # handles mixed formats, e.g. with microseconds
    ms = [round(x.timestamp() * 1000) for x in t]          # same result whatever unit pandas uses
    return [(a, b) for a, b in zip(ms, d["value_ft"])]


def main():
    cls = pd.read_csv(ROOT / "data/live_feed_dark_gauges_classified.csv", dtype={"site": str})
    st = pd.read_csv(ROOT / "data/stations_7floods_v3.csv", dtype={"site": str})
    rows = cls.merge(st[["event", "site", "gap_start_utc", "gap_h"]], on=["event", "site"], how="left")
    mine = {}
    lab = ROOT / "data/my_live_labels.csv"
    if lab.exists():
        m = pd.read_csv(lab, dtype=str, encoding="utf-8-sig")
        m.columns = [c.strip().lower() for c in m.columns]
        mine = {(r.site.strip(), r.event.strip()): (r.my_class or "").strip().upper().replace(" ", "_")
                for r in m.itertuples()}
    out, agree, n_lab = [], 0, 0
    print(f"{'row':>3}  {'site':<12}{'event':<10}{'old':<14}{'new':<14}{'yours':<14}")
    for i, r in enumerate(rows.itertuples(index=False), start=1):
        tag = f"{i:02d}_{r.site}_{r.event}"
        new, note = "", ""
        iem, usgs = CACHE / f"{tag}_iem.csv", CACHE / f"{tag}_usgs.csv"
        try:
            g0 = pd.Timestamp(r.gap_start_utc, tz="UTC")
            gap = types.SimpleNamespace(start=round(g0.timestamp() * 1000),
                                        end=round((g0 + pd.Timedelta(hours=float(r.gap_h))).timestamp() * 1000),
                                        open_end=False)
            arch = read_series(usgs)
            crest = max(v for _, v in arch if v == v)
            live = read_series(iem) if iem.exists() else None
            new = classify(gap, live, crest)
        except NoLiveData:
            new = "NO_LIVE_DATA"
        except Exception as e:                       # report, do not stop
            new, note = "ERROR", f"{type(e).__name__}: {e}"
        yours = mine.get((r.site, r.event), "")
        if yours:
            n_lab += 1
            agree += yours == new
        flag = "CHANGED" if new != r.live_class else ""
        print(f"{i:>3}  {r.site:<12}{r.event:<10}{r.live_class:<14}{new:<14}{yours:<14}{flag} {note}")
        out.append(dict(row=i, site=r.site, event=r.event, old_class=r.live_class, new_class=new, my_class=yours, note=note))
    pd.DataFrame(out).to_csv(ROOT / "data/live_classes_recheck.csv", index=False)
    print(f"\n{sum(1 for o in out if o['old_class'] != o['new_class'])} rows changed class")
    if n_lab:
        print(f"your labels agree with the NEW class on {agree} of {n_lab} rows")


if __name__ == "__main__":
    main()