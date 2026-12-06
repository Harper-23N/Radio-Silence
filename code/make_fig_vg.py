"""RadioSilence Hour 99: Figure 5, the virtual gauge on test floods.

Run from the project folder, after vg_evaluate.py:   python code/make_fig_vg.py
Reads   results/vg_blankout.csv  (Hour 95: crest errors of every method on every test pair-flood)
        data/vg_models.json, data/events.csv, data/raw/<event>/<site>.csv  (to redraw one example)
Writes  figs/fig5_virtual.png and .pdf, figs/fig5_virtual_caption.txt
Panel A  grouped bars: median |crest error| of each method, grouped by how far the river rose, with the
         interquartile range as whiskers (one bar per method per group; n pairs under each group).
Panel B  one example: the pair-flood whose fitted-model crest error is closest to the median (a typical case,
         not the best one), with the truth, the hidden stretch, the fitted model and its 90% interval, and the
         two simple methods.
Colours as in the guide: hold-last-value orange, fitted model blue (Okabe-Ito, colour-blind safe, as in
Figures 2-3); naive transfer is a third, lighter hue with a hatch so the bars also differ in greyscale.
The oracle is left out of panel A: it is exact at the crest by construction.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

CODE = Path(__file__).resolve().parent
sys.path.insert(0, str(CODE))
import vg_evaluate as ve  # noqa: E402

ROOT = CODE.parent
BLUE, VERM, SKY = "#0072B2", "#D55E00", "#56B4E9"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
METHODS = [("persist", "Hold last value", VERM, None), ("transfer", "Copy upstream change", SKY, "///"),
           ("regress", "Fitted model", BLUE, None)]
GROUPS = [(0, 10, "Rise under 10 ft"), (10, 20, "10-20 ft"), (20, 1e9, "Over 20 ft")]


def save(fig, name):
    (ROOT / "figs").mkdir(exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(ROOT / "figs" / f"{name}.{ext}", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"wrote figs/{name}.png and .pdf")


def example_series(r, models, events):
    """Recompute truth, hidden stretch and estimates for one pair-flood (same code path as vg_evaluate)."""
    m = models[f"{r.pair_id}|{r.event}"]
    a, b = ve.window(r.event, events)
    u, d = ve.load(r.event, r.upstream, a, b), ve.load(r.event, r.downstream, a, b, pad_h=0)
    idx = u.index.union(d.index)
    u, d = u.reindex(idx), d.reindex(idx)
    t0, tc = pd.Timestamp(r.rise_start_utc), pd.Timestamp(r.crest_utc)
    ulag = u.shift(int(m["lag_steps"]))
    hid = d.index[(d.index > t0) & (d.index <= tc)]
    reg = ve.predict(m, ulag[hid])
    c = m[m["chosen"]]
    return {"d": d, "t0": t0, "tc": tc, "hid": hid, "reg": reg, "lo": reg + c["resid_p05_ft"],
            "hi": reg + c["resid_p95_ft"], "persist": pd.Series(d[t0], index=hid),
            "transfer": d[t0] + ulag[hid] - ulag[t0], "model": m["chosen"], "lag_h": m["lag_h"]}


def main():
    bo = pd.read_csv(ROOT / "results" / "vg_blankout.csv", dtype={"upstream": str, "downstream": str})
    bo = bo.dropna(subset=["crest_err_regress", "crest_err_persist", "crest_err_transfer"])
    if bo.empty:
        sys.exit("results/vg_blankout.csv has no complete rows: run vg_evaluate.py first")
    n_pairs, n_floods = len(bo), bo.event.nunique()

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(7.2, 3.1), gridspec_kw={"width_ratios": [1.05, 1], "wspace": 0.32})
    # Panel A: grouped bars
    w = 0.26
    groups = [gr for gr in GROUPS if ((bo.rise_ft >= gr[0]) & (bo.rise_ft < gr[1])).any()]   # skip empty groups
    for gi, (lo, hi, name) in enumerate(groups):
        g = bo[(bo.rise_ft >= lo) & (bo.rise_ft < hi)]
        for mi, (k, label, col, hatch) in enumerate(METHODS):
            e = g[f"crest_err_{k}"].abs()
            if e.empty:
                continue
            x = gi + (mi - 1) * w
            q1, med, q3 = e.quantile([.25, .5, .75])
            ax.bar(x, med, w * 0.92, color=col if not hatch else "white", edgecolor=col, hatch=hatch,
                   linewidth=1.1, label=label if gi == 0 else None, zorder=2)
            ax.errorbar(x, med, yerr=[[med - q1], [q3 - med]], color=INK2, lw=0.8, capsize=2, zorder=3)
        ax.text(gi, -0.16, f"n = {len(g)}", transform=ax.get_xaxis_transform(), ha="center", fontsize=7.5, color=INK2)
    ax.set_xticks(range(len(groups)), [g[2] for g in groups])
    ax.axhline(2, color=INK2, lw=0.8, ls=(0, (3, 2)), zorder=1)
    ax.text(1.01, 2, "2-ft\ntarget", transform=ax.get_yaxis_transform(), va="center", ha="left", fontsize=7, color=INK2)
    ax.set_ylabel("Median |crest error| (ft)")
    ax.set_title("A  Crest error on hidden rises", loc="left", fontsize=9.5, color=INK, fontweight="bold")
    ax.legend(frameon=False, fontsize=7.5, loc="upper left")
    ax.grid(axis="x", visible=False)

    # Panel B: a typical example
    models = json.loads((ROOT / "data" / "vg_models.json").read_text(encoding="utf-8"))
    events = pd.read_csv(ROOT / "data" / "events.csv").set_index("event")
    med_err = bo.crest_err_regress.abs().median()
    big = bo[bo.rise_ft >= 10] if (bo.rise_ft >= 10).any() else bo
    r = big.iloc[(big.crest_err_regress.abs() - med_err).abs().argsort().iloc[0]]
    s = example_series(r, models, events)
    view = s["d"][(s["d"].index >= s["t0"] - pd.Timedelta(hours=18)) & (s["d"].index <= s["tc"] + pd.Timedelta(hours=18))]
    hrs = lambda idx: (idx - s["t0"]).total_seconds() / 3600 if isinstance(idx, pd.Timestamp) else (idx - s["t0"]).total_seconds().to_numpy() / 3600
    bx.axvspan(0, hrs(s["tc"]), color=GRID, alpha=0.6, lw=0, zorder=0, label="Hidden stretch")
    bx.fill_between(hrs(s["hid"]), s["lo"].to_numpy(), s["hi"].to_numpy(), color=BLUE, alpha=0.16, lw=0, label="90% interval")
    bx.plot(hrs(view.index), view.to_numpy(), color=INK, lw=1.4, label="Truth (USGS)")
    bx.plot(hrs(s["hid"]), s["reg"].to_numpy(), color=BLUE, lw=1.6, label=f"Fitted model ({s['model']})")
    bx.plot(hrs(s["hid"]), s["persist"].to_numpy(), color=VERM, lw=1.3, ls=(0, (4, 2)), label="Hold last value")
    bx.plot(hrs(s["hid"]), s["transfer"].to_numpy(), color=SKY, lw=1.3, ls=(0, (1, 1.5)), label="Copy upstream change")
    bx.set_xlabel("Hours from the start of the rise")
    bx.set_ylabel("Gage height (ft)")
    bx.set_title(f"B  Example: {r.event}, {r.upstream} to {r.downstream}", loc="left", fontsize=9.5, color=INK, fontweight="bold")
    bx.legend(frameon=False, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=2)
    save(fig, "fig5_virtual")

    cap = (f"Figure 5. Virtual-gauge blank-out tests on {n_pairs} test pair-floods from {n_floods} held-out floods. "
           f"The downstream gauge was hidden from the start of its rise to its crest and estimated from its upstream "
           f"neighbour. (A) Median absolute crest error (whiskers: interquartile range) for holding the last value "
           f"(orange), copying the upstream change (light blue, hatched) and the fitted stage-to-stage model (blue), "
           f"by size of rise; dashed line: the 2-ft target. (B) A typical case (fitted-model crest error "
           f"{r.crest_err_regress:+.2f} ft, closest to the median of {med_err:.2f} ft): truth, the fitted model with "
           f"its 90% prediction interval from training residuals, and the two simple methods. Models were fitted on "
           f"earlier floods only (lag {s['lag_h']:.2f} h). Across all test pairs the 90% interval held "
           f"{bo.coverage_90.mean():.0%} of hidden points and {bo.crest_in_interval.astype(float).mean():.0%} of crests, "
           f"so it is too narrow.")
    (ROOT / "figs" / "fig5_virtual_caption.txt").write_text(cap, encoding="utf-8")
    print("wrote figs/fig5_virtual_caption.txt\n\n" + cap)


if __name__ == "__main__":
    main()