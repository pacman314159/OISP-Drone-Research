---
id: "0041"
title: SEGGER SystemView Tracing Scope & Exclusion of Maintenance and Calibration Tasks (Retired)
author: Drone Research Team / Developer
date: 2026-10-27
time: 22:34:00 +07:00
tags: ["#zettelkasten", "#firmware", "#profiling", "#fc_v01", "#sysview", "#openocd", "#freertos", "#wcet", "#calibration", "#retired"]
references:
  - "[[0006-taskCreationConfigEnumsAndTaskArgsPassingDecision]]"
  - "[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]"
  - "[[0025-rotEllipsoidMagCalibSimdAdamEkfUnitSphereStackLifecycle]]"
  - "[[0026-sixPointAccelCalibSimdEllipsoidFitFsmLedArchitecture]]"
  - "[[0040-fsmCalibrationTerminalStateAndRebootBoundaryDecision]]"
  - "[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]"
  - "[[0058-systemViewTeardownPsramSdSoleTimingTransport]]"
---

# Zettel 0041: SEGGER SystemView Tracing Scope & Exclusion of Maintenance and Calibration Tasks (Retired)

> [!CAUTION] Retired 2026-12-12 — superseded, do not implement
> This note is **void**. It was already superseded in practice by the marker-coverage contract of `[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]` §9 (one marker pair per `TaskIDs` entry, calibration workers included), and the transport it excludes tasks *from* has been deleted outright: the sole timing transport is now the PSRAM→SD tracer with `TRACE_START`/`TRACE_END` macros (`[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`). Read §2-§4 as the record of a rule that was tried and reversed — never as policy. The live rule is `0007` §9 Rule 5: coverage is per subsystem, not per flight path, so calibration workers carry their pair like every other task ID.

## 1. Metadata & Scope
- **ID**: `0041`
- **Author**: Drone Research Team / Developer
- **Date**: 2026-10-27
- **Time**: 22:34:00 +07:00
- **Status**: **Retired 2026-12-12** by `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]` (Gate A, explicit supersession). Historical record only.
- **Module Context** *(as of 2026-10-27; every path below is gone)*: Layer 3 Middleware (`src/middleware/sysview_tracing.h/.cpp`), Layer 4 Calibration Tasks (`src/core/sensor/calib_tasks.cpp`), RTOS Timing Analyzers (`analyzers/tools/sysview_report.py`)

---

## 2. Core Architectural Principle: In-Flight Tracing Scope (historical)
SEGGER SystemView trace instrumentation in `FC_v01` was architected for **in-flight real-time CPU profiling, scheduling latency validation, and execution jitter verification**. The same scope statement now applies to the SD tracer.

The SystemView tracing infrastructure exists specifically to verify:
1. **500 Hz IMU Real-Time Deadline Compliance**: Ensuring `accel_gyro_daq_task` and `sensor_preprocess_task` execute within their strict 2,000 $\mu\text{s}$ period with sub-microsecond jitter.
2. **Cascaded Control & Estimation Latency**: Profiling `ekf_roll_pitch_task`, `ekf_yaw_task`, `ekf_altitude_task`, and motor output mixing to verify total algorithmic delay from gyro sample to PWM output.
3. **Core Affinity & Priority Preemption Determinism**: Verifying Core 0 vs. Core 1 load balancing and non-blocking inter-task communication over lock-free static ring buffers.

---

## 3. Rationale for Excluding Calibration Tasks

Interactive setup and sensor calibration routines (`task_calib_gyro`, `task_calib_baro`, `task_calib_accel`, `task_calib_mag`) were previously instrumented with `SYSVIEW_START` and `SYSVIEW_END` markers. This practice is formally prohibited due to three architectural issues:

### 3.1 Severe Trace Metric Distortion
Calibration tasks are inherently non-flight, asynchronous setup operations. For instance:
- `task_calib_accel` waits interactively for the pilot to position the drone across 6 physical orientations, holding stationary for 2.0 seconds per orientation.
- `task_calib_mag` waits for manual tumble rotations and user button clicks.
- Initial settling delays (`vTaskDelay(CALIB_SETTLING_DELAY_MS)`) hold tasks for up to 1,500 ms.

