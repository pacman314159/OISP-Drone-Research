#!/usr/bin/env python3
"""
minipaper_fig_timing.py - 3-panel execution-time BOX PLOT for the 2-page
PKNU mini paper (right column of the results block, panels stacked).

Reads the archived raw TRC_0008.BIN system trace and computes, per task,
execution-time quantiles from every completed iteration:

  box      = Q1..Q3 (interquartile range, 50% of the samples)
  median   = thick line inside the box
  whiskers = 1.5 * IQR rule; caps at the last sample inside the fence
  dots     = outliers beyond the fence
  diamond  = mean execution time
  dashed   = nominal period (the real-time budget)

Panel (c) uses a broken x-axis: the SD logger's distribution is bimodal
(buffer append at ~46 us, sector flush at ~15 ms) with one 114.8 ms
outlier past the 100 ms period, so a single linear axis would crush the box.

Usage: python minipaper_fig_timing.py
"""
import struct
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from matplotlib.patches import Patch
from matplotlib.lines import Line2D

sys.stdout.reconfigure(encoding="utf-8")

BIN_IN = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\data\TRC_0008.BIN"
OUT = (r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents"
       r"\minipaper_pknu\imgs\fig1_task_timing.png")

TASKS = ["ACCEL_GYRO_DAQ", "EKF_ROLL_PITCH", "SD_LOGGER"]
LETTERS = ["(a)", "(b)", "(c)"]

BLUE = "#2b5c8f"
BLUE_L = "#aec3d8"
RED = "#c0392b"
GREY = "#8a8a8a"

HDR = struct.Struct("<4sBBHIII11I")   # 64 B
TSK = struct.Struct("<B3s16s")        # 20 B
REC = struct.Struct("<IIHBB")         # 12 B
FTR = struct.Struct("<III")           # 12 B


