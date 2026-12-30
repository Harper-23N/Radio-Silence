"""RadioSilence: live evaluation of the LOCKED detector on the DarkWatch log (guide: "Live evaluation on DarkWatch").

Run from the project folder:   python code/darkwatch_eval.py            (detect only, no internet)
                               python code/darkwatch_eval.py --verify   (also check each alarm against USGS data)
Reads   data/darkwatch_log.csv (v1, 21-28 Nov 2026), data/darkwatch_log_v2.csv and data/darkwatch_log_v2/ (v2, from 28 Nov 2026)
        data/watchlist.csv, data/features.csv (op_max_ft, prior_record_ft), data/neighbours.csv (upstream)
Writes  results/darkwatch_eval.csv   one row per alarm episode (with the USGS check if --verify)

What the detector sees: only what DarkWatch saw. Each reading enters the feed at the first poll that returned
it (not at its observation time), and the rules run at every poll on readings seen so far, exactly as a
forecaster's tool polling every 15 min would. Rules and thresholds are the locked gd_detect.py ones; nothing
is tuned here. Episodes are merged as in replay.py (a rule re-firing within EPISODE_GAP_H continues an episode).
Limits (reported, not fixed): DarkWatch keeps only the newest reading per poll, so gauges reporting every 5 min
are seen every 15 min; v1 values of 4 sites that switched between sensors are not used; a SILENT alarm while
DarkWatch itself missed polls (gap > 30 min) is marked DARKWATCH_GAP and not counted.

--verify (needs internet; USGS_API_KEY recommended) checks the USGS record 12 h around each alarm:
  SILENT       CONFIRMED if DarkWatch was polling through the silence (the feed really had nothing new);
               note says whether the USGS record later filled the gap (transmission) or not (gauge stopped).
  FROZEN       CONFIRMED if the USGS record moved >= 0.2 ft over the flat stretch; FALSE_ALARM if it also stayed
               within 0.1 ft (the river really was flat); UNCLEAR between.
  IMPLAUSIBLE  CONFIRMED if USGS has no value within 7 min of the reading, or one more than 1 ft away
               (removed or corrected); FALSE_ALARM if USGS kept it.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import gd_detect as gd  # noqa: E402
from darkwatch_log import CUTOFF, read_v2  # noqa: E402
from replay import EPISODE_GAP_H, detail  # noqa: E402

ROOT = CODE.parent
DATA, RESULTS = ROOT / "data", ROOT / "results"
V1_BAD = {"08101340", "08104590", "08167200", "08168770"}     # switched sensors poll to poll in v1 (darkwatch.py)
HISTORY_H = 72                                                # readings kept behind each poll (rules need <= 27 h)
POLL_GAP_MIN = 30


def load_log(until=CUTOFF):
    """All rows as (poll, site, series, obs, value). v1 rows join the site's only v2 series, if it has one."""
    v2 = read_v2(dtype={"site": str, "time_series_id": str})
    v1 = pd.read_csv(DATA / "darkwatch_log.csv", dtype={"site": str})
    one = v2.dropna(subset=["time_series_id"]).groupby("site").time_series_id.unique()
    one = {s: ids[0] for s, ids in one.items() if len(ids) == 1}
    v1 = v1[v1.site.isin(one) & ~v1.site.isin(V1_BAD)].assign(time_series_id=lambda d: d.site.map(one))
    d = pd.concat([v1, v2], ignore_index=True)
    d["poll"] = pd.to_datetime(d.poll_time_utc, utc=True, format="ISO8601")
    d["obs"] = pd.to_datetime(d.latest_obs_time_utc, utc=True, format="ISO8601", errors="coerce")
    d["value"] = pd.to_numeric(d.latest_value_ft, errors="coerce")
    d = d[d.poll <= pd.Timestamp(until)]
    return d[["poll", "site", "time_series_id", "obs", "value"]]


def limits():
    """(op_max, prior_record) per site, from the flood the site was watched for (watchlist name)."""
    w = pd.read_csv(DATA / "watchlist.csv", dtype=str)
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str}).set_index(["event", "site"])
    out = {}
    for r in w.itertuples():
        x = f.loc[(r.name, r.site)] if (r.name, r.site) in f.index else None
        out[r.site] = (None, None) if x is None else (
            x.op_max_ft if pd.notna(x.op_max_ft) else None, x.prior_record_ft if pd.notna(x.prior_record_ft) else None)
    return out, dict(zip(w.site, w.nwsli)), dict(zip(w.site, w.name))


def feed(rows):
    """Readings of one series, indexed by observation time, with the poll that first returned each."""
    r = rows.dropna(subset=["obs", "value"]).sort_values("poll")
    r = r.drop_duplicates("obs", keep="first").sort_values("obs")
    return pd.Series(r.value.to_numpy(), index=pd.DatetimeIndex(r.obs)), pd.Series(r.poll.to_numpy(), index=pd.DatetimeIndex(r.obs))


