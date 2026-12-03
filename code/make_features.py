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

# test floods
t = read("census_live.csv")
t = t[t.status == "ok"].assign(dev_test="test", dark=lambda x: x.dark1h, cls=lambda x: x.live_class)
meta = read("site_meta.csv")
# blank a limit or flood stage that changed during the flood or was entered after it started
for col in ["op_max_ft", "flood_stage_ft"]:
    bad = meta.notes.fillna("").str.contains(f"{col}: (?:period boundary during flood|entered after event start)")
    meta.loc[bad, col] = np.nan
t = t.merge(meta[K + ["huc", "drainage_area_sqmi", "prior_record_ft", "op_max_ft", "flood_stage_ft"]],
            on=K, how="left", validate="1:1")

# development floods
d = read("census_dev_merged.csv")
d = d[d.archive_status == "ok"].assign(dev_test="dev", dark=lambda x: x.v2_dark1h,
                                       cls=lambda x: x.reviewed_live_class.fillna(x.v2_live_class))
# census_mine.csv has max_rise_1h_ft = 0 for nearly every development gauge, so use the pilot table (AI-computed)
pilot = read("stations_7floods_v3.csv")[K + ["med_int_min", "max_rise_1h_ft"]]
d = d.merge(pilot, on=K, how="left", validate="1:1")
# area and HUC do not change between floods: borrow them where the same gauge is in a test flood
static = meta.dropna(subset=["drainage_area_sqmi"]).drop_duplicates("site")[["site", "huc", "drainage_area_sqmi"]]
d = d.merge(static, on="site", how="left")
d["prior_record_ft"] = np.nan          # site_meta.csv has no development-flood rows
# development limits come from the pilot table (CURRENT values, not checked for flood time except in Hour 25)
th = read("gauge_thresholds_usgs.csv").rename(columns={"nws_flood_stage_ft": "flood_stage_ft"})
th["site"] = th.site.str.zfill(8)
d = d.merge(th[["site", "op_max_ft", "flood_stage_ft"]], on="site", how="left", validate="m:1")
# Hour 25: these limits changed or ended around the flood
d.loc[d.site.isin(["08104590", "03466500", "08072050", "03463300"]), "op_max_ft"] = np.nan

cols = K + ["dev_test", "dark", "cls", "rise_ft", "max_ft", "max_rise_1h_ft", "med_int_min",
            "huc", "drainage_area_sqmi", "prior_record_ft", "op_max_ft", "flood_stage_ft"]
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
            "prior_record_ft", "ft_above_record", "above_record", "op_max_ft", "reached_op_max", "flood_stage_ft", "reached_flood_stage",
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