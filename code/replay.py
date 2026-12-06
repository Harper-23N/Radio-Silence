"""RadioSilence Hour 84: replay past floods through the detector as if live, and log every alarm.

Run from the project folder:
    python code/replay.py texas --sites 08165500 08166200 08166250 08167000   # the Guadalupe gauges
    python code/replay.py texas harvey                                          # whole dev floods
    python code/replay.py texas --local America/Chicago                         # also print local time
For each gauge-flood it steps through the event window every 15 minutes and calls all four rules in
code/gd_detect.py with only the readings available at that moment (each rule cuts the series at `now`):
    SILENT       silent_alarm(series, now)
    FROZEN       frozen_alarm(series, now, upstream)
    IMPLAUSIBLE  implausible_alarm(series, now, op_max, prior_record)
    UNDER_READ   under_read_alarm(series, now, upstream, travel_h, upstream ceiling)
Upstream = nearest upstream neighbour (data/neighbours.csv) that has a live file for the same flood;
travel_h = data/travel_times.csv x UR_TRAVEL_MULT (UR_TRAVEL_H if the pair has none).
Readings listed in data/known_inserted_live.csv (values added to the live archive afterwards, e.g. Hunt's
37.52 ft survey crest) are removed first: a forecaster could not have seen them.
One line per alarm EPISODE: a rule turning on for a gauge counts as a new episode only if the same rule
last fired on that gauge more than EPISODE_GAP_H hours earlier; otherwise it continues the episode
(e.g. a feed stuck on 1310.71 ft with brief good readings in between is one problem, not eleven).
Writes data/replay_<floods>.csv.

Runs the rules in gd_detect.ACTIVE_RULES (the locked detector). Development floods only, until the lock.
Test floods are replayed once, after the lock: python code/replay.py <test flood> --test
needs data/thresholds.json with "locked": true AND identical to the settings in gd_detect.py.
"""
import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
sys.path.insert(0, str(CODE))
import gd_detect as gd  # noqa: E402

STEP = "15min"
EPISODE_GAP_H = 6


def load_live(event, nwsli):
    path = DATA / "live" / event / f"{nwsli}.csv"
    if not isinstance(nwsli, str) or not path.is_file():
        return None
    d = pd.read_csv(path, encoding="utf-8-sig")
    s = pd.Series(pd.to_numeric(d.value_ft, errors="coerce").values,
                  index=pd.to_datetime(d.time_utc, utc=True, errors="coerce"))
    s = s[s.index.notna()].dropna()
    return s[~s.index.duplicated()].sort_index()


def inserted():
    """{(event, nwsli): set of UTC times} of readings added to the live archive after the fact."""
    p = DATA / "known_inserted_live.csv"
    out = {}
    if p.is_file():
        for r in pd.read_csv(p, dtype=str).itertuples():
            out.setdefault((r.event, r.nwsli.upper()), set()).add(pd.Timestamp(r.time_utc))
    return out


def detail(rule, a):
    if rule == "SILENT":
        return (f"last reading {a['last_stage_ft']} ft at {a['last_reading_at']:%H:%M}, rose {a['rise_ft']} ft "
                f"in the hour before; silent > {a['threshold_min']:.0f} min")
    if rule == "FROZEN":
        return f"stuck near {a['stage_ft']} ft for {a['flat_h']} h ({a['flat_readings']} readings)"
    if rule == "IMPLAUSIBLE":
        return f"{a['why']}: {a['stage_ft']} ft at {a['reading_at']:%H:%M}" + (
            f" (ceiling {a['ceiling_ft']:.1f} ft)" if a.get("ceiling_ft") is not None else "")
    return (f"reads {a['stage_ft']} ft; rose {a['rise_ft']} ft vs upstream {a['upstream_rise_ft']} ft "
            f"(ratio {a['ratio']})")


RULES = ("SILENT", "FROZEN", "IMPLAUSIBLE", "UNDER_READ")   # all rules (tuning); main() uses gd.ACTIVE_RULES


def check_locked():
    """Test floods: thresholds.json must say locked AND match gd_detect.py exactly."""
    th = DATA / "thresholds.json"
    if not th.is_file():
        return "data/thresholds.json does not exist (run write_thresholds.py at the lock, Hour 85)"
    j = json.loads(th.read_text(encoding="utf-8"))
    if j.get("locked") is not True:
        return "thresholds.json is not marked locked"
    cur = gd.current_thresholds()
    diff = [k for k in cur if j.get("thresholds", {}).get(k) != cur[k]]
    return f"gd_detect.py differs from thresholds.json in: {', '.join(diff)}" if diff else None


