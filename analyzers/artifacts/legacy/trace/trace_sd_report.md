# FC_v01 PSRAM SD Trace Report — `TRC_0008.BIN`

- **Source**: `F:\TRC_0008.BIN`
- **Generated**: 2026-11-25 12:28:43
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**PASS** — clean capture

All C9 checks hold: the footer is at its declared offset, no record was dropped, 47,216 records with `end_us >= start_us` (0 B of preallocation padding ignored).

## 2. Capture header

| Field | Value |
| :--- | :--- |
| Magic | `FCTR` |
| Format version | 1 |
| Record size | 12 B |
| Task table entries | 19 |
| Declared duration | 20000 ms |
| Ring size | 4,194,304 B (4.0 MiB) |
| Base time at arm (`start_us`) | 3,240,326 µs |
| Reserved words non-zero | 0 |

## 3. Global statistics

| Metric | Value |
| :--- | :--- |
| Total records | 47,216 |
| Dropped records | 0 |
| Stop reason | 0 — duration elapsed |
| Captured duration | 20.010 s |
| Average record rate | 2359.6 rec/s |
| File size | 567,048 B (553.8 KiB) |
| Minimum legal size | 567,048 B (64 + 19*20 + 47,216*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 13.5 % of the PSRAM ring |
| Card throughput | 27.7 KiB/s |
| 32-bit timestamp wraps crossed | 0 |
| File-order inversions (starts) | 7,342 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 10,005 | 500.01 | 2000.0 | 2000.0 | 2377.0 | 2461.0 | 163.9 | 1045.3 | 2177.0 | 0.0 | 0 |
| 1 | ACCEL_GYRO_PREP | 10,006 | 499.99 | 2000.0 | 1998.0 | 2292.0 | 2538.0 | 113.1 | 39.4 | 733.0 | 100.0 | 0 |
| 2 | BARO_DAQ | 1,001 | 50.00 | 20000.0 | 20000.0 | 20132.1 | 20290.0 | 39.7 | 1011.4 | 2776.0 | 100.0 | 0 |
| 3 | MAG_DAQ | 2,001 | 100.00 | 9999.9 | 9985.0 | 10317.0 | 10409.0 | 199.2 | 1918.3 | 2987.0 | 100.0 | 0 |
| 4 | MAG_PREPROCESS | 2,001 | 100.00 | 9999.9 | 10007.0 | 10256.0 | 10490.0 | 163.5 | 48.7 | 510.0 | 100.0 | 0 |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 199 | 10.00 | 99953.4 | 100001.0 | 100117.1 | 114879.0 | 1636.9 | 5964.5 | 114837.0 | 100.0 | 0 |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 2,001 | 100.00 | 10000.0 | 10001.5 | 10129.0 | 10182.0 | 104.1 | 31.4 | 774.0 | 100.0 | 0 |
| 9 | STATUS_LED | 0 | — | — | — | — | — | — | — | — | — | — |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 1,001 | 50.00 | 20000.0 | 20000.0 | 20003.0 | 20245.0 | 12.2 | 5579.1 | 5818.0 | 100.0 | 915 |
| 15 | EKF_ROLL_PITCH | 10,006 | 500.00 | 2000.0 | 1999.0 | 2244.0 | 2313.0 | 115.3 | 369.7 | 764.0 | 100.0 | 0 |
| 16 | EKF_YAW | 1,991 | 99.50 | 10050.3 | 10007.0 | 10273.0 | 19948.0 | 703.0 | 227.4 | 463.0 | 100.0 | 0 |
| 17 | EKF_ALTITUDE | 2,001 | 100.00 | 9999.9 | 9991.0 | 10337.0 | 10608.0 | 208.0 | 134.8 | 579.0 | 100.0 | 0 |
| 18 | MOTOR | 5,003 | 250.00 | 4000.0 | 4007.0 | 4038.0 | 4140.0 | 25.8 | 21.2 | 157.0 | 99.8 | 0 |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 567048 B >= min 567048 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 567036 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | PASS | 0 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 47216 record(s) |
| iteration counts plausible vs nominal frequency | FAIL | 1 task(s) far off nominal (warning only) |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [5, 7, 9, 10, 11, 12, 13] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task
- ⚠️ SD_LOGGER: implied rate 10.0 Hz over 19.791 s vs nominal 100 Hz (90% off, 199 iterations)

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
