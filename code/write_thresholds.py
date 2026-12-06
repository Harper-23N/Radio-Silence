"""RadioSilence Hour 85: write data/thresholds.json from gd_detect.py and mark it LOCKED.

Run from the project folder, once, at the lock:   python code/write_thresholds.py
The file records every setting the detector uses (taken straight from gd_detect.py, so they cannot
disagree), the active rules, the lock date, and the dev-flood scores that justified them.
replay.py refuses test floods unless this file is locked and still matches gd_detect.py.
After this: commit, then  git tag thresholds-locked  and do not edit the thresholds again.
"""
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gd_detect as gd  # noqa: E402

DATA = Path(__file__).resolve().parent.parent / "data"

out = {
    "locked": True,
    "locked_on": dt.date.today().isoformat(),
    "chosen_on": "all 7 development floods (harvey, texas, helene, vermont, kentucky, yellowstone, waverly)",
    "criterion": "best whole-detector F1 (metrics.py); ties -> simpler / current value",
    "dev_scores": {"precision": 0.34, "recall": 0.49, "f1": 0.40, "false_per_100_calm_gauge_days": 2.27,
                   "source": "data/frozen_combo_dev.csv (SILENT+IMPLAUSIBLE+FROZEN, tol 0.05 ft, 2 h, 6 ft)"},
    "evidence": ["data/lock_tuning_dev.csv", "data/frozen_combo_dev.csv", "data/silence_floor_dev.csv",
                 "data/frozen_tuning_dev.csv", "data/implausible_dev.csv", "data/under_read_tuning_dev.csv"],
    "thresholds": gd.current_thresholds(),
}
path = DATA / "thresholds.json"
if path.is_file() and json.loads(path.read_text(encoding="utf-8")).get("locked"):
    sys.exit("thresholds.json is already LOCKED. Do not overwrite it.")
path.write_text(json.dumps(out, indent=2), encoding="utf-8")
print(f"wrote {path.relative_to(DATA.parent)} (LOCKED {out['locked_on']}); active rules: {', '.join(gd.ACTIVE_RULES)}")