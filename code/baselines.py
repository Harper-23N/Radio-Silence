"""RadioSilence Hour 86: compare the locked detector with three simple baselines on DEVELOPMENT floods.

Run from the project folder, after the lock:   python code/baselines.py
Methods (all real time: each alarm uses only readings available when it fires):
  DETECTOR     the locked detector (gd_detect.ACTIVE_RULES with the locked thresholds)
  PLAIN_FLAG   baseline 1: any gap of 1 hour or more in the live feed; fires 60 min after the last reading
  RANGE_CHECK  baseline 2: a reading outside the gauge's historical range: below its USGS operational minimum
               (or below -0.5 ft if unknown) or above its prior record stage (or operational maximum if unknown)
  SILENCE_ONLY baseline 3: the silence rule alone (locked SILENT settings)
Repeats of the same method on the same gauge within 6 h are one episode (same as replay.py).
Scored with metrics.py (same definitions as the lock). Also a preview of the H3 test on dev floods:
in how many flood-bootstrap resamples (floods drawn with replacement) the detector's F1 beats each baseline.
The real H3 verdict uses TEST floods, once, in Week 8; this run only shows the method works.
Writes data/baselines_dev.csv, data/replay_dev_locked.csv. About 2-5 min.
"""
import multiprocessing as mp
import os
import sys
import time

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gd_detect as gd  # noqa: E402
import metrics  # noqa: E402
import replay  # noqa: E402
from tune_lock_dev import DEV_FLOODS, _init, run  # noqa: E402

GAP_MIN = 60
EPISODE_GAP = pd.Timedelta(hours=replay.EPISODE_GAP_H)
N_BOOT, SEED = 1000, 2026


def episodes_from(rows):
    """rows: list of (event, site, method, fired_at, active_until). Adds episode numbering like replay.py."""
    out, last = [], {}
    for ev, site, method, fired, until in sorted(rows, key=lambda r: (r[0], r[1], r[2], r[3])):
        key = (ev, site, method)
        new = key not in last or fired - last[key][0] > EPISODE_GAP
        n = (last[key][1] if key in last else 0) + new
        last[key] = (max(until, last.get(key, (until, 0))[0]), n)
        out.append({"event": ev, "site": site, "rule": method, "episode": n, "new_episode": new, "fired_at_utc": fired})
    return pd.DataFrame(out, columns=["event", "site", "rule", "episode", "new_episode", "fired_at_utc"])


def plain_flag(s, start, end):
    """Every gap > GAP_MIN in the live feed (including one still open at the window end)."""
    t = list(s.index[(s.index >= start - pd.Timedelta(minutes=GAP_MIN)) & (s.index <= end)])
    rows = []
    for a, b in zip(t, t[1:] + [end]):
        fire = a + pd.Timedelta(minutes=GAP_MIN)
        if b - a > pd.Timedelta(minutes=GAP_MIN) and start <= fire <= end:
            rows.append((fire, b))
    return rows


def range_check(s, low, high, start, end):
    w = s[(s.index >= start) & (s.index <= end)]
    bad = w[(w < low) | ((w > high) if high is not None else False)]
    return [(t, t) for t in bad.index]


