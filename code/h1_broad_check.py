"""Post hoc, 27 Dec 2026, added after mentor feedback (13 Dec): H1 with live-only outages counted too.
Run from the project folder: python code/h1_broad_check.py
Live-only outage = live gap of 1 h or more with no archive gap. Uses test gauges with live data.
Shared gaps = the clusters in data/ingest_clusters.csv. Does not change the H1 verdict."""
import json
import numpy as np, pandas as pd
import statsmodels.formula.api as smf

f = pd.read_csv('data/features.csv', dtype={'site': str})
f = f[(f.dev_test == 'test') & f.fail.notna() & f.rise_ft.notna()]
c = pd.read_csv('data/census_live.csv', dtype={'site': str})
cl = pd.read_csv('data/ingest_clusters.csv', parse_dates=['start', 'last_start'])

def live_only(r, drop_shared):
    if not isinstance(r.live_gap_results_json, str): return 0
    for g in json.loads(r.live_gap_results_json):
        if g['archive_relation'] != 'LIVE_ONLY' or g['hours'] < 1: continue
        t = pd.Timestamp(g['start_utc'])
        x = cl[(cl.event == r.event) & (cl.start <= t) & (cl.last_start >= t)]
        if not (drop_shared and len(x)): return 1
    return 0

def fit(d, y, name):
    d = d[(d.rise_ft >= 20) | (d.rise_ft < 5)].copy()
    d['y'] = d[y].astype(int); d['big'] = (d.rise_ft >= 20).astype(int)
    m = smf.logit('y ~ big', data=d).fit(disp=False, cov_type='cluster', cov_kwds={'groups': pd.factorize(d.event)[0]})
    lo, hi = np.exp(m.conf_int().loc['big'])
    b, s = d[d.big == 1].y, d[d.big == 0].y
    print(f'{name}: big {b.sum()}/{len(b)}, small {s.sum()}/{len(s)}, OR {np.exp(m.params["big"]):.1f} ({lo:.1f}-{hi:.1f})')

c['lo_kept'] = [live_only(r, True) for r in c.itertuples()]
c['lo_all'] = [live_only(r, False) for r in c.itertuples()]
d = f.merge(c[['event', 'site', 'live_gap_status', 'lo_kept', 'lo_all']], on=['event', 'site'], validate='1:1')
live = d[d.live_gap_status == 'ok'].copy()
live['broad'] = live[['fail', 'lo_kept']].max(axis=1)
live['broad_all'] = live[['fail', 'lo_all']].max(axis=1)
fit(d, 'fail', 'Original H1')
fit(live, 'fail', 'Original definition, live-data gauges only')
fit(live, 'broad', 'Broader, shared gaps left out')
fit(live, 'broad_all', 'Broader, shared gaps kept')
