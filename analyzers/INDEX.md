# analyzers INDEX

Global single-use IDs (`probes/`, `artifacts/`, `archive/`) start at 0000 and
increment +1; never reused. Data uses 3-character prefixes with per-prefix
counters.

## Data prefixes

| Prefix | Covers |
|---|---|
| LOG | blackbox flight log (firmware-assigned) |
| TRC | PSRAM trace capture (firmware-assigned) |
| SVD | SystemView binary capture (.SVDat) |
| SVC | SystemView CSV export |
| BNC | thrust-bench run set |
| CAL | calibration dataset |
| SIM | synthetic/simulated dataset |
| IMP | imported external measurement |
| REF | reference / golden data |

## Entries

| ID | Kind | Path | Date | Description | Related |
|---:|---|---|---|---|---|
| BNC_0000 | data | data/BNC_0000.csv | 2026-12-12 | thrust-bench run set |  |
| LOG_0014 | data | data/LOG_0014.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0020 | data | data/LOG_0020.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0021 | data | data/LOG_0021.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0022 | data | data/LOG_0022.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0025 | data | data/LOG_0025.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0026 | data | data/LOG_0026.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0028 | data | data/LOG_0028.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0030 | data | data/LOG_0030.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0031 | data | data/LOG_0031.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0032 | data | data/LOG_0032.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0033 | data | data/LOG_0033.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0034 | data | data/LOG_0034.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0035 | data | data/LOG_0035.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0036 | data | data/LOG_0036.BIN | 2026-12-12 | blackbox flight log |  |
| LOG_0037 | data | data/LOG_0037.BIN | 2026-12-12 | blackbox flight log |  |
| REF_0000 | data | data/REF_0000.json | 2026-12-12 | reference/golden data |  |
| REF_0001 | data | data/REF_0001.json | 2026-12-12 | reference/golden data |  |
| REF_0002 | data | data/REF_0002.json | 2026-12-12 | reference/golden data |  |
| REF_0003 | data | data/REF_0003.json | 2026-12-12 | reference/golden data |  |
| REF_0004 | data | data/REF_0004.json | 2026-12-12 | reference/golden data |  |
| SIM_0000 | data | data/SIM_0000.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0001 | data | data/SIM_0001.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0002 | data | data/SIM_0002.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0003 | data | data/SIM_0003.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0004 | data | data/SIM_0004.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0005 | data | data/SIM_0005.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0006 | data | data/SIM_0006.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0007 | data | data/SIM_0007.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SIM_0008 | data | data/SIM_0008.BIN | 2026-12-12 | synthetic/simulated dataset |  |
| SVC_0000 | data | data/SVC_0000.csv | 2026-12-12 | SystemView CSV export |  |
| SVC_0001 | data | data/SVC_0001.csv | 2026-12-12 | SystemView CSV export |  |
| SVC_0002 | data | data/SVC_0002.csv | 2026-12-12 | SystemView CSV export |  |
| SVD_0000 | data | data/SVD_0000.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0001 | data | data/SVD_0001.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0002 | data | data/SVD_0002.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0003 | data | data/SVD_0003.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0004 | data | data/SVD_0004.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0005 | data | data/SVD_0005.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0006 | data | data/SVD_0006.SVDat | 2026-12-12 | SystemView binary capture |  |
| SVD_0007 | data | data/SVD_0007.SVDat | 2026-12-12 | SystemView binary capture |  |
| TRC_0007 | data | data/TRC_0007.BIN | 2026-12-12 | PSRAM trace capture |  |
| TRC_0008 | data | data/TRC_0008.BIN | 2026-12-12 | PSRAM trace capture |  |
| TRC_0010 | data | data/TRC_0010.BIN | 2026-12-12 | PSRAM trace capture |  |
| TRC_0011 | data | data/TRC_0011.BIN | 2026-12-12 | PSRAM trace capture |  |
| TRC_0012 | data | data/TRC_0012.BIN | 2026-12-12 | PSRAM trace capture |  |
| 0000 | probe | probes/0000_slice_view.py | 2026-12-12 | single-use forensic timeline of ACCEL_GYRO_DAQ WCET slice | outputs 0005_slice_view.png (when run) |
| 0001 | figure | artifacts/0001_async_i2c_sequence.html | 2026-12-12 | archify sequence diagram: FC_v01 async I2C IMU path |  |
| 0002 | report | artifacts/0002_trace_metrics.html | 2026-12-12 | SD trace metrics dashboard: core occupancy, jitter, WCET, runtime histograms | TRC_0008 |
| 0003 | figure | artifacts/0003_bldc_thrust_test.png | 2026-08-06 | BLDC voltage/PWM thrust test figure (old bench asset) | BNC_0000 |
| 0004 | figure | artifacts/0004_bldc_thrust_test_copy.png | 2026-08-06 | BLDC voltage/PWM thrust test figure, second variant | BNC_0000 |