def load_runtimes(path):
    blob = open(path, "rb").read()
    magic, _, _, tcnt = HDR.unpack_from(blob, 0)[:4]
    assert magic == b"FCTR", "not a trace capture"
    tasks = [TSK.unpack_from(blob, 64 + i * 20)[2]
             .split(b"\x00")[0].decode() for i in range(tcnt)]
    off = 64 + tcnt * 20
    n_rec = FTR.unpack_from(blob, off + ((len(blob) - off - 12) // 12) * 12)[0]
    out = {}
    for i in range(n_rec):
        s, e, tid, _, _ = REC.unpack_from(blob, off + i * 12)
        if e >= s:
            out.setdefault(tasks[tid], []).append(e - s)
    return out


def quantile(sorted_v, p):
    k = (len(sorted_v) - 1) * p
    f = int(k)
    c = min(f + 1, len(sorted_v) - 1)
    return sorted_v[f] + (sorted_v[c] - sorted_v[f]) * (k - f)


def tukey(vals):
    v = sorted(vals)
    q1, med, q3 = quantile(v, 0.25), quantile(v, 0.5), quantile(v, 0.75)
    iqr = q3 - q1
    lo_f, hi_f = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    w_lo = min(x for x in v if x >= lo_f)
    w_hi = max(x for x in v if x <= hi_f)
    fliers = [x for x in v if x < lo_f or x > hi_f]
    return dict(q1=q1, med=med, q3=q3, w_lo=w_lo, w_hi=w_hi,
                fliers=fliers, mean=sum(v) / len(v), n=len(v),
                vmin=v[0], vmax=v[-1])


def draw_box(ax, s, colour="normal"):
    y, h = 0.0, 0.40
    ax.add_patch(plt.Rectangle((s["q1"], y - h / 2), s["q3"] - s["q1"], h,
                               facecolor=BLUE_L, edgecolor=BLUE,
                               linewidth=0.9, zorder=4))
    ax.plot([s["med"], s["med"]], [y - h / 2, y + h / 2], color="#16324d",
            lw=1.5, zorder=6, solid_capstyle="butt")
    for xw in (s["w_lo"], s["w_hi"]):
        ax.plot([s["med"], xw], [y, y], color=BLUE, lw=0.8, zorder=3)
        ax.plot([xw, xw], [y - 0.13, y + 0.13], color=BLUE, lw=0.8, zorder=3)
    if s["fliers"]:
        ax.plot(s["fliers"], [y] * len(s["fliers"]), ls="none", marker="o",
                ms=1.1, mfc="none", mec=GREY, mew=0.45, alpha=0.55, zorder=2)
    ax.plot(s["mean"], y, marker="D", ms=3.4, color=RED,
            markeredgecolor="white", markeredgewidth=0.4, zorder=7)


def style_axis(ax, title=None):
    ax.set_ylim(-0.48, 0.52)
    ax.set_yticks([])
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    ax.tick_params(axis="x", width=0.6, length=2.2, pad=1.4)
    ax.xaxis.set_major_formatter(
        mticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    if title:
        ax.set_title(title, loc="left", fontsize=6.6, pad=1.6,
                     color="#1a1a1a")


def main():
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Times New Roman", "DejaVu Serif"],
        "font.size": 6.4,
        "axes.linewidth": 0.7,
        "xtick.labelsize": 5.9,
        "savefig.facecolor": "white",
    })

    rt = load_runtimes(BIN_IN)
    nominal = {"ACCEL_GYRO_DAQ": 2000.0, "EKF_ROLL_PITCH": 2000.0,
               "SD_LOGGER": 100000.0}

    fig = plt.figure(figsize=(2.66, 2.32))
    gs = fig.add_gridspec(3, 2, width_ratios=[1.75, 1.0], height_ratios=[1, 1, 1],
                          hspace=0.50, wspace=0.055,
                          left=0.025, right=0.995, top=0.945, bottom=0.255)

    # (a) ACCEL_GYRO_DAQ - single axis
    ax_a = fig.add_subplot(gs[0, :])
    s = tukey(rt["ACCEL_GYRO_DAQ"])
    per = nominal["ACCEL_GYRO_DAQ"]
    draw_box(ax_a, s)
    ax_a.axvline(per, color=GREY, lw=0.7, ls=(0, (3, 2)), zorder=1)
    ax_a.axvspan(per, s["vmax"], color=RED, alpha=0.10, lw=0, zorder=0)
    ax_a.set_xlim(0, max(s["vmax"], per) * 1.05)
    style_axis(ax_a, "(a) ACCEL GYRO DAQ")
    ax_a.text(per + (ax_a.get_xlim()[1] - per) / 2, 0.24,
              "over budget", fontsize=5.2, color=RED, ha="center", va="bottom")

    # (b) EKF_ROLL_PITCH - single axis
    ax_b = fig.add_subplot(gs[1, :])
    s = tukey(rt["EKF_ROLL_PITCH"])
    per = nominal["EKF_ROLL_PITCH"]
    draw_box(ax_b, s)
    ax_b.axvline(per, color=GREY, lw=0.7, ls=(0, (3, 2)), zorder=1)
    ax_b.set_xlim(0, max(s["vmax"], per) * 1.04)
    style_axis(ax_b, "(b) EKF ROLL PITCH")

    # (c) SD_LOGGER - broken axis: box on the left, period + outlier right
    ax_c1 = fig.add_subplot(gs[2, 0])
    ax_c2 = fig.add_subplot(gs[2, 1], sharey=ax_c1)
    s = tukey(rt["SD_LOGGER"])
    per = nominal["SD_LOGGER"]
    draw_box(ax_c1, s)
    ax_c1.set_xlim(0, 24000)
    ax_c1.set_xticks([0, 5000, 10000, 15000, 20000])
    style_axis(ax_c1, "(c) SD LOGGER")
    ax_c1.spines["right"].set_visible(False)
    ax_c2.set_xlim(97000, 119500)
    ax_c2.set_xticks([100000, 115000])
    style_axis(ax_c2)
    ax_c2.spines["left"].set_visible(False)
    ax_c2.tick_params(left=False)
    ax_c2.axvline(per, color=GREY, lw=0.7, ls=(0, (3, 2)), zorder=1)
    ax_c2.plot([s["vmax"]], [0], marker="o", ms=2.6, mfc=RED, mec=RED,
               zorder=5)
    ax_c2.annotate(f"{s['vmax']/1000:.1f} ms", xy=(s["vmax"], 0),
                   xytext=(-6, 9), textcoords="offset points",
                   fontsize=5.6, color=RED, va="bottom", ha="right")
    ax_c2.text(per + 700, -0.40, "period", fontsize=5.2, color=GREY,
               ha="left", va="bottom")
    # break marks at the axis line only
    kw = dict(color="k", clip_on=False, lw=0.7)
    d = 0.016
    ax_c1.plot((1 - d, 1 + d), (-d, d), transform=ax_c1.transAxes, **kw)
    ax_c2.plot((-d, d), (-d, d), transform=ax_c2.transAxes, **kw)

    fig.text(0.5, 0.155, "execution time (\u00b5s)", ha="center",
             fontsize=6.4)

    handles = [
        Patch(facecolor=BLUE_L, edgecolor=BLUE, lw=0.6, label="box: Q1\u2013Q3"),
        Line2D([], [], color="#16324d", lw=1.4, label="median"),
        Line2D([], [], color=BLUE, lw=0.7, marker="|", ms=4,
               label="whisker: 1.5\u00d7IQR"),
        Line2D([], [], color=GREY, marker="o", mfc="none", ms=1.6, lw=0,
               label="outlier"),
        Line2D([], [], color=RED, marker="D", ms=3.2, lw=0,
               markeredgecolor="white", label="mean"),
        Line2D([], [], color=GREY, lw=0.7, ls=(0, (3, 2)),
               label="period (budget)"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=3, fontsize=5.5,
               frameon=False, handlelength=1.2, columnspacing=0.9,
               handletextpad=0.35, bbox_to_anchor=(0.5, -0.012))

    fig.savefig(OUT, dpi=400)
    print("saved", OUT)


if __name__ == "__main__":
    main()