def seen_by(s, first, now):
    """What the detector knew at poll `now`: readings first returned at or before it, last HISTORY_H hours."""
    k = (first.to_numpy() <= now) & (s.index >= now - pd.Timedelta(hours=HISTORY_H))
    return s[k]


def run_series(site, sid, rows, polls, up, lim):
    s, first = feed(rows)
    if len(s) < 10:
        return []
    op_max, prior = lim
    out, on, last_on, episode = [], {}, {}, {}
    # IMPLAUSIBLE: flags from the whole feed, each knowable when the reading (or, for a spike, the next one) arrived
    flags = gd.implausible_flags(s, None, op_max, prior)
    imp = {}
    for f in flags:
        known = first[f["fired_at"]] if f["fired_at"] in first.index else first[f["reading_at"]]
        imp.setdefault(pd.Timestamp(known), []).append(f)
    prev = None
    for now in polls:
        alarms = {"SILENT": None, "FROZEN": None, "IMPLAUSIBLE": None}
        cur = seen_by(s, first, now)
        if len(cur) >= 10:
            alarms["SILENT"] = gd.silent_alarm(cur, now)
            u = None if up is None else seen_by(*up, now)
            alarms["FROZEN"] = gd.frozen_alarm(cur, now, upstream=u, op_max=op_max, prior_record=prior)
        new = [f for t, fs in imp.items() if (prev is None or t > prev) and t <= now for f in fs]
        alarms["IMPLAUSIBLE"] = new[0] if new else None
        for rule, x in alarms.items():
            if x and not on.get(rule):
                fresh = rule not in last_on or now - last_on[rule] > pd.Timedelta(hours=EPISODE_GAP_H)
                episode[rule] = episode.get(rule, 0) + fresh
                row = {"site": site, "time_series_id": sid, "rule": rule, "episode": episode[rule],
                       "new_episode": fresh, "fired_at_utc": pd.Timestamp(x["fired_at"]), "poll_utc": now,
                       "detail": detail(rule, x)}
                if rule == "SILENT":
                    row.update(silence_start=x["last_reading_at"], stage_ft=x["last_stage_ft"])
                elif rule == "FROZEN":
                    row.update(silence_start=x["flat_since"], stage_ft=x["stage_ft"])
                else:
                    row.update(silence_start=x["reading_at"], stage_ft=x["stage_ft"])
                out.append(row)
            if x:
                last_on[rule] = now
            on[rule] = bool(x)
        prev = now
    return out


def poll_gap(site_polls, a, b):
    """Longest gap (min) between DarkWatch polls of this site from a to b."""
    p = pd.DatetimeIndex(site_polls).as_unit("ns")             # pandas 3 may store microseconds
    a, b = pd.Timestamp(a).as_unit("ns"), pd.Timestamp(b).as_unit("ns")
    p = p[(p >= a) & (p <= b)]
    edges = np.r_[a.value, p.asi8, b.value]
    return float(np.diff(np.sort(edges)).max() / 6e10)


