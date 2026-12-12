#!/usr/bin/env python3
"""
report_fig5_ekf.py - EKF output figure for Chapter 5 from LOG_0035.BIN
(blackbox bench run with ATT_EULER + ALT mask enabled).

Panel 1: roll/pitch/yaw time series from the 7-state attitude EKF (500 Hz)
Panel 2: altitude EKF output z and vertical velocity vz (100 Hz)

Usage: python report_fig5_ekf.py [F:\\LOG_0035.BIN]
"""
import sys
import struct
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.stdout.reconfigure(encoding="utf-8")

OUT_DIR = r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents\report_oisp\imgs"
DATA_DIR = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\data"

HDR = "<4sH24sIHBII467s"
HEADER_SIZE = 512
# type: (payload_size, name)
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
    magic, sid, board, boot, mask, pol, maxsz, ch, _ = struct.unpack(HDR, d[:512])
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
            elif name == "BARO_FILT":
                ts, press = struct.unpack("<If", p)
                streams.setdefault("p_filt", []).append((ts, press))
            i += 1 + plen
        else:
            i += 1
    out = {}
    for k, v in streams.items():
        out[k] = np.array(v, dtype=np.float64)
    return out


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else DATA_DIR + r"\LOG_0035.BIN"
    s = parse(path)
    eu = s["euler"]
    al = s["alt"]
    print(f"euler={len(eu)} alt={len(al)}")

    te = (eu[:, 0] - eu[0, 0]) / 1e6
    ta = (al[:, 0] - al[0, 0]) / 1e6
    t_end = te[-1]
    print(f"duration: {t_end:.1f} s")
    for j, nm in enumerate(("roll", "pitch", "yaw")):
        print(f"  {nm}: mean={np.mean(eu[:,1+j]):7.2f} deg  min={np.min(eu[:,1+j]):7.2f}  max={np.max(eu[:,1+j]):7.2f}  std={np.std(eu[:,1+j]):.2f}")
    print(f"  z:  mean={np.mean(al[:,1]):.3f} m  min={np.min(al[:,1]):.3f}  max={np.max(al[:,1]):.3f}")
    print(f"  vz: mean={np.mean(al[:,2]):.3f} m/s  min={np.min(al[:,2]):.3f}  max={np.max(al[:,2]):.3f}")

    # drop head (ground init settling) if needed - keep as-is unless transient big
    fig, axes = plt.subplots(2, 1, figsize=(6.3, 5.2), sharex=True)

    ax = axes[0]
    ax.plot(te, eu[:, 1], color="#d62728", lw=1.0, label="roll")
    ax.plot(te, eu[:, 2], color="#2ca02c", lw=1.0, label="pitch")
    ax.plot(te, eu[:, 3], color="#1f77b4", lw=1.0, label="yaw")
    ax.set_ylabel("Góc tư thế (độ)")
    ax.legend(loc="lower right", fontsize=8, ncol=3, framealpha=0.9)
    ax.grid(True, alpha=0.3)

    ax = axes[1]
    # baro-derived altitude as reference: shift so t=0 matches the EKF ground
    # reference (z starts at 0 by design)
    pr = s.get("p_raw")
    if pr is not None and len(pr) > 10:
        P0_SEA = 101325.0
        h_baro = 44330.0 * (1.0 - (pr[:, 1] / P0_SEA) ** (1.0 / 5.255))
        h_baro = h_baro - h_baro[0]
        tb = (pr[:, 0] - eu[0, 0]) / 1e6
        m = (tb >= 0) & (tb <= t_end)
        ax.plot(tb[m], h_baro[m], color="#7f7f7f", lw=0.8, alpha=0.8,
                label="áp suất thô quy đổi (tham chiếu)")
    ax.plot(ta, al[:, 1], color="#9467bd", lw=1.2, label="độ cao z (EKF)")
    ax.plot(ta, al[:, 2], color="#ff7f0e", lw=1.0, label="vận tốc đứng $v_z$ (EKF)")
    ax.axhline(0, color="k", lw=0.6, alpha=0.5)
    ax.set_ylabel("Trạng thái độ cao")
    ax.set_ylim(top=15)  # headroom cho legend
    ax.set_xlabel("Thời gian (s)")
    ax.legend(loc="upper left", fontsize=8, ncol=2)
    ax.grid(True, alpha=0.3)

    fig.align_ylabels(axes)
    fig.tight_layout()
    out1 = OUT_DIR + r"\fig5_ekf_output.png"
    fig.savefig(out1, dpi=300)
    print("saved", out1)


if __name__ == "__main__":
    main()
