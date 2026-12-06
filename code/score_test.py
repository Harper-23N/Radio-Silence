"""RadioSilence Hours 102-103: score the one-time test run (results/test_alarms.csv), with flood-bootstrap intervals.

Run from the project folder, AFTER the test-run output is committed:   python code/score_test.py
Reads   results/test_alarms.csv, results/test_windows.csv  (Hour 101, committed)
        data/features.csv (fail), data/census_live.csv (live class, archive gaps, NWS IDs),
        data/raw/<event>/<site>.csv (crest times), data/live/<event>/<nwsli>.csv (calm days, silences)
Writes  results/table3_test.csv       Table 3: each method, value (95% flood-bootstrap interval)
        results/test_bootstrap.csv    every resample's scores (for the Hour 103 plot)
        results/test_episodes.csv     the failure episodes and which methods hit them (error analysis)

Definitions are those of metrics.py (fixed before the development scoring, Hour 87), applied to test floods:
  Failure episode  archive dark gap in the rise or crest (census_live.csv archive_gap_results_json,
                   in_rise or spans_peak) on a gauge-flood with fail = 1 whose live class is not
                   LIVE_PRESENT or NO_LIVE_DATA (census live_class).
  Hit              an alarm from 1 h before to 2 h after the episode starts.  True alarm: an alarm episode on
                   a failed gauge from 1 h before an episode's start to its end.  Calm gauge-days: live-data
                   days on fail = 0 gauge-floods.  Lead: USGS archive crest time minus the first hit.
Bootstrap: 1,000 resamples of whole FLOODS with replacement (seed 2026); 95% interval = 2.5th-97.5th
percentiles. Paired: share of resamples in which the detector's F1 is higher than each baseline's.
Sensitivity (paper/test_analysis_plan.md, written before the run): silence-based alarms (detector SILENT,
SILENCE_ONLY, PLAIN_FLAG) whose silence began in a shared ingest gap are removed and everything re-scored.
The H3 verdict (K4, Part 5) uses the PRIMARY result only.
"""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import metrics  # noqa: E402

ROOT = CODE.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
METHODS = ["DETECTOR", "PLAIN_FLAG", "RANGE_CHECK", "SILENCE_ONLY"]
BASELINES = METHODS[1:]
N_BOOT, SEED = 1000, 2026
EARLY, HIT = pd.Timedelta(hours=metrics.EARLY_H), pd.Timedelta(hours=metrics.HIT_H)
SILENCE_MIN, CHAIN_MIN, CLUSTER_N = 30, 15, 5


def committed(path):
    def git(*a):
        return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    rel = path.relative_to(ROOT).as_posix()
    return bool(git("log", "-1", "--format=%H", "--", rel)) and not git("status", "--porcelain", "--", rel)


# ---------------------------------------------------------------- truth for the test floods
def load_times(event, nwsli):
    """(all row times, valid-reading times) of a live file, sorted; None if missing."""
    p = DATA / "live" / event / f"{nwsli}.csv"
    if not isinstance(nwsli, str) or not p.is_file():
        return None
    d = pd.read_csv(p, usecols=["time_utc", "value_ft"], encoding="utf-8-sig")
    t = pd.to_datetime(d.time_utc, utc=True, errors="coerce")
    ok = t.notna()
    valid = t[ok & pd.to_numeric(d.value_ft, errors="coerce").notna()]
    return t[ok].sort_values(), valid.drop_duplicates().sort_values()


