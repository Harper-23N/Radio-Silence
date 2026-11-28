"""Compare each changed data/dark_rows/*_iem.csv with the committed (old) version.

Run from the RadioSilence folder AFTER plot_dark_rows.py --refresh:
    python -I code/compare_dark_rows.py
Shows, per changed file: readings, min and max stage (old -> new), and how many readings differ.
A label can only change if the live line you looked at changed, so look at the plots for these rows.
"""
import csv, io, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8").stdout


def load(text):
    out = {}
    for r in csv.DictReader(io.StringIO(text.lstrip("﻿"))):
        v = (r.get("value_ft") or "").strip()
        out[r["time_utc"]] = float(v) if v else None
    return out


def stats(d):
    vals = [v for v in d.values() if v is not None]
    return len(vals), (min(vals) if vals else None), (max(vals) if vals else None)


def main():
    names = [n for n in git("diff", "--name-only", "--", "data/dark_rows").split() if n.endswith("_iem.csv")]
    print(f"{'file':<36}{'readings':>16}{'min ft':>20}{'max ft':>22}{'differ':>8}")
    for n in names:
        old = load(git("show", f"HEAD:{n}"))
        new = load((ROOT / n).read_text(encoding="utf-8"))
        so, sn = stats(old), stats(new)
        differ = sum(1 for t in set(old) | set(new) if old.get(t) != new.get(t))
        f = lambda x: "-" if x is None else f"{x:.2f}"
        print(f"{Path(n).name:<36}{so[0]:>7} ->{sn[0]:>6}{f(so[1]):>10} ->{f(sn[1]):>8}{f(so[2]):>11} ->{f(sn[2]):>8}{differ:>8}")
    print(f"\n{len(names)} changed files")


if __name__ == "__main__":
    main()