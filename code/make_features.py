"""build data/features.csv, one row per gauge-event.

Run from the project folder:   python code/make_features.py

fail (draft definition, confirm before modelling)
  0      no archive gap (rule v2 dark flag = 0)
  1      archive dark AND live feed SILENT / FROZEN / UNDER_READ / IMPLAUSIBLE
  0      archive dark but live feed LIVE_PRESENT (data missing from archive only)
  blank  archive dark and NO_LIVE_DATA / UNRESOLVED / no live class (can't tell)
Test floods use the automatic live class. Development floods use the reviewed class where there is one.
Live-only failures are NOT counted. hand_label is carried along and does not change fail.
"""
import numpy as np
import pandas as pd

K = ["event", "site"]
def read(p): return pd.read_csv("data/" + p, dtype={"site": str, "huc": str})

FAILED = ["SILENT", "FROZEN", "UNDER_READ", "IMPLAUSIBLE"]
HUC2 = {"01": "New England", "02": "Mid-Atlantic", "03": "South Atlantic-Gulf", "04": "Great Lakes",
        "05": "Ohio", "06": "Tennessee", "07": "Upper Mississippi", "08": "Lower Mississippi",
        "09": "Souris-Red-Rainy", "10": "Missouri", "11": "Arkansas-White-Red", "12": "Texas-Gulf",
        "13": "Rio Grande", "14": "Upper Colorado", "15": "Lower Colorado", "16": "Great Basin",
        "17": "Pacific Northwest", "18": "California"}

def load_meta(name):
    m = read(name)
    # keep the value in effect when the flood started; blank it only if it was entered after the flood began.
    # A limit or stage that changed DURING the flood keeps its start-of-flood value and is flagged.
    notes = m.notes.fillna("")
    for col in ["op_max_ft", "flood_stage_ft"]:
        m.loc[notes.str.contains(f"{col}: entered after event start"), col] = np.nan
        m[col.replace("_ft", "_changed_in_flood")] = notes.str.contains(f"{col}: period boundary during flood").astype(int)
    return m[K + ["huc", "drainage_area_sqmi", "prior_record_ft", "op_max_ft", "flood_stage_ft",
                  "op_max_changed_in_flood", "flood_stage_changed_in_flood"]]

# test floods
t = read("census_live.csv")
t = t[t.status == "ok"].assign(dev_test="test", dark=lambda x: x.dark1h, cls=lambda x: x.live_class)
t = t.merge(load_meta("site_meta.csv"), on=K, how="left", validate="1:1")

# development floods
d = read("census_dev_merged.csv")
d = d[d.archive_status == "ok"].assign(dev_test="dev", dark=lambda x: x.v2_dark1h,
                                       cls=lambda x: x.reviewed_live_class.fillna(x.v2_live_class))
# development 1-h rise and reporting interval from my own census, re-run 3 Dec with current code
pilot = read("census_mine_dev_rerun.csv")[K + ["med_int_min", "max_rise_1h_ft"]]
d = d.merge(pilot, on=K, how="left", validate="1:1")
d = d.merge(load_meta("site_meta_dev.csv"), on=K, how="left", validate="1:1")

cols = K + ["dev_test", "dark", "cls", "rise_ft", "max_ft", "max_rise_1h_ft", "med_int_min",
            "huc", "drainage_area_sqmi", "prior_record_ft", "op_max_ft", "flood_stage_ft",
            "op_max_changed_in_flood", "flood_stage_changed_in_flood"]
f = pd.concat([d[cols], t[cols]], ignore_index=True)

f["fail"] = np.where(f.dark == 0, 0, np.where(f.cls.isin(FAILED), 1, np.where(f.cls == "LIVE_PRESENT", 0, np.nan)))
f["fail"] = f.fail.astype("Int64")
f["log10_area"] = np.log10(f.drainage_area_sqmi.where(f.drainage_area_sqmi > 0)).round(3)
diff = f.max_ft - f.prior_record_ft
f["ft_above_record"] = diff.clip(lower=0).round(2)
f["above_record"] = (diff > 0).astype("Int64").where(diff.notna())
for col, flag in [("op_max_ft", "reached_op_max"), ("flood_stage_ft", "reached_flood_stage")]:
    f[flag] = (f.max_ft >= f[col]).astype("Int64").where(f[col].notna() & f.max_ft.notna())
f["region"] = f.huc.str.zfill(8).str[:2].map(HUC2).where(f.huc.notna())

hand = read("hand_check_150.csv")[K + ["label"]].rename(columns={"label": "hand_label"})
f = f.merge(hand.drop_duplicates(K), on=K, how="left")

f = f.rename(columns={"med_int_min": "report_interval_min", "dark": "archive_dark", "cls": "live_class"})
out = f[K + ["dev_test", "region", "fail", "rise_ft", "max_rise_1h_ft", "log10_area", "report_interval_min",
             "prior_record_ft", "ft_above_record", "above_record", "op_max_ft", "reached_op_max", "op_max_changed_in_flood", "flood_stage_ft", "reached_flood_stage",
         "flood_stage_changed_in_flood",
         "archive_dark", "live_class", "hand_label"]]
out = out.astype({"archive_dark": "Int64"}).sort_values(["dev_test", "event", "site"])
out.to_csv("data/features.csv", index=False)

print("rows:", out.dev_test.value_counts().to_dict())
for s, x in out.groupby("dev_test"):
    print(f"\n== {s} ==  fail:", x.fail.value_counts(dropna=False).to_dict())
    print("missing:", {k: int(v) for k, v in x.drop(columns=["live_class", "hand_label"]).isna().sum().items() if v})
    c = x.dropna(subset=["fail", "rise_ft", "max_rise_1h_ft", "log10_area", "above_record"])
    print(f"complete rows for the main model: {len(c)} (fail = 1: {int(c.fail.sum())})")
    for extra in (["reached_op_max"], ["reached_op_max", "reached_flood_stage"]):
        e = c.dropna(subset=extra)
        print(f"  also needing {' + '.join(extra)}: {len(e)} (fail = 1: {int(e.fail.sum())})")
    big = x[x.rise_ft >= 20]
    print("20 ft+:", len(big), "fail:", big.fail.value_counts(dropna=False).to_dict())
h = out.dropna(subset=["hand_label"])
h = h.assign(hand=h.hand_label.str.split(":").str[0])
print("\nhand label vs fail (test)\n", pd.crosstab(h.hand, h.fail.astype(str)))