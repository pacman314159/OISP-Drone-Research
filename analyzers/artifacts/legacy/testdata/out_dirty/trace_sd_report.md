# FC_v01 PSRAM SD Trace Report — `TRACE_TEST.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST.BIN`
- **Generated**: 2026-12-12 15:30:13
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**FAIL (C9)**

Violations (each one makes the capture unusable as a zero-loss reference):

- ❌ DROPPED: footer reports 3 lost record(s) — the capture is not usable as a zero-loss reference (rebuild with a larger ring / shorter duration)

## 2. Capture header

| Field | Value |
| :--- | :--- |
| Magic | `FCTR` |
| Format version | 1 |
| Record size | 12 B |
| Task table entries | 19 |
| Declared duration | 10000 ms |
| Ring size | 4,194,304 B (4.0 MiB) |
| Base time at arm (`start_us`) | 4,293,467,295 µs |
| Reserved words non-zero | 0 |

## 3. Global statistics

| Metric | Value |
| :--- | :--- |
| Total records | 4,007 |
| Dropped records | 3 |
| Stop reason | 2 — ring full |
| Captured duration | 10.045 s |
| Average record rate | 398.9 rec/s |
| File size | 48,540 B (47.4 KiB) |
| Minimum legal size | 48,540 B (64 + 19*20 + 4,007*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 1.2 % of the PSRAM ring |
| Card throughput | 4.7 KiB/s |
| 32-bit timestamp wraps crossed | 1 |
| File-order inversions (starts) | 151 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 2,000 | 479.90 | 2083.8 | 2001.0 | 5270.2 | 12000.0 | 599.1 | 180.3 | 1500.0 | 99.0 | 3 |
| 1 | ACCEL_GYRO_PREP | 0 | — | — | — | — | — | — | — | — | — | — |
| 2 | BARO_DAQ | 500 | 49.85 | 20059.6 | 20010.0 | 20752.8 | 40000.0 | 1033.6 | 911.7 | 3200.0 | 99.6 | 0 |
| 3 | MAG_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 4 | MAG_PREPROCESS | 0 | — | — | — | — | — | — | — | — | — | — |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 0 | — | — | — | — | — | — | — | — | — | — |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 0 | — | — | — | — | — | — | — | — | — | — |
| 9 | STATUS_LED | 10 | 1.02 | 980700.4 | 975231.0 | 1031380.0 | 1032005.0 | 39504.7 | 51.0 | 92.0 | 100.0 | 0 |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 0 | — | — | — | — | — | — | — | — | — | — |
| 15 | EKF_ROLL_PITCH | 0 | — | — | — | — | — | — | — | — | — | — |
| 16 | EKF_YAW | 997 | 99.19 | 10081.8 | 10009.0 | 12117.3 | 21000.0 | 752.4 | 262.7 | 1800.0 | 88.8 | 5 |
| 17 | EKF_ALTITUDE | 0 | — | — | — | — | — | — | — | — | — | — |
| 18 | MOTOR | 500 | 249.27 | 4011.7 | 3997.0 | 4820.1 | 6000.0 | 144.0 | 95.9 | 420.0 | 96.8 | 2 |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 48540 B >= min 48540 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 48528 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | FAIL | 3 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 4007 record(s) |
| iteration counts plausible vs nominal frequency | PASS | all captured tasks within tolerance |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [1, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 17] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
