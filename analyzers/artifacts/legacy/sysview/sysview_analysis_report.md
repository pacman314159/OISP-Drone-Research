# SEGGER SystemView Session Analysis Report

- **Source File**: `snap_core0.csv`
- **Trace Duration**: 0.0113 s (11.29 ms)
- **Total Events**: 262

## 1. Task Full Loop Timing Statistics

| Task | Priority | Loops | Freq (Hz) | Period (µs) | Jitter (µs) | Avg Iteration (µs) | WCET (µs) | CPU Load (%) | Free Stack (Bytes) |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| EKF_ROLL_PITCH | 3 | 6 | 659.8 | 1515.6 | 581.9 | 435.7 | 505.0 | 23.15% | 5836 |
| ACCEL_GYRO_PREP | 3 | 6 | 620.9 | 1610.6 | 524.5 | 72.3 | 91.0 | 4.48% | 1576 |
| MOTOR | 4 | 3 | 348.9 | 2866.5 | 1116.5 | 72.0 | 78.0 | 1.91% | 3204 |
| EKF_ALTITUDE | 2 | 1 | 0.0 | 0.0 | 0.0 | 186.0 | 186.0 | 1.65% | 2924 |
| btController | 23 | 1 | 0.0 | 0.0 | 0.0 | 153.0 | 153.0 | 1.36% | 1852 |
| MAG_DAQ | 2 | 1 | 0.0 | 0.0 | 0.0 | 112.0 | 112.0 | 0.99% | 2468 |
| MAG_PREPROCESS | 2 | 1 | 0.0 | 0.0 | 0.0 | 69.0 | 69.0 | 0.61% | 3092 |

## 2. Hardware Interrupts (ISRs)

| ISR Name | Invocations | Min (µs) | Avg (µs) | Max (µs) | CPU Load (%) |
| :--- | :--- | :--- | :--- | :--- | :--- |

## 3. Custom Instrumentation Markers

| Marker | Context | Passes | Min (µs) | Avg (µs) | Max (µs) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Stop Marker 0x00000013 | MOTOR | 3 | 27.0 | 30.7 | 35.0 |
| Stop Marker 0x00000002 | ACCEL_GYRO_PREP | 6 | 29.0 | 100.7 | 414.0 |
| Stop Marker 0x00000010 | EKF_ROLL_PITCH | 6 | 308.0 | 381.7 | 445.0 |
| Stop Marker 0x00000004 | MAG_DAQ | 1 | 0.0 | 0.0 | 0.0 |
| Stop Marker 0x00000005 | MAG_PREPROCESS | 1 | 27.0 | 27.0 | 27.0 |
| Stop Marker 0x00000012 | EKF_ALTITUDE | 1 | 139.0 | 139.0 | 139.0 |
