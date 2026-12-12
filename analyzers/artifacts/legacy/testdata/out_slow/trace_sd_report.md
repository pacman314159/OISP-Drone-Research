# FC_v01 PSRAM SD Trace Report — `TRACE_TEST_SLOW.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST_SLOW.BIN`
- **Generated**: 2026-12-12 15:30:17
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**PASS** — clean capture

All C9 checks hold: the footer is at its declared offset, no record was dropped, 4,010 records with `end_us >= start_us` (0 B of preallocation padding ignored).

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
| Captured duration | 19.928 s |
| Average record rate | 201.2 rec/s |
| File size | 48,576 B (47.4 KiB) |
| Minimum legal size | 48,576 B (64 + 19*20 + 4,010*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 1.2 % of the PSRAM ring |
| Card throughput | 2.4 KiB/s |
| 32-bit timestamp wraps crossed | 1 |
| File-order inversions (starts) | 115 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 2,000 | 479.10 | 2087.2 | 2000.0 | 5776.1 | 12000.0 | 602.1 | 181.7 | 1500.0 | 99.0 | 3 |
| 1 | ACCEL_GYRO_PREP | 0 | — | — | — | — | — | — | — | — | — | — |
| 2 | BARO_DAQ | 500 | 49.80 | 20080.9 | 20018.0 | 20764.5 | 40000.0 | 1049.1 | 906.5 | 3200.0 | 99.4 | 0 |
| 3 | MAG_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
| 4 | MAG_PREPROCESS | 0 | — | — | — | — | — | — | — | — | — | — |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 0 | — | — | — | — | — | — | — | — | — | — |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 0 | — | — | — | — | — | — | — | — | — | — |
| 9 | STATUS_LED | 10 | 1.00 | 999608.7 | 1003784.0 | 1041551.8 | 1042392.0 | 31250.3 | 49.5 | 92.0 | 100.0 | 0 |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 0 | — | — | — | — | — | — | — | — | — | — |
| 15 | EKF_ROLL_PITCH | 0 | — | — | — | — | — | — | — | — | — | — |
| 16 | EKF_YAW | 1,000 | 50.14 | 19945.0 | 20014.0 | 20694.0 | 21127.0 | 700.0 | 262.2 | 1800.0 | 89.0 | 5 |
| 17 | EKF_ALTITUDE | 0 | — | — | — | — | — | — | — | — | — | — |
| 18 | MOTOR | 500 | 249.24 | 4012.2 | 4001.0 | 4557.6 | 6000.0 | 129.7 | 95.8 | 420.0 | 96.0 | 2 |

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
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 4010 record(s) |
| iteration counts plausible vs nominal frequency | FAIL | 1 task(s) far off nominal (warning only) |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [1, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 17] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task
- ⚠️ EKF_YAW: implied rate 50.1 Hz over 19.925 s vs nominal 100 Hz (50% off, 1000 iterations)

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
