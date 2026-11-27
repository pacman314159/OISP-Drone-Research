#!/usr/bin/env python3
"""
poster_fig_fft.py - poster-styled IMU noise-spectrum figure (0.8 x 1.8 m poster).

Same data and content as the accelerometer/gyroscope panels of
analyzers/report_fig5.py (LOG_0032.BIN static bench session), re-styled:
large fonts, white background, no in-image title, English labels,
accelerometer + gyroscope streams only.

Usage: python poster_fig_fft.py
"""
import sys
import struct
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.stdout.reconfigure(encoding="utf-8")

LOG = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\binary_black_box_data\LOG_0032.BIN"
OUT = r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents\poster_oisp\img\poster_fft_accel_gyro.png"

HDR = "<4sH24sIHBII467s"
HEADER_SIZE = 512
# All packet types must be dispatched (and skipped by their true size), so the
# parser never mistakes a payload byte for a type id and loses alignment.
SIZE = {0x01: 31, 0x02: 31, 0x03: 19, 0x04: 19, 0x05: 8, 0x06: 8,
        0x07: 23, 0x08: 19, 0x09: 23, 0x0A: 31, 0x0B: 19}

FS_IMU = 500.0
XMAX_HZ = 50.0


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
        if t in SIZE:
            p = d[i + 1:i + 1 + SIZE[t]]
            if t in (0x01, 0x02):
                streams.setdefault(t, []).append(struct.unpack("<I3xffffff", p))
            i += 1 + SIZE[t]
        else:
            i += 1
    return {k: np.array(v, dtype=np.float64) for k, v in streams.items()}


def trim(arr, n_start, n_end):
    return arr[n_start:len(arr) - n_end] if len(arr) > n_start + n_end else arr


def amp_spectrum(x, fs):
    """Amplitude spectral density (unit/sqrt(Hz)) via Hann-windowed periodogram,
    lightly smoothed (~1 Hz bins). Same method as report_fig5.py."""
    x = x - np.mean(x)
    n = len(x)
    w = np.hanning(n)
    X = np.fft.rfft(x * w)
    psd = 2.0 * np.abs(X) ** 2 / (fs * np.sum(w ** 2))
    f = np.fft.rfftfreq(n, 1.0 / fs)
    a = np.sqrt(psd)
    bin_n = max(1, int(round(fs / 1.0)))
    if bin_n > 1:
        k = bin_n
        a = np.convolve(a, np.ones(k) / k, mode="same")
    return f, a


def main():
    plt.rcParams.update({
        "font.size": 19,
        "axes.labelsize": 21,
        "axes.linewidth": 1.4,
        "xtick.labelsize": 18,
        "ytick.labelsize": 18,
        "legend.fontsize": 17,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "savefig.facecolor": "white",
    })

    s = parse(LOG)
    imu_r = trim(s[0x01], 2500, 500)  # drop 5 s head, 1 s tail
    imu_f = trim(s[0x02], 2500, 500)
    print(f"imu samples: {len(imu_r)}")

    fig, axes = plt.subplots(2, 1, figsize=(8.0, 6.6), sharex=True)
    colors = ["#d62728", "#2ca02c", "#1f77b4"]

    def plot_panel(ax, raw, filt, ylab):
        for j in range(3):
            f, a = amp_spectrum(raw[:, j], FS_IMU)
            ax.plot(f[f <= XMAX_HZ], a[f <= XMAX_HZ], color=colors[j], lw=1.0, alpha=0.35)
            f, a = amp_spectrum(filt[:, j], FS_IMU)
            ax.plot(f[f <= XMAX_HZ], a[f <= XMAX_HZ], color=colors[j], lw=2.2)
        from matplotlib.lines import Line2D
        handles = [
            Line2D([], [], color="gray", lw=1.0, alpha=0.5, label="raw"),
            Line2D([], [], color="gray", lw=2.2, label="filtered"),
        ]
        ax.legend(handles=handles, loc="upper right", framealpha=0.9)
        ax.set_ylabel(ylab)
        ax.set_xlim(0, XMAX_HZ)
        ax.grid(True, alpha=0.3)
        ax.tick_params(width=1.3, length=6)

    plot_panel(axes[0], imu_r[:, 4:7], imu_f[:, 4:7], "Accelerometer (g/√Hz)")
    plot_panel(axes[1], imu_r[:, 1:4], imu_f[:, 1:4], "Gyroscope (deg/s/√Hz)")
    axes[1].set_xlabel("Frequency (Hz)")

    fig.align_ylabels(axes)
    fig.tight_layout(h_pad=4.0)
    fig.savefig(OUT, dpi=300)
    print("saved", OUT)


if __name__ == "__main__":
    main()