def truth_and_silences(win):
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    f = f[f.dev_test == "test"]
    live = pd.read_csv(DATA / "census_live.csv", dtype={"site": str}).set_index(["event", "site"])
    fail = {(x.event, x.site): x.fail for x in f.itertuples()}
    eps, skipped = [], {}
    calm = {}                                           # flood -> calm gauge-days
    silences = []                                       # (event, nwsli, silence start) for the ingest-gap rule
    for n, x in enumerate(f.itertuples(), 1):
        key = (x.event, x.site)
        if key not in win:
            continue
        start, end = win[key]
        nwsli = live.nwsli.get(key)
        tt = load_times(x.event, nwsli)
        if tt is not None:
            t_all, t_ok = tt
            w = t_all[(t_all >= start) & (t_all <= end)]
            if x.fail == 0 and len(w) > 1:
                calm[x.event] = calm.get(x.event, 0.0) + (w.max() - w.min()).total_seconds() / 86400
            v = t_ok[(t_ok >= start) & (t_ok <= end)]
            if len(v):
                gaps = v.diff()
                for t0 in v.shift(1)[gaps > pd.Timedelta(minutes=SILENCE_MIN)]:
                    silences.append((x.event, nwsli, t0))
                if end - v.iloc[-1] > pd.Timedelta(minutes=SILENCE_MIN):
                    silences.append((x.event, nwsli, v.iloc[-1]))
        if x.fail == 1:
            cls = live.live_class.get(key)
            cls = cls if isinstance(cls, str) else None
            if cls in metrics.NOT_DETECTABLE:
                skipped[cls] = skipped.get(cls, 0) + 1
            else:
                js = live.archive_gap_results_json.get(key)
                for g in json.loads(js) if isinstance(js, str) and js.strip() else []:
                    if g.get("in_rise") or g.get("spans_peak"):
                        eps.append({"event": x.event, "site": x.site, "start": pd.Timestamp(g["start_utc"]),
                                    "end": pd.Timestamp(g["end_utc"]), "class": cls or "unknown"})
        if n % 1000 == 0:
            print(f"  read {n}/{len(f)} gauge-floods", flush=True)
    episodes = pd.DataFrame(eps, columns=["event", "site", "start", "end", "class"])
    crest = {}
    for e in episodes[["event", "site"]].drop_duplicates().itertuples():
        a, b = win[(e.event, e.site)]
        crest[(e.event, e.site)] = metrics.archive_crest(e.event, e.site, a, b)
    return {"episodes": episodes, "fail": fail, "calm": calm, "crest": crest, "skipped": skipped}, silences


def ingest_clusters(silences):
    """{event: [(first start, last start)]} of shared ingest gaps: silence starts chained within 15 min,
    clusters with >= 5 gauges (paper/test_analysis_plan.md)."""
    out = {}
    s = pd.DataFrame(silences, columns=["event", "nwsli", "t"])
    for ev, g in s.groupby("event"):
        g = g.sort_values("t")
        new = g.t.diff() > pd.Timedelta(minutes=CHAIN_MIN)
        for _, c in g.groupby(new.cumsum()):
            if c.nwsli.nunique() >= CLUSTER_N:
                out.setdefault(ev, []).append((c.t.min(), c.t.max()))
    return out


# ---------------------------------------------------------------- scoring (same definitions as metrics.score)
def tallies(a, episodes, crest):
    """Per-flood counts so the bootstrap only has to add them up.
    a: prepared alarms of ONE method (event, site, rule, episode, fired_at_utc, fail)."""
    out = {}
    floods = set(episodes.event) | set(a.event)
    for ev in floods:
        ae, ee = a[a.event == ev], episodes[episodes.event == ev]
        n_eps = n_true = n_false = 0
        for (_, site, _, _), g in ae.groupby(["event", "site", "rule", "episode"], sort=False):
            n_eps += 1
            if g.fail.iloc[0] == 1:
                e = ee[ee.site == site]
                n_true += any(((g.fired_at_utc >= s - EARLY) & (g.fired_at_utc <= t)).any()
                              for s, t in zip(e.start, e.end))
            else:
                n_false += 1
        hits, delays, leads = 0, [], []
        hit_flags = []
        for r in ee.itertuples():
            x = ae.fired_at_utc[(ae.site == r.site) & (ae.fired_at_utc >= r.start - EARLY) &
                                (ae.fired_at_utc <= r.start + HIT)]
            hit_flags.append(len(x) > 0)
            if len(x):
                hits += 1
                first = x.min()
                delays.append((first - r.start).total_seconds() / 3600)
                c = crest.get((r.event, r.site))
                if c is not None:
                    leads.append((c - first).total_seconds() / 3600)
        out[ev] = {"eps": n_eps, "true": n_true, "false": n_false, "fail_eps": len(ee), "hits": hits,
                   "delays": delays, "leads": leads, "hit_flags": hit_flags}
    return out


