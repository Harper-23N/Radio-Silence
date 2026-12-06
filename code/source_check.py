"""RadioSilence: is the live feed itself trustworthy? (simultaneous-silence check, Week 8 "srccheck" hour)

Run from the project folder:   python code/source_check.py
A live-feed silence could be the GAUGE failing, or Iowa State's archive / the NWS-satellite relay missing
data for many gauges at once. For every live-feed silence this script asks: when this gauge went quiet,
what share of the OTHER gauges in the same flood were quiet too?

Reads   data/live/<event>/<nwsli>.csv     live feed (Iowa State HADS copy), all floods
        data/events.csv                   flood windows
        data/census_live.csv              test floods: live gaps per gauge-flood, live_class (H2)
        data/census_live_dev.csv, data/replay_dev_locked.csv, metrics.py   dev floods: detector recall
Writes  data/source_check_silences.csv    one row per silence: share of other gauges silent, flags
        data/source_check_summary.csv     H2 share, live-only outages and dev recall, before / after

Rules (fixed before looking at the results):
  Silent at time t   no live reading in the 30 min before t (the locked SILENT floor), and the gauge has
                     reported at least once before t in this flood. Checked every 5 min.
  Share              (other gauges silent) / (other gauges that have reported), at the moment this
                     gauge's own silence became known (last reading + 30 min, max over the next 15 min).
  Network-wide       share >= 25% AND at least 5 other gauges silent (primary).
                     10% and 50% are reported as a sensitivity check.
A flagged silence is not proven to be Iowa State's fault (a hurricane can knock out power or radio at many
real gauges at once); it only means it cannot be blamed on that one gauge.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
sys.path.insert(0, str(CODE))

SILENT_MIN = 30
STEP = "5min"
LOOK_MIN = 15
PRIMARY, MIN_OTHERS = 0.25, 5
SENS = (0.10, 0.50)
H2_WRONG_ALIVE = {"FROZEN", "UNDER_READ", "IMPLAUSIBLE"}


def ns(times):
    """tz-aware UTC times -> int64 nanoseconds, whatever resolution pandas stored them in."""
    return np.asarray(pd.DatetimeIndex(times).tz_convert("UTC").tz_localize(None).as_unit("ns").asi8, dtype="int64")


class Network:
    """Per flood: how many gauges were silent at each 5-min step."""

    def __init__(self, event, start, end):
        self.grid = pd.date_range(start, end, freq=STEP).as_unit("ns")
        g = self.grid.asi8                                    # nanoseconds (resolution-safe: pandas 3 may use us)
        self.silent = np.zeros(len(g), dtype=int)
        self.reported = np.zeros(len(g), dtype=int)
        self.times = {}
        folder = DATA / "live" / event
        for f in sorted(folder.glob("*.csv")) if folder.is_dir() else []:
            try:
                d = pd.read_csv(f, usecols=["time_utc", "value_ft"], encoding="utf-8-sig")
            except (ValueError, pd.errors.EmptyDataError):
                continue
            d = d[pd.to_numeric(d.value_ft, errors="coerce").notna()]
            t = pd.to_datetime(d.time_utc, utc=True, errors="coerce").dropna()
            t = t[(t >= start - pd.Timedelta(days=1)) & (t <= end)]
            t = np.unique(ns(t))
            if len(t) < 10:
                continue
            self.times[f.stem.upper()] = t
            i = np.searchsorted(t, g, side="right") - 1          # last reading at or before each step
            has = i >= 0
            since = np.where(has, g - t[np.clip(i, 0, None)], 0)
            self.reported += has
            self.silent += has & (since > SILENT_MIN * 60 * 10**9)
        self.n = len(self.times)

    def share_at(self, nwsli, last_reading):
        """(share of other gauges silent, number of other gauges silent) when this gauge's silence was known."""
        t0 = pd.Timestamp(last_reading) + pd.Timedelta(minutes=SILENT_MIN)
        k = (self.grid >= t0) & (self.grid <= t0 + pd.Timedelta(minutes=LOOK_MIN))
        if not k.any():
            return np.nan, 0
        me = 1 if nwsli and nwsli.upper() in self.times else 0
        others_silent = self.silent[k] - me
        others = self.reported[k] - me
        share = np.where(others > 0, others_silent / np.maximum(others, 1), np.nan)
        j = int(np.nanargmax(share)) if np.isfinite(share).any() else 0
        return float(share[j]), int(others_silent[j])

    def last_before(self, nwsli, t):
        x = self.times.get(str(nwsli).upper())
        if x is None:
            return None
        i = np.searchsorted(x, pd.Timestamp(t).as_unit("ns").value, side="right") - 1
        return pd.Timestamp(x[i], tz="UTC") if i >= 0 else None


