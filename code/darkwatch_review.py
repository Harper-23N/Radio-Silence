"""Hour 63: DarkWatch midpoint review.

Run from the project folder:
    python code/darkwatch_review.py
    python code/darkwatch_review.py --log data/darkwatch_log.csv data/darkwatch_log_v2.csv

Rules (fixed before looking at the results; copy into the logbook):

  Usual interval   For each gauge, the median step between successive NEW latest_obs_time_utc values,
                   measured from polls after the cron-job.org switch (00:35 UTC 24 Nov 2026), when polling
                   was every 15 min. Falls back to all polls if fewer than 5 steps. Floor 15 min.
                   This is the feed's delivery cycle (e.g. 60 min for hourly GOES transmissions).
  Silent           minutes_since_obs > K x usual interval (K = 3), or the gauge is missing from the reply.
  Episode          consecutive silent polls of one gauge. Ends at the first poll that is not silent.
  Logger check     the logger's own cadence during the episode. If the biggest gap between polls inside
                   or just around the episode is > 45 min (> 120 min before the switch, when GitHub ran
                   about hourly), the episode is marked logger_gap = True.
  Rising           last reading before silence minus the lowest reading in the 6 h before it >= 0.5 ft,
                   OR the first reading after silence is >= 0.5 ft above the last one before (rose while dark).
  Shared gap       silence onsets within 15 min of each other chain into a cluster; 5+ distinct gauges in a
                   cluster = shared ingest/feed gap, not a gauge problem (same rule as Hour 61).

  Auto screen      CANDIDATE = rising, not in a shared gap, no logger gap. Everything else is kept in the
                   episode file with the reason. The flood-warning check (IEM VTEC browser) is by hand:
                   fill flood_warning / warning_id / keep / notes in data/darkwatch_events.csv.

Writes
  data/darkwatch_episodes.csv   every silent episode, with screen reason
  data/darkwatch_events.csv     candidates only, with blank columns for the hand check
                                (not overwritten if it exists; use --force)
  data/darkwatch_cadence.csv    polls per UTC day, before/after the switch
Prints a summary to paste into the logbook.
"""
from __future__ import annotations

import argparse
import os
import sys

import pandas as pd

from darkwatch_log import CUTOFF, ORIGINAL, read_v2

SWITCH = pd.Timestamp("2026-11-24T00:35", tz="UTC")   # cron-job.org takes over (logbook, Hour 17)
K = 3.0                     # silent when age > K x usual interval
FLOOR_MIN = 15.0            # usual interval never below the 15-min poll cadence
LOGGER_GAP_MIN = 45.0       # after the switch: a poll gap this long means the logger missed slots
LOGGER_GAP_BEFORE = 120.0   # before the switch GitHub ran ~hourly, so only 2 h+ counts
RISE_WIN_H = 6.0            # look-back window for "rising"
RISE_FT = 0.5               # rise threshold, ft
WINDOW_MIN = 15.0           # shared-gap clustering window (Hour 61)
MIN_GAUGES = 5              # shared-gap cluster size (Hour 61)


