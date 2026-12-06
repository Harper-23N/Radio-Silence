"""RadioSilence Hour 85: compare detector settings by F1 on ALL development floods, before locking.

Run from the project folder:   python code/tune_lock_dev.py
                               python code/tune_lock_dev.py texas harvey      (only some dev floods)
Uses replay.replay_gauge (the real rules) and metrics.score (the Hour 87 definitions).
1. Baseline: current thresholds in gd_detect.py, all four rules. Scored overall and per rule.
2. Rule sets: F1 of every combination of the four rules (from the baseline alarms).
3. Threshold sweeps, one at a time (guide: 3-4 values each): only that rule is re-run with the new value;
   the other rules keep their baseline alarms; the whole detector is re-scored.
Writes data/lock_tuning_dev.csv (every value tried with its dev-flood scores; guide step 3).
Pick: best F1; ties -> the current (simpler, already justified) value. Nothing is locked by this script.
Runs gauges in parallel; about 5-15 min for all 7 dev floods.
"""
import itertools
import multiprocessing as mp
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gd_detect as gd  # noqa: E402
import metrics  # noqa: E402
import replay  # noqa: E402

DEV_FLOODS = ["harvey", "texas", "helene", "vermont", "kentucky", "yellowstone", "waverly"]
SWEEPS = [  # (parameter, rule, values, current value)
    ("silent_min_gap", "SILENT", [15, 30, 60], gd.MIN_GAP_MIN),
    ("silent_rise", "SILENT", [0.25, 0.5, 1.0], gd.RISE_FT),
    ("frozen_tol", "FROZEN", [0.05, 0.1, 0.25], gd.FROZEN_TOL_FT),
    ("frozen_min_flat_h", "FROZEN", [1, 2, 3], gd.FROZEN_MIN_FLAT_H),
    ("frozen_in_flood", "FROZEN", [0, 3, 6], gd.FROZEN_IN_FLOOD_FT),
    ("ceiling_margin", "IMPLAUSIBLE", [0, 2, 5], gd.CEILING_MARGIN_FT),
    ("spike_ft", "IMPLAUSIBLE", [10, 15, 20], gd.SPIKE_FT),
    ("ur_rise", "UNDER_READ", [10, 15, 20], gd.UR_RISE_FT),
    ("ur_fraction", "UNDER_READ", [0.2, 0.3, 0.5], gd.UR_FRACTION),
]
_CTX = None


def _init(floods):
    global _CTX
    _CTX = replay.build_context(floods)


def _one(job):
    ev, site, rules, params = job
    return replay.replay_gauge(_CTX, ev, site, rules=rules, params=params)


def run(pool, jobs_gauges, rules, params=None):
    jobs = [(ev, site, tuple(rules), params or {}) for ev, site in jobs_gauges]
    rows = [x for part in pool.map(_one, jobs, chunksize=4) for x in part]
    return pd.DataFrame(rows, columns=replay.COLUMNS)


def summary(alarms, t):
    s = metrics.score(alarms, t["episodes"], t["calm_days"], t["crest"])
    return s.get("ALL", {}), s


def main():
    floods = sys.argv[1:] or DEV_FLOODS
    t0 = time.time()
    t = metrics.truth(floods)
    ctx = replay.build_context(floods)
    gauges = replay.gauges(ctx)
    print(f"dev floods: {', '.join(floods)}; {len(gauges)} gauge-floods; failure episodes: {len(t['episodes'])}; "
          f"calm live data: {t['calm_days']:.0f} gauge-days", flush=True)
    rows = []
    with mp.Pool(processes=max(1, (os.cpu_count() or 2) - 1), initializer=_init, initargs=(floods,)) as pool:
        base_raw = run(pool, gauges, replay.RULES)
        base = metrics.prepare(base_raw, t["fail"])
        all_, per = summary(base, t)
        print(f"\nBaseline (current gd_detect.py, all four rules) [{time.time() - t0:.0f} s]")
        print(pd.DataFrame(per).T[["alarm_episodes", "precision", "recall", "f1", "false_per_100_calm_gauge_days",
                                   "median_lead_h"]].astype(float).round(2).to_string())
        base_raw.to_csv(metrics.DATA / "replay_dev_all_baseline.csv", index=False)

        print("\nRule sets (F1 from the baseline alarms):")
        for k in range(1, 5):
            for combo in itertools.combinations(replay.RULES, k):
                m, _ = summary(base[base.rule.isin(combo)], t)
                rows.append({"test": "rule_set", "parameter": "+".join(combo), "value": "", "current": k == 4, **m})
                print(f"  {'+'.join(combo):40s} P {m['precision']:.2f}  R {m['recall']:.2f}  F1 {m['f1']:.2f}  "
                      f"false/100 {m['false_per_100_calm_gauge_days']:.2f}")

        print("\nThreshold sweeps (one at a time; whole detector re-scored):")
        for name, rule, values, current in SWEEPS:
            for v in values:
                if v == current:
                    m = all_
                    rule_f1 = per.get(rule, {}).get("f1")
                else:
                    new = metrics.prepare(run(pool, gauges, [rule], {name: v}), t["fail"])
                    combined = pd.concat([base[base.rule != rule], new], ignore_index=True)
                    m, s = summary(combined, t)
                    rule_f1 = s.get(rule, {}).get("f1")
                rows.append({"test": "sweep", "parameter": name, "value": v, "current": v == current,
                             "rule": rule, "rule_f1": rule_f1, **m})
                print(f"  {name:18s} = {v:<5} {'(current)' if v == current else '         '} "
                      f"P {m['precision']:.2f}  R {m['recall']:.2f}  F1 {m['f1']:.2f}  "
                      f"false/100 {m['false_per_100_calm_gauge_days']:.2f}  [{time.time() - t0:.0f} s]", flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(metrics.DATA / "lock_tuning_dev.csv", index=False)
    print("\nBest value per threshold (F1; ties -> current):")
    sw = d[d.test == "sweep"].copy()
    for name, g in sw.groupby("parameter", sort=False):
        best = g.sort_values(["f1", "current"], ascending=[False, False]).iloc[0]
        cur = g[g.current].iloc[0]
        flag = "" if best.current else f"   <- differs from current {cur.value} (F1 {cur.f1:.2f})"
        print(f"  {name:18s} {best.value:<5} F1 {best.f1:.2f}{flag}")
    print(f"\nwrote data/lock_tuning_dev.csv and data/replay_dev_all_baseline.csv  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    mp.freeze_support()
    main()