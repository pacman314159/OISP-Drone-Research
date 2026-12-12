# FC_v01 PSRAM SD Trace Report — `TRACE_TEST_STRADDLE.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST_STRADDLE.BIN`
- **Generated**: 2026-12-12 15:30:20
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**PASS** — clean capture

All C9 checks hold: the footer is at its declared offset, no record was dropped, 2 records with `end_us >= start_us` (0 B of preallocation padding ignored).

## 2. Capture header

| Field | Value |
| :--- | :--- |
| Magic | `FCTR` |
| Format version | 1 |
| Record size | 12 B |
| Task table entries | 19 |
| Declared duration | 10000 ms |
| Ring size | 4,194,304 B (4.0 MiB) |
| Base time at arm (`start_us`) | 4,294,957,296 µs |
| Reserved words non-zero | 0 |

## 3. Global statistics

| Metric | Value |
| :--- | :--- |
| Total records | 2 |
| Dropped records | 0 |
| Stop reason | 1 — manual stop |
| Captured duration | 0.001 s |
| Average record rate | 2500.0 rec/s |
| File size | 480 B (0.5 KiB) |
| Minimum legal size | 480 B (64 + 19*20 + 2*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 0.0 % of the PSRAM ring |
| Card throughput | 585.9 KiB/s |
| 32-bit timestamp wraps crossed | 1 |
| File-order inversions (starts) | 0 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 2 | 1428.57 | 700.0 | 700.0 | 700.0 | 700.0 | — | 206.0 | 312.0 | 100.0 | 0 |
| 1 | ACCEL_GYRO_PREP | 0 | — | — | — | — | — | — | — | — | — | — |
| 2 | BARO_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 3 | MAG_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 4 | MAG_PREPROCESS | 0 | — | — | — | — | — | — | — | — | — | — |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 0 | — | — | — | — | — | — | — | — | — | — |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 0 | — | — | — | — | — | — | — | — | — | — |
| 9 | STATUS_LED | 0 | — | — | — | — | — | — | — | — | — | — |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 0 | — | — | — | — | — | — | — | — | — | — |
| 15 | EKF_ROLL_PITCH | 0 | — | — | — | — | — | — | — | — | — | — |
| 16 | EKF_YAW | 0 | — | — | — | — | — | — | — | — | — | — |
| 17 | EKF_ALTITUDE | 0 | — | — | — | — | — | — | — | — | — | — |
| 18 | MOTOR | 0 | — | — | — | — | — | — | — | — | — | — |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 480 B >= min 480 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 468 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | PASS | 0 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 2 record(s) |
| iteration counts plausible vs nominal frequency | FAIL | 1 task(s) far off nominal (warning only) |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task
- ⚠️ ACCEL_GYRO_DAQ: implied rate 1428.6 Hz over 0.001 s vs nominal 500 Hz (186% off, 2 iterations)

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
