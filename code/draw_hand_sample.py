"""Hour 50: draw the 150 gauge-event hand-check sample (AI-written, Claude; log in the prompt log).

100 archive-dark gauge-events and 50 healthy big-rise (>= 20 ft) gauge-events from data/census_archive.csv,
each split across floods in proportion to that flood's share of the pool (largest remainder).
Same seed + same census file = same sample. Run from the project folder:
    python -I code/draw_hand_sample.py
"""
import csv
import hashlib
import platform
import random
import sys
from pathlib import Path

SEED = 20261128
N_DARK, N_HEALTHY, BIG_RISE_FT = 100, 50, 20.0
CENSUS = Path("data/census_archive.csv")
NWSLI = Path("data/census_nwsli.csv")
OUT = Path("data/hand_check_150.csv")
LOG = Path("data/hand_check_150_draw.txt")  # written here, as UTF-8, so no Tee-Object is needed
lines = []


def say(text):
    print(text)
    lines.append(text)
COLS = ["case", "group", "event", "site", "nwsli", "label", "unsure", "reason"]


def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def draw(pool, n, rng, name):
    if len(pool) < n:
        sys.exit(f"{name}: pool has only {len(pool)} rows, need {n}")
    floods = {}
    for r in sorted(pool, key=lambda r: (r["event"], r["site"])):
        floods.setdefault(r["event"], []).append(r)
    # whole-number arithmetic, so there are no rounding surprises
    take = {e: n * len(v) // len(pool) for e, v in floods.items()}
    ties = {e: rng.random() for e in floods}
    order = sorted(floods, key=lambda e: (-(n * len(floods[e]) % len(pool)), ties[e]))
    for e in order[: n - sum(take.values())]:
        take[e] += 1
    say(f"\n{name}: {n} of {len(pool)}")
    picked = []
    for e, v in floods.items():
        say(f"  {e:45s} {take[e]:3d} of {len(v)}")
        picked += rng.sample(v, take[e])
    rng.shuffle(picked)  # so you do not label one flood all in a row
    return picked


def main():
    if OUT.exists():
        sys.exit(f"{OUT} already exists. Not overwriting it (it may hold your labels).")
    rows = [r for r in read(CENSUS) if r["status"] == "ok"]
    ids = {r["site"]: r["nwsli"] for r in read(NWSLI)}
    dark = [r for r in rows if r["dark1h"] == "1"]
    healthy = [r for r in rows if r["dark1h"] == "0" and r["rise_ft"] and float(r["rise_ft"]) >= BIG_RISE_FT]
    rng = random.Random(SEED)
    sample = [("dark", r) for r in draw(dark, N_DARK, rng, "archive-dark")]
    sample += [("healthy", r) for r in draw(healthy, N_HEALTHY, rng, "healthy big-rise")]
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for i, (group, r) in enumerate(sample, 1):
            w.writerow({"case": f"c{i:03d}", "group": group, "event": r["event"], "site": r["site"],
                        "nwsli": ids.get(r["site"], ""), "label": "", "unsure": "", "reason": ""})
    digest = hashlib.sha256(CENSUS.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    say(f"\nseed {SEED}; Python {platform.python_version()}; census sha256 {digest[:16]}; "
        f"wrote {OUT} ({len(sample)} rows)")
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()