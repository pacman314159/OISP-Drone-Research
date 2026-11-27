#!/usr/bin/env python3
"""
poster_fig_ekf.py - poster-styled EKF output figure (0.8 x 1.8 m conference poster).

Same data and content as analyzers/report_fig5_ekf.py (LOG_0035.BIN, 27.5 s
hand-manipulation blackbox session), re-styled: large fonts, white background,
no in-image title, English labels, no session/note IDs.

Usage: python poster_fig_ekf.py
"""
import sys
import struct
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.stdout.reconfigure(encoding="utf-8")

LOG = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\binary_black_box_data\LOG_0037.BIN"
OUT = r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents\poster_oisp\img\poster_ekf_output.png"

HDR = "<4sH24sIHBII467s"
HEADER_SIZE = 512
PKT = {
    0x01: (31, "IMU_RAW"),
    0x02: (31, "IMU_FILT"),
    0x03: (19, "MAG_RAW"),
    0x04: (19, "MAG_FILT"),
    0x05: (8,  "BARO_RAW"),
    0x06: (8,  "BARO_FILT"),
    0x07: (23, "ATT_QUAT"),
    0x08: (19, "ATT_EULER"),
    0x09: (23, "POWER"),
    0x0A: (31, "RC"),
    0x0B: (19, "ALT"),
}


def parse(path):
    with open(path, "rb") as f:
        d = f.read()
    streams = {}
    i = HEADER_SIZE
    n = len(d)
    while i < n:
        t = d[i]
        if t == 0:
            i = ((i + 511) // 512) * 512
            continue
        if t in PKT:
            plen, name = PKT[t]
            p = d[i + 1:i + 1 + plen]
            if name == "ATT_EULER":
                ts, r, p_, y = struct.unpack("<I3xfff", p)
                streams.setdefault("euler", []).append((ts, r, p_, y))
            elif name == "ALT":
                ts, z, vz, az = struct.unpack("<I3xfff", p)
                streams.setdefault("alt", []).append((ts, z, vz, az))
            elif name == "BARO_RAW":
                ts, press = struct.unpack("<If", p)
                streams.setdefault("p_raw", []).append((ts, press))
            i += 1 + plen
        else:
            i += 1
    return {k: np.array(v, dtype=np.float64) for k, v in streams.items()}


def main():
    plt.rcParams.update({
        "font.size": 19,
        "axes.labelsize": 21,
        "axes.linewidth": 1.4,
        "xtick.labelsize": 18,
        "ytick.labelsize": 18,
        "legend.fontsize": 16,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    })

    s = parse(LOG)
    eu = s["euler"]
    al = s["alt"]
    te = (eu[:, 0] - eu[0, 0]) / 1e6
    ta = (al[:, 0] - al[0, 0]) / 1e6
    t_end = te[-1]
    print(f"euler={len(eu)} alt={len(al)} duration={t_end:.1f} s")

    fig, axes = plt.subplots(2, 1, figsize=(8.0, 6.6), sharex=True)

    ax = axes[0]
    ax.plot(te, eu[:, 1], color="#d62728", lw=1.6, label="roll")
    ax.plot(te, eu[:, 2], color="#2ca02c", lw=1.6, label="pitch")
    ax.plot(te, eu[:, 3], color="#1f77b4", lw=1.6, label="yaw")
    ax.set_ylabel("Attitude angle (deg)")
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=3, framealpha=0.9,
              borderaxespad=0.0)
    ax.grid(True, alpha=0.3)
    ax.tick_params(width=1.3, length=6)

    ax = axes[1]
    pr = s.get("p_raw")
    if pr is not None and len(pr) > 10:
        P0_SEA = 101325.0
        h_baro = 44330.0 * (1.0 - (pr[:, 1] / P0_SEA) ** (1.0 / 5.255))
        h_baro = h_baro - h_baro[0]
        tb = (pr[:, 0] - eu[0, 0]) / 1e6
        m = (tb >= 0) & (tb <= t_end)
        ax.plot(tb[m], h_baro[m], color="#7f7f7f", lw=1.2, alpha=0.8,
                label="pressure-derived altitude (reference)")
    ax.plot(ta, al[:, 1], color="#9467bd", lw=2.0, label="altitude z (EKF)")
    ax.plot(ta, al[:, 2], color="#ff7f0e", lw=1.6, label=r"vertical velocity $v_z$ (EKF)")
    ax.axhline(0, color="k", lw=0.8, alpha=0.5)
    ax.set_ylabel("Altitude state")
    ax.set_xlabel("Time (s)")
    ax.legend(loc="lower left", bbox_to_anchor=(0.0, 1.02), ncol=1, framealpha=0.9,
              borderaxespad=0.0)
    ax.grid(True, alpha=0.3)
    ax.tick_params(width=1.3, length=6)

    fig.align_ylabels(axes)
    fig.subplots_adjust(top=0.87, bottom=0.12, left=0.14, right=0.98, hspace=0.60)
    fig.savefig(OUT, dpi=300)
    print("saved", OUT)


if __name__ == "__main__":
    main()
