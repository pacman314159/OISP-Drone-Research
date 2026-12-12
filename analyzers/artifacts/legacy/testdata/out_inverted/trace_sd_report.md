# FC_v01 PSRAM SD Trace Report — `TRACE_TEST_INVERTED.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST_INVERTED.BIN`
- **Generated**: 2026-12-12 15:30:21
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**FAIL (C9)**

Violations (each one makes the capture unusable as a zero-loss reference):

- ❌ INVERTED: 1 record(s) have end_us < start_us (first at index 10, -5 µs) — clock or write-path fault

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
| Total records | 4,010 |
| Dropped records | 0 |
| Stop reason | 1 — manual stop |
| Captured duration | 10.043 s |
| Average record rate | 399.3 rec/s |
| File size | 48,576 B (47.4 KiB) |
| Minimum legal size | 48,576 B (64 + 19*20 + 4,010*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 1.2 % of the PSRAM ring |
| Card throughput | 4.7 KiB/s |
| 32-bit timestamp wraps crossed | 1 |
| File-order inversions (starts) | 134 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 2,000 | 479.58 | 2085.2 | 2001.0 | 5728.1 | 12000.0 | 590.6 | 180.3 | 1500.0 | 99.2 | 3 |
| 1 | ACCEL_GYRO_PREP | 0 | — | — | — | — | — | — | — | — | — | — |
| 2 | BARO_DAQ | 500 | 49.75 | 20100.7 | 20012.0 | 20886.8 | 40000.0 | 1037.0 | 906.1 | 3200.0 | 99.0 | 0 |
| 3 | MAG_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 4 | MAG_PREPROCESS | 0 | — | — | — | — | — | — | — | — | — | — |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 0 | — | — | — | — | — | — | — | — | — | — |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 0 | — | — | — | — | — | — | — | — | — | — |
| 9 | STATUS_LED | 10 | 1.01 | 993054.3 | 985490.0 | 1044886.2 | 1045938.0 | 38005.3 | 49.4 | 92.0 | 100.0 | 0 |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 0 | — | — | — | — | — | — | — | — | — | — |
| 15 | EKF_ROLL_PITCH | 0 | — | — | — | — | — | — | — | — | — | — |
| 16 | EKF_YAW | 1,000 | 99.50 | 10050.2 | 10011.0 | 11181.6 | 21000.0 | 530.6 | 262.7 | 1800.0 | 91.0 | 5 |
| 17 | EKF_ALTITUDE | 0 | — | — | — | — | — | — | — | — | — | — |
| 18 | MOTOR | 500 | 249.13 | 4013.9 | 4006.0 | 4529.7 | 6000.0 | 132.2 | 95.8 | 420.0 | 96.4 | 2 |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 48576 B >= min 48576 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 48564 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | PASS | 0 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | FAIL | 1 inverted record(s) first at index 10 (-5 µs) |
| at least one record present | PASS | 4010 record(s) |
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