def summarize(parts, calm_days):
    eps = sum(p["eps"] for p in parts)
    true = sum(p["true"] for p in parts)
    false = sum(p["false"] for p in parts)
    fe = sum(p["fail_eps"] for p in parts)
    hits = sum(p["hits"] for p in parts)
    delays = [d for p in parts for d in p["delays"]]
    leads = [d for p in parts for d in p["leads"]]
    prec = true / eps if eps else np.nan
    rec = hits / fe if fe else np.nan
    f1 = 2 * prec * rec / (prec + rec) if prec == prec and rec == rec and prec + rec > 0 else \
        (0.0 if prec == prec and rec == rec else np.nan)
    return {"alarm_episodes": eps, "true_alarms": true, "precision": prec, "failure_episodes": fe, "hits": hits,
            "recall": rec, "f1": f1, "false_per_100_calm_gauge_days": 100 * false / calm_days if calm_days else np.nan,
            "median_delay_h": float(np.median(delays)) if delays else np.nan,
            "median_lead_h": float(np.median(leads)) if leads else np.nan}


def analyse(prepared, t, floods, label):
    """Point estimates, flood bootstrap and paired wins for all methods."""
    tal = {m: tallies(prepared[m], t["episodes"], t["crest"]) for m in METHODS}
    empty = {"eps": 0, "true": 0, "false": 0, "fail_eps": 0, "hits": 0, "delays": [], "leads": [], "hit_flags": []}
    point = {m: summarize([tal[m].get(ev, empty) for ev in floods], sum(t["calm"].get(ev, 0) for ev in floods))
             for m in METHODS}
    rng = np.random.default_rng(SEED)
    boots = []
    for b in range(N_BOOT):
        pick = rng.choice(floods, size=len(floods), replace=True)
        calm = sum(t["calm"].get(ev, 0) for ev in pick)
        for m in METHODS:
            s = summarize([tal[m].get(ev, empty) for ev in pick], calm)
            boots.append({"analysis": label, "resample": b, "method": m, **{k: s[k] for k in
                          ("precision", "recall", "f1", "false_per_100_calm_gauge_days", "median_lead_h")}})
        if (b + 1) % 250 == 0:
            print(f"  {label}: bootstrap {b + 1}/{N_BOOT}", flush=True)
    bt = pd.DataFrame(boots)
    rows = []
    det = bt[bt.method == "DETECTOR"].set_index("resample").f1
    for m in METHODS:
        x = bt[bt.method == m]
        r = {"analysis": label, "method": m, **point[m]}
        for k in ("precision", "recall", "f1", "false_per_100_calm_gauge_days", "median_lead_h"):
            v = x[k].dropna()
            r[f"{k}_lo"], r[f"{k}_hi"] = (v.quantile(0.025), v.quantile(0.975)) if len(v) else (np.nan, np.nan)
        if m != "DETECTOR":
            other = x.set_index("resample").f1
            wins = [(d == d) and (o != o or d > o) for d, o in zip(det, other.reindex(det.index))]
            r["detector_wins_pct"] = 100 * float(np.mean(wins))
        rows.append(r)
    return pd.DataFrame(rows), bt, tal


def k4(tab):
    """K4 / H3 rule (guide Part 5), primary result."""
    d = tab[tab.method == "DETECTOR"].iloc[0]
    w = tab.set_index("method").detector_wins_pct
    if w["SILENCE_ONLY"] < 50 or w["PLAIN_FLAG"] < 50:
        return "CONTRADICTED (detector F1 beats the silence-only rule or the plain flag in under 50% of resamples)"
    if d.precision >= 0.6 and d.recall >= 0.6 and w["PLAIN_FLAG"] >= 95:
        return "SUPPORTED (precision and recall >= 0.6, beats the plain flag in >= 95% of resamples)"
    return "UNRESOLVED (wins in 50-95% of resamples, or precision/recall below 0.6): report as partial"


def fmt(v, lo, hi, nd=2):
    return "n/a" if v != v else f"{v:.{nd}f} ({lo:.{nd}f}-{hi:.{nd}f})"


