"""Hand check of 25 healthy gauges with SMALL rises (post hoc, 29 Dec 2026). Written by Claude.

The first hand check's 50 healthy gauges all rose 20 ft or more, so it could not show how often the archive rule
misses failures on small rises. Same protocol (paper/hand_check_protocol.md) and same plots as the first check.
Run from the project folder, in this order:
    python code/small_rise_check.py draw         pick the 25 gauges (seed 20261229); refuses to run twice
    python code/small_rise_check.py plot         make the plots (needs data/raw and data/live on this computer)
    python code/small_rise_check.py label        shows each plot and asks for your label; saves after every case
    python code/small_rise_check.py score        only after all 25 are labelled
Zoom into case 6 (UTC):   python code/small_rise_check.py zoom 6 2021-09-01T00:00Z 2021-09-03T00:00Z

Pool: test-flood gauges that are not archive-dark, rose under 5 ft and have at least 10 live readings
(without live data the answer could only be "unclear"). Split across floods by share of the pool, as before.
Files: data/hand_check_small25.csv (your labels), figs/hand_check_small/, results/small_rise_check.txt
"""
import csv
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

SEED, N, MAX_RISE_FT, MIN_LIVE = 20261229, 25, 5.0, 10
CENSUS, OUT = Path("data/census_live.csv"), Path("data/hand_check_small25.csv")
FIGS, RESULT = "figs/hand_check_small", Path("results/small_rise_check.txt")
COLS = ["case", "group", "event", "site", "nwsli", "label", "unsure", "reason"]
LABELS = ["no_failure", "real_failure:SILENT", "real_failure:FROZEN", "real_failure:UNDER_READ", "real_failure:IMPLAUSIBLE",
          "real_failure:WRONG_HIGH", "data_removed_other", "inserted_crest_only", "maintenance", "ice", "unclear"]


def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def save(rows):
    tmp = OUT.with_suffix(".tmp")                          # write a new file first, so a crash cannot lose labels
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    os.replace(tmp, OUT)


