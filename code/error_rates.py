"""Hour 57: the gap rule's error rates from the 150-case hand check, with 95% Wilson CIs.

Run from the project folder (reads only; writes nothing unless you pass --out):
    python -I code/error_rates.py
    python -I code/error_rates.py --out data/error_rates.csv

Input: data/hand_check_150.csv  (columns: case, group, event, site, nwsli, label, unsure, reason)
    group  = dark (rule flagged, 100 cases) or healthy (rule said fine, 50 cases)
    label  = real_failure:<CLASS>, no_failure, unclear, data_removed_other
    unsure = '?' if I marked the label as uncertain

Definitions (guide, Hour 57):
    Precision = confirmed failures among the rule's dark calls / dark cases
    Miss rate = failures found among the rule's healthy calls / healthy cases
A "confirmed failure" is any real_failure:* label. no_failure and data_removed_other are not failures.
'unclear' has no agreed treatment, so three versions are reported:
    main     unclear cases left out of the denominator
    high     every unclear case counted as a failure
    low      no unclear case counted as a failure (all stay in the denominator)
A fourth line drops every '?' case as well (sensitivity to my own uncertain labels).
Each case is one gauge-event (a gauge in one flood).
"""
import argparse, csv, sys
from collections import Counter
from statsmodels.stats.proportion import proportion_confint

GROUPS = {"dark": "Precision (rule-dark cases that were real failures)",
          "healthy": "Miss rate (rule-healthy cases that were real failures)"}


def is_fail(label):
    return label.startswith("real_failure")


def rate(rows, unclear, drop_unsure=False):
    """Return (k, n) for one group under one way of handling 'unclear'."""
    if drop_unsure:
        rows = [r for r in rows if r["unsure"] != "?"]
    if unclear == "exclude":
        rows = [r for r in rows if r["label"] != "unclear"]
    k = sum(is_fail(r["label"]) or (unclear == "fail" and r["label"] == "unclear") for r in rows)
    return k, len(rows)


def wilson(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return 100 * lo, 100 * hi


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="?", default="data/hand_check_150.csv")
    ap.add_argument("--out", help="optional CSV to save the table to")
    a = ap.parse_args()

    rows = list(csv.DictReader(open(a.csv, encoding="utf-8-sig")))   # utf-8-sig: Excel's BOM
    by = {g: [r for r in rows if r["group"] == g] for g in GROUPS}

    # sanity checks: fail loudly rather than report a wrong number
    bad = [r["case"] for r in rows if r["group"] not in GROUPS or not r["label"].strip()]
    if bad:
        sys.exit(f"Unknown group or blank label in: {', '.join(bad)}")
    known = ("no_failure", "unclear", "data_removed_other")
    odd = [r["case"] for r in rows if not (is_fail(r["label"]) or r["label"] in known)]
    if odd:
        sys.exit(f"Unrecognised label in: {', '.join(odd)}")
    print(f"{a.csv}: {len(rows)} cases  (dark {len(by['dark'])}, healthy {len(by['healthy'])})")
    for g in GROUPS:
        c = Counter(r["label"] for r in by[g])
        print(f"  {g:8s} " + ", ".join(f"{k} {v}" for k, v in sorted(c.items())))
    print()

    versions = [("main: unclear left out", "exclude", False),
                ("high: unclear = failure", "fail", False),
                ("low: unclear = not failure", "keep", False),
                ("main, '?' cases also left out", "exclude", True)]
    out = []
    for g, title in GROUPS.items():
        print(title)
        for name, unclear, drop in versions:
            k, n = rate(by[g], unclear, drop)
            lo, hi = wilson(k, n)
            print(f"  {name:32s} {k:3d}/{n:<3d} = {100*k/n:5.1f}%   95% CI {lo:4.1f}-{hi:4.1f}%")
            out.append({"statistic": g, "version": name, "k": k, "n": n,
                        "pct": round(100 * k / n, 1), "ci_low": round(lo, 1), "ci_high": round(hi, 1)})
        print()

    # sentences for the methods section (main version)
    kd, nd = rate(by["dark"], "exclude"); ld, hd = wilson(kd, nd)
    kh, nh = rate(by["healthy"], "exclude"); lh, hh = wilson(kh, nh)
    ud = sum(r["label"] == "unclear" for r in by["dark"])
    uh = sum(r["label"] == "unclear" for r in by["healthy"])
    print("Draft sentences (check and reword in your own words):")
    print(f"  The automatic rule was correct for {kd} of {nd} flagged gauge-events that could be judged "
          f"({100*kd/nd:.0f}%, 95% Wilson CI {ld:.0f}-{hd:.0f}%); {ud} of {len(by['dark'])} were unclear.")
    print(f"  Among {nh} gauge-events the rule called healthy that could be judged, {kh} had a real failure "
          f"(miss rate {100*kh/nh:.0f}%, 95% CI {lh:.0f}-{hh:.0f}%); {uh} of {len(by['healthy'])} were unclear.")

    if a.out:
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
        print(f"\nSaved {a.out}")


if __name__ == "__main__":
    main()