## Legacy (pre-ledger artifacts)

| File | Path |
|---|---|
| fig5_ekf_output.png | artifacts\legacy\fig5_ekf_output.png |
| 0000-FFT-Accel_filt.png | artifacts\legacy\img\0000-FFT-Accel_filt.png |
| 0000-FFT-Gyro_filt.png | artifacts\legacy\img\0000-FFT-Gyro_filt.png |
| 0000-FFT-Mag_filt.png | artifacts\legacy\img\0000-FFT-Mag_filt.png |
| 0000-HIST-Accel_filt.png | artifacts\legacy\img\0000-HIST-Accel_filt.png |
| 0000-HIST-Gyro_filt.png | artifacts\legacy\img\0000-HIST-Gyro_filt.png |
| 0000-HIST-Mag_filt.png | artifacts\legacy\img\0000-HIST-Mag_filt.png |
| 0001-FFT-Accel_filt.png | artifacts\legacy\img\0001-FFT-Accel_filt.png |
| 0001-FFT-Gyro_filt.png | artifacts\legacy\img\0001-FFT-Gyro_filt.png |
| 0001-FFT-Mag_filt.png | artifacts\legacy\img\0001-FFT-Mag_filt.png |
| 0001-HIST-Accel_filt.png | artifacts\legacy\img\0001-HIST-Accel_filt.png |
| 0001-HIST-Gyro_filt.png | artifacts\legacy\img\0001-HIST-Gyro_filt.png |
| 0001-HIST-Mag_filt.png | artifacts\legacy\img\0001-HIST-Mag_filt.png |
| 0000-LOG.txt | artifacts\legacy\log\0000-LOG.txt |
| 0001-LOG.txt | artifacts\legacy\log\0001-LOG.txt |
| 0002-LOG.txt | artifacts\legacy\log\0002-LOG.txt |
| sysview_analysis_plot.png | artifacts\legacy\sysview\sysview_analysis_plot.png |
| sysview_analysis_report.md | artifacts\legacy\sysview\sysview_analysis_report.md |
| sysview_dual_core_plot.png | artifacts\legacy\sysview\sysview_dual_core_plot.png |
| sysview_dual_core_report.md | artifacts\legacy\sysview\sysview_dual_core_report.md |
| task_timing_histograms.png | artifacts\legacy\sysview\task_timing_histograms.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_badsize\trace_sd_report.md |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_clean\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_clean\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_clean\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_dirty\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_dirty\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_dirty\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_gap\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_gap\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_gap\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_inverted\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_inverted\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_inverted\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_padded\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_padded\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_padded\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\testdata\out_slow\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\testdata\out_slow\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_slow\trace_sd_table.csv |
| trace_sd_report.md | artifacts\legacy\testdata\out_straddle\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\testdata\out_straddle\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\trace\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\trace\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\trace\trace_sd_table.csv |
| trace_sd_period_hist.png | artifacts\legacy\trace\trc0007\trace_sd_period_hist.png |
| trace_sd_report.md | artifacts\legacy\trace\trc0007\trace_sd_report.md |
| trace_sd_table.csv | artifacts\legacy\trace\trc0007\trace_sd_table.csv |