def load(paths: list[str], until: str = CUTOFF) -> pd.DataFrame:
    frames = []
    for p in paths:
        kw = {"dtype": {"site": str}, "encoding_errors": "replace"}
        v2 = os.path.abspath(p) == str(ORIGINAL)               # v2 = the original file plus the daily files
        f = read_v2(**kw) if v2 else pd.read_csv(p, **kw)
        print(f"{p}: {len(f):,} rows, columns {list(f.columns)}")
        f["source_file"] = os.path.basename(p)
        frames.append(f)
    for f in frames:
        t = pd.to_datetime(f.poll_time_utc, utc=True, format="ISO8601", errors="coerce")
        print(f"  {f.source_file.iloc[0]}: polls {t.min():%m-%d %H:%M} to {t.max():%m-%d %H:%M} UTC, "
              f"max rows per (site, poll) = {f.groupby(['site', 'poll_time_utc']).size().max()}")
    d = pd.concat(frames, ignore_index=True)
    if "time_series_id" not in d:
        d["time_series_id"] = ""
    need = {"poll_time_utc", "site", "latest_obs_time_utc", "latest_value_ft", "minutes_since_obs"}
    miss = need - set(d.columns)
    if miss:
        sys.exit(f"log is missing columns {miss}; tell me what the logger writes now")
    d["poll"] = pd.to_datetime(d.poll_time_utc, utc=True, format="ISO8601", errors="coerce")
    d["obs"] = pd.to_datetime(d.latest_obs_time_utc, utc=True, format="ISO8601", errors="coerce")
    d["val"] = pd.to_numeric(d.latest_value_ft, errors="coerce")
    d["age"] = pd.to_numeric(d.minutes_since_obs, errors="coerce")
    bad = d.poll.isna().sum()
    if bad:
        print(f"dropped {bad} rows with an unreadable poll time")
    d = d[d.poll.notna()]
    late = d.poll > pd.Timestamp(until)
    print(f"cut-off {until}: left out {int(late.sum()):,} later rows")
    d = d[~late]
    n0 = len(d)
    # v2 logs one row per time series, so a gauge can have 2-3 rows in one poll. Keep the NEWEST reading:
    # if any series at the gauge was still sending, the gauge was not dark. Report where series disagree.
    grp = d.groupby(["site", "poll"])
    spread = (grp.obs.transform("max") - grp.obs.transform("min")).dt.total_seconds() / 60
    multi = d[grp.site.transform("size") > 1]
    dis = d[spread > 60].drop_duplicates(["site", "poll"])
    print(f"(site, poll) pairs with more than one row: {multi[['site', 'poll']].drop_duplicates().shape[0]:,} "
          f"at {multi.site.nunique()} gauges")
    print(f"  pairs where the series' latest readings differ by > 60 min: {len(dis):,} at {dis.site.nunique()} gauges"
          + (f" {sorted(dis.site.unique())[:10]}" if len(dis) else ""))
    if "time_series_id" in d:
        d.attrs["series_disagree"] = dis
    d = (d.sort_values(["site", "poll", "obs"], ascending=[True, True, False], na_position="last")
           .drop_duplicates(["site", "poll"]))
    print(f"kept the newest reading per (site, poll): removed {n0 - len(d)} rows; "
          f"{len(d):,} rows, {d.site.nunique()} gauges\n")
    return d.reset_index(drop=True)


def cadence(d: pd.DataFrame) -> pd.DataFrame:
    polls = pd.Series(sorted(d.poll.unique()))
    gaps = polls.diff().dt.total_seconds() / 60
    print("LOGGER CADENCE")
    print(f"  first poll {polls.iloc[0]:%Y-%m-%d %H:%M}, last poll {polls.iloc[-1]:%Y-%m-%d %H:%M} UTC, "
          f"{len(polls)} distinct polls")
    for name, m in [("before switch", polls < SWITCH), ("after switch", polls >= SWITCH)]:
        p = polls[m]
        if len(p) < 2:
            print(f"  {name}: {len(p)} polls"); continue
        hrs = (p.iloc[-1] - p.iloc[0]).total_seconds() / 3600
        g = p.diff().dt.total_seconds().div(60).dropna()
        slots = hrs * 4 + 1
        print(f"  {name}: {len(p)} polls over {hrs:.1f} h = {len(p)/slots:.0%} of 15-min slots; "
              f"median gap {g.median():.0f} min; longest gap {g.max():.0f} min "
              f"(ending {p.iloc[int(g.values.argmax()) + 1]:%m-%d %H:%M})")
    after = polls[polls >= SWITCH]
    if len(after):
        first24 = after[after < after.iloc[0] + pd.Timedelta(hours=24)]
        print(f"  first 24 h after switch: {len(first24)} polls (96 expected)  <- logbook [fill in]")
    long = [(polls.iloc[i - 1], g) for i, g in gaps.items() if g > LOGGER_GAP_MIN and polls.iloc[i] >= SWITCH]
    print(f"  poll gaps > {LOGGER_GAP_MIN:.0f} min after switch: {len(long)}")
    for t, g in long[:10]:
        print(f"    {t:%m-%d %H:%M} UTC  {g:.0f} min")
    day = polls.dt.floor("D")
    c = (pd.DataFrame({"day_utc": day.dt.strftime("%Y-%m-%d"), "after_switch": polls >= SWITCH})
         .groupby(["day_utc", "after_switch"]).size().rename("polls").reset_index())
    return c, polls


def usual_interval(d: pd.DataFrame) -> pd.Series:
    out = {}
    for s, g in d.groupby("site"):
        def steps(x):
            o = x.obs.dropna().drop_duplicates().sort_values()
            return o.diff().dt.total_seconds().div(60).dropna()
        st = steps(g[g.poll >= SWITCH])
        if len(st) < 5:
            st = steps(g)
        out[s] = max(FLOOR_MIN, st.median()) if len(st) else float("nan")
    return pd.Series(out, name="usual_min")


