"""Hour 61: archive vs reality metrics (two numbers, with 95% Wilson CIs), plus sensitivity checks.

Run from the project folder:   python code/archive_vs_reality.py

DEFINITIONS (written before computing; copy these into the logbook):

(a) Archive gaps where the live feed had data.
    Population: archive-dark gauge-events (dark1h == 1) with live data, i.e. live_class not
    NO_LIVE_DATA and not UNRESOLVED (expected 217).
    "No data" = live_class SILENT. "Had data" = every other class
    (LIVE_PRESENT, FROZEN, UNDER_READ, IMPLAUSIBLE).
    (a) = had data / population. Expected 149/217.
    Sensitivity (added 1 Dec after the A3 plot, Ian 02135200): a LIVE_PRESENT row is treated as SILENT
    if a live gap of 60+ min covers at least 50% of its archive gap. Expected 148/217.

(b) Live outages the archive did not share (later repaired, or never lost).
    Population: live gaps of at least MIN_H hours in live_gap_results_json, all gauge-events.
    HEADLINE MIN_H = 1.0 (60 min). Each gap has archive_relation LIVE_ONLY, ARCHIVE_GAP_OVERLAP or
    ARCHIVE_COVERAGE_UNKNOWN. UNKNOWN is left out.
    (b) = LIVE_ONLY / (LIVE_ONLY + ARCHIVE_GAP_OVERLAP), reported per gap and per gauge-event
    (a gauge-event counts as LIVE_ONLY if it has at least one LIVE_ONLY gap), because gaps from one
    gauge are not independent.
    Sensitivity (added 1 Dec): MIN_H = 1.5 and 2.0 h. 79% of LIVE_ONLY gaps are exactly 75 min
    (four missed 15-min readings), just over the 60-min cut-off, so (b) depends on the cut-off.

Shared ingest-gap rule (fixed before looking at the "after" numbers; headline gaps >= 60 min):
    Within one event, sort LIVE_ONLY gap start times. Start a new cluster whenever the next start is more
    than WINDOW_MIN after the previous one. A cluster with MIN_GAUGES or more distinct gauges is a shared
    ingest gap (Iowa State or relay), not a gauge problem. Every live gap (any archive_relation) that starts
    inside a flagged cluster's time span is removed from numerator and denominator.
    The same clusters are used for the MIN_H sensitivity rows. K = 3 and 10 are printed as a check only.
    Each cluster is cross-checked against data/hour42_outage_minutes.csv (peak share of gauges with a live
    series that were confirmed silent). Small shares (a few %) mean the cluster may NOT be feed-wide.

Writes data/archive_vs_reality.csv (summary) and data/ingest_clusters.csv (flagged clusters).
"""
import json
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

WINDOW_MIN = 15      # starts within 15 min of each other chain into one cluster
MIN_GAUGES = 5       # cluster size that counts as a shared ingest gap
IDA_CHECK = {"03382100": "c022", "02143040": "c089", "01642190": "c111", "01398102": "c157"}
rows = []


def ci(k, n):
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    return f"{k}/{n} = {k/n:.1%}  95% Wilson CI [{lo:.1%}, {hi:.1%}]"


d = pd.read_csv("data/census_live.csv", dtype={"site": str})
print(f"census_live.csv: {len(d)} gauge-events, {int((d.dark1h == 1).sum())} archive-dark\n")

# ---------------- (a) ----------------
dark = d[d.dark1h == 1]
pop = dark[~dark.live_class.isin(["NO_LIVE_DATA", "UNRESOLVED"])].copy()
had = int((pop.live_class != "SILENT").sum())
print("(a) archive-dark gauge-events with live data where the live feed was sending data")
print("    classes:", pop.live_class.value_counts().to_dict())
print("    headline:", ci(had, len(pop)))
rows.append(dict(metric="a_live_had_data", variant="headline", unit="gauge-event", k=had, n=len(pop)))


def live_overlap(r):
    g0 = pd.Timestamp(r.gap_start_utc, tz="UTC"); g1 = g0 + pd.Timedelta(hours=float(r.gap_h))
    best = 0.0
    if isinstance(r.live_gap_results_json, str):
        for x in json.loads(r.live_gap_results_json):
            a, b = pd.Timestamp(x["start_utc"]), pd.Timestamp(x["end_utc"])
            best = max(best, (min(b, g1) - max(a, g0)).total_seconds() / (g1 - g0).total_seconds())
    return best


