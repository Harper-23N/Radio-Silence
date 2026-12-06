# Guadalupe River, 4 July 2025: what the locked detector would have reported (CDT)

Replay of the live feed (Iowa State HADS) with the locked detector (thresholds-locked, ab836e9),
using only readings available at each moment. Times are CDT (UTC-5). Gauge readings from the
live feed unless marked archive; crests marked "survey" were added by USGS afterwards.
Archive values are from data/guadalupe_4jul2025_hydrographs.json (pulled 16 Nov 2026).

| Time (CDT) | Gauge | What the data showed | Detector |
|---|---|---|---|
| ~3:00 am | Hunt | Rising fast: 10.1 ft at 3:00, 21.1 ft at 4:00 (archive) | — |
| 4:30 am | Kerrville | Live feed sends one impossible reading, 94.5 ft (archive later removed it) | **IMPLAUSIBLE** (above 62 ft ceiling) |
| 4:35 am | Hunt | Last reading, 29.45 ft, then silent for 35 hours | — |
| **5:05 am** | **Hunt** | No reading for 30 min after rising 12.6 ft in the hour before | **SILENT** |
| ~5:10 am | Hunt | Estimated crest 37.52 ft (survey, inserted later) | — |
| 5:15 am | Kerrville | Starts rising (1.8 ft at 5:00, 5.2 ft at 5:15, archive) | — |
| 6:15 am | Center Point | Archive ends at 6.16 ft; live feed keeps reporting | — |
| 6:30 am | Kerrville | Crest 34.29 ft (archive) | — |
| 7:30 am | Center Point | True crest 39.61 ft (survey); live feed peaks at 30.51 ft, then reads ~19-21 ft for hours | none (locked detector) |
| 9:00 am | Center Point | Still reading ~19.5 ft and flat while Kerrville had risen ~17 ft upstream | UNDER_READ (case study only: rule not in the locked detector; 7:45 am with shorter travel time) |

**What it would have added:** at 5:05 am, a message that Hunt, the gauge nearest the camps, had
stopped reporting while rising about 12 ft an hour, roughly when Hunt crested. At 4:30 am, a flag
that one Kerrville reading was impossible. It would not have flagged Center Point's under-reading
with the locked rules.

**What it does not show:** this is a replay of one flood. It does not show that any warning would
have been issued sooner, or that anyone would have acted on it. The silence alarm says a gauge
stopped reporting during a fast rise, not how high the water went.