def episodes(d: pd.DataFrame, usual: pd.Series, polls: pd.Series) -> pd.DataFrame:
    d = d.join(usual, on="site")
    d["silent"] = d.obs.isna() | (d.age > K * d.usual_min)
    rows = []
    for s, g in d.groupby("site"):
        g = g.reset_index(drop=True)
        run = (g.silent != g.silent.shift()).cumsum()
        for _, e in g[g.silent].groupby(run[g.silent]):
            i0, i1 = e.index[0], e.index[-1]
            before = g.iloc[:i0]
            after = g.iloc[i1 + 1:]
            last_obs = e.obs.dropna().min() if e.obs.notna().any() else (before.obs.dropna().max() if len(before) else pd.NaT)
            last_val = g.loc[g.obs == last_obs, "val"].dropna()
            last_val = last_val.iloc[0] if len(last_val) else float("nan")
            # 6 h look-back on distinct readings the logger saw
            seen = g.iloc[:i1 + 1].dropna(subset=["obs"]).drop_duplicates("obs")
            win = seen[(seen.obs <= last_obs) & (seen.obs >= last_obs - pd.Timedelta(hours=RISE_WIN_H))] if pd.notna(last_obs) else seen.iloc[0:0]
            rise6 = last_val - win.val.min() if len(win) and pd.notna(last_val) else float("nan")
            nxt = after.dropna(subset=["obs"])
            nxt = nxt[nxt.obs > last_obs] if pd.notna(last_obs) else nxt
            first_back = nxt.iloc[0] if len(nxt) else None
            jump = (first_back.val - last_val) if first_back is not None else float("nan")
            end_t = first_back.obs if first_back is not None else e.poll.iloc[-1]
            dark_h = (end_t - last_obs).total_seconds() / 3600 if pd.notna(last_obs) else float("nan")
            # logger cadence inside the episode, including the poll before and after
            lo = before.poll.iloc[-1] if len(before) else e.poll.iloc[0]
            hi = after.poll.iloc[0] if len(after) else e.poll.iloc[-1]
            p = polls[(polls >= lo) & (polls <= hi)]
            max_poll_gap = p.diff().dt.total_seconds().div(60).max() if len(p) > 1 else 0.0
            rows.append(dict(
                site=s, usual_min=g.usual_min.iloc[0], onset_poll_utc=e.poll.iloc[0], last_silent_poll_utc=e.poll.iloc[-1],
                n_silent_polls=len(e), max_age_min=e.age.max(), missing_from_reply=bool(e.obs.isna().any()),
                last_obs_utc=last_obs, last_value_ft=last_val, rise_6h_ft=rise6,
                back_obs_utc=first_back.obs if first_back is not None else pd.NaT,
                back_value_ft=first_back.val if first_back is not None else float("nan"),
                jump_ft=jump, dark_h=dark_h, still_silent=first_back is None,
                max_poll_gap_min=max_poll_gap, after_switch=e.poll.iloc[0] >= SWITCH))
    return pd.DataFrame(rows)


