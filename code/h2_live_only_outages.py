import pandas as pd

d = pd.read_csv("data/census_live.csv", dtype={"site": str})
print(len(d), "gauge-events;", "columns:", list(d.columns))

d["live_only_gap_count"] = pd.to_numeric(d["live_only_gap_count"], errors="coerce").fillna(0)
lo = d[d.live_only_gap_count > 0]

print("\nlive-only outages (live_only_gap_count > 0):", len(lo), "of", len(d))
print("  of those, archive-dark too (dark1h == 1):", int((lo.dark1h == 1).sum()))
print("  of those, archive healthy (dark1h == 0):", int((lo.dark1h == 0).sum()))
print("\nby event:")
print(lo.groupby("event").size().sort_values(ascending=False).to_string())

lo.to_csv("data/h2_live_only_outages.csv", index=False)
print("\nwrote data/h2_live_only_outages.csv")