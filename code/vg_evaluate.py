"""RadioSilence Hours 95-98: test the virtual gauge on TEST floods, on Center Point, with intervals, and decide K5.

Run from the project folder, after fit_vg.py (Hour 94):   python code/vg_evaluate.py
Reads   data/vg_models.json        (Hour 94: lag, coefficients, residual range, fitted on TRAINING floods only)
        data/train_summary.csv     (Hour 93: which pair-floods are kept, and their role)
        data/events.csv            (flood windows: start 00:00 UTC to end + 1 day, as in the census)
        data/raw/<event>/<site>.csv  (USGS archive for the flood: the truth the blank-out hides)
Writes  results/vg_blankout.csv     one row per test pair-flood: errors of every method, interval coverage
        results/vg_center_point.csv the real-failure estimate (Hour 96)
        results/vg_summary.csv      method summary, K5 inputs and verdict

Hour 95, blank-out (test floods, both gauges healthy): hide the downstream gauge from the start of its rise to
  its crest. Rise start = the lowest reading in the 48 h before the crest (the last one, if tied).
  Methods (all use only the upstream gauge and the downstream value at the rise start, except the oracle):
    persist    D(t) = D(t0)                                    hold the last value
    transfer   D(t) = D(t0) + U(t - lag) - U(t0 - lag)         copy the upstream change (pilot's naive method)
    regress    D(t) = model(U(t - lag))                        the Hour 94 model (linear or quadratic)
    oracle     straight line from D(t0) to the true crest     uses the future: a reference, never a method
  The lag is the Hour 94 training lag for every method. RMSE over the hidden points; crest error = estimate
  minus truth at the true crest time (ft).
Hour 96, real failure: Kerrville -> Center Point model, 4 Jul 2025. Estimated crest = highest model value on
  4 Jul, compared with the 39.61 ft survey crest (12:30 UTC) and the ~21 ft the live feed reported.
Hour 97, uncertainty: 90% prediction interval = estimate + [5th, 95th percentile of training residuals].
  Coverage = share of hidden points (and of crests) inside it; the target is about 90%.
Hour 98, K5 (guide Part 5, H4):
  Supported     median |crest error| of regress <= 2 ft, bootstrap 95% CI upper bound <= 3 ft, AND regress
                beats both hold-last-value and naive transfer (smaller |crest error|) in >= 80% of test pairs
  Contradicted  median |crest error| > 5 ft, or regress not better than naive transfer
                (beats it in fewer than half the pairs)
  Unresolved    anything between: report error by river size and rise speed
  Bootstrap: 1,000 resamples of whole floods (seed 2026).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
from fit_vg import grid  # noqa: E402  (same 15-min grid as the model fit)

ROOT = CODE.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
METHODS = ["persist", "transfer", "regress", "oracle"]
N_BOOT, SEED = 1000, 2026
STEP = pd.Timedelta(minutes=15)
CP_KEY = "08166200_08166250|texas"
CP_SURVEY_FT, CP_SURVEY_T = 39.61, pd.Timestamp("2025-07-04 12:30", tz="UTC")
CP_LIVE_NOTE = "live feed peaked at 30.51 ft, then read about 19-21 ft"


def window(ev, events):
    e = events.loc[ev]
    return pd.Timestamp(e.start, tz="UTC"), pd.Timestamp(e.end, tz="UTC") + pd.Timedelta(days=1)


def load(ev, site, a, b, pad_h=13):
    p = DATA / "raw" / ev / f"{site}.csv"
    if not p.is_file():
        return None
    g = grid(p)
    return None if g is None else g[(g.index >= a - pd.Timedelta(hours=pad_h)) & (g.index <= b)]


def predict(m, u):
    """Model estimate from the lagged upstream series (NaN where upstream is missing)."""
    c = m[m["chosen"]]["coef"]
    return pd.Series(np.polynomial.polynomial.polyval(u.to_numpy(), c), index=u.index)


def blankout(m, u, d, a, b):
    """One test pair-flood. Returns a dict of results, or a reason string."""
    idx = u.index.union(d.index)
    u, d = u.reindex(idx), d.reindex(idx)
    dw = d[(d.index >= a) & (d.index <= b)].dropna()
    if len(dw) < 8:
        return "downstream has too few readings in the flood"
    tc = dw.idxmax()
    before = dw[(dw.index >= tc - pd.Timedelta(hours=48)) & (dw.index <= tc)]
    t0 = before[::-1].idxmin()
    if dw[tc] - dw[t0] < 1 or tc <= t0:
        return "no rise to hide"
    ulag = u.shift(int(m["lag_steps"]))
    if np.isnan(ulag.get(t0, np.nan)):
        return "upstream missing at the rise start"
    hid = d[(d.index > t0) & (d.index <= tc)]
    est = {"persist": pd.Series(d[t0], index=hid.index),
           "transfer": d[t0] + ulag[hid.index] - ulag[t0],
           "regress": predict(m, ulag[hid.index]),
           "oracle": pd.Series(d[t0] + (dw[tc] - d[t0]) * ((hid.index - t0) / (tc - t0)).to_numpy(dtype=float), index=hid.index)}
    r = {"rise_start_utc": t0, "crest_utc": tc, "d_start_ft": round(float(d[t0]), 2), "true_crest_ft": round(float(dw[tc]), 2),
         "rise_ft": round(float(dw[tc] - d[t0]), 2), "rise_h": round((tc - t0).total_seconds() / 3600, 2),
         "hidden_points": int(hid.notna().sum())}
    for k, e in est.items():
        ok = e.notna() & hid.notna()
        r[f"rmse_{k}"] = round(float(np.sqrt(np.mean((e[ok] - hid[ok]) ** 2))), 3) if ok.any() else np.nan
        r[f"crest_err_{k}"] = round(float(e.get(tc, np.nan) - dw[tc]), 3) if not np.isnan(e.get(tc, np.nan)) else np.nan
    c = m[m["chosen"]]
    lo, hi = est["regress"] + c["resid_p05_ft"], est["regress"] + c["resid_p95_ft"]
    ok = est["regress"].notna() & hid.notna()
    r["coverage_90"] = round(float(((hid[ok] >= lo[ok]) & (hid[ok] <= hi[ok])).mean()), 3) if ok.any() else np.nan
    r["crest_in_interval"] = bool(lo.get(tc, np.nan) <= dw[tc] <= hi.get(tc, np.nan)) if not np.isnan(lo.get(tc, np.nan)) else np.nan
    return r


def k5(rows, floods_boot):
    a = rows["crest_err_regress"].abs()
    med = float(a.median())
    hi = float(np.percentile(floods_boot, 97.5))
    beats_both = float(np.mean((a < rows["crest_err_persist"].abs()) & (a < rows["crest_err_transfer"].abs())))
    beats_tr = float(np.mean(a < rows["crest_err_transfer"].abs()))
    if med > 5 or beats_tr < 0.5:
        v = "CONTRADICTED"
    elif med <= 2 and hi <= 3 and beats_both >= 0.8:
        v = "SUPPORTED"
    else:
        v = "UNRESOLVED"
    return v, med, hi, beats_both, beats_tr


def main():
    models = json.loads((DATA / "vg_models.json").read_text(encoding="utf-8"))
    s = pd.read_csv(DATA / "train_summary.csv", dtype={"upstream": str, "downstream": str})
    s = s[s.keep]
    events = pd.read_csv(DATA / "events.csv").set_index("event")
    RESULTS.mkdir(exist_ok=True)

    # ---------------- Hour 95 + 97: blank-outs on test floods
    rows, skipped = [], {}
    for r in s[s.role == "blankout"].itertuples():
        key = f"{r.pair_id}|{r.event}"
        m = models.get(key)
        if m is None:
            skipped["no model (Hour 94)"] = skipped.get("no model (Hour 94)", 0) + 1
            continue
        a, b = window(r.event, events)
        u, d = load(r.event, r.upstream, a, b), load(r.event, r.downstream, a, b, pad_h=0)
        if u is None or d is None:
            skipped["no archive file"] = skipped.get("no archive file", 0) + 1
            continue
        out = blankout(m, u, d, a, b)
        if isinstance(out, str):
            skipped[out] = skipped.get(out, 0) + 1
            continue
        rows.append({"pair_id": r.pair_id, "event": r.event, "upstream": r.upstream, "downstream": r.downstream,
                     "model": m["chosen"], "lag_h": m["lag_h"], **out})
    bo = pd.DataFrame(rows)
    bo.to_csv(RESULTS / "vg_blankout.csv", index=False)
    print(f"blank-out tests: {len(bo)} pair-floods on {bo.event.nunique() if len(bo) else 0} test floods; skipped: {skipped}")
    if bo.empty:
        sys.exit("no blank-out could be run")

    summ = []
    for k in METHODS:
        e = bo[f"crest_err_{k}"]
        summ.append({"method": k, "pairs": int(e.notna().sum()), "median_abs_crest_err_ft": round(float(e.abs().median()), 2),
                     "median_crest_err_ft": round(float(e.median()), 2), "median_rmse_ft": round(float(bo[f"rmse_{k}"].median()), 2)})
    sm = pd.DataFrame(summ)
    print("\n" + sm.to_string(index=False) + "\n(oracle uses the true crest: a reference only)")
    print(f"\n90% interval (regress): coverage over hidden points {bo.coverage_90.mean():.1%}, "
          f"crests inside the interval {bo.crest_in_interval.astype(float).mean():.1%} (target ~90%)")

    # ---------------- Hour 98: K5 with a flood bootstrap
    floods = sorted(bo.event.unique())
    rng = np.random.default_rng(SEED)
    boot = []
    for _ in range(N_BOOT):
        pick = rng.choice(floods, size=len(floods), replace=True)
        x = pd.concat([bo[bo.event == ev] for ev in pick])
        boot.append(float(x.crest_err_regress.abs().median()))
    verdict, med, hi, both, tr = k5(bo, boot)
    lo = float(np.percentile(boot, 2.5))
    print(f"\nK5 inputs: median |crest error| of the fitted model {med:.2f} ft (95% flood-bootstrap CI {lo:.2f}-{hi:.2f}); "
          f"beats hold-last AND naive transfer in {both:.0%} of test pairs; beats naive transfer in {tr:.0%}")
    print(f"K5 by the Part 5 rule: {verdict}")
    by = bo.assign(size=pd.cut(bo.rise_ft, [0, 10, 20, 1e9], labels=["rise < 10 ft", "10-20 ft", "> 20 ft"]),
                   speed=pd.cut(bo.rise_ft / bo.rise_h.clip(lower=0.25), [0, 1, 3, 1e9], labels=["< 1 ft/h", "1-3 ft/h", "> 3 ft/h"]))
    print("\nmedian |crest error| of the fitted model by rise size and speed (for an unresolved verdict):")
    print(by.groupby("size", observed=True).crest_err_regress.apply(lambda x: x.abs().median()).round(2).to_string())
    print(by.groupby("speed", observed=True).crest_err_regress.apply(lambda x: x.abs().median()).round(2).to_string())

    # ---------------- Hour 96: Center Point, a real failure
    cp = models.get(CP_KEY)
    cp_row = {}
    if cp is None:
        print("\nCenter Point: no Kerrville -> Center Point model in vg_models.json")
    else:
        a, b = window("texas", events)
        u = load("texas", "08166200", a, b)
        est = predict(cp, u.shift(int(cp["lag_steps"])))
        day = est[(est.index >= pd.Timestamp("2025-07-04 06:00", tz="UTC")) & (est.index <= pd.Timestamp("2025-07-04 20:00", tz="UTC"))].dropna()
        t_hat, v_hat = day.idxmax(), float(day.max())
        c = cp[cp["chosen"]]
        cp_row = {"model": cp["chosen"], "lag_h": cp["lag_h"], "estimated_crest_ft": round(v_hat, 2),
                  "estimated_crest_utc": t_hat, "interval_90_ft": f"{v_hat + c['resid_p05_ft']:.2f} to {v_hat + c['resid_p95_ft']:.2f}",
                  "survey_crest_ft": CP_SURVEY_FT, "survey_crest_utc": CP_SURVEY_T,
                  "error_vs_survey_ft": round(v_hat - CP_SURVEY_FT, 2),
                  "timing_error_h": round((t_hat - CP_SURVEY_T).total_seconds() / 3600, 2), "live_feed": CP_LIVE_NOTE}
        pd.DataFrame([cp_row]).to_csv(RESULTS / "vg_center_point.csv", index=False)
        print(f"\nCenter Point, 4 Jul 2025 (real failure): estimated crest {v_hat:.2f} ft at {t_hat:%H:%M} UTC "
              f"(90% interval {cp_row['interval_90_ft']} ft) vs survey {CP_SURVEY_FT} ft at 12:30 UTC "
              f"-> error {cp_row['error_vs_survey_ft']:+.2f} ft, {cp_row['timing_error_h']:+.2f} h; {CP_LIVE_NOTE}")

    reg = sm.method == "regress"                        # K5 is about the fitted model
    sm["k5_verdict"] = np.where(reg, verdict, "")
    sm["k5_median_abs_crest_err_ci"] = np.where(reg, f"{lo:.2f}-{hi:.2f}", "")
    sm["k5_beats_both_share"] = np.where(reg, f"{both:.3f}", "")
    sm.to_csv(RESULTS / "vg_summary.csv", index=False)
    print("\nwrote results/vg_blankout.csv, results/vg_center_point.csv, results/vg_summary.csv")


if __name__ == "__main__":
    main()