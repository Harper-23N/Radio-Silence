"""Hour 94 check: does each quadratic virtual-gauge model keep rising over the upstream stages it will see?

Run from the project folder, after fit_vg.py:   python code/check_quad.py
Reads   data/vg_models.json, data/train/<pair_id>/*.csv (training floods only; no test data)
Writes  data/vg_quad_check.csv
A quadratic with a negative U^2 term rises to a turning point, then FALLS as upstream keeps rising. Above that
point the model predicts a lower downstream stage for a bigger flood, which is physically wrong.
"""
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fit_vg import DATA, load_floods  # noqa: E402

models = json.load(open(DATA / "vg_models.json"))
rows = []
for key, m in models.items():
    if not m.get("quad_would_win", m["chosen"] == "quadratic"):
        continue
    a, b, c = m["quadratic"]["coef"]
    r = SimpleNamespace(pair_id=m["pair_id"], upstream=m["upstream"], downstream=m["downstream"],
                        usable_peaks=";".join(m["train_peaks"]))
    umax = max(float(u.max()) for u, _, _ in load_floods(r))
    turn = -b / (2 * c) if c < 0 else np.inf
    rows.append({"key": key, "c": c, "train_u_max_ft": round(umax, 2), "turn_u_ft": round(turn, 2),
                 "turns_inside_training": turn <= umax, "turns_below_1.5x_max": turn <= 1.5 * umax})
t = pd.DataFrame(rows)
print(f"quadratic models: {len(t)}; curving down (c < 0): {int((t.c < 0).sum())}")
print(f"turn over inside the training range: {int(t.turns_inside_training.sum())}; "
      f"below 1.5x the training max: {int(t['turns_below_1.5x_max'].sum())}")
print(t[t.key.str.startswith("08166200_08166250")].to_string(index=False))
t.to_csv(DATA / "vg_quad_check.csv", index=False)
print("wrote data/vg_quad_check.csv")