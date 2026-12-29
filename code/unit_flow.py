"""Unit flow, step 2: does flood size measured as flow per square mile predict gauge failure?

Post hoc (added after mentor feedback, 13 Dec 2026). Follows the plan and amendments 1 and 2 in CHANGELOG.md, 28 Dec 2026.
Run from the project folder, in this order:
    python code/unit_flow.py --check    data quality only. Never shows which gauges failed.
    python code/unit_flow.py --fake     whole analysis on MADE-UP outcomes, to test the code. Saves nothing.
    python code/unit_flow.py --real     the real result. Run once the checks are settled.
Reads   data/features.csv, events.csv, site_meta.csv, site_meta_dev.csv, flow_annual_peaks.csv, flow_15min_max.csv
Writes (--real only)  data/unit_flow.csv, data/unit_flow_table.csv, data/unit_flow_models.csv

Choices the plan left open, fixed here before any result was seen:
  - several flow series at one gauge: the one with the most readings is used
  - several annual-peak records in the window: the highest is used
  - regulated check: a gauge-flood is regulated if its annual peak for that water year (or the latest earlier one)
    has the flag REGULATED or a dam-failure flag
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

DATA = Path(__file__).resolve().parent.parent / "data"
K = ["event", "site"]
OTHER = ["max_rise_1h_ft", "log10_area", "above_record"]
N_BOOT, SEED = 1000, 2026
GROUPS = ["lowest quarter", "2nd quarter", "3rd quarter", "top quarter, below top 5%", "top 5%"]


def read(name, **kw):
    p = DATA / name
    if not p.exists():
        sys.exit(f"missing data/{name}")
    return pd.read_csv(p, dtype={"site": str}, **kw)


def flags(s):
    return s.fillna("").str.upper().str.split("+")


def build():
    """One row per gauge-flood with its peak flow, where the peak came from, and q."""
    f = read("features.csv")
    area = pd.concat([read(n, usecols=K + ["drainage_area_sqmi"]) for n in ("site_meta.csv", "site_meta_dev.csv")])
    d = f.merge(area.drop_duplicates(K), on=K, how="left", validate="1:1")
    ev = pd.read_csv(DATA / "events.csv", parse_dates=["start", "end"]).set_index("event")
    # Peak dates are local. The census window (00:00 UTC on the start date to 00:00 UTC after the end date) runs, in
    # U.S. local time, from the evening before the start date to the evening of the end date.
    d["w0"], d["w1"] = d.event.map(ev.start) - pd.Timedelta(days=1), d.event.map(ev.end)
    wy = lambda t: t.dt.year + (t.dt.month >= 10)
    d["wy0"], d["wy1"] = wy(d.event.map(ev.start)), wy(d.event.map(ev.end))

    p = read("flow_annual_peaks.csv")
    p = p[p.unit.str.lower().eq("ft^3/s")].copy()
    for c in ("value", "year", "month", "day", "water_year"):
        p[c] = pd.to_numeric(p[c], errors="coerce")
    p = p.dropna(subset=["value", "water_year"])
    p["date"] = pd.to_datetime(p[["year", "month", "day"]], errors="coerce")
    p["m0"] = pd.to_datetime(dict(year=p.year, month=p.month, day=1), errors="coerce")
    p["m1"] = p.m0 + pd.offsets.MonthEnd(0)
    p["flags"] = flags(p.qualifier)

    x = d[K + ["w0", "w1"]].merge(p, on="site")
    exact = x.date.between(x.w0, x.w1)
    month = x.date.isna() & x.m0.notna() & (x.m0 <= x.w1) & (x.m1 >= x.w0)
    x = x[exact | month].assign(month_only=lambda t: t.date.isna())
    x = x.sort_values(["month_only", "value"], ascending=[True, False]).drop_duplicates(K)
    d = d.merge(x[K + ["value", "month_only", "qualifier"]].rename(columns={"value": "annual_cfs", "qualifier": "annual_flags"}), on=K, how="left")

    q = read("flow_15min_max.csv")
    q = q[q.unit.str.lower().eq("ft^3/s")].sort_values(["n_readings", "max_cfs"], ascending=False)
    d = d.merge(q.drop_duplicates(K)[K + ["max_cfs", "max_time_utc", "max_code", "n_readings", "weak"]], on=K, how="left")

    # MAXDAILYMEAN "peaks" are daily averages, so the higher 15-minute flow is used. The same if the 15-minute flow is
    # more than 10% above any other annual peak (then the listed peak is not this flood's highest flow).
    mean = d.annual_flags.fillna("").str.contains("MAXDAILYMEAN")
    use15 = d.max_cfs.notna() & (d.annual_cfs.isna() | (mean & (d.max_cfs >= d.annual_cfs)) | (d.max_cfs > 1.1 * d.annual_cfs))
    d["replaced"] = (use15 & d.annual_cfs.notna()).astype(int)
    d["source"] = np.where(use15, "15min", np.where(d.annual_cfs.notna(), "annual", "none"))
    d["peak_cfs"] = d.max_cfs.where(use15, d.annual_cfs)
    d["weak"] = ((d.source == "15min") & (d.weak == 1)).astype(int)

    best = p.sort_values("value", ascending=False).drop_duplicates(["site", "water_year"])       # one peak per water year
    y = d[K + ["wy0", "wy1"]].merge(best[["site", "water_year", "value", "flags"]], on="site")
    now = y[y.water_year.between(y.wy0, y.wy1)].groupby(K).value.max().rename("wy_peak_cfs")
    old = y[y.water_year < y.wy0].groupby(K).value.agg(["median", "size"])
    old = old["median"].where(old["size"] >= 10).rename("median_annual_cfs")
    last = y[y.water_year <= y.wy1].sort_values("water_year").drop_duplicates(K, keep="last")
    reg = last.set_index(K)["flags"].map(lambda t: int(any(v == "REGULATED" or "DAM" in v for v in t))).rename("regulated")
    d = d.merge(now, on=K, how="left").merge(old, on=K, how="left").merge(reg, on=K, how="left")

    ok = (d.peak_cfs > 0) & (d.drainage_area_sqmi > 0)
    d["q"] = (d.peak_cfs / d.drainage_area_sqmi).where(ok)
    d["log_q"] = np.log(d.q)
    d["log_q_upper"] = np.where(d.weak == 1, np.log((np.fmax(d.wy_peak_cfs, d.peak_cfs) / d.drainage_area_sqmi).where(ok)), d.log_q)
    d["log_ratio"] = np.log((d.peak_cfs / d.median_annual_cfs).where(ok & (d.median_annual_cfs > 0)))
    d["log_rise"] = np.log1p(d.rise_ft)
    return d


# ---------- model: logistic regression, flood-clustered errors, flood bootstrap
def newton(X, y, w, b):
    for _ in range(60):
        p = 1 / (1 + np.exp(-np.clip(X @ b, -35, 35)))
        H = (X * (w * p * (1 - p))[:, None]).T @ X
        try:
            step = np.linalg.solve(H, X.T @ (w * (y - p)))
        except np.linalg.LinAlgError:
            return b, None, False
        b = b + step
        if np.abs(step).max() < 1e-8:
            return b, H, True
        if np.abs(b).max() > 50:
            break
    return b, None, False


def fit(d, x, others=OTHER, fixed=False, boot=True):
    """Odds ratio of x per 1 SD, with a clustered interval and a flood-bootstrap interval."""
    if fixed:
        d = d[d.groupby("event").y.transform("sum") > 0]
    sd, y, g = d[x].std(), d.y.to_numpy(float), pd.factorize(d.event)[0]
    G = g.max() + 1
    Z = [(d[x] - d[x].mean()) / sd] + [(d[c] - d[c].mean()) / (d[c].std() or 1) for c in others]
    X = np.column_stack(Z + ([pd.get_dummies(d.event).to_numpy(float)] if fixed else [np.ones(len(d))])).astype(float)
    b, H, ok = newton(X, y, np.ones(len(y)), np.zeros(X.shape[1]))
    out = dict(rows=len(d), failures=int(y.sum()), floods=G, sd=sd)
    if not ok:
        return {**out, "note": "did not converge"}
    p = 1 / (1 + np.exp(-X @ b))
    S = np.zeros((G, X.shape[1]))
    np.add.at(S, g, X * (y - p)[:, None])
    iH = np.linalg.inv(H)
    se = np.sqrt((iH @ (S.T @ S) @ iH)[0, 0] * G / (G - 1))
    out.update(coef=b[0], or_sd=np.exp(b[0]), lo=np.exp(b[0] - 1.96 * se), hi=np.exp(b[0] + 1.96 * se), note="")
    if boot:
        rng, bs = np.random.default_rng(SEED), []
        for _ in range(N_BOOT):
            w = np.bincount(rng.integers(0, G, G), minlength=G)[g].astype(float)
            bb, _, good = newton(X, y, w, b)
            if good:
                bs.append(bb[0])
        out.update(blo=np.exp(np.percentile(bs, 2.5)), bhi=np.exp(np.percentile(bs, 97.5)), boot_ok=len(bs))
    return out


def show(name, r):
    if "or_sd" not in r:
        print(f"  {name:44s} {r['note']} ({r['rows']:,} rows, {r['failures']} failures)")
        return
    b = f"  bootstrap {r['blo']:.2f}-{r['bhi']:.2f}" if "blo" in r else ""
    print(f"  {name:44s} OR {r['or_sd']:.2f} ({r['lo']:.2f}-{r['hi']:.2f}){b}  [{r['rows']:,} rows, {r['failures']} failures, {r['floods']} floods]")


def group_table(d, label):
    cut = d.q.quantile([.25, .5, .75, .95]).to_numpy()
    g = np.searchsorted(cut, d.q, side="left")
    out = []
    for i, name in enumerate(GROUPS):
        s = d[g == i]
        k, n = int(s.y.sum()), len(s)
        lo, hi = proportion_confint(k, n, method="wilson") if n else (np.nan, np.nan)
        out.append(dict(basins=label, group=name, q_from=s.q.min(), q_to=s.q.max(), failed=k, gauges=n,
                        pct=100 * k / n if n else np.nan, ci_lo=100 * lo, ci_hi=100 * hi))
    return out


def analyse(d, fake):
    tag = "MADE-UP OUTCOMES, NOT A RESULT" if fake else "REAL OUTCOMES (post hoc)"
    print(f"\n===== {tag} =====")
    known = d[d.y.notna()]
    print("\nWhat the failed and healthy gauges have (all floods):")
    for v, name in ((1, "failed"), (0, "healthy")):
        s = known[known.y == v]
        print(f"  {name:8s} {len(s):5,} gauge-floods: usable q {int((s.q.notna() & (s.weak == 0)).sum()):,}, "
              f"WEAK {int((s.q.notna() & (s.weak == 1)).sum())}, no q {int(s.q.isna().sum())}  "
              f"| from annual peaks {int((s.source == 'annual').sum()):,}, 15-minute {int((s.source == '15min').sum()):,}")
    fl = known[known.y == 1]
    lost = int((fl.q.isna() | (fl.weak == 1)).sum())

    full = known.dropna(subset=["log_q", "log_rise"] + OTHER)
    main = full[full.weak == 0]
    t = known[(known.dev_test == "test") & known.q.notna() & (known.weak == 0)]
    rows = group_table(t, "all")
    third = pd.qcut(t.drainage_area_sqmi, 3, labels=["small", "medium", "large"])
    for lab in ("small", "medium", "large"):
        s = t[third == lab]
        rows += group_table(s, f"{lab} ({s.drainage_area_sqmi.min():.0f}-{s.drainage_area_sqmi.max():,.0f} sq mi)")
    tab = pd.DataFrame(rows)
    print("\nFailure rate by unit flow (test floods, WEAK left out; q in ft3/s per sq mi):")
    print(tab.round({"q_from": 1, "q_to": 1, "pct": 1, "ci_lo": 1, "ci_hi": 1}).to_string(index=False))

    print("\nMain models (all floods, same rows, odds ratio per 1 standard deviation):")
    A, B = fit(main, "log_rise"), fit(main, "log_q")
    show("A: feet of rise", A)
    show("B: unit flow q", B)
    res = [("A main: rise", A), ("B main: q", B)]
    verdict = "NOT SHOWN"
    if "or_sd" in B:
        per2 = np.exp(B["coef"] / B["sd"] * np.log(2))
        print(f"  each doubling of q multiplies the odds of failure by {per2:.2f}")
        up = int(B["lo"] > 1) + int(B["blo"] > 1)
        verdict = "HOLDS" if up == 2 else "SUGGESTIVE" if up == 1 else "OPPOSITE DIRECTION" if max(B["hi"], B["bhi"]) < 1 else "NOT SHOWN"
    if lost > len(fl) / 2:
        verdict = "CANNOT TELL (more than half of the failures are WEAK or have no q)"
    print(f"  failures WEAK or without q: {lost} of {len(fl)}")
    print(f"  VERDICT: {verdict}{'   <- made-up outcomes' if fake else ''}")

    print("\nChecks (cannot change the verdict):")
    ann = main[main.source == "annual"]
    for name, df, x, kw in [
            ("all rows, WEAK included", full, "log_q", {}),
            ("WEAK set to that year's annual peak", full, "log_q_upper", {}),
            ("annual-peak rows only", ann, "log_q", {}),
            ("test floods only", main[main.dev_test == "test"], "log_q", {}),
            ("no regulated peaks", main[main.regulated != 1], "log_q", {}),
            ("without fastest 1-hour rise", main, "log_q", {"others": OTHER[1:]}),
            ("flood fixed effects", main, "log_q", {"fixed": True, "boot": False}),
            ("flood ratio instead of q", main.dropna(subset=["log_ratio"]), "log_ratio", {})]:
        r = fit(df, x, **kw)
        show(name, r)
        res.append((name, r))
    return tab, pd.DataFrame([{"model": n, **r} for n, r in res]), verdict


def check(d):
    d = d.drop(columns=["fail", "archive_dark", "live_class", "hand_label"])
    print(f"{len(d):,} gauge-floods. Peak from: {d.source.value_counts().to_dict()}")
    print(f"no drainage area {int(d.drainage_area_sqmi.isna().sum())}; zero or negative flow {int((d.peak_cfs <= 0).sum())}; "
          f"usable q {int(d.q.notna().sum()):,}; WEAK {int(d.weak.sum())}; regulated {int((d.regulated == 1).sum()):,}; "
          f"flood ratio available {int(d.log_ratio.notna().sum()):,}")
    p = read("flow_annual_peaks.csv")
    print(f"annual peaks replaced by a higher 15-minute flow: {int(d.replaced.sum())}")
    print("annual-peak flags:", flags(p.qualifier).explode().replace("", "none").value_counts().head(20).to_dict())
    print("units:", p.unit.value_counts(dropna=False).to_dict(), read("flow_15min_max.csv").unit.value_counts(dropna=False).to_dict())
    print("annual-peak records per gauge and water year:", p.groupby(["site", "water_year"]).size().value_counts().head(4).to_dict())
    b = d[(d.source == "annual") & (d.max_cfs > 0) & (d.month_only != True)]  # noqa: E712
    r = b.max_cfs / b.annual_cfs
    print(f"\n15-minute highest / annual peak, same flood, {len(b):,} gauge-floods: median {r.median():.3f}, "
          f"within 10% for {100 * r.between(.9, 1.1).mean():.0f}%, 15-minute more than 10% higher for {int((r > 1.1).sum())}")
    cols = ["event", "site", "peak_cfs", "drainage_area_sqmi", "q", "source", "weak", "annual_flags", "max_code"]
    fmt = lambda t: t[cols].round({"q": 1, "drainage_area_sqmi": 2}).fillna("").to_string(index=False)
    print("\nq percentiles:", d.q.quantile([.01, .25, .5, .75, .95, .99, 1]).round(2).to_dict())
    print("\n20 largest q, check by hand on the USGS site:\n" + fmt(d.nlargest(20, "q")))
    m = d[d.month_only == True]  # noqa: E712
    print(f"\nannual peaks with no day, check by hand ({len(m)}):\n" + (fmt(m.head(40)) if len(m) else "none"))
    print("\n15-minute more than 10% above the annual peak (largest 10):\n"
          + b.assign(times=r).nlargest(10, "times")[["event", "site", "annual_cfs", "max_cfs", "times", "max_code"]].round(2).to_string(index=False))
    h = d[(d.site == "08165500") & (d.event == "texas")]
    print(f"\nHunt: q = {h.q.iloc[0]:.1f} (expected about 813), source {h.source.iloc[0]}, weak {h.weak.iloc[0]}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    for x in ("check", "fake", "real"):
        g.add_argument("--" + x, action="store_true")
    a = ap.parse_args()
    d = build()
    if a.check:
        return check(d)
    if a.fake:                                  # outcomes invented from random numbers; the real ones are thrown away
        rng = np.random.default_rng(7)
        known, d = d.fail.notna(), d.drop(columns=["fail"])
        z = lambda s: ((s - s.mean()) / s.std()).fillna(0)
        for name, beta in (("no effect planted", 0.0), ("odds ratio 2.0 per SD planted", np.log(2))):
            print(f"\n########## {name}")
            eta = -3.9 + beta * z(d.log_q) + .5 * d.above_record.astype(float).fillna(0)
            analyse(d.assign(y=np.where(known, rng.random(len(d)) < 1 / (1 + np.exp(-eta)), np.nan)), fake=True)
        return
    d["y"] = d.fail
    tab, mod, verdict = analyse(d, fake=False)
    keep = K + ["dev_test", "drainage_area_sqmi", "peak_cfs", "source", "annual_flags", "month_only", "max_code", "weak", "regulated",
                "median_annual_cfs", "wy_peak_cfs", "q", "fail"]
    d[keep].to_csv(DATA / "unit_flow.csv", index=False)
    tab.round(3).to_csv(DATA / "unit_flow_table.csv", index=False)
    mod.assign(verdict=np.where(mod.model == "B main: q", verdict, "")).round(4).to_csv(DATA / "unit_flow_models.csv", index=False)
    print("\nwrote data/unit_flow.csv, data/unit_flow_table.csv, data/unit_flow_models.csv")


if __name__ == "__main__":
    main()