# RadioSilence

**How often do USGS river gauges fail during floods, and can software catch and fill the gap?**
Harper Fang, Wayzata High School. ISEF 2027 project (formerly "GaugeDark").

On 4 July 2025 the Hunt gauge on Texas's Guadalupe River went silent at 29.45 ft, and Center Point's live feed peaked at 30.51 ft, then read about 19-21 ft, while the river crested at 39.61 ft. This project measures how often U.S. stream gauges stop delivering valid real-time stage data as rivers rise, what predicts it, and whether a real-time detector plus a neighbour-based "virtual gauge" can flag failures and estimate the missing stage on held-out floods.

## Results (17 pre-registered test floods)

| Hypothesis | Verdict | Key number |
|---|---|---|
| H1 Big rises break gauges | Supported | 16.8% failed at rises ≥ 20 ft vs 1.1% under 5 ft; OR 17.4 (9.4–32.1) |
| H2 Failure is often "wrong but alive" | Supported | 35.9% (29.9–42.5) of archive-dark gauges kept sending frozen, too-low or impossible values |
| H3 Detector beats a plain no-data flag | Contradicted | F1 0.06 (0.04–0.10); beat the silence rule alone in only 18.2% of resamples |
| H4 Virtual gauge estimates a hidden crest | Unresolved | Median crest error 1.51 ft (1.31–2.12) vs 2.75 / 8.65 ft for simple methods |
| H5 Equipment limits explain part | Unresolved | All 28 gauges that reached their limit had it changed during the flood |

The paper is `paper/RadioSilence_paper.pdf`.

## Repository

| Folder | Contents |
|---|---|
| `code/` | All analysis scripts (Python). Each script's docstring says what it reads, writes and how to run it. |
| `data/` | Flood list (`events.csv`), censuses, features, model tables. Raw downloads are gitignored (see below). |
| `results/` | Held-out test outputs: detector alarms (`test_alarms.csv`, committed before scoring), Table 3, bootstrap, error analysis, virtual-gauge results. |
| `figs/` | Figures made by the scripts. |
| `paper/` | Paper (LaTeX + PDF + Zotero `.bib`), section drafts, hand-check protocol, test analysis plan. |
| `demo/` | `RadioSilence_demo.html`: offline replay of two floods (open in any browser, no internet needed). |
| `prereg.md` | Pre-registration: flood-selection rule. |
| `CHANGELOG.md` | Dated record of every rule change, bug fix and deviation from the plan. |
| `.github/workflows/`, `code/darkwatch.py` | DarkWatch, a live logger polling ~166 gauges every 15 min since 21 Nov 2026. |
| `build/` | Scripts that generated the original research guide (not needed for the research). |

The detector's thresholds were locked on 5 Dec 2026 (git tag `thresholds-locked`, `data/thresholds.json`) and the detector was run once on the test floods (`code/run_test.py --run-once`).

## Data sources

| Data | Source | Pulled |
|---|---|---|
| Flood list | USGS Short-Term Network (high-water marks), NOAA Storm Events | 26 Nov 2026 |
| Gage height (15-min) | USGS Water Data API, parameter 00065 | 26–27 Nov 2026 |
| Gauge metadata, equipment limits, peaks | USGS Water Data API | 27 Nov, 3 Dec 2026 |
| Live NWS feed | Iowa Environmental Mesonet HADS archive | 28 Nov 2026 (test), 4 Dec 2026 (dev) |
| Second copy of live feed (Ida check) | NOAA NCEI HADS archive | Dec 2026 |
| River neighbours | USGS NLDI | Dec 2026 |
| Virtual-gauge training floods | USGS Water Data API | 6 Dec 2026 |

## How to reproduce

**Requirements:** Windows PowerShell, Python 3.15.0, packages in `requirements.txt` (`python -m pip install -r requirements.txt`).

**Raw data.** The raw downloads (`data/raw`, `data/live`, `data/train`, `data/ncei_hads`, `data/nldi_cache`; about 35,000 files) are not in the repository because of their size. They are available from me on request, or can be re-downloaded (several hours; set a free USGS API key in `USGS_API_KEY` first): `census_pull.py --include-dev` (gage height), `pull_live_batch1.py --batch 1` and `--batch 2` plus `pull_live_dev.py` (live feed), `site_meta_batch.py` and `site_meta_dev.py` (metadata), `nldi_neighbours.py` (neighbours), `pull_training.py` (training floods). Each script's docstring gives its options. USGS revises its archive, so re-downloaded data may differ slightly from the copies used here.

**Run everything** from the repository root:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\reproduce.ps1            # 30 steps, about 12 minutes
.\reproduce.ps1 -From 12   # resume at a step after fixing a problem
git status --short         # compare with the committed results
```

Tested on 10 Dec 2026 in a fresh clone: every test-flood result (H1–H5 inputs, Table 3, post-hoc check, virtual gauge) reproduced exactly. Regenerated PNG figures are not byte-identical but should look the same. `results/error_cases.csv` will differ only in its hand-filled `cause` column.

**Not run by `reproduce.ps1`:**

| Step | Why |
|---|---|
| Downloads (above) | Hours of downloading; the run uses the saved copies. |
| `run_test.py --run-once` | The detector is run once only; `score_test.py` re-scores its committed output. |
| `baselines.py` | Development detector scores (about 20 min): `python code/baselines.py`. |
| `detector_robustness.py` | ±25% thresholds on test floods (about 68 h, resumable). |
| `darkwatch_eval.py --verify` | Needs internet and the current DarkWatch log. |

**Known gap.** `data/census_archive.csv` (committed 28 Nov 2026) was produced by a census run whose script was not committed. `code/check_hour46.py` re-runs the frozen v2 gap rule on every row from the raw data: the failure flags (`dark1h`, `dark3h`) match on all 6,775 gauge-events with enough readings. Its gap-count column differs on 62 rows and is not used by any later step. `reproduce.ps1` runs this check as step 1.

## AI use

Parts of the code, figures and paper assembly were written with Claude (Anthropic). Every prompt is in the AI log for ISEF Form 2A. All runs, research decisions and the abstract are my own.