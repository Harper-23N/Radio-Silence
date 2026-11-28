"""Print the live-only gaps (start, end, hours) for every row in data/live_changes.csv.

Run from the RadioSilence folder:  python -I code/show_live_changes.py
Writes data/live_changes_gaps.csv. If many gauges share the SAME gap times, the cause is probably the
feed (or the network), not the gauges.
"""
import csv, json, sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def main():
    changed = {(r["event"], r["site"].zfill(8) if len(r["site"]) < 8 and r["site"].isdigit() else r["site"])
               for r in rows(DATA / "live_changes.csv")}
    out = []
    for r in rows(DATA / "census_live.csv"):
        key = (r["event"], r["site"])
        if key not in changed and (r["event"], r["site"].lstrip("0")) not in {(e, s.lstrip("0")) for e, s in changed}:
            continue
        for g in json.loads(r["live_gap_results_json"] or "[]"):
            if g.get("archive_relation") == "LIVE_ONLY":
                out.append([r["event"], r["site"], r["nwsli"], g["start_utc"], g["end_utc"], round(g["hours"], 2), g["open_end"]])
    out.sort(key=lambda x: (x[0], x[3]))
    with (DATA / "live_changes_gaps.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["event", "site", "nwsli", "gap_start_utc", "gap_end_utc", "hours", "open_end"])
        w.writerows(out)
    for x in out:
        print(f"{x[0]:<38}{x[1]:<12}{x[2]:<8}{x[3]}  ->  {x[4]}  {x[5]:>7} h  open_end={x[6]}")
    print(f"\n{len(out)} live-only gaps in the {len(changed)} changed rows -> data/live_changes_gaps.csv")


if __name__ == "__main__":
    main()