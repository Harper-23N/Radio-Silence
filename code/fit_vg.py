"""RadioSilence Hour 94: fit the stage-to-stage virtual-gauge model for every pair, on TRAINING floods only.

Run from the project folder, after pull_training.py:   python code/fit_vg.py
Reads   data/train_summary.csv  (Hour 93: kept pair-floods and their usable training floods)
        data/train/<pair_id>/<site>_<peak date>.csv
Writes  data/vg_models.json     one model per pair-flood (key "pair_id|event")
        data/vg_models.csv      the same, one row each, for checking by eye

For each pair-flood (its own training floods, all before its test flood):
  1. Put both gauges on a 15-min grid (straight line between readings; gaps > 90 min stay empty).
  2. Lag = the shift (0-12 h, 15-min steps) that maximises the correlation of 15-min CHANGES,
     upstream(t - lag) vs downstream(t), pooled over all training floods (as in the pilot's best_lag).
  3. Fit  linear:    D(t) = a + b * U(t - lag)
          quadratic: D(t) = a + b * U(t - lag) + c * U(t - lag)^2      (least squares, all training points)
  4. Use LINEAR for every pair (pre-test decision, Hour 94, 6 Dec 2026): of 155 pairs where the quadratic won
     leave-one-flood-out, 104 curved downward and 62 turned over inside their own training range, so they
     would predict a LOWER downstream stage for a bigger upstream flood. The quadratic is still fitted and
     saved (with its leave-one-flood-out errors) for a sensitivity check; "quad_would_win" records the old rule.
  5. Save coefficients, lag, training RMSE and the residual 5th/95th percentiles (for Hour 103's intervals).
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
STEP = pd.Timedelta(minutes=15)
MAX_GAP = pd.Timedelta(minutes=90)
MAX_LAG_STEPS = 48            # 12 h, the Hour 92 travel-time limit
TIE_FT = 0.1


def grid(path):
    """Series on a 15-min grid over the file's 3-day window; NaN where readings are > 90 min apart."""
    d = pd.read_csv(path)
    v = pd.to_numeric(d.value_ft, errors="coerce")
    s = pd.Series(v.values, index=pd.to_datetime(d.time_utc, utc=True, format="ISO8601", errors="coerce"))
    s = s[s.index.notna()].dropna()
    s = s.groupby(level=0).mean().sort_index()
    s.index = s.index.as_unit("ns")                    # pandas 3 may store microseconds; asi8 below must be ns
    if len(s) < 2:
        return None
    g = pd.date_range(s.index[0].ceil("15min"), s.index[-1].floor("15min"), freq=STEP).as_unit("ns")
    if len(g) < 2:
        return None
    t = s.index.asi8.astype("float64")
    out = np.interp(g.asi8.astype("float64"), t, s.to_numpy())
    nxt = np.searchsorted(s.index.asi8, g.asi8, side="left")          # first reading at or after each step
    prv = np.clip(nxt - 1, 0, len(s) - 1)
    nxt = np.clip(nxt, 0, len(s) - 1)
    exact = s.index.asi8[nxt] == g.asi8
    span = (s.index.asi8[nxt] - s.index.asi8[prv])
    out[(~exact) & (span > MAX_GAP.value)] = np.nan
    return pd.Series(out, index=g)


def load_floods(r):
    """[(U grid, D grid, D peak date)] for the pair-flood's usable training floods."""
    floods = []
    for pk in [x.strip() for x in str(r.usable_peaks).split(";") if x.strip()]:
        f = DATA / "train" / r.pair_id
        u, d = grid(f / f"{r.upstream}_{pk}.csv"), grid(f / f"{r.downstream}_{pk}.csv")
        if u is None or d is None:
            continue
        idx = u.index.union(d.index)
        floods.append((u.reindex(idx), d.reindex(idx), pk))
    return floods


def best_lag(floods):
    """Lag (steps) maximising the pooled correlation of 15-min changes, U(t - lag) vs D(t)."""
    best, lag = -2.0, 0
    for L in range(MAX_LAG_STEPS + 1):
        x = np.concatenate([u.diff().shift(L).to_numpy() for u, _, _ in floods])
        y = np.concatenate([d.diff().to_numpy() for _, d, _ in floods])
        ok = ~(np.isnan(x) | np.isnan(y))
        if ok.sum() < 20:
            continue
        x, y = x[ok], y[ok]
        sxx, syy = float((x * x).sum()), float((y * y).sum())
        if sxx and syy:
            c = float((x * y).sum()) / np.sqrt(sxx * syy)
            if c > best:
                best, lag = c, L
    return lag, best


def xy(floods, lag, skip=None):
    xs, ys = [], []
    for i, (u, d, _) in enumerate(floods):
        if i == skip:
            continue
        x, y = u.shift(lag).to_numpy(), d.to_numpy()
        ok = ~(np.isnan(x) | np.isnan(y))
        xs.append(x[ok])
        ys.append(y[ok])
    return np.concatenate(xs), np.concatenate(ys)


def fit(x, y, deg):
    """Least-squares polynomial; coefficients lowest power first [a, b(, c)]."""
    if len(x) < deg + 2 or np.ptp(x) == 0:
        return None
    return list(np.polynomial.polynomial.polyfit(x, y, deg))


def predict(coef, x):
    return np.polynomial.polynomial.polyval(x, coef)


