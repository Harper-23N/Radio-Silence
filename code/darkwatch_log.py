"""Read, split and check the DarkWatch v2 log.

The log used to be one file, data/darkwatch_log_v2.csv, which would pass GitHub's 100 MB file limit in late
January 2027. It is now one file per UTC day in data/darkwatch_log_v2/ (YYYY-MM-DD.csv, same columns).
The original file is kept and nothing here ever writes to it.

    python code/darkwatch_log.py --split    copy the original into daily files (refuses if any exist already)
    python code/darkwatch_log.py --check    compare the daily files with the original, row by row

read_v2() returns every row of the original AND the daily files, each row once, in poll order. So it does not
matter if some polls are only in one of them.
"""
from __future__ import annotations
import io
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
ORIGINAL, DAILY = DATA / "darkwatch_log_v2.csv", DATA / "darkwatch_log_v2"
CUTOFF = "2027-01-15T23:59:59Z"      # last poll used in the paper; fixed in CHANGELOG 29 Dec 2026, before the final run
HEADER = b"poll_time_utc,site,time_series_id,latest_obs_time_utc,latest_value_ft,minutes_since_obs"


def rows(path: Path) -> list[bytes]:
    """Data rows without line endings (git on Windows may change those)."""
    head, *body = path.read_bytes().splitlines() or [b""]
    if head != HEADER:
        raise SystemExit(f"{path}: unexpected header {head[:120]!r}")
    return [r for r in body if r]


def daily_files(folder: Path = DAILY) -> list[Path]:
    return sorted(folder.glob("????-??-??.csv"))


def read_v2(original: Path = ORIGINAL, folder: Path = DAILY, **kw):
    import pandas as pd
    files = ([original] if original.exists() else []) + daily_files(folder)
    if not files:
        raise FileNotFoundError(f"no DarkWatch v2 log at {original} or in {folder}")
    unique = dict.fromkeys(r for f in files for r in rows(f))
    ordered = sorted(unique, key=lambda r: r.split(b",", 1)[0])       # stable: keeps the order inside a poll
    return pd.read_csv(io.BytesIO(b"\n".join([HEADER, *ordered]) + b"\n"), **kw)


def split(original: Path = ORIGINAL, folder: Path = DAILY) -> None:
    if daily_files(folder):
        raise SystemExit(f"{folder} already has daily files; not touching them")
    days: dict[str, list[bytes]] = {}
    for r in rows(original):
        days.setdefault(r[:10].decode(), []).append(r)
    folder.mkdir(exist_ok=True)
    for day, rs in days.items():
        with open(folder / f"{day}.csv", "xb") as fh:                 # x: fail rather than overwrite
            fh.write(b"\r\n".join([HEADER, *rs]) + b"\r\n")
    print(f"wrote {len(days)} daily files")


def check(original: Path = ORIGINAL, folder: Path = DAILY) -> bool:
    """True if the daily files hold every original row, in order, up to the last poll that was split."""
    files = daily_files(folder)
    old, new = rows(original), [r for f in files for r in rows(f)]
    misfiled = sum(r[:10].decode() != f.stem for f in files for r in rows(f))
    in_new, in_old = set(new), set(old)
    only_old = [r for r in old if r not in in_new]
    only_new = sum(r not in in_old for r in new)
    shared_ok = [r for r in old if r in in_new] == [r for r in new if r in in_old]
    print(f"original {len(old):,} rows | {len(files)} daily files {len(new):,} rows | "
          f"only in original {len(only_old):,} | only in daily files {only_new:,}")
    print(f"shared rows identical and in the same order: {shared_ok} | rows in the wrong day: {misfiled}")
    if only_old:
        print(f"  original-only polls run {only_old[0][:22].decode()} to {only_old[-1][:22].decode()}; "
              "fine if these are polls made after the split (read_v2 reads both)")
    return shared_ok and not misfiled


if __name__ == "__main__":
    if sys.argv[1:] == ["--split"]:
        split()
        sys.exit(not check())
    if sys.argv[1:] == ["--check"]:
        sys.exit(not check())
    sys.exit(__doc__)
