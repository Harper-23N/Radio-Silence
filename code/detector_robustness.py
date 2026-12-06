"""RadioSilence Hour 108: is the DETECTOR test result stable? Thresholds +-25%, leave-one-flood-out, calm data.
(Not to be confused with code/robustness.py, the Hour 68 robustness of the failure model.)

Run from the project folder, after the test run is committed and scored:   python code/detector_robustness.py
This does NOT re-tune anything: the locked detector and the H3 verdict stay as they are. It reports how much
the test result would move if each threshold had been 25% lower or higher.
Reads   results/test_alarms.csv, results/test_windows.csv  (Hour 101, committed)
        the same truth as score_test.py (features, census_live, live and archive files)
        data/calm_stress_summary.csv   (Hour 88: false alarms per 100 gauge-days on calm October data)
Writes  results/detector_robustness/<setting>_<low|high>.csv   the re-replayed alarms of each variant (cached: a re-run
                                                      skips variants already done)
        results/detector_robustness.csv     detector precision, recall, F1, false alarms per variant, change from locked
        results/loeo_test.csv      leave-one-flood-out: detector recall and F1 without each test flood
Variants: the seven locked settings that replay.replay_gauge can override without editing gd_detect.py:
  SILENT       rise needed in the hour before (0.5 ft), silence floor (30 min)
  FROZEN       flat tolerance (0.05 ft), hours flat (2 h), height above the 24-h low (6 ft)
  IMPLAUSIBLE  ceiling margin (2 ft), spike size (15 ft)   (FROZEN is re-run too: it ignores readings
               IMPLAUSIBLE flags, so these settings reach it)
Only the rule(s) a setting belongs to are re-replayed; the other rules keep their locked test alarms.
Settings with no override (e.g. 2 x the reporting interval, the negative-reading limits) are not varied.
Takes a while: FROZEN variants re-replay every gauge-flood. Leave it plugged in; it resumes if stopped.
"""
import multiprocessing as mp
import os
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import gd_detect as gd  # noqa: E402
import metrics  # noqa: E402
import replay  # noqa: E402
import run_test  # noqa: E402
import score_test as st  # noqa: E402

ROOT = CODE.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
OUT = RESULTS / "detector_robustness"
VARIANTS = [  # (replay param, gd constant, rules to re-replay)
    ("silent_rise", "RISE_FT", ("SILENT",)),
    ("silent_min_gap", "MIN_GAP_MIN", ("SILENT",)),
    ("frozen_tol", "FROZEN_TOL_FT", ("FROZEN",)),
    ("frozen_min_flat_h", "FROZEN_MIN_FLAT_H", ("FROZEN",)),
    ("frozen_in_flood", "FROZEN_IN_FLOOD_FT", ("FROZEN",)),
    ("ceiling_margin", "CEILING_MARGIN_FT", ("IMPLAUSIBLE", "FROZEN")),
    ("spike_ft", "SPIKE_FT", ("IMPLAUSIBLE", "FROZEN")),
]


def _one(job):
    ev, site, rules, params = job
    ctx = run_test._CTX
    if (ev, site) not in ctx["win"].index:
        return []
    s = replay.series(ctx, ev, site)
    if s is None or len(s) < 10:
        return []
    return replay.replay_gauge(ctx, ev, site, rules=rules, params=params)


def detector_score(alarms, t, floods):
    a = metrics.prepare(alarms, t["fail"])
    tal = st.tallies(a, t["episodes"], t["crest"])
    empty = {"eps": 0, "true": 0, "false": 0, "fail_eps": 0, "hits": 0, "delays": [], "leads": [], "hit_flags": []}
    return st.summarize([tal.get(ev, empty) for ev in floods], sum(t["calm"].get(ev, 0) for ev in floods)), tal