Instrumenting these phases with SystemView markers introduces synthetic Worst-Case Execution Times (WCET) on the order of hundreds of milliseconds or seconds, completely corrupting RTOS automated timing analysis and jitter metrics.

### 3.2 JTAG Apptrace Buffer Saturation (historical)
SystemView events are streamed over the on-chip USB-JTAG interface (`esp-builtin`) via a finite circular memory buffer configured with `CONFIG_SYSVIEW_BUF_WAIT_TMO=0`. Emitting high-volume SystemView markers during multi-epoch numerical solvers (such as the SIMD Adam ellipsoid fit running hundreds of iterations) floods the JTAG buffer with non-operational trace packets, risking buffer overflow drops when transitioning into operational states.

### 3.3 Separation of Concerns (Bench Setup vs. In-Flight Execution)
SystemView profiling is an engineering tool for verifying hard real-time flight deadlines under full operational task load. Bench setup, sensor offset calibration, and flash persistence occur strictly on the ground prior to arming (`STATE_CALIB`). Instrumenting maintenance routines violates the principle that SystemView markers should reflect repeatable periodic flight loops.

---

## 4. Architectural Rules & Implementation Policy (retired — reversed by `0058`)

> [!CAUTION] These rules are void. Rule 1 in particular is the **opposite** of the live contract: every `TaskIDs` entry, calibration workers included, must carry one `TRACE_START`/`TRACE_END` pair plus a name row in `k_trace_task_names[]` (`0007` §9 Rule 1/5, `0058` §4.3). The list below is kept only to explain why some `calib_tasks.cpp` markers were missing between 2026-10-27 and 2026-11-20.

1. **Zero SystemView Instrumentation in `src/core/sensor/calib_tasks.cpp`**: All calibration tasks were to omit `SYSVIEW_START` and `SYSVIEW_END` macros. *(void)*
2. **Permitted SystemView Targets**: Only continuous, periodic operational tasks executing in `STATE_PREFLIGHT`, `STATE_READY`, `STATE_TAKEOFF`, and `STATE_FLIGHT` were allowed to contain SystemView markers (`SYSVIEW_START` / `SYSVIEW_END`). *(void)*
   - `TASK_ACCEL_GYRO_DAQ_ID` (500 Hz)
   - `TASK_SENSOR_PREPROCESS_ID` (500 Hz)
   - `TASK_MAG_DAQ_ID` (75 Hz)
   - `TASK_BARO_DAQ_ID` (50 Hz)
   - `TASK_POWER_DAQ_ID` (10 Hz)
   - `TASK_EKF_ATTITUDE_ID` (100 Hz)
   - `TASK_EKF_YAW_ID` (100 Hz)
   - `TASK_EKF_ALTITUDE_ID` (100 Hz)
   - `TASK_MOTOR_ID` (500 Hz)
   - `TASK_SD_LOGGER_ID` (100 Hz)
   - `TASK_BLE_TELEM_ID` (20 Hz)
   - `TASK_RC_RECEIVER_ID` (50 Hz)
   - `TASK_FSM_ID` (100 Hz)

---

## 5. Cross-References & Traceability
- [[0058-systemViewTeardownPsramSdSoleTimingTransport]]: **retires this note in full** (Gate A). The SystemView transport and its calibrator exclusion are both gone; the SD tracer's coverage rule (§4.3 there) puts calibration workers back in the task table with a compile-time assert behind them.
- [[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]: its §9 Rule 5 (coverage is per subsystem, not per flight path) is the rule that replaced this exclusion; §9 Rule 1 now names `k_trace_task_names[]` in `middleware/trace_sd.cpp` as the enforcement point.
- [[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]: this exclusion was already superseded in practice by `0007` §9 (one pair per `TaskIDs` entry, calibration workers included). It did not affect the 2026-11-22 capture: calibration workers are dormant outside `CALIB`, so they never appear in a `PREFLIGHT`/`READY` trace window.

