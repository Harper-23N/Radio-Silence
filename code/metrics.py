"""RadioSilence Hour 87: score the detector's alarms against labelled failures (development floods).

Run from the project folder, after replay.py:   python code/metrics.py data/replay_texas_harvey.csv
Test on a made-up example:                      python code/test_metrics.py

Definitions (written before scoring; keep them fixed):
  Failure episode  an archive dark gap during the rise or crest (census_live_dev.csv v2_gap_results_json,
                   in_rise or spans_peak) on a gauge-flood with fail = 1, whose live feed was not fine:
                   class from my hand labels (my_live_labels.csv) where I have one, else the census class.
                   LIVE_PRESENT (live feed fine) and NO_LIVE_DATA are left out: a live detector cannot see them.
  Alarm episode    one row of replay output with new_episode = True (repeats within 6 h already merged).
  Hit              an alarm (any rule) from 1 h before the episode starts to 2 h after it starts
                   (the live feed can fail shortly before the archive goes dark).
  True alarm       an alarm episode on a failed gauge that falls inside a failure episode
                   (1 h before its start to its end). All other alarm episodes are false.
  Precision        true alarm episodes / all alarm episodes (gauge-floods with fail = 0 or 1).
  Recall           failure episodes with a hit / all failure episodes.
  F1               2 x precision x recall / (precision + recall).
  False alarms per 100 calm gauge-days   alarm episodes on fail = 0 gauges / their days of live data x 100.
  Delay            first hit time minus episode start (h; median over hit episodes; negative = early).
  Lead             USGS crest time (archive maximum) minus first hit time (h; median; positive = before crest).
Writes data/metrics_<replay file name>.csv (one row per rule plus ALL).
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
DATA = CODE.parent / "data"
EARLY_H, HIT_H = 1.0, 2.0
NOT_DETECTABLE = {"LIVE_PRESENT", "NO_LIVE_DATA"}


def score(alarms, episodes, calm_days, crest=None):
    """Pure scoring, no files. alarms: event, site, rule, episode, fired_at_utc, fail (0/1).
    episodes: event, site, start, end. calm_days: total live days on fail = 0 gauges.
    crest: {(event, site): crest time}. Returns {rule or 'ALL': metrics dict}."""
    crest = crest or {}
    out = {}
    rules = sorted(alarms.rule.unique()) if len(alarms) else []
    for rule in rules + ["ALL"]:
        a = alarms if rule == "ALL" else alarms[alarms.rule == rule]
        eps_key = ["event", "site", "rule", "episode"]
        grouped = a.groupby(eps_key, sort=False) if len(a) else []
        n_alarm_eps, n_true, n_false_calm = 0, 0, 0
        for _, g in grouped:
            n_alarm_eps += 1
            ev, site, fail = g.event.iloc[0], g.site.iloc[0], g.fail.iloc[0]
            e = episodes[(episodes.event == ev) & (episodes.site == site)]
            inside = any(((g.fired_at_utc >= s - pd.Timedelta(hours=EARLY_H)) & (g.fired_at_utc <= t)).any()
                         for s, t in zip(e.start, e.end)) if fail == 1 else False
            n_true += inside
            n_false_calm += fail == 0
        hits, delays, leads = 0, [], []
        for r in episodes.itertuples():
            x = a[(a.event == r.event) & (a.site == r.site)]
            x = x[(x.fired_at_utc >= r.start - pd.Timedelta(hours=EARLY_H)) &
                  (x.fired_at_utc <= r.start + pd.Timedelta(hours=HIT_H))]
            if len(x):
                hits += 1
                first = x.fired_at_utc.min()
                delays.append((first - r.start).total_seconds() / 3600)
                c = crest.get((r.event, r.site))
                if c is not None:
                    leads.append((c - first).total_seconds() / 3600)
        p = n_true / n_alarm_eps if n_alarm_eps else np.nan
        rc = hits / len(episodes) if len(episodes) else np.nan
        f1 = 2 * p * rc / (p + rc) if p == p and rc == rc and (p + rc) > 0 else (0.0 if p == p and rc == rc else np.nan)
        out[rule] = {"alarm_episodes": n_alarm_eps, "true_alarms": n_true, "precision": p,
                     "failure_episodes": len(episodes), "hits": hits, "recall": rc, "f1": f1,
                     "false_per_100_calm_gauge_days": 100 * n_false_calm / calm_days if calm_days else np.nan,
                     "median_delay_h": float(np.median(delays)) if delays else np.nan,
                     "median_lead_h": float(np.median(leads)) if leads else np.nan}
    return out


def load_live_days(event, nwsli, start, end):
    p = DATA / "live" / event / f"{nwsli}.csv"
    if not isinstance(nwsli, str) or not p.is_file():
        return 0.0
    t = pd.to_datetime(pd.read_csv(p, usecols=["time_utc"]).time_utc, utc=True, errors="coerce").dropna()
    t = t[(t >= start) & (t <= end)]
    return (t.max() - t.min()).total_seconds() / 86400 if len(t) > 1 else 0.0


def archive_crest(event, site, start, end):
    p = DATA / "raw" / event / f"{site}.csv"
    if not p.is_file():
        return None
    d = pd.read_csv(p, usecols=["time_utc", "value_ft"])
    d["t"] = pd.to_datetime(d.time_utc, utc=True, errors="coerce")
    d["v"] = pd.to_numeric(d.value_ft, errors="coerce")
    d = d[(d.t >= start) & (d.t <= end)].dropna(subset=["t", "v"])
    return None if d.empty else d.loc[d.v.idxmax(), "t"]


def truth(floods):
    """Labelled failure episodes, fail flags, calm live days and crest times for these (dev) floods."""
    f = pd.read_csv(DATA / "features.csv", dtype={"site": str})
    f = f[f.event.isin(floods)]
    if (f.dev_test == "test").any():
        sys.exit("Test floods are scored once, after thresholds are locked (Hour 88).")
    win = pd.read_csv(DATA / "census_archive_dev.csv", dtype={"site": str}).set_index(["event", "site"])
    live = pd.read_csv(DATA / "census_live_dev.csv", dtype={"site": str}).set_index(["event", "site"])
    lab = pd.read_csv(DATA / "my_live_labels.csv", dtype={"site": str}).set_index(["event", "site"])
    eps, skipped = [], {}
    for x in f[f.fail == 1].itertuples():
        key = (x.event, x.site)
        cls = lab.my_class.get(key) if key in lab.index else None
        cls = cls if isinstance(cls, str) else live.v2_live_class.get(key)
        if cls in NOT_DETECTABLE:
            skipped[cls] = skipped.get(cls, 0) + 1
            continue
        js = live.v2_gap_results_json.get(key)
        for g in json.loads(js) if isinstance(js, str) else []:
            if g.get("in_rise") or g.get("spans_peak"):
                eps.append({"event": x.event, "site": x.site, "start": pd.Timestamp(g["start_utc"]),
                            "end": pd.Timestamp(g["end_utc"]), "class": cls or "unknown"})
    episodes = pd.DataFrame(eps, columns=["event", "site", "start", "end", "class"])
    fail = {(x.event, x.site): x.fail for x in f.itertuples()}
    calm_days = 0.0
    for x in f[f.fail == 0].itertuples():
        if (x.event, x.site) in win.index:
            w = win.loc[(x.event, x.site)]
            calm_days += load_live_days(x.event, live.nwsli.get((x.event, x.site)),
                                        pd.Timestamp(w.start_utc), pd.Timestamp(w.end_utc))
    crest = {}
    for e in episodes[["event", "site"]].drop_duplicates().itertuples():
        w = win.loc[(e.event, e.site)]
        crest[(e.event, e.site)] = archive_crest(e.event, e.site, pd.Timestamp(w.start_utc), pd.Timestamp(w.end_utc))
    return {"episodes": episodes, "fail": fail, "calm_days": calm_days, "crest": crest, "skipped": skipped}


def prepare(replay_rows, fail):
    """Replay rows -> alarms table for score(): keep gauges with fail 0/1, number episodes per rule."""
    r = replay_rows.copy()
    r["fired_at_utc"] = pd.to_datetime(r.fired_at_utc, utc=True)
    r["fail"] = [fail.get((e, s)) for e, s in zip(r.event, r.site)]
    a = r[r.fail.isin([0, 1])].copy()
    if len(a):
        a["episode"] = a.groupby(["event", "site", "rule"]).new_episode.transform(lambda s: s.astype(bool).cumsum())
    return a


def main():
    if len(sys.argv) < 2:
        sys.exit("usage: python code/metrics.py data/replay_<floods>.csv")
    rp = Path(sys.argv[1])
    r = pd.read_csv(rp, dtype={"site": str})
    floods = sorted(r.event.unique()) if len(r) else []
    t = truth(floods)
    episodes, crest = t["episodes"], t["crest"]
    res = score(prepare(r, t["fail"]), episodes, t["calm_days"], crest)
    out = pd.DataFrame(res).T
    print(f"floods: {', '.join(floods)}; failure episodes: {len(episodes)} on {episodes.site.nunique()} gauges "
          f"(by class: {episodes['class'].value_counts().to_dict()}); left out: {t['skipped']}")
    print(f"calm live data: {t['calm_days']:.0f} gauge-days; archive crest times found: "
          f"{sum(v is not None for v in crest.values())} of {len(crest)}")
    show = out.copy()
    for c in ["precision", "recall", "f1", "false_per_100_calm_gauge_days", "median_delay_h", "median_lead_h"]:
        show[c] = show[c].astype(float).round(2)
    print(show.to_string())
    dest = DATA / f"metrics_{rp.stem}.csv"
    out.to_csv(dest, index_label="rule")
    print(f"wrote {dest.relative_to(DATA.parent)}")


if __name__ == "__main__":
    main()