def build_context(floods):
    """Everything the replay needs that does not depend on the thresholds."""
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    win = pd.concat([pd.read_csv(DATA / n, dtype={"site": str}) for n in ("census_archive_dev.csv", "census_archive.csv")
                     if (DATA / n).is_file()], ignore_index=True)
    win = win.drop_duplicates(["event", "site"]).set_index(["event", "site"])
    ids = {}
    for n in ("census_live_dev.csv", "census_nwsli.csv"):
        if (DATA / n).is_file():
            m = pd.read_csv(DATA / n, dtype=str)
            for r in m.itertuples():
                if isinstance(r.nwsli, str) and r.nwsli.strip():
                    ids.setdefault((getattr(r, "event", None), r.site), r.nwsli.strip().upper())
                    ids.setdefault((None, r.site), r.nwsli.strip().upper())
    nb = pd.read_csv(DATA / "neighbours.csv", dtype={"site": str, "neighbour": str})
    nb = nb[nb.direction == "upstream"].sort_values(["site", "rank"])
    tt = pd.read_csv(DATA / "travel_times.csv", dtype={"site": str, "upstream": str})
    travel = {(r.site, r.upstream): r.travel_h for r in tt.itertuples() if pd.notna(r.travel_h)}
    return {"floods": list(floods), "features": f, "fi": f.set_index(["event", "site"]), "win": win, "ids": ids,
            "nb": nb, "travel": travel, "drop": inserted()}


def nwsli(ctx, ev, site):
    return ctx["ids"].get((ev, site)) or ctx["ids"].get((None, site))


def series(ctx, ev, site):
    sid = nwsli(ctx, ev, site)
    s = load_live(ev, sid)
    if s is not None and (ev, sid) in ctx["drop"]:
        s = s[~s.index.isin(list(ctx["drop"][(ev, sid)]))]
    return s


def gauges(ctx, sites=None):
    """(event, site) pairs to replay, in order."""
    return [(e, s) for ev in ctx["floods"] for e, s in ctx["fi"].index if e == ev and (not sites or s in sites)]


