#!/usr/bin/env python3
"""
poster_fig_trace_summary.py - poster-styled WIDE trace period figure (2x3 grid)
for the 0.8 x 1.8 m conference poster.

The raw TRC_0008.BIN trace is not on this machine, so this figure is rebuilt
from the DERIVED per-task statistics in the trace_sd_table.csv of the same
session as the report's fig5_trace_period_hist.png.  Per task the CSV holds
mean / median / p99 / min / max period, jitter sigma, iteration count and
measured frequency - NOT raw period samples and NOT quartiles - so each panel
draws a box-and-whisker built from precomputed stats via ax.bxp():
whiskers = measured min..max, box = median +/- 1 sigma (one measured jitter
sigma either side of the median), median line = median; mean (dashed) and p99
(dotted) are marked separately.  The poster caption documents these
substitutions.

Usage: python poster_fig_trace_summary.py
"""
import csv
import sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

sys.stdout.reconfigure(encoding="utf-8")

CSV_IN = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\SysView data\2026-11-25-trace\trace_sd_table.csv"
OUT = r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents\poster_oisp\img\poster_trace_period_hist_wide.png"


def main():
    plt.rcParams.update({
        "font.size": 26,
        "axes.labelsize": 16,
        "axes.linewidth": 1.6,
        "xtick.labelsize": 20,
        "ytick.labelsize": 20,
        "legend.fontsize": 21,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    })

    with open(CSV_IN, newline="", encoding="utf-8") as fh:
        rows = [r for r in csv.DictReader(fh) if r["status"] == "ok"]
    # same six representative tasks as the report figure (first six captured)
    rows = rows[:6]

    fig, axes = plt.subplots(2, 3, figsize=(12.8, 7.0), squeeze=False)

    legend_handles = [
        Patch(facecolor="#aec3d8", edgecolor="#2b5c8f", label="box: median ± 1σ"),
        Line2D([], [], color="k", lw=2, label="whiskers: min..max"),
        Line2D([], [], color="#e05d44", marker="D", ls="none", markersize=13,
               label="mean (diamond)"),
        Line2D([], [], color="#f0a202", lw=3, ls=":", label="p99"),
    ]

    for ax, r in zip(axes.flat, rows):
        lo = float(r["period_min_us"])
        hi = float(r["period_max_us"])
        med = float(r["period_median_us"])
        mean = float(r["period_mean_us"])
        p99 = float(r["period_p99_us"])
        sig = float(r["jitter_us"])

        pad = max((hi - lo) * 0.10, 1.0)
        ax.set_xlim(lo - pad, hi + pad)
        ax.set_ylim(-0.6, 0.6)

        # box-and-whisker from precomputed stats (the CSV has no quartiles)
        stat = {
            "med": med,
            "q1": med - sig,
            "q3": med + sig,
            "whislo": lo,
            "whishi": hi,
            "mean": mean,
            "fliers": [],
            "label": r["task_name"],
        }
        ax.bxp([stat], vert=False, positions=[0.0], widths=0.8,
               showfliers=False, patch_artist=True,
               boxprops=dict(facecolor="#aec3d8", edgecolor="#2b5c8f", lw=2),
               whiskerprops=dict(color="k", lw=2),
               capprops=dict(color="k", lw=2),
               medianprops=dict(color="#2b5c8f", lw=3),
               meanprops=dict(marker="none"))
        # mean as a distinct marker: visible even when mean == median
        ax.plot(mean, 0.0, marker="D", color="#e05d44", markersize=15,
                 markeredgecolor="#8c1f10", markeredgewidth=1.2, ls="none",
                 zorder=10, clip_on=False)
        ax.axvline(p99, color="#f0a202", lw=3, ls=":", ymin=0.08, ymax=0.92)

        ax.set_title(r["task_name"], fontsize=20, pad=30)
        ax.text(0.5, 1.015,
                f"{int(r['iterations']):,} it · {float(r['freq_hz']):.0f} Hz · σ={float(r['jitter_us']):.0f} µs",
                transform=ax.transAxes, ha="center", va="bottom", fontsize=13, color="#444444")
        ax.set_yticks([])
        ax.xaxis.set_major_locator(matplotlib.ticker.MaxNLocator(3))
        ax.tick_params(width=1.6, length=7)
        ax.grid(True, axis="x", alpha=0.25)

    for ax in axes[1]:
        ax.set_xlabel("Period (µs)")

    fig.legend(handles=legend_handles, loc="upper center", ncol=4, framealpha=0.9,
               bbox_to_anchor=(0.5, 1.02), handlelength=1.8, columnspacing=1.4)

    fig.tight_layout(h_pad=1.6, w_pad=2.4, rect=(0, 0, 1, 0.92))
    fig.savefig(OUT, dpi=300)
    print("saved", OUT)


if __name__ == "__main__":
    main()
