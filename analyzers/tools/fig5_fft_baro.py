#!/usr/bin/env python3
"""
report_fig5.py - Generate Chapter 5 (experimental results) figures for the
OISP report from a real FC_v01 blackbox log.

Figures:
  fig5_fft_raw_filt.png    FFT spectra raw vs filtered, unified X axis (Hz) 0-50 Hz
                           for all three sensors (accel, gyro, mag)
  fig5_baro_raw_filt.png   Barometer altitude raw vs filtered time series

Also prints per-axis noise statistics (sigma raw / filtered / reduction factor)
used to fill the Chapter 5 statistics table.

Usage: python report_fig5.py [LOG_0032.BIN]
"""
import sys
import struct
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

sys.stdout.reconfigure(encoding="utf-8")

LOG_DIR = r"D:\OneDrive_MSFT\Work\Drone_Research\analyzers\data"
OUT_DIR = r"D:\OneDrive_MSFT\Work\Drone_Research\competition_documents\report_oisp\imgs"

HDR = "<4sH24sIHBII467s"
HEADER_SIZE = 512
PKT_IMU_RAW, PKT_IMU_FILT = 0x01, 0x02
PKT_MAG_RAW, PKT_MAG_FILT = 0x03, 0x04
PKT_BARO_RAW, PKT_BARO_FILT = 0x05, 0x06
SIZE = {PKT_IMU_RAW: 31, PKT_IMU_FILT: 31, PKT_MAG_RAW: 19, PKT_MAG_FILT: 19,
        PKT_BARO_RAW: 8, PKT_BARO_FILT: 8}
P0 = 101325.0  # sea level Pa

FS_IMU = 500.0
FS_MAG = 100.0
FS_BARO = 50.0
XMAX_HZ = 50.0  # unified X axis for every panel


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
        if t in SIZE:
            p = d[i + 1:i + 1 + SIZE[t]]
            if t in (PKT_IMU_RAW, PKT_IMU_FILT):
                ts, gx, gy, gz, ax, ay, az = struct.unpack("<I3xffffff", p)
                streams.setdefault(t, []).append((ts, gx, gy, gz, ax, ay, az))
            elif t in (PKT_MAG_RAW, PKT_MAG_FILT):
                ts, mx, my, mz = struct.unpack("<I3xfff", p)
                streams.setdefault(t, []).append((ts, mx, my, mz))
            elif t in (PKT_BARO_RAW, PKT_BARO_FILT):
                ts, press = struct.unpack("<If", p)
                streams.setdefault(t, []).append((ts, press))
            i += 1 + SIZE[t]
        else:
            i += 1
    out = {}
    for k, v in streams.items():
        out[k] = np.array(v, dtype=np.float64)
    return out


def trim(arr, n_start, n_end):
    return arr[n_start:len(arr) - n_end] if len(arr) > n_start + n_end else arr


def amp_spectrum(x, fs):
    """Amplitude spectral density (unit/sqrt(Hz)) via Hann-windowed periodogram,
    lightly smoothed (~1 Hz bins)."""
    x = x - np.mean(x)
    n = len(x)
    w = np.hanning(n)
    X = np.fft.rfft(x * w)
    psd = 2.0 * np.abs(X) ** 2 / (fs * np.sum(w ** 2))  # one-sided PSD, window-corrected
    f = np.fft.rfftfreq(n, 1.0 / fs)
    a = np.sqrt(psd)
    # smooth (moving average over ~1 Hz bins)
    bin_n = max(1, int(round(fs / 1.0)))
    if bin_n > 1:
        k = bin_n
        a_s = np.convolve(a, np.ones(k) / k, mode="same")
    else:
        a_s = a
    return f, a_s


