"""RadioSilence Hour 81, step 4: run the implausible rule on DEVELOPMENT floods and check every alarm.

Run from the project folder:   python code/implausible_dev.py
Reads   data/features.csv (op_max_ft, prior_record_ft), data/census_archive_dev.csv (window, archive max_ft, rise_ft),
        data/census_live_dev.csv (nwsli), data/live/<event>/<nwsli>.csv
Writes  data/implausible_dev.csv  one row per alarm episode (back-to-back flagged readings = one episode)

Each episode is CONFIRMED WRONG if any flagged reading is negative, an error code (|value| >= 999 ft),
above the later archive crest + 1 ft, or below the archive's pre-flood level - 1 ft
(archive max_ft - rise_ft; the live feed and archive can use different stage columns, so allow 1 ft).
Otherwise it is REAL WATER? = probably a false alarm; open those in plot_gauge.py and check by eye.
NO_ARCHIVE_TO_CHECK = no archive crest for that gauge, so only negative / error-code checks were possible.
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gd_detect import implausible_flags  # noqa: E402
from test_frozen_dev import load_live  # noqa: E402

ERROR_CODE_FT, SLACK_FT = 999.0, 1.0


def main():
    f = pd.read_csv("data/features.csv", dtype={"site": str})
    f = f[f.dev_test == "dev"][["event", "site", "fail", "op_max_ft", "prior_record_ft"]]
    a = pd.read_csv("data/census_archive_dev.csv", dtype={"site": str})[
        ["event", "site", "start_utc", "end_utc", "max_ft", "rise_ft"]]
    ids = pd.read_csv("data/census_live_dev.csv", dtype={"site": str})[["event", "site", "nwsli"]]
    g = f.merge(a, on=["event", "site"]).merge(ids, on=["event", "site"], how="left")

    rows, used = [], 0
    for r in g.itertuples():
        s = load_live(r.event, r.nwsli)
        if s is None or len(s) < 10:
            continue
        s = s[(s.index >= pd.Timestamp(r.start_utc)) & (s.index <= pd.Timestamp(r.end_utc))]
        used += 1
        flags = implausible_flags(s, op_max=r.op_max_ft, prior_record=r.prior_record_ft)
        if not flags:
            continue
        pos = s.index.get_indexer([x["reading_at"] for x in flags])
        episodes, cur = [], [0]
        for i in range(1, len(flags)):
            if pos[i] == pos[i - 1] + 1:
                cur.append(i)
            else:
                episodes.append(cur)
                cur = [i]
        episodes.append(cur)
        has_archive = pd.notna(r.max_ft) and pd.notna(r.rise_ft)
        top = r.max_ft + SLACK_FT if has_archive else float("inf")
        low = r.max_ft - r.rise_ft - SLACK_FT if has_archive else float("-inf")
        for ep in episodes:
            vals = [flags[i]["stage_ft"] for i in ep]
            why = sorted({flags[i]["why"] for i in ep})
            wrong = [v for v in vals if v < 0 or abs(v) >= ERROR_CODE_FT or v > top or v < low]
            rows.append({"event": r.event, "site": r.site, "nwsli": r.nwsli, "failed_gauge": int(r.fail) if pd.notna(r.fail) else None,
                         "fired_at": flags[ep[0]]["fired_at"], "readings": len(ep), "why": "+".join(why),
                         "first_value_ft": vals[0], "max_value_ft": max(vals), "min_value_ft": min(vals),
                         "ceiling_ft": flags[ep[0]]["ceiling_ft"], "archive_max_ft": r.max_ft,
                         "status": "CONFIRMED_WRONG" if wrong else ("REAL_WATER?" if has_archive
                                                                     else "NO_ARCHIVE_TO_CHECK")})
    d = pd.DataFrame(rows, columns=["event", "site", "nwsli", "failed_gauge", "fired_at", "readings", "why",
                                    "first_value_ft", "max_value_ft", "min_value_ft", "ceiling_ft",
                                    "archive_max_ft", "status"])
    d.to_csv("data/implausible_dev.csv", index=False)
    print(f"development gauge-floods with live data: {used}")
    print(f"alarm episodes: {len(d)} on {d.site.nunique()} gauges")
    if len(d):
        print("\nby status and reason:")
        print(d.groupby(["status", "why"]).size().to_string())
        print("\nhealthy gauges (fail = 0) with an alarm:", d[d.failed_gauge == 0].site.nunique())
        rw = d[d.status != "CONFIRMED_WRONG"]
        if len(rw):
            print("\nnot confirmed wrong (check these by eye):")
            print(rw[["event", "site", "nwsli", "fired_at", "why", "first_value_ft", "ceiling_ft",
                      "archive_max_ft", "status"]].to_string(index=False))
    print("\nwrote data/implausible_dev.csv")


if __name__ == "__main__":
    main()