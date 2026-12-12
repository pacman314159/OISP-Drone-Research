# FC_v01 PSRAM SD Trace Report — `TRACE_TEST_BADSIZE.BIN`

- **Source**: `D:\OneDrive_MSFT\Work\Drone_Research\analyzers\tools\..\artifacts\legacy\testdata\TRACE_TEST_BADSIZE.BIN`
- **Generated**: 2026-12-12 15:30:21
- **Tool**: `analyzers/parse_trace_sd.py` (one record = one completed task iteration)

## 1. Verdict

**FAIL (C9)**

Violations (each one makes the capture unusable as a zero-loss reference):

- ❌ no self-consistent footer found in 48564 B: expected [header 64 + 19 tasks x 20 + records x 12 + footer 12] with zero padding after the footer. The smallest legal layout is 456 B and this file could hold at most 4009 records. Truncated, or the SD write of the last chunk never completed.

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
| Total records | 0 |
| Dropped records | 0 |
| Stop reason | 0 — duration elapsed |
| Captured duration | nan s |
| Average record rate | — rec/s |
| File size | 48,564 B (47.4 KiB) |
| Minimum legal size | 456 B (64 + 19*20 + 0*12 + 12) |
| Trailing padding ignored | 0 B |
| Ring high-water | — % of the PSRAM ring |
| Card throughput | — KiB/s |
| 32-bit timestamp wraps crossed | 0 |
| File-order inversions (starts) | 0 |

## 4. Per-task statistics

| ID | Task | Iters | Freq (Hz) | Period mean (µs) | median | p99 | max | Jitter σ (µs) | Runtime mean (µs) | WCET (µs) | Core0 (%) | Migrations |
| ---: | :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ACCEL_GYRO_DAQ | 0 | — | — | — | — | — | — | — | — | — | — |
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
| conservation (bytes >= header + tasks + records + footer) | FAIL | file 48564 B / minimum 456 B |

## 6. Warnings

- ⚠️ the record section could not be parsed; no statistics are available

## 7. Definitions (zettel 0007 §5)

- **Period**: `start_us[i] - start_us[i-1]` of the same task, records sorted by start time.
- **Frequency**: `1e6 / mean(period)` — measured, not nominal.
- **Jitter**: sample standard deviation of the period (N-1 denominator).
- **Runtime**: `end_us - start_us` of one full loop iteration; **WCET** is its maximum.
- **p99**: linear-interpolated 99th percentile of the period.
- **Core share**: fraction of iterations whose `start_core` is 0 (or 1).
- **Migration**: `start_core != end_core` on one iteration.
- All durations in µs, all frequencies in Hz.
