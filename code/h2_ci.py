from statsmodels.stats.proportion import proportion_confint

for label, k, n in [
    ("headline: live data present (excl NO_LIVE_DATA)", 78, 230),
    ("sensitivity: also excl UNRESOLVED",               78, 217),
    ("sensitivity: all 273 dark rows",                  78, 273),
]:
    lo, hi = proportion_confint(k, n, alpha=0.05, method="wilson")
    print(f"{label}: {k}/{n} = {k/n:.1%}  95% Wilson CI [{lo:.1%}, {hi:.1%}]")