def replay_gauge(ctx, ev, site, rules=RULES, params=None):
    """Replay one gauge-flood. params (optional) override thresholds for tuning, e.g.
    {"silent_min_gap": 30, "frozen_tol": 0.1, "ur_rise": 15}. Returns a list of alarm dicts."""
    p = params or {}
    fi, win = ctx["fi"], ctx["win"]
    if (ev, site) not in win.index:
        return []
    s = series(ctx, ev, site)
    if s is None or len(s) < 10:
        return []
    start, end = pd.Timestamp(win.loc[(ev, site), "start_utc"]), pd.Timestamp(win.loc[(ev, site), "end_utc"])
    s = s[(s.index >= start - pd.Timedelta(hours=24)) & (s.index <= end)]   # 24 h of history before
    up_site, up = None, None
    for cand in ctx["nb"][ctx["nb"].site == site].neighbour:
        if (ev, cand) in fi.index:
            u = series(ctx, ev, cand)
            if u is not None and len(u) >= 10:
                up_site, up = cand, u[(u.index >= start - pd.Timedelta(hours=24)) & (u.index <= end)]
                break
    tr = ctx["travel"].get((site, up_site))
    tr = gd.UR_TRAVEL_H if tr is None or pd.isna(tr) else tr * gd.UR_TRAVEL_MULT
    me_f = fi.loc[(ev, site)]
    up_f = fi.loc[(ev, up_site)] if up_site else None
    saved = (gd.CEILING_MARGIN_FT, gd.SPIKE_FT)
    gd.CEILING_MARGIN_FT = p.get("ceiling_margin", saved[0])
    gd.SPIKE_FT = p.get("spike_ft", saved[1])
    rows, on, last_on, episode = [], {}, {}, {}
    try:
        for now in pd.date_range(start, end, freq=STEP):
            alarms = {}
            if "SILENT" in rules:
                alarms["SILENT"] = gd.silent_alarm(s, now, rise_ft=p.get("silent_rise", gd.RISE_FT),
                                                   min_gap_min=p.get("silent_min_gap", gd.MIN_GAP_MIN))
            if "FROZEN" in rules:
                alarms["FROZEN"] = gd.frozen_alarm(s, now, upstream=up, op_max=me_f.op_max_ft,
                                                   prior_record=me_f.prior_record_ft,
                                                   tol_ft=p.get("frozen_tol", gd.FROZEN_TOL_FT),
                                                   min_flat_h=p.get("frozen_min_flat_h", gd.FROZEN_MIN_FLAT_H),
                                                   in_flood_ft=p.get("frozen_in_flood", gd.FROZEN_IN_FLOOD_FT))
            if "IMPLAUSIBLE" in rules:
                alarms["IMPLAUSIBLE"] = gd.implausible_alarm(s, now, me_f.op_max_ft, me_f.prior_record_ft)
            if "UNDER_READ" in rules:
                alarms["UNDER_READ"] = gd.under_read_alarm(
                    s, now, up, travel_h=tr, rise_ft=p.get("ur_rise", gd.UR_RISE_FT),
                    fraction=p.get("ur_fraction", gd.UR_FRACTION),
                    upstream_op_max=None if up_f is None else up_f.op_max_ft,
                    upstream_prior_record=None if up_f is None else up_f.prior_record_ft) if up is not None else None
            for rule, x in alarms.items():
                if x and not on.get(rule):
                    new = rule not in last_on or now - last_on[rule] > pd.Timedelta(hours=EPISODE_GAP_H)
                    episode[rule] = episode.get(rule, 0) + new
                    rows.append({"event": ev, "site": site, "nwsli": nwsli(ctx, ev, site), "rule": rule,
                                 "episode": episode[rule], "new_episode": new,
                                 "fired_at_utc": pd.Timestamp(x["fired_at"]), "step_utc": now,
                                 "upstream": up_site or "", "travel_h": round(tr, 2) if up_site else "",
                                 "detail": detail(rule, x)})
                if x:
                    last_on[rule] = now
                on[rule] = bool(x)
    finally:
        gd.CEILING_MARGIN_FT, gd.SPIKE_FT = saved
    return rows


COLUMNS = ["event", "site", "nwsli", "rule", "episode", "new_episode", "fired_at_utc", "step_utc", "upstream",
           "travel_h", "detail"]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("floods", nargs="+", help="event names, e.g. texas harvey")
    p.add_argument("--sites", nargs="*", help="only these USGS site numbers")
    p.add_argument("--local", help="also print local time in this zone, e.g. America/Chicago")
    p.add_argument("--test", action="store_true", help="allow test floods (only after thresholds are locked)")
    a = p.parse_args()

    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    split = dict(zip(f.event, f.dev_test))
    for ev in a.floods:
        if ev not in split:
            sys.exit(f"unknown flood: {ev}")
        if split[ev] == "test":
            problem = check_locked()
            if not a.test or problem:
                sys.exit(f"{ev} is a TEST flood. Test floods are replayed once, with --test, after the lock"
                         + (f": {problem}" if problem else "."))
    ctx = build_context(a.floods)
    rows, current = [], None
    for ev, site in gauges(ctx, a.sites):
        if ev != current:
            current = ev
            print(f"\n=== {ev}: {sum(1 for e, _ in gauges(ctx, a.sites) if e == ev)} gauges ===", flush=True)
        for x in replay_gauge(ctx, ev, site, rules=gd.ACTIVE_RULES):
            rows.append(x)
            if x["new_episode"]:
                fired = x["fired_at_utc"]
                loc = f" ({fired.tz_convert(a.local):%m-%d %H:%M %Z})" if a.local else ""
                print(f"{fired:%Y-%m-%d %H:%M} UTC{loc} | {site} {x['nwsli']:6s} | {x['rule']:11s} | {x['detail']}",
                      flush=True)
    d = pd.DataFrame(rows, columns=COLUMNS)
    out = DATA / f"replay_{'_'.join(a.floods)}{'_sites' if a.sites else ''}.csv"
    d.to_csv(out, index=False)
    e = d[d.new_episode.astype(bool)] if len(d) else d
    print(f"\n{len(e)} alarm episodes on {e.site.nunique()} gauges" + (f": {e.rule.value_counts().to_dict()}" if len(e) else "")
          + f" ({len(d)} raw alarms before merging repeats within {EPISODE_GAP_H} h)")
    print(f"wrote {out.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()