pop["ov"] = [live_overlap(r) for r in pop.itertuples()]
doubt = pop[(pop.live_class == "LIVE_PRESENT") & (pop.ov >= 0.5)]
had2 = had - len(doubt)
print(f"    sensitivity: {len(doubt)} LIVE_PRESENT row(s) have a live gap of 60+ min over >=50% of the archive gap "
      f"({', '.join(doubt.event + ' ' + doubt.site)}); treated as SILENT:", ci(had2, len(pop)))
rows.append(dict(metric="a_live_had_data", variant="doubtful_live_present_as_silent", unit="gauge-event",
                 k=had2, n=len(pop)))

# ---------------- (b) gap table ----------------
gaps = pd.DataFrame([dict(g, event=e, site=s)
                     for e, s, v in zip(d.event, d.site, d.live_gap_results_json)
                     if isinstance(v, str) for g in json.loads(v)])
gaps["t0"] = pd.to_datetime(gaps.start_utc, utc=True)
gaps = gaps[gaps.hours >= 1.0]                      # nothing below 60 min is ever used
print(f"\nlive gaps >= 60 min: {len(gaps)}  {gaps.archive_relation.value_counts().to_dict()}")
print(f"    exactly 75 min (1.25 h): {int((gaps.hours == 1.25).sum())} of {len(gaps)}")


def b_metrics(g, tag, min_h=1.0, quiet=False):
    g = g[g.hours >= min_h]
    known = g[g.archive_relation.isin(["LIVE_ONLY", "ARCHIVE_GAP_OVERLAP"])]
    k = int((known.archive_relation == "LIVE_ONLY").sum())
    ge = known.groupby(["event", "site"]).archive_relation.apply(lambda s: (s == "LIVE_ONLY").any())
    if not quiet:
        print(f"(b) {tag}, min gap {min_h * 60:.0f} min")
        print("    per gap:        ", ci(k, len(known)))
        print("    per gauge-event:", ci(int(ge.sum()), len(ge)))
    rows.append(dict(metric=f"b_{tag}", variant=f"min_gap_{min_h * 60:.0f}min", unit="gap", k=k, n=len(known)))
    rows.append(dict(metric=f"b_{tag}", variant=f"min_gap_{min_h * 60:.0f}min", unit="gauge-event",
                     k=int(ge.sum()), n=len(ge)))


print()
b_metrics(gaps, "before_ingest_removal")


# ---------------- shared ingest clusters ----------------
def clusters(g, min_gauges):
    out = []
    for ev, x in g[g.archive_relation == "LIVE_ONLY"].sort_values("t0").groupby("event"):
        cid = (x.t0.diff() > pd.Timedelta(minutes=WINDOW_MIN)).cumsum()
        for _, c in x.groupby(cid):
            if c.site.nunique() >= min_gauges:
                out.append(dict(event=ev, start=c.t0.min(), last_start=c.t0.max(),
                                gauges=c.site.nunique(), gaps=len(c)))
    return pd.DataFrame(out)


def remove(g, cl):
    drop = pd.Series(False, index=g.index)
    for c in cl.itertuples():
        drop |= (g.event == c.event) & g.t0.between(c.start, c.last_start)
    return g[~drop], int(drop.sum())


cl = clusters(gaps, MIN_GAUGES)
h42 = pd.read_csv("data/hour42_outage_minutes.csv")
h42["t"] = pd.to_datetime(h42.minute_utc, utc=True)
peak, share = [], []
for c in cl.itertuples():
    w = h42[(h42.event == c.event) & h42.t.between(c.start, c.last_start + pd.Timedelta(minutes=30))]
    p = int(w.gauges_confirmed_silent.max()) if len(w) else 0
    peak.append(p)
    share.append(round(p / w.gauges_live.max(), 3) if len(w) and w.gauges_live.max() else None)