def draw():
    if OUT.exists():
        sys.exit(f"{OUT} already exists. Not drawing again (it may hold your labels).")
    pool = [r for r in read(CENSUS) if r["status"] == "ok" and float(r["dark1h"] or 1) == 0 and r["rise_ft"]
            and float(r["rise_ft"]) < MAX_RISE_FT and r["live_data_status"] == "ok" and float(r["live_readings"] or 0) >= MIN_LIVE]
    floods = {}
    for r in sorted(pool, key=lambda r: (r["event"], r["site"])):
        floods.setdefault(r["event"], []).append(r)
    rng = random.Random(SEED)
    take = {e: N * len(v) // len(pool) for e, v in floods.items()}
    ties = {e: rng.random() for e in floods}
    order = sorted(floods, key=lambda e: (-(N * len(floods[e]) % len(pool)), ties[e]))
    for e in order[: N - sum(take.values())]:
        take[e] += 1
    picked = [r for e, v in floods.items() for r in rng.sample(v, take[e])]
    rng.shuffle(picked)
    save([{"case": f"s{i:03d}", "group": "healthy_small", "event": r["event"], "site": r["site"], "nwsli": r["nwsli"],
           "label": "", "unsure": "", "reason": ""} for i, r in enumerate(picked, 1)])
    print(f"drew {len(picked)} of {len(pool):,} gauges (seed {SEED}): " + ", ".join(f"{e} {n}" for e, n in take.items() if n))
    print(f"wrote {OUT}")


def plot(args):
    """Run plot_hand_check.py unchanged, pointed at this sample and its own folder."""
    import plot_hand_check as p
    original = p.read_rows
    p.read_rows = lambda path: original(OUT if path == "data/hand_check_150.csv" else path)
    p.OUTDIR = FIGS
    sys.argv = ["plot_hand_check.py", *args]
    p.main()


def gap_notes():
    notes, case = {}, None
    for path in sorted(Path(FIGS).glob("gaps_*.txt")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line and not line.startswith(" "):
                case = line.split()[0]
                notes[case] = []
            elif case:
                notes[case].append(line)
    return notes


def label():
    rows, notes = read(OUT), gap_notes()
    todo = [r for r in rows if not r["label"]]
    print(f"{len(rows) - len(todo)} of {len(rows)} done. Re-read paper/hand_check_protocol.md first. Type q to stop; labels are saved.")
    for r in todo:
        png = Path(FIGS) / f"{r['case']}.png"
        if not png.exists():
            print(f"\n{r['case']}: no plot, run the plot step first; skipped")
            continue
        print(f"\n=== {r['case']}  {r['event']}  gauge {r['site']}   {png}")
        print("\n".join(notes.get(r["case"], ["  (no gap notes)"])))
        if hasattr(os, "startfile"):
            os.startfile(png.resolve())
        print("  " + "\n  ".join(f"{i:>2} {x}" for i, x in enumerate(LABELS, 1)))
        while True:
            a = input("label number (q = stop): ").strip().lower()
            if a == "q":
                return
            if a.isdigit() and 1 <= int(a) <= len(LABELS):
                break
            print(f"  type a number from 1 to {len(LABELS)}, or q")
        u = input("unsure? (type ? or press Enter): ").strip()
        why = ""
        while not why:
            why = input("one-line reason: ").strip()
        r.update(label=LABELS[int(a) - 1], unsure="?" if u else "", reason=why)
        save(rows)
    print("\nAll cases with a plot are labelled. Next: python code/small_rise_check.py score")


def score():
    from statsmodels.stats.proportion import proportion_confint
    rows = read(OUT)
    left = [r["case"] for r in rows if not r["label"]]
    if left:
        sys.exit(f"{len(left)} cases still have no label ({', '.join(left[:5])} ...). Finish them before scoring.")
    bad = [r["case"] for r in rows if r["label"] not in LABELS]
    if bad:
        sys.exit(f"labels not in the protocol: {bad}")
    n, miss = len(rows), [r for r in rows if r["label"].startswith("real_failure")]
    unclear, k = sum(r["label"] == "unclear" for r in rows), len(miss)

    def rate(k, n):
        if not n:
            return "no cases"
        lo, hi = proportion_confint(k, n, method="wilson")
        return f"{k} of {n} = {k / n:.1%} (95% CI {max(lo, 0):.1%}-{hi:.1%})"
    counts = {}
    for r in rows:
        counts[r["label"]] = counts.get(r["label"], 0) + 1
    text = [f"Healthy gauges with rises under 5 ft (seed {SEED}): failures the archive rule missed",
            f"  leaving out {unclear} unclear:        {rate(k, n - unclear)}",
            f"  unclear counted as missed:     {rate(k + unclear, n)}",
            f"  unclear counted as no failure: {rate(k, n)}",
            "  first check, rises of 20 ft or more, unclear left out: " + rate(8, 44),
            f"  labels: {counts}; marked unsure: {sum(bool(r['unsure']) for r in rows)}"]
    text += [f"  missed: {r['case']} {r['event']} {r['site']} {r['label']}: {r['reason']}" for r in miss]
    RESULT.parent.mkdir(exist_ok=True)
    RESULT.write_text("\n".join(text) + "\n", encoding="utf-8")
    print("\n".join(text) + f"\nwrote {RESULT}")


if __name__ == "__main__":
    a = sys.argv[1:]
    if not CENSUS.exists():
        sys.exit("run this from the project folder")
    if a == ["draw"]:
        draw()
    elif a and a[0] in ("plot", "zoom", "label", "score") and not OUT.exists():
        sys.exit("run the draw step first")
    elif a == ["plot"]:
        plot(["1", str(N)])
    elif len(a) == 4 and a[0] == "zoom":
        plot([a[1], a[1], a[2], a[3]])
    elif a == ["label"]:
        label()
    elif a == ["score"]:
        score()
    else:
        sys.exit(__doc__)