def main():
    alarms_path = RESULTS / "test_alarms.csv"
    if not alarms_path.is_file():
        sys.exit("results/test_alarms.csv not found: run code/run_test.py --run-once first (Hour 101).")
    if "--dry-run-ok" not in sys.argv and not committed(alarms_path):
        sys.exit("STOP: commit results/test_alarms.csv before scoring (Hour 101 step 3).")
    raw = pd.read_csv(alarms_path, dtype={"site": str})
    w = pd.read_csv(RESULTS / "test_windows.csv", dtype={"site": str})
    win = {(r.event, r.site): (pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)) for r in w.itertuples()}
    floods = sorted({e for e, _ in win})
    print(f"{len(floods)} test floods, {len(win)} gauge-floods; reading live files and archive crests ...", flush=True)
    t, silences = truth_and_silences(win)
    print(f"failure episodes: {len(t['episodes'])} on {t['episodes'].site.nunique()} gauges "
          f"(by class {t['episodes']['class'].value_counts().to_dict()}); left out: {t['skipped']}; "
          f"calm live data: {sum(t['calm'].values()):.0f} gauge-days", flush=True)

    raw["fired_at_utc"] = pd.to_datetime(raw.fired_at_utc, utc=True)
    raw["silence_start_utc"] = pd.to_datetime(raw.silence_start_utc, utc=True)

    def prep(r):
        return {m: metrics.prepare(r[r.method == m].drop(columns="method"), t["fail"]) for m in METHODS}

    tab1, bt1, tal = analyse(prep(raw), t, floods, "primary")

    clusters = ingest_clusters(silences)
    silent_based = (raw.method.isin(["SILENCE_ONLY", "PLAIN_FLAG"]) | ((raw.method == "DETECTOR") & (raw.rule == "SILENT")))
    in_gap = [any(a <= s <= b for a, b in clusters.get(ev, [])) if s == s else False
              for ev, s in zip(raw.event, raw.silence_start_utc)]
    drop = silent_based & pd.Series(in_gap, index=raw.index)
    print(f"\nsensitivity: {sum(len(v) for v in clusters.values())} shared ingest gaps; removing {int(drop.sum())} "
          f"silence-based alarm rows ({raw[drop].groupby('method').size().to_dict()})", flush=True)
    tab2, bt2, _ = analyse(prep(raw[~drop]), t, floods, "sensitivity_ingest_gaps")

    tab = pd.concat([tab1, tab2], ignore_index=True)
    tab.to_csv(RESULTS / "table3_test.csv", index=False)
    pd.concat([bt1, bt2]).to_csv(RESULTS / "test_bootstrap.csv", index=False)
    ep = t["episodes"].copy()
    for m in METHODS:
        ep[f"hit_{m}"] = False
        for ev in floods:
            idx = ep.index[ep.event == ev]                 # tallies() walks each flood's episodes in this order
            flags = tal[m].get(ev, {}).get("hit_flags", [])
            if len(idx) and len(flags) == len(idx):
                ep.loc[idx, f"hit_{m}"] = flags
    ep.to_csv(RESULTS / "test_episodes.csv", index=False)

    for label, x in (("PRIMARY (decides H3)", tab1), ("SENSITIVITY: ingest-gap alarms removed", tab2)):
        print(f"\n{label}: value (95% flood-bootstrap interval)")
        show = pd.DataFrame({
            "precision": [fmt(r.precision, r.precision_lo, r.precision_hi) for r in x.itertuples()],
            "recall": [fmt(r.recall, r.recall_lo, r.recall_hi) for r in x.itertuples()],
            "F1": [fmt(r.f1, r.f1_lo, r.f1_hi) for r in x.itertuples()],
            "false/100 calm days": [fmt(r.false_per_100_calm_gauge_days, r.false_per_100_calm_gauge_days_lo,
                                        r.false_per_100_calm_gauge_days_hi) for r in x.itertuples()],
            "lead h": [fmt(r.median_lead_h, r.median_lead_h_lo, r.median_lead_h_hi, 1) for r in x.itertuples()],
            "detector wins %": ["" if r.method == "DETECTOR" else f"{r.detector_wins_pct:.1f}" for r in x.itertuples()],
        }, index=x.method)
        print(show.to_string())
    print(f"\nK4 by the Part 5 rule (primary): {k4(tab1)}")
    print("wrote results/table3_test.csv, results/test_bootstrap.csv, results/test_episodes.csv")


if __name__ == "__main__":
    main()