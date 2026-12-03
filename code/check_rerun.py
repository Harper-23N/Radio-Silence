"""One-off check after re-running run_census.py on the development floods.

Run from the project folder:   python code/check_rerun.py
Reads only; changes nothing.
"""
import pandas as pd

def r(p): return pd.read_csv("data/" + p, dtype={"site": str})
K = ["event", "site"]

old, new = r("census_mine_before_rerun.csv"), r("census_mine.csv")
dev, pilot = r("census_dev_merged.csv"), r("stations_7floods_v3.csv")
dev = dev[dev.archive_status == "ok"]

print("1. Rows: old", len(old), "| new", len(new))
print("   new gauges per event:", new.event.value_counts().to_dict())

m = old.merge(new, on=K, suffixes=("_old", "_new"))
print(f"2. Old gauges found in new file: {len(m)} of {len(old)}")
print("   dark1h changed:", int((m.dark1h_old != m.dark1h_new).sum()))
print("   rise_ft changed by > 0.1 ft:", int(((m.rise_ft_old - m.rise_ft_new).abs() > 0.1).sum()))
print("   max_ft changed by > 0.1 ft:", int(((m.max_ft_old - m.max_ft_new).abs() > 0.1).sum()))

x = dev[K + ["rise_ft"]].merge(new[K + ["rise_ft", "max_rise_1h_ft", "med_int_min"]], on=K, how="left",
                               suffixes=("_feat", "_new"))
print(f"3. Feature-table dev gauges with a new value: {int(x.max_rise_1h_ft.notna().sum())} of {len(x)}")
print("   new max_rise_1h_ft = 0:", int((x.max_rise_1h_ft == 0).sum()))
print("   rise_ft differs from the feature table by > 0.1 ft:",
      int(((x.rise_ft_feat - x.rise_ft_new).abs() > 0.1).sum()))

y = x.merge(pilot[K + ["max_rise_1h_ft", "med_int_min"]], on=K, suffixes=("", "_pilot"))
d = (y.max_rise_1h_ft - y.max_rise_1h_ft_pilot).abs()
print(f"4. max_rise_1h_ft vs pilot ({len(y)} gauges): median difference {d.median():.2f} ft, "
      f"> 0.5 ft for {int((d > 0.5).sum())}")
print("   reporting interval differs from pilot:", int((y.med_int_min != y.med_int_min_pilot).sum()))