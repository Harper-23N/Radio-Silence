"""Three post hoc checks (29 Dec 2026). They read saved files only and change no verdict.

Run from the project folder:   python code/quick_checks.py          (a few seconds, no internet)
Reads   data/hand_check_150.csv, data/features.csv, data/site_meta.csv, results/vg_blankout.csv
Writes  results/quick_checks.txt (everything printed on screen)

1. H2 with my own labels: of the randomly drawn dark cases I could judge, what share was "wrong but alive"?
2. Virtual gauge range: how wide must the range be to hold about 90% of crests on a flood it has not seen?
3. Basin size: is the crest error larger when the upstream gauge drains much less land than the downstream one?

Flood bootstrap: 1,000 resamples of whole floods, seed 2026, as in the paper.
Written by Claude, extending posthoc_checks.py (25 Dec 2026). Plan: CHANGELOG, 29 Dec 2026.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from statsmodels.stats.proportion import proportion_confint

ROOT = Path(__file__).resolve().parent.parent
SITE = {"site": str}
WRONG = ("real_failure:FROZEN", "real_failure:UNDER_READ", "real_failure:IMPLAUSIBLE")
N_BOOT, SEED = 1000, 2026
RISE_BINS, RISE_LABELS = [-np.inf, 10, 20, np.inf], ["under 10 ft", "10-20 ft", "20 ft or more"]
AREA_BINS, AREA_LABELS = [0, 0.2, 0.4, 0.6, 0.8, 1.0], ["under 20%", "20-40%", "40-60%", "60-80%", "80-100%"]
lines = []


def say(text=""):
    print(text)
    lines.append(str(text))


def flood_bootstrap(d, stat):
    """95% interval of stat(d) from redrawing whole floods."""
    rng = np.random.default_rng(SEED)
    parts = [g for _, g in d.groupby("event")]
    vals = [stat(pd.concat([parts[i] for i in rng.integers(0, len(parts), len(parts))], ignore_index=True)) for _ in range(N_BOOT)]
    vals = np.array(vals, float)
    return np.nanpercentile(vals, [2.5, 97.5]), int(np.isnan(vals).sum())


def pct(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return f"{k} of {n} = {k / n:.1%} (95% CI {lo:.1%}-{hi:.1%})"


def check_h2():
    say("1. H2 WITH MY OWN HAND LABELS")
    h = pd.read_csv(ROOT / "data" / "hand_check_150.csv", dtype=SITE)
    h = h[h.group == "dark"]                                   # the 100 random dark cases, not the 9 added later
    j = h[h.label != "unclear"].copy()
    j["wrong"] = j.label.isin(WRONG)
    k, n = int(j.wrong.sum()), len(j)
    (lo, hi), _ = flood_bootstrap(j, lambda d: d.wrong.mean())
    wlo = proportion_confint(k, n, method="wilson")[0]
    say(f"  {len(h)} random dark cases, {len(h) - n} unclear, {n} judged")
    say(f"  wrong but alive, my labels:   {pct(k, n)}; flood bootstrap {lo:.1%}-{hi:.1%}")
    f = pd.read_csv(ROOT / "data" / "features.csv", dtype=SITE)
    t = f[(f.dev_test == "test") & (f.archive_dark == 1) & ~f.live_class.isin(["NO_LIVE_DATA", "UNRESOLVED"])]
    say(f"  classifier, all test floods:  {pct(int(t.live_class.isin(['FROZEN', 'UNDER_READ', 'IMPLAUSIBLE']).sum()), len(t))}")
    m = j.merge(f[["event", "site", "live_class"]], on=["event", "site"], how="left", validate="1:1")
    c = m.live_class.isin(["FROZEN", "UNDER_READ", "IMPLAUSIBLE"])
    say(f"  same {n} cases, classifier:    {int(c.sum())} wrong but alive; both agree on {int((c == m.wrong).sum())} of {n} "
        f"(classifier only {int((c & ~m.wrong).sum())}, me only {int((~c & m.wrong).sum())})")
    say(f"  H2 rule (at least 25%, lower bound at least 15%): {'met' if k / n >= .25 and wlo >= .15 else 'NOT met'} with my labels")
    say(f"  my labels: {j.label.value_counts().to_dict()}")


def load_pairs():
    v = pd.read_csv(ROOT / "results" / "vg_blankout.csv", dtype={"upstream": str, "downstream": str})
    v = v.dropna(subset=["crest_err_regress"]).copy()
    v["err"] = v.crest_err_regress.abs()
    v["size"] = pd.cut(v.rise_ft, RISE_BINS, labels=RISE_LABELS, right=False)
    return v


def check_range():
    say("\n2. HOW WIDE SHOULD THE VIRTUAL GAUGE'S RANGE BE?")
    v = load_pairs()
    say(f"  range used in the paper: {pct(int(v.crest_in_interval.astype(bool).sum()), len(v))} of crests inside (goal 85-95%)")
    v["half"] = np.nan
    for e in v.event.unique():                                 # width learned from the other floods, tested on this one
        train = v.loc[v.event != e, "err"]
        v.loc[v.event == e, "half"] = np.quantile(train, min(1, 0.9 * (1 + 1 / len(train))))
    v["inside"] = v.err <= v.half
    k = int(v.inside.sum())
    (lo, hi), _ = flood_bootstrap(v, lambda d: d.inside.mean())
    say(f"  new range, from the other floods: +/-{v.half.median():.1f} ft (from {v.half.min():.1f} to {v.half.max():.1f} by flood)")
    say(f"  crests inside: {pct(k, len(v))}; flood bootstrap {lo:.1%}-{hi:.1%}")
    say("  by size of rise:")
    for s, g in v.groupby("size", observed=False):
        say(f"    {s:<14} {pct(int(g.inside.sum()), len(g))}")
    worst = v.groupby("event").inside.agg(["sum", "size"]).query("size >= 10").assign(share=lambda d: d["sum"] / d["size"]).share
    say(f"  lowest flood with 10 or more pairs: {worst.idxmin()}, {worst.min():.0%} inside")
    cp = 57.92 - 39.61
    say(f"  Center Point, 4 July 2025: missed by {cp:.1f} ft, so {'inside' if cp <= v.half.max() else 'outside'} this range too")


def check_area():
    say("\n3. DOES THE ERROR GROW WHEN THE UPSTREAM BASIN IS MUCH SMALLER?")
    v = load_pairs()
    a = pd.read_csv(ROOT / "data" / "site_meta.csv", dtype=SITE).drop_duplicates("site").set_index("site").drainage_area_sqmi
    v["ratio"] = v.upstream.map(a) / v.downstream.map(a)
    ok = v[(v.ratio > 0) & (v.ratio <= 1)].copy()
    say(f"  {len(v)} pairs; {int(v.ratio.isna().sum())} with no drainage area and {int((v.ratio > 1).sum())} with a ratio over 100% left out; {len(ok)} used")
    ok["bin"] = pd.cut(ok.ratio, AREA_BINS, labels=AREA_LABELS)
    say(f"  {'upstream share':<16}{'pairs':>6}{'floods':>8}{'median error (ft)':>20}{'median rise (ft)':>19}{'copying (ft)':>14}")
    for b, g in ok.groupby("bin", observed=False):
        say(f"  {b:<16}{len(g):>6}{g.event.nunique():>8}{g.err.median():>20.2f}{g.rise_ft.median():>19.1f}{g.crest_err_transfer.abs().median():>14.2f}")
    gap = lambda d: d.loc[d.ratio < 0.6, "err"].median() - d.loc[d.ratio >= 0.6, "err"].median()
    (lo, hi), miss = flood_bootstrap(ok, gap)
    say(f"  under 60% minus 60% or more: {gap(ok):+.2f} ft (flood bootstrap {lo:+.2f} to {hi:+.2f}{f'; {miss} resamples had an empty group' if miss else ''})")
    rho = lambda d: spearmanr(d.ratio, d.err)[0]
    (lo, hi), _ = flood_bootstrap(ok, rho)
    say(f"  rank correlation, ratio vs error: {rho(ok):+.2f} (flood bootstrap {lo:+.2f} to {hi:+.2f}); below 0 = error grows as the share falls")
    r = spearmanr(ok.ratio, ok.rise_ft)[0]
    say(f"  rank correlation, ratio vs size of rise: {r:+.2f} (near 0 = the pattern is not just bigger floods)")


if __name__ == "__main__":
    check_h2()
    check_range()
    check_area()
    out = ROOT / "results" / "quick_checks.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\nwrote results/quick_checks.txt")
