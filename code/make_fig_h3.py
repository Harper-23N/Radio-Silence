"""RadioSilence Hour 103: the paired-bootstrap plot for H3 (is the detector really better?).

Run from the project folder, after score_test.py:   python code/make_fig_h3.py
Reads   results/test_bootstrap.csv  (score_test.py: F1 of every method in each of 1,000 flood resamples)
Writes  figs/fig_h3_bootstrap.png and .pdf, figs/fig_h3_bootstrap_caption.txt
One panel per baseline: the distribution over resamples of (detector F1 - baseline F1). Right of zero = the
detector wins that resample. The share of wins uses the same rule as score_test.py (a resample where the
baseline has no defined F1 counts as a detector win), so the numbers match Table 3 and the K4 verdict.
K4 reference lines: the detector must win in >= 95% of resamples against the plain flag to support H3, and in
>= 50% against the plain flag and the silence-only rule to avoid contradicting it.
Primary result only (the result that decides H3); the pre-registered sensitivity is reported in Table 3.
"""
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BLUE, VERM = "#0072B2", "#D55E00"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.grid": True, "grid.color": GRID,
                     "grid.linewidth": 0.6, "axes.axisbelow": True, "figure.facecolor": SURF,
                     "axes.facecolor": SURF, "savefig.facecolor": SURF})
BASELINES = [("PLAIN_FLAG", "vs plain flag"), ("SILENCE_ONLY", "vs silence rule alone"), ("RANGE_CHECK", "vs range check")]


def main():
    p = ROOT / "results" / "test_bootstrap.csv"
    if not p.is_file():
        sys.exit("results/test_bootstrap.csv not found: run score_test.py first (Hour 102)")
    b = pd.read_csv(p)
    b = b[b.analysis == "primary"]
    f1 = b.pivot(index="resample", columns="method", values="f1")
    det = f1["DETECTOR"]
    fig, axes = plt.subplots(1, 3, figsize=(7.4, 2.7), sharey=True, gridspec_kw={"wspace": 0.18})
    lines = []
    for ax, (k, name) in zip(axes, BASELINES):
        base = f1[k]
        diff = (det - base).dropna()
        wins = float(np.mean([(d == d) and (o != o or d > o) for d, o in zip(det, base)]))
        lo, hi = np.percentile(diff, [2.5, 97.5]) if len(diff) else (np.nan, np.nan)
        span = max(abs(diff.min()), abs(diff.max()), 0.05) if len(diff) else 0.1
        bins = np.linspace(-span, span, 41)
        ax.hist(diff[diff <= 0], bins=bins, color=VERM, label="baseline wins or ties")
        ax.hist(diff[diff > 0], bins=bins, color=BLUE, label="detector wins")
        ax.axvline(0, color=INK, lw=0.9)
        ax.set_title(f"{name[3:].capitalize()}\ndetector wins {wins:.1%}", fontsize=8.5, color=INK, loc="left")
        lines.append(f"Detector {name}: wins in {wins:.1%} of resamples; difference 95% interval {lo:+.2f} to {hi:+.2f}")
    axes[0].set_ylabel("Resamples")
    h, l = axes[0].get_legend_handles_labels()
    fig.legend(h, l, frameon=False, fontsize=7.5, loc="lower center", ncol=2, bbox_to_anchor=(0.5, -0.2))
    axes[1].set_xlabel("Detector F1 minus baseline F1 in the same resample")
    (ROOT / "figs").mkdir(exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(ROOT / "figs" / f"fig_h3_bootstrap.{ext}", dpi=300, bbox_inches="tight")
    (ROOT / "paper" / "figs_paper").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "paper" / "figs_paper" / "fig_h3_bootstrap.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    n = len(det)
    cap = (f"Paired flood bootstrap on test floods ({n} resamples of whole floods). Each panel shows the detector's F1 "
           f"minus a baseline's F1 in the same resample; blue = the detector wins. K4: H3 needs wins in >= 95% of "
           f"resamples against the plain flag (with precision and recall >= 0.6); wins under 50% against the plain flag "
           f"or the silence-only rule contradict it. " + " ".join(l + "." for l in lines))
    (ROOT / "figs" / "fig_h3_bootstrap_caption.txt").write_text(cap, encoding="utf-8")
    print("wrote figs/fig_h3_bootstrap.png and .pdf, figs/fig_h3_bootstrap_caption.txt\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()