def shared_gaps(ep: pd.DataFrame) -> pd.DataFrame:
    ep = ep.sort_values("onset_poll_utc").reset_index(drop=True)
    gap = ep.onset_poll_utc.diff().dt.total_seconds().div(60)
    ep["cluster"] = (gap.isna() | (gap > WINDOW_MIN)).cumsum()
    size = ep.groupby("cluster").site.nunique()
    ep["cluster_gauges"] = ep.cluster.map(size)
    ep["shared_gap"] = ep.cluster_gauges >= MIN_GAUGES
    return ep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", nargs="+", default=None)
    ap.add_argument("--watchlist", default="data/watchlist.csv")
    ap.add_argument("--force", action="store_true", help="overwrite data/darkwatch_events.csv")
    ap.add_argument("--until", default=CUTOFF, help="last poll to use, UTC (default: the paper's cut-off)")
    a = ap.parse_args()
    logs = a.log or [p for p in ("data/darkwatch_log.csv", "data/darkwatch_log_v2.csv") if os.path.exists(p)]
    if not logs:
        sys.exit("no log found; pass --log path/to/log.csv")
    d = load(logs, a.until)
    cad, polls = cadence(d)

    err = [p + ".errors" for p in [*logs, "data/darkwatch_log_v2"] if os.path.exists(p + ".errors")]
    for p in err:
        lines = [x for x in open(p, encoding="utf-8", errors="replace") if x.strip()]
        print(f"  {p}: {len(lines)} failed polls" + (f", last: {lines[-1].strip()[:120]}" if lines else ""))

    usual = usual_interval(d)
    print(f"\nUSUAL INTERVAL (min) across {usual.notna().sum()} gauges: "
          f"{usual.value_counts().sort_index().head(8).to_dict()}")
    nodata = usual[usual.isna()].index.tolist()
    if nodata:
        print(f"  {len(nodata)} gauges never returned a reading (left out): {nodata[:10]}")

    d = d[d.site.isin(usual.dropna().index)]
    usual = usual.dropna()
    ep = episodes(d, usual, polls)
    if ep.empty:
        print("\nNo silent episodes at all (K = 3). Result: none, which is still a result.")
        return
    ep = shared_gaps(ep)
    ep["rising"] = (ep.rise_6h_ft >= RISE_FT) | (ep.jump_ft >= RISE_FT)
    ep["logger_gap"] = ep.max_poll_gap_min > ep.after_switch.map({True: LOGGER_GAP_MIN, False: LOGGER_GAP_BEFORE})
    ep["screen"] = "CANDIDATE"
    ep.loc[~ep.rising, "screen"] = "QUIET_WATER"
    unknown = ep.rise_6h_ft.isna() & ep.jump_ft.isna()
    ep.loc[unknown, "screen"] = "RISE_UNKNOWN"          # no values to judge: check by hand, don't call it quiet
    ep.loc[ep.logger_gap, "screen"] = "LOGGER_GAP"
    ep.loc[ep.shared_gap, "screen"] = "SHARED_GAP"

    if os.path.exists(a.watchlist):
        w = pd.read_csv(a.watchlist, dtype=str)[["site", "nwsli", "name"]]
        ep = ep.merge(w, on="site", how="left")

    print(f"\nSILENT EPISODES (age > {K:g} x usual interval): {len(ep)} at {ep.site.nunique()} gauges")
    print("  by screen:", ep.screen.value_counts().to_dict())
    print("  before / after switch:", ep.after_switch.map({False: "before", True: "after"}).value_counts().to_dict())
    print("  still silent at last poll:", int(ep.still_silent.sum()))
    sh = ep[ep.shared_gap].groupby("cluster").agg(start=("onset_poll_utc", "min"), gauges=("site", "nunique"))
    print(f"  shared gaps ({MIN_GAUGES}+ gauges within {WINDOW_MIN:g} min): {len(sh)}")
    for _, r in sh.iterrows():
        print(f"    {r.start:%m-%d %H:%M} UTC  {r.gauges} gauges")
    for k in (2, 4):
        n = (d.join(usual, on="site").pipe(lambda x: x.obs.isna() | (x.age > k * x.usual_min))).sum()
        print(f"  sensitivity: silent polls at K = {k}: {n}  (K = 3: {(ep.n_silent_polls).sum()})")

    cand = ep[ep.screen.isin(["CANDIDATE", "RISE_UNKNOWN"])].sort_values("onset_poll_utc")
    print(f"\nCANDIDATES for the flood-warning check: {len(cand)}")
    cols = ["site", "nwsli", "name", "last_obs_utc", "dark_h", "last_value_ft", "rise_6h_ft", "jump_ft"]
    if len(cand):
        with pd.option_context("display.width", 200, "display.max_columns", 20):
            print(cand[[c for c in cols if c in cand]].round({"dark_h": 1, "last_value_ft": 2, "rise_6h_ft": 2, "jump_ft": 2}).to_string(index=False))
        print("  For each: IEM VTEC browser (mesonet.agron.iastate.edu/vtec/) -> was a flood warning (FL.W / FA.W / FF.W)"
              " active for that point or county at last_obs_utc?")

    os.makedirs("data", exist_ok=True)
    ep.to_csv("data/darkwatch_episodes.csv", index=False)
    cad.to_csv("data/darkwatch_cadence.csv", index=False)
    out = "data/darkwatch_events.csv"
    ev = cand.assign(flood_warning="", warning_id="", keep="", notes="")
    if os.path.exists(out) and not a.force:
        out = "data/darkwatch_events_auto.csv"
        print(f"\ndata/darkwatch_events.csv exists (hand edits kept); wrote {out} instead. Use --force to replace.")
    ev.to_csv(out, index=False)
    print(f"\nwrote data/darkwatch_episodes.csv ({len(ep)}), {out} ({len(ev)}), data/darkwatch_cadence.csv")


if __name__ == "__main__":
    main()