def lofo_crest_errors(floods, lag, deg):
    """Leave one training flood out: predicted minus true downstream crest (ft), for each held-out flood."""
    errs = []
    for i, (u, d, _) in enumerate(floods):
        x, y = xy(floods, lag, skip=i)
        coef = fit(x, y, deg)
        if coef is None or d.isna().all():
            continue
        t = d.idxmax()
        ux = u.shift(lag).get(t)
        if ux is None or np.isnan(ux):
            continue
        errs.append(float(predict(coef, ux) - d.max()))
    return errs


def main():
    s = pd.read_csv(DATA / "train_summary.csv", dtype={"upstream": str, "downstream": str})
    s = s[s.keep]
    models, rows = {}, []
    for n, r in enumerate(s.itertuples(), 1):
        floods = load_floods(r)
        key = f"{r.pair_id}|{r.event}"
        if len(floods) < 3:
            rows.append({"key": key, "pair_id": r.pair_id, "event": r.event, "role": r.role,
                         "n_floods": len(floods), "chosen": "", "note": "fewer than 3 readable training floods"})
            continue
        lag, corr = best_lag(floods)
        x, y = xy(floods, lag)
        m = {"pair_id": r.pair_id, "event": r.event, "role": r.role, "upstream": r.upstream,
             "downstream": r.downstream, "train_peaks": [p for _, _, p in floods], "n_floods": len(floods),
             "n_points": int(len(x)), "lag_steps": lag, "lag_h": lag * 0.25, "lag_corr": round(corr, 3),
             "travel_h_hour83": r.travel_h}
        lofo = {}
        for name, deg in (("linear", 1), ("quadratic", 2)):
            coef = fit(x, y, deg)
            if coef is None:
                continue
            res = y - predict(coef, x)
            e = lofo_crest_errors(floods, lag, deg)
            lofo[name] = float(np.median(np.abs(e))) if e else np.inf
            m[name] = {"coef": [round(float(c), 6) for c in coef], "train_rmse_ft": round(float(np.sqrt(np.mean(res ** 2))), 3),
                       "resid_p05_ft": round(float(np.percentile(res, 5)), 3),
                       "resid_p95_ft": round(float(np.percentile(res, 95)), 3),
                       "lofo_crest_err_ft": [round(v, 2) for v in e],
                       "lofo_median_abs_crest_err_ft": round(lofo[name], 2) if np.isfinite(lofo[name]) else None}
        if "linear" not in m:
            rows.append({"key": key, "pair_id": r.pair_id, "event": r.event, "role": r.role,
                         "n_floods": len(floods), "chosen": "", "note": "could not fit (no variation upstream)"})
            continue
        m["quad_would_win"] = bool("quadratic" in lofo and lofo["quadratic"] < lofo["linear"] - TIE_FT)
        m["chosen"] = "linear"                                  # pre-test decision: see docstring step 4
        models[key] = m
        c = m[m["chosen"]]
        rows.append({"key": key, "pair_id": r.pair_id, "event": r.event, "role": r.role, "n_floods": len(floods),
                     "lag_h": m["lag_h"], "lag_corr": m["lag_corr"], "travel_h_hour83": r.travel_h,
                     "chosen": m["chosen"], "quad_would_win": m["quad_would_win"], "train_rmse_ft": c["train_rmse_ft"],
                     "lofo_median_abs_crest_err_ft": c["lofo_median_abs_crest_err_ft"], "note": ""})
        if n % 50 == 0:
            print(f"  {n}/{len(s)} pair-floods", flush=True)

    (DATA / "vg_models.json").write_text(json.dumps(models, indent=1), encoding="utf-8")
    t = pd.DataFrame(rows)
    t.to_csv(DATA / "vg_models.csv", index=False)
    f = t[t.chosen != ""]
    print(f"\nfitted {len(f)} of {len(s)} pair-floods ({f.pair_id.nunique()} pairs); "
          f"not fitted: {len(t) - len(f)}")
    print(f"chosen: {f.chosen.value_counts().to_dict()} (quadratic would have won under the old rule: "
          f"{int(f.quad_would_win.fillna(False).astype(bool).sum())})")
    print(f"lag (h): median {f.lag_h.median():.2f}, at the 12 h limit: {int((f.lag_h >= 12).sum())}; "
          f"median lag correlation {f.lag_corr.median():.2f}")
    print(f"lag vs Hour 83 travel time: correlation {f[['lag_h', 'travel_h_hour83']].corr().iloc[0, 1]:.2f}")
    print(f"training RMSE (ft): median {f.train_rmse_ft.median():.2f}")
    print(f"leave-one-flood-out crest error (ft, median of |error|): median over pairs "
          f"{f.lofo_median_abs_crest_err_ft.median():.2f}; pairs within 2 ft: "
          f"{int((f.lofo_median_abs_crest_err_ft <= 2).sum())} of {len(f)}")
    cp = models.get("08166200_08166250|texas")
    if cp:
        c = cp[cp["chosen"]]
        print(f"\nKerrville -> Center Point: lag {cp['lag_h']} h (corr {cp['lag_corr']}), {cp['chosen']} "
              f"coef {c['coef']}, training RMSE {c['train_rmse_ft']} ft, "
              f"LOFO crest errors {c['lofo_crest_err_ft']}")
    print("wrote data/vg_models.json, data/vg_models.csv")


if __name__ == "__main__":
    main()