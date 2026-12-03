import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

# fake data: 200 gauges, failure more likely when the rise is large
rng = np.random.default_rng(1)           # change the seed to see the estimate move
n = 200
rise = rng.uniform(0, 30, n)             # feet risen, 0-30
true_logit = -3.0 + 0.10 * rise          # true slope 0.10 -> true odds ratio exp(0.10) = 1.105
p_fail = 1 / (1 + np.exp(-true_logit))
fail = rng.binomial(1, p_fail)           # 1 = failed, 0 = worked
data = pd.DataFrame({"rise": rise, "fail": fail})

# fit
model = smf.logit("fail ~ rise", data).fit()
print(model.summary())

# odds ratio per foot, with 95% CI
print("odds ratio per foot:", np.exp(model.params["rise"]))
print("95% CI:", np.exp(model.conf_int().loc["rise"]).values)

# predicted failure probability at 5 ft and 20 ft
print(model.predict(pd.DataFrame({"rise": [5, 20]})))