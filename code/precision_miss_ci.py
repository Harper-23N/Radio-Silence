"""Precision and miss rate from the hand-check sheet, with 95% Wilson intervals.

Run from the repo root:  python -I code/precision_miss_ci.py
Reads  data/hand_check_150.csv  and  data/census_archive.csv
Writes data/precision_miss_ci.csv  and prints a table.

Definitions (paper/hand_check_protocol.md):
  precision  = real_failure among archive-dark gauges
  miss rate  = real_failure among the 50 healthy gauges
  'unclear' is reported three ways:
    excluded    - removed from the denominator
    all_failure - counted as a real failure
    none        - counted as not a failure (kept in the denominator)

Groups in the sheet:
  dark      the 100 sampled archive-dark gauges (c001-c100)
  healthy   the 50 sampled healthy big-rise gauges (c101-c150)
  dark_ext  the 9 extra dark gauges with rise >= 20 ft (c151-c159)
Big-rise dark = every dark gauge with rise_ft >= 20 (sampled + extension), which
should be all 20 dark gauges that met the 20 ft criterion.
"""
import csv
import math
import sys

SHEET = "data/hand_check_150.csv"
CENSUS = "data/census_archive.csv"
OUT = "data/precision_miss_ci.csv"
BIG_RISE_FT = 20.0
Z = 1.959963984540054  # 95% two-sided


def wilson(k, n, z=Z):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def read_table(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        head = f.readline()
        f.seek(0)
        delim = "\t" if head.count("\t") > head.count(",") else ","
        return list(csv.DictReader(f, delimiter=delim))


def counts(rows):
    rf = sum(r["label"].startswith("real_failure") for r in rows)
    un = sum(r["label"] == "unclear" for r in rows)
    return len(rows), rf, un


def three_ways(rows):
    n, rf, un = counts(rows)
    return {
        "excluded": (rf, n - un),
        "all_failure": (rf + un, n),
        "none": (rf, n),
    }


def main():
    sheet = read_table(SHEET)
    blank = [r["case"] for r in sheet if not r["label"].strip()]
    if blank:
        sys.exit("Blank label in: " + ", ".join(blank))
    census = {(r["event"], r["site"]): r for r in read_table(CENSUS)}

    for r in sheet:
        key = (r["event"], r["site"])
        if key not in census:
            sys.exit(f"{r['case']}: {key} not in census")
        r["rise_ft"] = float(census[key]["rise_ft"])

    dark = [r for r in sheet if r["group"] == "dark"]
    ext = [r for r in sheet if r["group"] == "dark_ext"]
    healthy = [r for r in sheet if r["group"] == "healthy"]
    big = [r for r in dark + ext if r["rise_ft"] >= BIG_RISE_FT]

    if (len(dark), len(healthy)) != (100, 50):
        print(f"WARNING: expected 100 dark and 50 healthy, got {len(dark)} and {len(healthy)}")
    if len(big) != 20:
        print(f"WARNING: expected 20 big-rise dark gauges, got {len(big)}")
    if any(r["rise_ft"] < BIG_RISE_FT for r in ext):
        print("WARNING: an extension gauge has rise < 20 ft")

    sets = [
        ("precision", "100 sampled dark (any rise)", dark),
        ("precision", "all dark with rise >= 20 ft (sampled + extension)", big),
        ("precision", "sampled dark with rise >= 20 ft only", [r for r in dark if r["rise_ft"] >= BIG_RISE_FT]),
        ("miss_rate", "50 healthy big-rise", healthy),
    ]
    out = []
    print(f"{'metric':<10} {'set':<52} {'unclear':<12} {'k/n':>7} {'est':>7}  95% Wilson")
    for metric, name, rows in sets:
        n, rf, un = counts(rows)
        dro = sum(r["label"] == "data_removed_other" for r in rows)
        print(f"-- {name}: n={n}, real_failure={rf}, data_removed_other={dro}, "
              f"no_failure={sum(r['label']=='no_failure' for r in rows)}, unclear={un}")
        for how, (k, d) in three_ways(rows).items():
            lo, hi = wilson(k, d)
            print(f"{metric:<10} {name:<52} {how:<12} {k:>3}/{d:<3} {100*k/d:6.1f}%  [{100*lo:.1f}, {100*hi:.1f}]")
            out.append([metric, name, how, k, d, round(k / d, 4), round(lo, 4), round(hi, 4)])

    try:  # cross-check against statsmodels when installed
        from statsmodels.stats.proportion import proportion_confint
        for row in out:
            lo, hi = proportion_confint(row[3], row[4], alpha=0.05, method="wilson")
            assert abs(lo - row[6]) < 1e-3 and abs(hi - row[7]) < 1e-3, row
        print("statsmodels cross-check: OK")
    except ImportError:
        print("statsmodels not installed; own Wilson formula used")

    with open(OUT, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["metric", "set", "unclear_handling", "k", "n", "estimate", "ci_low", "ci_high"])
        w.writerows(out)
    print("wrote", OUT)


if __name__ == "__main__":
    main()