def stats_table_row(name, unit, raw, filt):
    """raw/filt: Nx3 arrays. Prints per-axis sigma."""
    print(f"\n--- {name} ({unit}) ---")
    for j, ax in enumerate("XYZ"):
        s_r = float(np.std(raw[:, j], ddof=1))
        s_f = float(np.std(filt[:, j], ddof=1))
        ratio = s_r / s_f if s_f > 0 else float("inf")
        print(f"  {ax}: sigma_raw={s_r:.4f}  sigma_filt={s_f:.4f}  reduction={ratio:.1f}x")


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else LOG_DIR + r"\LOG_0032.BIN"
    s = parse(path)
    imu_r = trim(s[PKT_IMU_RAW], 2500, 500)    # drop 5 s head, 1 s tail
    imu_f = trim(s[PKT_IMU_FILT], 2500, 500)
    mag_r = trim(s[PKT_MAG_RAW], 500, 100)
    mag_f = trim(s[PKT_MAG_FILT], 500, 100)
    bar_r = trim(s[PKT_BARO_RAW], 250, 50)
    bar_f = trim(s[PKT_BARO_FILT], 150, 50)
    print(f"log={path}")
    print(f"samples: imu={len(imu_r)} mag={len(mag_r)} baro={len(bar_r)}")

    # ---------------- statistics ----------------
    stats_table_row("Accelerometer", "g",
                    imu_r[:, 4:7], imu_f[:, 4:7])
    stats_table_row("Gyroscope", "deg/s",
                    imu_r[:, 1:4], imu_f[:, 1:4])
    stats_table_row("Magnetometer", "Gauss (raw) / unitless (filt)",
                    mag_r[:, 1:4], mag_f[:, 1:4])
    p_r = bar_r[:, 1]
    p_f = bar_f[:, 1]
    print(f"\n--- Barometer (Pa) ---")
    print(f"  sigma_raw={np.std(p_r, ddof=1):.4f} Pa (BARO_FILT packet duplicates raw: no separate filtered pressure stream)")
    print(f"  mean_raw={np.mean(p_r):.2f} Pa")
    # altitude equivalent noise
    h = lambda p: 44330.0 * (1.0 - (p / P0) ** (1.0 / 5.255))
    print(f"  sigma_raw_alt={np.std(h(p_r), ddof=1):.4f} m  sigma_filt_alt={np.std(h(p_f), ddof=1):.4f} m")
    print(f"  R_baro used in firmware: variance of raw = {np.var(p_r, ddof=1):.4f} Pa^2")

    # ---------------- fig: FFT ----------------
    fig, axes = plt.subplots(3, 1, figsize=(6.3, 6.2), sharex=True)
    colors = ["#d62728", "#2ca02c", "#1f77b4"]

    def plot_panel(ax, raw, filt, fs, title, ylab, rescale_filt=1.0):
        fmax = XMAX_HZ
        for j in range(3):
            f, a = amp_spectrum(raw[:, j], fs)
            ax.plot(f[f <= fmax], a[f <= fmax], color=colors[j], lw=0.7, alpha=0.35)
            f, a = amp_spectrum(filt[:, j], fs)
            ax.plot(f[f <= fmax], a[f <= fmax] * rescale_filt, color=colors[j], lw=1.6)
        ax.set_title(title, fontsize=10)
        ax.set_ylabel(ylab)
        ax.set_xlim(0, fmax)
        ax.grid(True, alpha=0.3)

    plot_panel(axes[0], imu_r[:, 4:7], imu_f[:, 4:7], FS_IMU,
               "Gia tốc kế (g)", "Mật độ phổ (g/√Hz)")
    plot_panel(axes[1], imu_r[:, 1:4], imu_f[:, 1:4], FS_IMU,
               "Con quay hồi tiếp (độ/s)", "Mật độ phổ (độ/s/√Hz)")
    # mag filtered is direction-normalized (unit sphere) -> rescale its spectrum
    # by the mean raw field magnitude so both curves share the Gauss scale.
    B0 = float(np.mean(np.linalg.norm(mag_r[:, 1:4], axis=1)))
    plot_panel(axes[2], mag_r[:, 1:4], mag_f[:, 1:4], FS_MAG,
               "Từ kế (Gauss; đã lọc gồm hiệu chuẩn + LPF + chuẩn hoá hướng)",
               "Mật độ phổ (Gauss/√Hz)", rescale_filt=B0)
    axes[2].set_xlabel("Tần số (Hz)")
    fig.align_ylabels(axes)
    fig.tight_layout()
    out1 = OUT_DIR + r"\fig5_fft_raw_filt.png"
    fig.savefig(out1, dpi=300)
    print("saved", out1)

    # ---------------- fig: baro noise ----------------
    # NOTE: firmware has NO filtered pressure stream (BARO_FILT packet duplicates
    # the raw ring); smoothing happens inside the altitude EKF. So plot raw only,
    # annotated with the measured +-1sigma noise band.
    ts_r = (bar_r[:, 0] - bar_r[0, 0]) / 1e6
    h_r = h(p_r) - np.mean(h(p_r))
    sig = float(np.std(h_r, ddof=1))
    fig2, ax = plt.subplots(figsize=(6.3, 2.9))
    ax.axhspan(-sig, sig, color="#1f77b4", alpha=0.15,
               label=f"dải ±1σ = ±{sig:.2f} m")
    ax.plot(ts_r, h_r, color="#d62728", lw=0.8, alpha=0.9, label="áp suất thô (quy đổi độ cao)")
    ax.axhline(0, color="k", lw=0.6, alpha=0.5)
    ax.set_xlabel("Thời gian (s)")
    ax.set_ylabel("Độ cao áp suất (m)")
    ax.legend(loc="upper right", fontsize=9)
    ax.grid(True, alpha=0.3)
    fig2.tight_layout()
    out2 = OUT_DIR + r"\fig5_baro_noise.png"
    fig2.savefig(out2, dpi=300)
    print("saved", out2)


if __name__ == "__main__":
    main()
