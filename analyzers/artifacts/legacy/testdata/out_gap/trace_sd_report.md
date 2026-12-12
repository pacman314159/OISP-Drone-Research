# FC_v01 PSRAM SD Trace Report — `TRACE_TEST_GAP.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST_GAP.BIN`
- **Generated**: 2026-12-12 15:30:16
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**FAIL (C9)**

Violations (each one makes the capture unusable as a zero-loss reference):

- ❌ DROPPED: footer reports 60 lost record(s) — the capture is not usable as a zero-loss reference (rebuild with a larger ring / shorter duration)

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
| Total records | 3,950 |
| Dropped records | 60 |
| Stop reason | 2 — ring full |
| Captured duration | 10.044 s |
| Average record rate | 393.3 rec/s |
| File size | 47,856 B (46.7 KiB) |
| Minimum legal size | 47,856 B (64 + 19*20 + 3,950*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 1.1 % of the PSRAM ring |
| Card throughput | 4.7 KiB/s |
| 32-bit timestamp wraps crossed | 1 |
| File-order inversions (starts) | 118 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 2,000 | 479.58 | 2085.1 | 2001.0 | 5981.6 | 12000.0 | 600.3 | 180.8 | 1500.0 | 99.1 | 3 |
| 1 | ACCEL_GYRO_PREP | 0 | — | — | — | — | — | — | — | — | — | — |
| 2 | BARO_DAQ | 500 | 49.78 | 20086.4 | 20012.0 | 20915.5 | 40000.0 | 1048.4 | 917.8 | 3200.0 | 99.0 | 0 |
| 3 | MAG_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 4 | MAG_PREPROCESS | 0 | — | — | — | — | — | — | — | — | — | — |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 0 | — | — | — | — | — | — | — | — | — | — |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 0 | — | — | — | — | — | — | — | — | — | — |
| 9 | STATUS_LED | 10 | 1.01 | 991832.9 | 1009669.0 | 1093549.4 | 1099391.0 | 61132.2 | 49.2 | 92.0 | 100.0 | 0 |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 0 | — | — | — | — | — | — | — | — | — | — |
| 15 | EKF_ROLL_PITCH | 0 | — | — | — | — | — | — | — | — | — | — |
| 16 | EKF_YAW | 940 | 93.52 | 10692.8 | 10004.0 | 12063.8 | 608602.0 | 19541.3 | 259.6 | 1800.0 | 88.9 | 5 |
| 17 | EKF_ALTITUDE | 0 | — | — | — | — | — | — | — | — | — | — |
| 18 | MOTOR | 500 | 249.35 | 4010.3 | 3998.0 | 4621.2 | 6000.0 | 145.7 | 94.7 | 420.0 | 97.2 | 2 |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 47856 B >= min 47856 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 47844 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | FAIL | 60 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 3950 record(s) |
| iteration counts plausible vs nominal frequency | PASS | all captured tasks within tolerance |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [1, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 17] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task
- ⚠️ EKF_YAW: gap of 608602 µs at 60.8x the median period (10004 µs) — lost or truncated record

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