def main():
    alarms_path = RESULTS / "test_alarms.csv"
    if "--dry-run-ok" not in sys.argv and not st.committed(alarms_path):
        sys.exit("STOP: commit results/test_alarms.csv first (Hour 101).")
    raw = pd.read_csv(alarms_path, dtype={"site": str})
    raw["fired_at_utc"] = pd.to_datetime(raw.fired_at_utc, utc=True)
    det = raw[raw.method == "DETECTOR"].drop(columns=["method", "silence_start_utc"])
    w = pd.read_csv(RESULTS / "test_windows.csv", dtype={"site": str})
    win = {(r.event, r.site): (pd.Timestamp(r.start_utc), pd.Timestamp(r.end_utc)) for r in w.itertuples()}
    floods = sorted({e for e, _ in win})
    print(f"{len(floods)} test floods, {len(win)} gauge-floods; building the truth (same as score_test.py) ...", flush=True)
    t, _ = st.truth_and_silences(win)
    locked, tal = detector_score(det, t, floods)
    print(f"locked detector: precision {locked['precision']:.3f}, recall {locked['recall']:.3f}, F1 {locked['f1']:.3f}", flush=True)

    OUT.mkdir(parents=True, exist_ok=True)
    rows = [{"setting": "locked", "rules": "", "value": "", **{k: locked[k] for k in
             ("precision", "recall", "f1", "false_per_100_calm_gauge_days", "alarm_episodes", "hits")}}]
    gauges = sorted(win)
    t0 = time.time()
    with mp.Pool(processes=max(1, (os.cpu_count() or 2) - 1), initializer=run_test._init, initargs=(floods, win)) as pool:
        for param, const, rules in VARIANTS:
            base = getattr(gd, const)
            for side, factor in (("low", 0.75), ("high", 1.25)):
                value = round(base * factor, 4)
                f = OUT / f"{param}_{side}.csv"
                if f.is_file():
                    new = pd.read_csv(f, dtype={"site": str})
                else:
                    jobs = [(ev, site, rules, {param: value}) for ev, site in gauges]
                    parts = []
                    for i, part in enumerate(pool.imap_unordered(_one, jobs, chunksize=4), 1):
                        parts.extend(part)
                        if i % 1000 == 0:
                            print(f"    {param} {side}: {i}/{len(jobs)}  [{(time.time() - t0) / 60:.0f} min]", flush=True)
                    new = pd.DataFrame(parts, columns=replay.COLUMNS)
                    new.to_csv(f, index=False)
                new["fired_at_utc"] = pd.to_datetime(new.fired_at_utc, utc=True)
                keep = det[~det.rule.isin(rules)]
                alarms = pd.concat([keep, new[[c for c in keep.columns if c in new.columns]]], ignore_index=True)
                s, _ = detector_score(alarms, t, floods)
                rows.append({"setting": f"{const} {side} ({base} -> {value})", "rules": "+".join(rules), "value": value,
                             **{k: s[k] for k in ("precision", "recall", "f1", "false_per_100_calm_gauge_days",
                                                  "alarm_episodes", "hits")}})
                print(f"  {const:20s} {side:4s} {value:>8}: P {s['precision']:.3f}  R {s['recall']:.3f}  F1 {s['f1']:.3f}  "
                      f"[{(time.time() - t0) / 60:.0f} min]", flush=True)
    r = pd.DataFrame(rows)
    r["f1_change"] = (r.f1 - locked["f1"]).round(3)
    r.to_csv(RESULTS / "detector_robustness.csv", index=False)

    # leave-one-flood-out (locked detector)
    empty = {"eps": 0, "true": 0, "false": 0, "fail_eps": 0, "hits": 0, "delays": [], "leads": [], "hit_flags": []}
    lo = []
    for ev in floods:
        rest = [x for x in floods if x != ev]
        s = st.summarize([tal.get(x, empty) for x in rest], sum(t["calm"].get(x, 0) for x in rest))
        lo.append({"left_out": ev, "failure_episodes_left_out": tal.get(ev, empty)["fail_eps"],
                   "recall": s["recall"], "precision": s["precision"], "f1": s["f1"]})
    lo = pd.DataFrame(lo)
    lo.to_csv(RESULTS / "loeo_test.csv", index=False)

    cp = DATA / "calm_stress_summary.csv"
    calm = pd.read_csv(cp) if cp.is_file() else pd.DataFrame(columns=["rule", "per_100_gauge_days"])
    print("\n" + r[["setting", "precision", "recall", "f1", "f1_change", "false_per_100_calm_gauge_days"]].round(3).to_string(index=False))
    v = r[r.setting != "locked"]
    if v.f1_change.abs().max() > 0:
        top = v.loc[v.f1_change.abs().idxmax()]
        print(f"\nthreshold that matters most: {top.setting} (F1 {top.f1:.3f}, change {top.f1_change:+.3f})")
    else:
        print("\nno single setting changed F1 by moving 25% either way")
    print(f"leave-one-flood-out recall: {lo.recall.min():.3f} to {lo.recall.max():.3f} (locked {locked['recall']:.3f}); "
          f"F1 {lo.f1.min():.3f} to {lo.f1.max():.3f}")
    a = calm[calm.rule == "ALL"]
    if len(a):
        print(f"calm-data false alarms (Hour 88, October 2026): {float(a.per_100_gauge_days.iloc[0]):.2f} per 100 gauge-days "
              f"({', '.join(f'{x.rule} {x.per_100_gauge_days}' for x in calm[calm.rule != 'ALL'].itertuples())})")
    print("wrote results/detector_robustness.csv, results/loeo_test.csv, results/detector_robustness/")


if __name__ == "__main__":
    mp.freeze_support()
    main()