def verify(r):
    """(verdict, note) from the USGS record around one alarm. Needs gd_fetch and internet."""
    from gd_fetch import usgs_continuous
    a, b = r.silence_start - pd.Timedelta(hours=6), r.fired_at_utc + pd.Timedelta(hours=6)
    rows = usgs_continuous(r.site, a.strftime("%Y-%m-%dT%H:%M:%SZ"), b.strftime("%Y-%m-%dT%H:%M:%SZ"))
    u = pd.Series([v for _, v, _ in rows], index=pd.to_datetime([t for t, _, _ in rows], utc=True, format="ISO8601"),
                  dtype=float).dropna()
    if r.rule == "SILENT":
        if r.max_poll_gap_min > POLL_GAP_MIN:
            return "DARKWATCH_GAP", f"DarkWatch missed polls ({r.max_poll_gap_min:.0f} min gap)"
        inside = u[(u.index > r.silence_start) & (u.index < r.fired_at_utc)]
        return "CONFIRMED", ("USGS record later filled the gap: transmission, not the sensor" if len(inside)
                             else "USGS record also empty: the gauge stopped")
    if r.rule == "FROZEN":
        w = u[(u.index >= r.silence_start) & (u.index <= r.fired_at_utc)]
        if len(w) < 2:
            return "UNCLEAR", "USGS has no record for the flat stretch"
        rng = float(w.max() - w.min())
        if rng >= 0.2:
            return "CONFIRMED", f"USGS record moved {rng:.2f} ft while the feed stayed flat"
        if rng <= 0.1:
            return "FALSE_ALARM", f"USGS record also flat ({rng:.2f} ft): the river really was flat"
        return "UNCLEAR", f"USGS record moved {rng:.2f} ft"
    near = u[(u.index >= r.silence_start - pd.Timedelta(minutes=7)) & (u.index <= r.silence_start + pd.Timedelta(minutes=7))]
    if not len(near):
        return "CONFIRMED", "USGS has no value at that time (removed)"
    d = float((near - r.stage_ft).abs().min())
    return ("CONFIRMED", f"USGS value differs by {d:.2f} ft (corrected)") if d > 1 else \
           ("FALSE_ALARM", "USGS kept the value")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify", action="store_true", help="check each alarm against the USGS record (internet)")
    ap.add_argument("--until", default=CUTOFF, help="last poll to use, UTC (default: the paper's cut-off)")
    a = ap.parse_args()

    d = load_log(a.until)
    print(f"cut-off {a.until}")
    lim, ids, flood = limits()
    nb = pd.read_csv(DATA / "neighbours.csv", dtype={"site": str, "neighbour": str})
    nb = nb[nb.direction == "upstream"].sort_values(["site", "rank"])
    polls_of = {s: np.sort(g.poll.unique()) for s, g in d.groupby("site")}
    span = (d.poll.min(), d.poll.max())
    print(f"DarkWatch log: {span[0]:%d %b %H:%M} to {span[1]:%d %b %H:%M} UTC, {d.poll.nunique()} polls, "
          f"{d.site.nunique()} gauges, {d.dropna(subset=['time_series_id']).groupby(['site', 'time_series_id']).ngroups} series",
          flush=True)

    feeds = {k: g for k, g in d.dropna(subset=["time_series_id"]).groupby(["site", "time_series_id"])}
    first_series = {}
    for (site, sid), g in feeds.items():
        first_series.setdefault(site, (site, sid))
    rows = []
    for i, ((site, sid), g) in enumerate(feeds.items(), 1):
        up = None
        for cand in nb[nb.site == site].neighbour:
            if cand in first_series:
                up = feed(feeds[first_series[cand]])
                break
        rows += run_series(site, sid, g, pd.DatetimeIndex(polls_of[site]), up, lim.get(site, (None, None)))
        if i % 25 == 0:
            print(f"  {i}/{len(feeds)} series", flush=True)

    cols = ["site", "nwsli", "watched_for", "time_series_id", "rule", "episode", "new_episode", "fired_at_utc",
            "poll_utc", "silence_start", "stage_ft", "max_poll_gap_min", "detail", "verdict", "note"]
    e = pd.DataFrame(rows, columns=[c for c in cols if c not in ("nwsli", "watched_for", "max_poll_gap_min", "verdict", "note")])
    e = e[e.new_episode].copy() if len(e) else e
    e["nwsli"], e["watched_for"] = e.site.map(ids), e.site.map(flood)
    e["max_poll_gap_min"] = [poll_gap(pd.DatetimeIndex(polls_of[r.site]), pd.Timestamp(r.silence_start), r.poll_utc)
                             for r in e.itertuples()] if len(e) else []
    e["verdict"], e["note"] = "", ""
    if len(e):
        gapped = (e.rule == "SILENT") & (e.max_poll_gap_min > POLL_GAP_MIN)
        e.loc[gapped, ["verdict", "note"]] = ["DARKWATCH_GAP", "DarkWatch missed polls during the silence"]
    if a.verify:
        for i in e.index[e.verdict == ""]:
            try:
                e.loc[i, ["verdict", "note"]] = verify(e.loc[i])
            except Exception as ex:                                # one failed check must not lose the rest
                e.loc[i, ["verdict", "note"]] = ["NOT_CHECKED", f"USGS request failed: {ex}"]
            print(f"  checked {e.loc[i, 'site']} {e.loc[i, 'rule']}: {e.loc[i, 'verdict']}", flush=True)
    RESULTS.mkdir(exist_ok=True)
    e[cols].sort_values("fired_at_utc").to_csv(RESULTS / "darkwatch_eval.csv", index=False)

    counted = e[e.verdict != "DARKWATCH_GAP"]
    print(f"\nalarm episodes: {len(e)} ({len(e) - len(counted)} during DarkWatch gaps, not counted); "
          f"by rule: {counted.rule.value_counts().to_dict()}")
    if a.verify and len(counted):
        print(f"verdicts: {counted.verdict.value_counts().to_dict()}")
        c = (counted.verdict == "CONFIRMED").sum()
        print(f"=> {len(counted)} alarms, {c} confirmed by the USGS record")
    if len(e):
        print(e[["fired_at_utc", "site", "nwsli", "rule", "stage_ft", "verdict", "detail"]].to_string(index=False))
    print("wrote results/darkwatch_eval.csv")


if __name__ == "__main__":
    main()