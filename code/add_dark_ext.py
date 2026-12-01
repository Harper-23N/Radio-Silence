"""Hour 58 extension: add the dark big-rise gauge-events that the Hour 50 draw did not pick.

    python -I code/add_dark_ext.py

Run from the project folder. Finds every archive-dark (dark1h = 1) gauge-event with rise >= 20 ft in
data/census_archive.csv that is not already in data/hand_check_150.csv, and appends it as c151, c152, ...
with group "dark_ext" and blank label/unsure/reason. Original rows are not changed. Refuses to run twice.
Added after viewing began; log it in CHANGELOG.md. Then:  python -I code/plot_hand_check.py 151 159
"""
import csv
import sys
from pathlib import Path

CENSUS, NWSLI, SHEET = Path("data/census_archive.csv"), Path("data/census_nwsli.csv"), Path("data/hand_check_150.csv")
BIG_RISE_FT = 20.0


def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def main():
    sheet = read(SHEET)
    if any(r["group"] == "dark_ext" for r in sheet):
        sys.exit("dark_ext rows are already in the sheet. Nothing added.")
    have = {(r["event"], r["site"]) for r in sheet}
    ids = {r["site"]: r["nwsli"] for r in read(NWSLI)}
    new = [r for r in read(CENSUS)
           if r["status"] == "ok" and r["dark1h"] == "1" and r["rise_ft"] and float(r["rise_ft"]) >= BIG_RISE_FT
           and (r["event"], r["site"]) not in have]
    new.sort(key=lambda r: (r["event"], r["site"]))
    last = max(int(r["case"][1:]) for r in sheet)
    raw = SHEET.read_bytes()
    eol = "\r\n" if b"\r\n" in raw else "\n"       # keep the file's own line endings
    with open(SHEET, "a", newline="", encoding="utf-8") as f:
        if not raw.endswith(b"\n"):                   # the sheet has no newline after its last row
            f.write(eol)
        w = csv.writer(f, lineterminator=eol)
        for i, r in enumerate(new, last + 1):
            w.writerow([f"c{i:03d}", "dark_ext", r["event"], r["site"], ids.get(r["site"], ""), "", "", ""])
            print(f"c{i:03d}  {r['event']}  {r['site']}  rise {float(r['rise_ft']):.1f} ft")
    print(f"added {len(new)} rows to {SHEET}")


if __name__ == "__main__":
    main()