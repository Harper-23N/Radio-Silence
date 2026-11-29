"""Zoom every archive gap for a range of hand-check cases (AI-written, Claude; log in the prompt log).

    python -I code/zoom_all.py 15 25

Reads the gap list(s) written by plot_hand_check.py and runs its zoom around each archive gap,
6 hours either side (gaps whose zooms overlap share one image).
Writes figs/hand_check/c015_zoom1.png, c015_zoom2.png ... Does not touch the label sheet.
"""
import glob
import os
import re
import subprocess
import sys
from datetime import datetime, timedelta

OUTDIR = "figs/hand_check"
PAD = timedelta(hours=6)
T = r"(\d{4}-\d\d-\d\d \d\d:\d\d)"


def t(s):
    return datetime.strptime(s, "%Y-%m-%d %H:%M")


def read_gaps(lines):
    """case number -> list of (start, end) zoom ranges, one per archive gap (not yet merged)."""
    cases, n = {}, None
    for line in lines:
        head = re.match(r"c(\d{3})\s", line)
        if head:
            n = int(head.group(1))
            cases[n] = []
            continue
        gap = re.match(rf"\s+archive: {T} -> {T} UTC", line)
        if gap:
            cases[n].append((t(gap[1]) - PAD, t(gap[2]) + PAD))
        stop = re.match(rf"\s+archive: NO readings after {T}", line)
        if stop:  # the archive never comes back: look 6 h before to 6 h after it stops
            cases[n].append((t(stop[1]) - PAD, t(stop[1]) + PAD))
    return cases


def merge(ranges):
    out = []
    for a, b in sorted(ranges):
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    first, last = int(sys.argv[1]), int(sys.argv[2])
    cases = {}
    for path in sorted(glob.glob(f"{OUTDIR}/gaps_*.txt"), key=os.path.getmtime):
        with open(path, encoding="utf-8") as f:
            cases.update(read_gaps(f))
    made, problems = 0, []
    for n in range(first, last + 1):
        if n not in cases:
            problems.append(f"c{n:03d}: not in any gap list; run plot_hand_check.py for it first")
            continue
        for old in glob.glob(f"{OUTDIR}/c{n:03d}_zoom[0-9]*.png"):
            os.remove(old)
        for i, (a, b) in enumerate(merge(cases[n]), 1):
            single = f"{OUTDIR}/c{n:03d}_zoom.png"
            if os.path.exists(single):
                os.remove(single)
            run = subprocess.run([sys.executable, "-I", "code/plot_hand_check.py", str(n), str(n),
                                  f"{a:%Y-%m-%dT%H:%MZ}", f"{b:%Y-%m-%dT%H:%MZ}"],
                                 capture_output=True, text=True)
            if run.returncode or not os.path.exists(single):
                why = (run.stderr or run.stdout).strip().splitlines()[-1:]
                problems.append(f"c{n:03d} zoom{i} ({a} to {b} UTC): {why}")
                continue
            os.replace(single, f"{OUTDIR}/c{n:03d}_zoom{i}.png")
            print(f"c{n:03d}_zoom{i}.png  {a:%m-%d %H:%M} to {b:%m-%d %H:%M} UTC", flush=True)
            made += 1
    print(f"\n{made} zoom images in {OUTDIR}")
    for p in problems:
        print("PROBLEM", p)


if __name__ == "__main__":
    main()