def flags(share, others):
    out = {"network_wide": bool(share >= PRIMARY and others >= MIN_OTHERS)}
    for s in SENS:
        out[f"flag_{int(s * 100)}pct"] = bool(share >= s and others >= MIN_OTHERS)
    return out


def main():
    ev = pd.read_csv(DATA / "events.csv").set_index("event")
    nets = {}

    def net(event):
        if event not in nets:
            a = pd.Timestamp(ev.loc[event, "start"], tz="UTC")
            b = pd.Timestamp(ev.loc[event, "end"], tz="UTC") + pd.Timedelta(days=1)
            nets[event] = Network(event, a, b)
            print(f"  {event}: {nets[event].n} gauges with live data", flush=True)
        return nets[event]

    rows = []
    # ---- test floods: every live gap in the census (archive-dark rows and live-only outages)
    c = pd.read_csv(DATA / "census_live.csv", dtype={"site": str})
    print("test floods:", flush=True)
    for r in c.itertuples():
        js = r.live_gap_results_json
        gaps = json.loads(js) if isinstance(js, str) and js.strip() else []
        for g in gaps:
            n = net(r.event)
            last = n.last_before(r.nwsli, pd.Timestamp(g["start_utc"]) + pd.Timedelta(minutes=1)) \
                or pd.Timestamp(g["start_utc"])
            share, others = n.share_at(r.nwsli, last)
            rows.append({"set": "test_census", "event": r.event, "site": r.site, "nwsli": r.nwsli,
                         "live_class": r.live_class if isinstance(r.live_class, str) else "",
                         "dark1h": r.dark1h, "archive_relation": g.get("archive_relation", ""),
                         "silence_start_utc": g["start_utc"], "hours": g.get("hours"),
                         "share_others_silent": round(share, 3) if share == share else np.nan,
                         "others_silent": others, **flags(share, others)})

    # ---- dev floods: SILENT failure episodes used for detector recall
    import metrics
    dev = [e for e in ev.index if ev.loc[e, "dev_or_test"] == "dev"]
    print("dev floods:", flush=True)
    t = metrics.truth(dev)
    ids = pd.read_csv(DATA / "census_live_dev.csv", dtype={"site": str}).set_index(["event", "site"]).nwsli
    ep = t["episodes"]
    for e in ep[ep["class"] == "SILENT"].itertuples():
        n = net(e.event)
        nwsli = ids.get((e.event, e.site))
        last = n.last_before(nwsli, e.start + pd.Timedelta(minutes=15)) or e.start
        share, others = n.share_at(nwsli, last)
        rows.append({"set": "dev_episode", "event": e.event, "site": e.site, "nwsli": nwsli, "live_class": "SILENT",
                     "dark1h": 1, "archive_relation": "ARCHIVE_GAP_OVERLAP",
                     "silence_start_utc": last.isoformat(), "hours": np.nan,
                     "episode_start_utc": e.start.isoformat(),
                     "share_others_silent": round(share, 3) if share == share else np.nan,
                     "others_silent": others, **flags(share, others)})
    s = pd.DataFrame(rows)
    s.to_csv(DATA / "source_check_silences.csv", index=False)

    # ---- 1. how many silences coincide with network-wide gaps
    summ = []
    tc = s[s.set == "test_census"]
    print(f"\nTest floods: {len(tc)} live-feed silences; network-wide (>= {PRIMARY:.0%}, >= {MIN_OTHERS} others): "
          f"{int(tc.network_wide.sum())}  | sensitivity 10%: {int(tc.flag_10pct.sum())}, 50%: {int(tc.flag_50pct.sum())}")
    print("by flood (flagged / silences, peak share of others silent):")
    for e_, g in tc.groupby("event"):
        print(f"  {e_:40s} {int(g.network_wide.sum()):4d} / {len(g):4d}   peak {g.share_others_silent.max():.0%}")

    # ---- 2. H2: archive-dark gauge-floods whose live feed kept sending wrong values
    d = c[c.dark1h == 1]
    silent_rows = tc[(tc.dark1h == 1) & (tc.live_class == "SILENT")]
    overlap = silent_rows[silent_rows.archive_relation == "ARCHIVE_GAP_OVERLAP"]
    use = overlap if len(overlap) else silent_rows
    for col, label in (("network_wide", "primary 25%"), ("flag_10pct", "sensitivity 10%"), ("flag_50pct", "sensitivity 50%")):
        bad = set(map(tuple, use[use[col]][["event", "site"]].values))
        k = int(d.live_class.isin(H2_WRONG_ALIVE).sum())
        n0 = int((d.live_class != "NO_LIVE_DATA").sum())
        n1 = n0 - len(bad)
        summ.append({"measure": "H2 wrong-but-alive share", "rule": label, "before": f"{k}/{n0} = {k / n0:.1%}",
                     "after": f"{k}/{n1} = {k / n1:.1%}", "excluded": len(bad),
                     "note": "SILENT archive-dark rows whose live silence was network-wide left out of the denominator"})
    # ---- 3. live-only outages (archive fine, live feed silent)
    lo = tc[tc.archive_relation == "LIVE_ONLY"]
    rows0 = lo[["event", "site"]].drop_duplicates()
    for col, label in (("network_wide", "primary 25%"), ("flag_10pct", "sensitivity 10%"), ("flag_50pct", "sensitivity 50%")):
        keep = lo[~lo[col]][["event", "site"]].drop_duplicates()
        summ.append({"measure": "live-only outages (gauge-floods)", "rule": label, "before": len(rows0),
                     "after": len(keep), "excluded": len(rows0) - len(keep),
                     "note": f"{int(lo[col].sum())} of {len(lo)} live-only gaps network-wide"})

    # ---- 4. detector recall on dev floods without network-wide SILENT episodes
    rep = pd.read_csv(DATA / "replay_dev_locked.csv", dtype={"site": str})
    a = metrics.prepare(rep, t["fail"])
    de = s[s.set == "dev_episode"]
    for col, label in (("network_wide", "primary 25%"), ("flag_10pct", "sensitivity 10%"), ("flag_50pct", "sensitivity 50%")):
        bad = set(map(tuple, de[de[col]][["event", "site", "episode_start_utc"]].values))
        keep = ep[[(x.event, x.site, x.start.isoformat()) not in bad for x in ep.itertuples()]]
        b0 = metrics.score(a, ep, t["calm_days"], t["crest"]).get("ALL", {})
        b1 = metrics.score(a, keep, t["calm_days"], t["crest"]).get("ALL", {})
        summ.append({"measure": "dev detector recall (locked)", "rule": label,
                     "before": f"{b0.get('hits')}/{b0.get('failure_episodes')} = {b0.get('recall', np.nan):.2f}",
                     "after": f"{b1.get('hits')}/{b1.get('failure_episodes')} = {b1.get('recall', np.nan):.2f}",
                     "excluded": len(ep) - len(keep), "note": f"F1 {b0.get('f1', np.nan):.2f} -> {b1.get('f1', np.nan):.2f}"})

    out = pd.DataFrame(summ)
    out.to_csv(DATA / "source_check_summary.csv", index=False)
    print("\n" + out[["measure", "rule", "before", "after", "excluded"]].to_string(index=False))
    print(f"\ndev SILENT episodes checked: {len(de)}; network-wide: {int(de.network_wide.sum())}")
    print("wrote data/source_check_silences.csv, data/source_check_summary.csv")


if __name__ == "__main__":
    main()