"""RadioSilence Hour 88: stress test the LOCKED detector on calm (ordinary, non-flood) days.

Run from the project folder:
    python code/calm_stress.py --download    # live feed for 50 random gauges, 1-31 Oct 2026 (about 3-5 min)
    python code/calm_stress.py               # run the locked detector and count false alarms
A detector that cries wolf every night gets switched off, so this measures alarms where nothing is happening.
Data: Iowa State live feed (same source and code as pull_live_dev.py), 1 Oct 00:00 - 31 Oct 00:00 UTC 2026
  (30 days, chosen in advance; no flood in my study), saved to data/live/calm_2026_10/<nwsli>.csv.
Gauges: 50 drawn at random (seed 2026) from my census gauges that have an NWS id; a gauge with no live record
  in that month is replaced by the next one drawn.
Detector: gd_detect.ACTIVE_RULES with the LOCKED thresholds (refuses to run if gd_detect.py no longer matches
  data/thresholds.json). Stepped every 15 min from 24 h after the start (so each rule has history), past data
  only; the same 6-h episode merging as replay.py. No upstream neighbour (FROZEN uses its 'rising before' test).
Every alarm on calm data counts as false. Do NOT re-tune (thresholds are locked): report it as a known weakness.
Writes data/calm_stress_alarms.csv and data/calm_stress_summary.csv (alarm episodes per 100 gauge-days by rule).
"""
import argparse
import json
import random
import sys
from pathlib import Path
from time import sleep
from urllib.error import HTTPError

import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
sys.path.insert(0, str(CODE))
import gd_detect as gd  # noqa: E402
import replay  # noqa: E402
from gd_fetch import iem_hads  # noqa: E402
from pull_live_batch1 import PAUSE_SECONDS, log_stage_cols, rate_limit_pause, save_csv  # noqa: E402

EVENT = "calm_2026_10"
START, END = pd.Timestamp("2026-10-01T00:00Z"), pd.Timestamp("2026-10-31T00:00Z")
N_GAUGES, SEED = 50, 2026
FOLDER = DATA / "live" / EVENT
LIST = DATA / "calm_stress_gauges.csv"


def candidates():
    """All census gauges with an NWS id, in a fixed random order (seed 2026)."""
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    ids = {}
    for name in ("census_live_dev.csv", "census_nwsli.csv"):
        if (DATA / name).is_file():
            m = pd.read_csv(DATA / name, dtype=str)
            ids.update({s: n.strip().upper() for s, n in zip(m.site, m.nwsli) if isinstance(n, str) and n.strip()})
    sites = sorted(set(f.site) & set(ids))
    random.Random(SEED).shuffle(sites)
    return [(s, ids[s]) for s in sites]


def download():
    FOLDER.mkdir(parents=True, exist_ok=True)
    chosen, tried = [], 0
    for site, nwsli in candidates():
        if len(chosen) == N_GAUGES:
            break
        tried += 1
        dest = FOLDER / f"{nwsli}.csv"
        if not (dest.is_file() and dest.stat().st_size > 0):
            rows = None
            for attempt in range(1, 4):
                try:
                    info = {}
                    rows = iem_hads(nwsli, START.isoformat().replace("+00:00", "Z"), END.isoformat().replace("+00:00", "Z"), info=info)
                    break
                except HTTPError as e:
                    sleep(rate_limit_pause(e) if e.code == 429 else 5 * attempt)
                except OSError:
                    sleep(5 * attempt)
            sleep(PAUSE_SECONDS)
            if not rows:
                print(f"  {site} {nwsli}: no live record in Oct 2026, replaced", flush=True)
                continue
            save_csv(dest, rows)
            log_stage_cols(DATA, EVENT, nwsli, info)
        chosen.append({"site": site, "nwsli": nwsli})
        print(f"  [{len(chosen)}/{N_GAUGES}] {site} {nwsli}", flush=True)
    pd.DataFrame(chosen).to_csv(LIST, index=False)
    print(f"wrote {LIST.relative_to(DATA.parent)}: {len(chosen)} gauges ({tried} drawn)")