cl["h42_peak_silent"], cl["h42_peak_share"] = peak, share
cl.to_csv("data/ingest_clusters.csv", index=False)
print(f"\nshared ingest clusters (>= {MIN_GAUGES} gauges, starts within {WINDOW_MIN} min): {len(cl)}")
print(cl.to_string(index=False))
weak = cl[cl.h42_peak_share < 0.10]
print(f"\n{len(weak)} cluster(s) have a Hour 42 peak silent share under 10% (may not be feed-wide); "
      f"see 'strong clusters only' in the sensitivity block below.")

ida = gaps[(gaps.event == "2021_ida") & gaps.site.isin(IDA_CHECK)
           & gaps.t0.between("2021-08-27T00:45Z", "2021-08-27T03:00Z")]
print("\nIda 8/27 check (c022, c089, c111, c157): only c022 and c089 have a 60+ min live gap in the census")
print(ida.assign(case=ida.site.map(IDA_CHECK))[["case", "site", "start_utc", "end_utc", "archive_relation"]]
      .to_string(index=False))

kept, n_drop = remove(gaps, cl)
print(f"\nremoved {n_drop} live gaps that start inside a flagged cluster\n")
b_metrics(kept, "after_ingest_removal")

# ---------------- sensitivity block ----------------
print("\nSENSITIVITY (headline is the 60-min row, after removal)")
print(f"  {'min gap':>8}  {'before removal':<44}{'after removal'}")
for mh in (1.0, 1.5, 2.0):
    cells = []
    for g in (gaps, kept):
        kn = g[(g.hours >= mh) & g.archive_relation.isin(["LIVE_ONLY", "ARCHIVE_GAP_OVERLAP"])]
        k = int((kn.archive_relation == "LIVE_ONLY").sum())
        lo, hi = proportion_confint(k, len(kn), method="wilson")
        cells.append(f"{k}/{len(kn)} = {k / len(kn):.1%} [{lo:.1%}, {hi:.1%}]")
    print(f"  {mh * 60:>5.0f} min  {cells[0]:<44}{cells[1]}")
    if mh != 1.0:
        b_metrics(gaps, "before_ingest_removal", mh, quiet=True)
        b_metrics(kept, "after_ingest_removal", mh, quiet=True)

strong, nd = remove(gaps, cl[cl.h42_peak_share >= 0.10])
kn = strong[strong.archive_relation.isin(["LIVE_ONLY", "ARCHIVE_GAP_OVERLAP"])]
print(f"\n  strong clusters only (Hour 42 peak share >= 10%; removed {nd}):",
      ci(int((kn.archive_relation == "LIVE_ONLY").sum()), len(kn)))
rows.append(dict(metric="b_strong_clusters_only", variant="min_gap_60min", unit="gap",
                 k=int((kn.archive_relation == "LIVE_ONLY").sum()), n=len(kn)))

print("\n  cluster size check (60-min gaps, after removal):")
for k in (3, 10):
    g2, nd = remove(gaps, clusters(gaps, k))
    known = g2[g2.archive_relation.isin(["LIVE_ONLY", "ARCHIVE_GAP_OVERLAP"])]
    print(f"    K={k}: removed {nd};", ci(int((known.archive_relation == "LIVE_ONLY").sum()), len(known)))

# ---------------- Hour 42 threshold check ----------------
s = pd.read_csv("data/hour42_outage_summary.csv")
bad = s[s.gauges_needed_for_80pct > s.gauges_with_usable_live_series]
print(f"\nHour 42 check: the 80% bar is computed from all event gauges, so it cannot be reached in "
      f"{len(bad)} of {len(s)} events (needed > gauges with a usable live series):")
print(bad[["event", "gauges_with_usable_live_series", "gauges_needed_for_80pct", "peak_simultaneously_silent"]]
      .to_string(index=False))

out = pd.DataFrame(rows)
cis = [proportion_confint(r.k, r.n, method="wilson") for r in out.itertuples()]
out["share"] = (out.k / out.n).round(4)
out["ci_lo"], out["ci_hi"] = [round(a, 4) for a, _ in cis], [round(b, 4) for _, b in cis]
out.to_csv("data/archive_vs_reality.csv", index=False)
print("\nwrote data/archive_vs_reality.csv and data/ingest_clusters.csv")