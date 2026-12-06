"""RadioSilence Hour 85: try FROZEN's three settings TOGETHER on all development floods, before locking.

Run from the project folder, after tune_lock_dev.py (it reuses data/replay_dev_all_baseline.csv):
    python code/tune_frozen_combo_dev.py
tune_lock_dev.py changed one FROZEN setting at a time; here all 8 combinations of
  flat within 0.05 / 0.10 ft  x  flat for 2 / 3 h  x  at least 3 / 6 ft above the 24-h low
are re-run (FROZEN only) and scored with the other rules' baseline alarms, for three rule sets:
  ALL four rules,  SILENT+IMPLAUSIBLE+FROZEN,  SILENT+IMPLAUSIBLE (no FROZEN: same for every row).
Decision rule (set before running): keep FROZEN if its best combination gives an F1 at least as high as
SILENT+IMPLAUSIBLE alone; otherwise leave FROZEN out of the locked detector.
Writes data/frozen_combo_dev.csv. About 5-10 min.
"""
import itertools
import multiprocessing as mp
import os
import sys
import time

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import metrics  # noqa: E402
import replay  # noqa: E402
from tune_lock_dev import DEV_FLOODS, _init, run, summary  # noqa: E402

TOLS, FLATS, FLOODS_FT = [0.05, 0.1], [2, 3], [3, 6]


def main():
    t0 = time.time()
    base_path = metrics.DATA / "replay_dev_all_baseline.csv"
    if not base_path.is_file():
        sys.exit("Run python code/tune_lock_dev.py first (it writes data/replay_dev_all_baseline.csv).")
    t = metrics.truth(DEV_FLOODS)
    base = metrics.prepare(pd.read_csv(base_path, dtype={"site": str}), t["fail"])
    others = base[base.rule != "FROZEN"]
    gauges = replay.gauges(replay.build_context(DEV_FLOODS))
    si, _ = summary(others[others.rule.isin(["SILENT", "IMPLAUSIBLE"])], t)
    print(f"SILENT+IMPLAUSIBLE alone: P {si['precision']:.2f}  R {si['recall']:.2f}  F1 {si['f1']:.2f}  "
          f"false/100 {si['false_per_100_calm_gauge_days']:.2f}\n", flush=True)
    rows = []
    with mp.Pool(processes=max(1, (os.cpu_count() or 2) - 1), initializer=_init, initargs=(DEV_FLOODS,)) as pool:
        for tol, flat, fl in itertools.product(TOLS, FLATS, FLOODS_FT):
            fz = metrics.prepare(run(pool, gauges, ["FROZEN"], {"frozen_tol": tol, "frozen_min_flat_h": flat,
                                                                  "frozen_in_flood": fl}), t["fail"])
            for name, rules in [("ALL", None), ("SILENT+IMPLAUSIBLE+FROZEN", ["SILENT", "IMPLAUSIBLE"])]:
                o = others if rules is None else others[others.rule.isin(rules)]
                m, s = summary(pd.concat([o, fz], ignore_index=True), t)
                rows.append({"tol_ft": tol, "min_flat_h": flat, "in_flood_ft": fl, "rule_set": name,
                             "frozen_alarm_episodes": s.get("FROZEN", {}).get("alarm_episodes", 0),
                             "frozen_precision": s.get("FROZEN", {}).get("precision"),
                             "frozen_hits": s.get("FROZEN", {}).get("hits", 0), **m})
            a, b = rows[-2], rows[-1]
            print(f"tol {tol:<4} flat {flat} h  in-flood {fl} ft | ALL F1 {a['f1']:.2f} (P {a['precision']:.2f} "
                  f"R {a['recall']:.2f}) | S+I+F F1 {b['f1']:.2f} (P {b['precision']:.2f} R {b['recall']:.2f}, "
                  f"false/100 {b['false_per_100_calm_gauge_days']:.2f}) | FROZEN {b['frozen_alarm_episodes']} eps, "
                  f"{b['frozen_hits']} hits  [{time.time() - t0:.0f} s]", flush=True)
    d = pd.DataFrame(rows)
    d.to_csv(metrics.DATA / "frozen_combo_dev.csv", index=False)
    best = d.sort_values("f1", ascending=False).iloc[0]
    print(f"\nBest with FROZEN: {best.rule_set}, tol {best.tol_ft}, {best.min_flat_h} h, {best.in_flood_ft} ft: "
          f"F1 {best.f1:.2f}  vs  SILENT+IMPLAUSIBLE alone F1 {si['f1']:.2f}")
    print("Decision rule: keep FROZEN only if its best F1 >= SILENT+IMPLAUSIBLE alone ->",
          "KEEP FROZEN" if best.f1 >= si["f1"] else "LEAVE FROZEN OUT")
    print(f"wrote data/frozen_combo_dev.csv  [{time.time() - t0:.0f} s]")


if __name__ == "__main__":
    mp.freeze_support()
    main()