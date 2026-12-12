# FC_v01 PSRAM SD Trace Report — `TRC_0007.BIN`

- **Source**: `F:\TRC_0007.BIN`
- **Generated**: 2026-11-25 12:28:56
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**PASS** — clean capture

All C9 checks hold: the footer is at its declared offset, no record was dropped, 47,218 records with `end_us >= start_us` (0 B of preallocation padding ignored).

## 2. Capture header

| Field | Value |
| :--- | :--- |
| Magic | `FCTR` |
| Format version | 1 |
| Record size | 12 B |
| Task table entries | 19 |
| Declared duration | 20000 ms |
| Ring size | 4,194,304 B (4.0 MiB) |
| Base time at arm (`start_us`) | 3,236,327 µs |
| Reserved words non-zero | 0 |

## 3. Global statistics

| Metric | Value |
| :--- | :--- |
| Total records | 47,218 |
| Dropped records | 0 |
| Stop reason | 0 — duration elapsed |
| Captured duration | 20.010 s |
| Average record rate | 2359.7 rec/s |
| File size | 567,072 B (553.8 KiB) |
| Minimum legal size | 567,072 B (64 + 19*20 + 47,218*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | 13.5 % of the PSRAM ring |
| Card throughput | 27.7 KiB/s |
| 32-bit timestamp wraps crossed | 0 |
| File-order inversions (starts) | 7,880 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 10,005 | 500.01 | 2000.0 | 2000.0 | 2371.0 | 2464.0 | 149.5 | 1017.8 | 2136.0 | 0.0 | 0 |
| 1 | ACCEL_GYRO_PREP | 10,006 | 500.00 | 2000.0 | 1997.0 | 2277.0 | 2839.0 | 110.2 | 36.7 | 732.0 | 100.0 | 0 |
| 2 | BARO_DAQ | 1,001 | 50.00 | 20000.0 | 20000.0 | 20139.0 | 20201.0 | 44.3 | 1314.0 | 2666.0 | 100.0 | 0 |
| 3 | MAG_DAQ | 2,001 | 100.00 | 9999.9 | 9998.5 | 10253.0 | 10421.0 | 175.3 | 1991.2 | 2987.0 | 100.0 | 0 |
| 4 | MAG_PREPROCESS | 2,001 | 100.00 | 10000.0 | 10044.0 | 10311.0 | 10380.0 | 172.0 | 35.3 | 245.0 | 100.0 | 0 |
| 5 | BLE_TELEM | 0 | — | — | — | — | — | — | — | — | — | — |
| 6 | SD_LOGGER | 199 | 10.00 | 99963.6 | 100001.0 | 114870.5 | 120023.0 | 4599.7 | 9215.9 | 119987.0 | 100.0 | 0 |
| 7 | BLE_OTA | 0 | — | — | — | — | — | — | — | — | — | — |
| 8 | FSM_MAIN | 2,001 | 100.00 | 10000.0 | 10001.5 | 10117.0 | 10227.0 | 97.0 | 29.8 | 683.0 | 100.0 | 0 |
| 9 | STATUS_LED | 0 | — | — | — | — | — | — | — | — | — | — |
| 10 | CALIB_GYRO | 0 | — | — | — | — | — | — | — | — | — | — |
| 11 | CALIB_ACCEL | 0 | — | — | — | — | — | — | — | — | — | — |
| 12 | CALIB_MAG | 0 | — | — | — | — | — | — | — | — | — | — |
| 13 | CALIB_BARO | 0 | — | — | — | — | — | — | — | — | — | — |
| 14 | RC_RECEIVER | 1,001 | 50.00 | 20000.0 | 20000.0 | 20045.0 | 20252.0 | 20.7 | 5590.0 | 5757.0 | 100.0 | 697 |
| 15 | EKF_ROLL_PITCH | 10,006 | 500.00 | 2000.0 | 1998.0 | 2237.0 | 2309.0 | 107.7 | 374.5 | 679.0 | 100.0 | 0 |
| 16 | EKF_YAW | 1,993 | 99.60 | 10040.2 | 10041.5 | 10336.5 | 20008.0 | 655.4 | 198.9 | 446.0 | 100.0 | 0 |
| 17 | EKF_ALTITUDE | 2,001 | 100.00 | 10000.0 | 10000.0 | 10330.0 | 10620.0 | 67.8 | 105.0 | 241.0 | 0.0 | 0 |
| 18 | MOTOR | 5,003 | 250.00 | 4000.0 | 4008.0 | 4034.0 | 4152.0 | 26.1 | 20.0 | 60.0 | 100.0 | 0 |

Empty rows are tasks in the table that produced no record (on-demand tasks such as
calibration or OTA are expected to be empty outside their trigger window).

## 5. Validation detail

| Check | Result | Detail |
| :--- | :---: | :--- |
| magic == 'FCTR' | PASS | FCTR |
| version == 1 | PASS | 1 |
| record_size == 12 | PASS | 12 B |
| conservation (bytes >= header + tasks + records + footer) | PASS | file 567072 B >= min 567072 B |
| footer sits at 64 + task_count*20 + records*12 | PASS | offset 567060 B |
| trailing preallocation padding is zero | PASS | 0 B ignored |
| dropped == 0 | PASS | 0 record(s) lost |
| task_id in range | PASS | 0 bad record(s) |
| end_us >= start_us for every record | PASS | 0 inverted record(s) |
| at least one record present | PASS | 47218 record(s) |
| iteration counts plausible vs nominal frequency | FAIL | 1 task(s) far off nominal (warning only) |

## 6. Warnings

- ⚠️ no iterations captured for task id(s) [5, 7, 9, 10, 11, 12, 13] — normal for on-demand tasks (calibration, OTA) but suspicious for a periodic flight task
- ⚠️ SD_LOGGER: implied rate 10.0 Hz over 19.793 s vs nominal 100 Hz (90% off, 199 iterations)

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
