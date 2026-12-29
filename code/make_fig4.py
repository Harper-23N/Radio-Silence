"""RadioSilence Figure 4: the locked detector vs the three baselines on the 17 held-out test floods.

Run from the project folder, after score_test.py:   python code/make_fig4.py
Reads   results/table3_test.csv   (Hours 102-103: every method's scores with 95% flood-bootstrap intervals)
28 Dec 2026: label says H3 (the paper name) instead of K4 (project code); title moved to the paper caption.
Writes  figs/fig4_detector_test.png and .pdf, paper/figs_paper/fig4_detector_test.png, figs/fig4_detector_test_caption.txt
Four panels, one per score; each method is a dot with its 95% interval. Filled dots: the pre-registered (primary)
scoring. Hollow dots: the sensitivity check with shared ingest-gap alarms removed. Nothing is recomputed here.
Colours: detector Okabe-Ito blue, baselines grey (colour-blind safe; the detector also has a larger dot).
"""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
BLUE, GREY = "#0072B2", "#8a8986"
INK, INK2, GRID, SURF = "#0b0b0b", "#52514e", "#e4e3df", "#ffffff"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": GRID, "axes.labelcolor": INK2,
                     "xtick.color": INK2, "ytick.color": INK2, "axes.spines.top": False,
                     "axes.spines.right": False, "axes.spines.left": False, "axes.grid": True,
                     "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
                     "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.facecolor": SURF})
METHODS = [("DETECTOR", "Locked detector"), ("SILENCE_ONLY", "Silence rule alone"),
           ("RANGE_CHECK", "Range check"), ("PLAIN_FLAG", "Plain missing-data flag")]
PANELS = [("recall", "Recall\n(share of failures caught)", "{:.2f}", lambda r: f"{int(r.hits)}/{int(r.failure_episodes)}"),
          ("precision", "Precision\n(share of alarms that were true)", "{:.2f}", lambda r: f"{int(r.true_alarms)}/{int(r.alarm_episodes)}"),
          ("f1", "F1\n(decides H3)", "{:.2f}", lambda r: ""),
          ("false_per_100_calm_gauge_days", "False alarms per 100\ncalm gauge-days", "{:.2f}", lambda r: "")]


def main():
    t = pd.read_csv(ROOT / "results" / "table3_test.csv").set_index(["analysis", "method"])
    fig, axes = plt.subplots(1, 4, figsize=(9.6, 2.9), sharey=True)
    for ax, (col, title, fmt, extra) in zip(axes, PANELS):
        for i, (m, _) in enumerate(METHODS):
            y = len(METHODS) - 1 - i
            col_ = BLUE if m == "DETECTOR" else GREY
            for analysis, dy, filled in (("primary", 0.12, True), ("sensitivity_ingest_gaps", -0.16, False)):
                if (analysis, m) not in t.index:
                    continue
                r = t.loc[(analysis, m)]
                ax.plot([r[f"{col}_lo"], r[f"{col}_hi"]], [y + dy] * 2, color=col_, lw=1.6 if filled else 1.0,
                        alpha=1 if filled else 0.7, solid_capstyle="round")
                ax.plot(r[col], y + dy, "o", ms=7 if m == "DETECTOR" else 5.5, mew=1.4, mec=col_,
                        mfc=col_ if filled else SURF, zorder=3)
                if filled:
                    lab = fmt.format(r[col]) + (f"  ({extra(r)})" if extra(r) else "")
                    ax.annotate(lab, (r[f"{col}_hi"], y + dy), xytext=(4, 0), textcoords="offset points",
                                va="center", fontsize=7.5, color=INK if m == "DETECTOR" else INK2,
                                fontweight="bold" if m == "DETECTOR" else "normal")
        ax.set_title(title, loc="left", fontsize=8.5, color=INK)
        ax.set_xlim(left=0)
        ax.margins(x=0.35)
    axes[0].set_yticks(range(len(METHODS)), [lab for _, lab in METHODS][::-1])
    axes[0].set_ylim(-0.6, len(METHODS) - 0.4)
    axes[0].get_yticklabels()[-1].set_color(BLUE)
    axes[0].get_yticklabels()[-1].set_fontweight("bold")
    fig.text(0.01, -0.02, "Filled: pre-registered scoring. Hollow: shared ingest-gap alarms removed. "
             "Lines: 95% flood-bootstrap intervals (1,000 resamples).", fontsize=7.5, color=INK2)
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    (ROOT / "figs").mkdir(exist_ok=True)
    for ext in ("png", "pdf"):
        fig.savefig(ROOT / "figs" / f"fig4_detector_test.{ext}", dpi=300, bbox_inches="tight")
    (ROOT / "paper" / "figs_paper").mkdir(parents=True, exist_ok=True)
    fig.savefig(ROOT / "paper" / "figs_paper" / "fig4_detector_test.png", dpi=300, bbox_inches="tight")
    plt.close(fig)

    d, p = t.loc[("primary", "DETECTOR")], t.loc["primary"]
    cap = (f"Figure 4. The locked detector and three baselines on 17 held-out test floods ({int(d.failure_episodes)} "
           f"failure episodes). Dots: recall, precision, F1 and false alarms per 100 calm gauge-days; lines: 95% "
           f"flood-bootstrap intervals (1,000 resamples). Filled dots use the pre-registered scoring; hollow dots "
           f"remove alarms during shared ingest gaps. The detector's F1 was {d.f1:.2f} ({d.f1_lo:.2f}-{d.f1_hi:.2f}), "
           f"against {p.loc['SILENCE_ONLY'].f1:.2f} for the silence rule alone, {p.loc['RANGE_CHECK'].f1:.2f} for the "
           f"range check and {p.loc['PLAIN_FLAG'].f1:.2f} for the plain flag. Its F1 was higher than the silence rule's "
           f"in {p.loc['SILENCE_ONLY'].detector_wins_pct:.1f}% of resamples, the range check's in "
           f"{p.loc['RANGE_CHECK'].detector_wins_pct:.1f}% and the plain flag's in {p.loc['PLAIN_FLAG'].detector_wins_pct:.1f}%, "
           f"so H3 was contradicted. It raised {d.false_per_100_calm_gauge_days:.2f} false alarms per 100 calm gauge-days "
           f"against {p.loc['PLAIN_FLAG'].false_per_100_calm_gauge_days:.2f} for the plain flag.")
    (ROOT / "figs" / "fig4_detector_test_caption.txt").write_text(cap, encoding="utf-8")
    print("wrote figs/fig4_detector_test.png and .pdf, figs/fig4_detector_test_caption.txt\n\n" + cap)


if __name__ == "__main__":
    main()