def main():
    t0 = time.time()
    t = metrics.truth(DEV_FLOODS)
    ctx = replay.build_context(DEV_FLOODS)
    gauges = replay.gauges(ctx)
    meta = pd.concat([pd.read_csv(metrics.DATA / n, dtype={"site": str}) for n in ("site_meta_dev.csv", "site_meta.csv")
                      if (metrics.DATA / n).is_file()]).drop_duplicates(["event", "site"]).set_index(["event", "site"])

    # DETECTOR: SILENT and IMPLAUSIBLE settings did not change at the lock -> reuse the baseline replay;
    # FROZEN changed (0.05 ft, 6 ft) -> re-run it with the locked values.
    base = pd.read_csv(metrics.DATA / "replay_dev_all_baseline.csv", dtype={"site": str})
    keep = base[base.rule.isin([r for r in gd.ACTIVE_RULES if r != "FROZEN"])]
    with mp.Pool(processes=max(1, (os.cpu_count() or 2) - 1), initializer=_init, initargs=(DEV_FLOODS,)) as pool:
        fz = run(pool, gauges, ["FROZEN"]) if "FROZEN" in gd.ACTIVE_RULES else base.iloc[0:0]
    locked = pd.concat([keep, fz], ignore_index=True)
    locked.to_csv(metrics.DATA / "replay_dev_locked.csv", index=False)
    print(f"locked detector replayed ({', '.join(gd.ACTIVE_RULES)}) [{time.time() - t0:.0f} s]", flush=True)

    rows = []
    for ev, site in gauges:
        if (ev, site) not in ctx["win"].index:
            continue
        s = replay.series(ctx, ev, site)
        if s is None or len(s) < 10:
            continue
        w = ctx["win"].loc[(ev, site)]
        start, end = pd.Timestamp(w.start_utc), pd.Timestamp(w.end_utc)
        for fire, until in plain_flag(s, start, end):
            rows.append((ev, site, "PLAIN_FLAG", fire, until))
        m = meta.loc[(ev, site)] if (ev, site) in meta.index else None
        low = m.op_min_ft if m is not None and pd.notna(m.op_min_ft) else gd.NEG_FT
        f = ctx["fi"].loc[(ev, site)]
        high = f.prior_record_ft if pd.notna(f.prior_record_ft) else (f.op_max_ft if pd.notna(f.op_max_ft) else None)
        for fire, until in range_check(s, low, high, start, end):
            rows.append((ev, site, "RANGE_CHECK", fire, until))
    simple = episodes_from(rows)
    sil = locked[locked.rule == "SILENT"].assign(rule="SILENCE_ONLY")
    det_a = metrics.prepare(locked, t["fail"])        # detector keeps its rule names: episodes counted per rule
    simple_a = metrics.prepare(pd.concat([simple, sil[simple.columns]], ignore_index=True), t["fail"])

    def score_all(det_x, simple_x, eps, calm, crest):
        res = {"DETECTOR": metrics.score(det_x, eps, calm, crest).get("ALL", {})}
        for mth in ["PLAIN_FLAG", "RANGE_CHECK", "SILENCE_ONLY"]:
            res[mth] = metrics.score(simple_x[simple_x.rule == mth], eps, calm, crest).get("ALL", {})
        return res

    res = score_all(det_a, simple_a, t["episodes"], t["calm_days"], t["crest"])
    table = pd.DataFrame(res).T
    print(f"\nDev floods: {len(t['episodes'])} failure episodes, {t['calm_days']:.0f} calm gauge-days\n")
    print(table[["alarm_episodes", "precision", "recall", "f1", "false_per_100_calm_gauge_days", "median_delay_h",
                 "median_lead_h"]].astype(float).round(2).to_string())

    # flood bootstrap preview (H3 method; the verdict itself uses test floods in Week 8)
    per = {ev: metrics.truth([ev]) for ev in DEV_FLOODS}
    rng = np.random.default_rng(SEED)
    wins = {m: 0 for m in ["PLAIN_FLAG", "RANGE_CHECK", "SILENCE_ONLY"]}
    for b in range(N_BOOT):
        pick = rng.choice(DEV_FLOODS, size=len(DEV_FLOODS), replace=True)
        dx, sx, ex, calm, crest = [], [], [], 0.0, {}
        for k, ev in enumerate(pick):
            tag = f"{ev}#{k}"
            dx.append(det_a[det_a.event == ev].assign(event=tag))
            sx.append(simple_a[simple_a.event == ev].assign(event=tag))
            ex.append(per[ev]["episodes"].assign(event=tag))
            calm += per[ev]["calm_days"]
            crest.update({(tag, s): c for (e, s), c in per[ev]["crest"].items()})
        r = score_all(pd.concat(dx), pd.concat(sx), pd.concat(ex), calm, crest)
        f_det = r["DETECTOR"].get("f1", np.nan)
        for m in wins:
            f_m = r[m].get("f1", np.nan)
            wins[m] += bool(f_det == f_det and (f_m != f_m or f_det > f_m))
        if (b + 1) % 200 == 0:
            print(f"  bootstrap {b + 1}/{N_BOOT}  [{time.time() - t0:.0f} s]", flush=True)
    print("\nFlood bootstrap on DEV floods (preview only): detector F1 beats ...")
    for m, w in wins.items():
        print(f"  {m:13s} in {100 * w / N_BOOT:.1f}% of {N_BOOT} resamples")
    table["detector_beats_in_pct_of_resamples"] = [np.nan] + [100 * wins[m] / N_BOOT for m in wins]
    table.to_csv(metrics.DATA / "baselines_dev.csv", index_label="method")
    print(f"\nwrote data/baselines_dev.csv and data/replay_dev_locked.csv  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    mp.freeze_support()
    main()