def ceilings():
    """Per site: operational maximum and prior record (latest flood's values)."""
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    f = f.sort_values("event").drop_duplicates("site", keep="last").set_index("site")
    return f[["op_max_ft", "prior_record_ft"]]


def run():
    problem = replay.check_locked()
    if problem:
        sys.exit(f"Not running: {problem}. The stress test must use the LOCKED detector.")
    if not LIST.is_file():
        sys.exit("Run with --download first.")
    g = pd.read_csv(LIST, dtype={"site": str})
    ceil = ceilings()
    rows, days = [], 0.0
    first = START + pd.Timedelta(hours=24)
    for r in g.itertuples():
        s = replay.load_live(EVENT, r.nwsli)
        if s is None or len(s) < 10:
            continue
        s = s[(s.index >= START) & (s.index <= END)]
        days += (s.index[-1] - max(s.index[0], first)).total_seconds() / 86400 if s.index[-1] > first else 0
        op = ceil.op_max_ft.get(r.site) if r.site in ceil.index else None
        pr = ceil.prior_record_ft.get(r.site) if r.site in ceil.index else None
        on, last_on, ep = {}, {}, {}
        for now in pd.date_range(first, END, freq=replay.STEP):
            alarms = {}
            if "SILENT" in gd.ACTIVE_RULES:
                alarms["SILENT"] = gd.silent_alarm(s, now)
            if "FROZEN" in gd.ACTIVE_RULES:
                alarms["FROZEN"] = gd.frozen_alarm(s, now, op_max=op, prior_record=pr)
            if "IMPLAUSIBLE" in gd.ACTIVE_RULES:
                alarms["IMPLAUSIBLE"] = gd.implausible_alarm(s, now, op, pr)
            for rule, x in alarms.items():
                if x and not on.get(rule):
                    new = rule not in last_on or now - last_on[rule] > pd.Timedelta(hours=replay.EPISODE_GAP_H)
                    ep[rule] = ep.get(rule, 0) + new
                    rows.append({"site": r.site, "nwsli": r.nwsli, "rule": rule, "episode": ep[rule],
                                 "new_episode": new, "fired_at_utc": pd.Timestamp(x["fired_at"]),
                                 "detail": replay.detail(rule, x)})
                if x:
                    last_on[rule] = now
                on[rule] = bool(x)
        print(f"  {r.site} {r.nwsli}: {sum(1 for x in rows if x['site'] == r.site and x['new_episode'])} alarm episodes",
              flush=True)
    a = pd.DataFrame(rows, columns=["site", "nwsli", "rule", "episode", "new_episode", "fired_at_utc", "detail"])
    a.to_csv(DATA / "calm_stress_alarms.csv", index=False)
    e = a[a.new_episode.astype(bool)] if len(a) else a
    summ = pd.DataFrame([{"rule": rule, "alarm_episodes": int((e.rule == rule).sum()),
                          "gauges_with_alarm": int(e[e.rule == rule].site.nunique()),
                          "per_100_gauge_days": round(100 * (e.rule == rule).sum() / days, 2) if days else None}
                         for rule in list(gd.ACTIVE_RULES) + ["ALL"]])
    summ.loc[summ.rule == "ALL", ["alarm_episodes", "gauges_with_alarm"]] = [len(e), e.site.nunique()]
    summ.loc[summ.rule == "ALL", "per_100_gauge_days"] = round(100 * len(e) / days, 2) if days else None
    summ.to_csv(DATA / "calm_stress_summary.csv", index=False)
    print(f"\n{len(g)} gauges, {days:.0f} gauge-days of calm live data (1-31 Oct 2026); locked detector "
          f"({', '.join(gd.ACTIVE_RULES)}), every alarm counts as false:")
    print(summ.to_string(index=False))
    if len(e):
        print("\nalarm episodes:")
        print(e[["site", "nwsli", "rule", "fired_at_utc", "detail"]].to_string(index=False))
    print("\nwrote data/calm_stress_alarms.csv and data/calm_stress_summary.csv")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--download", action="store_true", help="download the calm-month live feed first")
    a = p.parse_args()
    download() if a.download else run()