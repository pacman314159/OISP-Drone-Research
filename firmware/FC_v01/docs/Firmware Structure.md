---
title: FC_v01 Firmware Architecture & Structure Specification
author: Drone Research Team / Developer
date: 2026-09-18
version: 1.0.0
status: Approved & Enforced
references:
  - "[[0000-firmwareStructureLayerDecision]]"
  - "[[0001-taskConfigMiddlewareIsrDecision]]"
  - "[[0002-taskEnumsAndHalAbstractionDecision]]"
  - "[[0003-simdHalArchitectureAndLayeringRule]]"
  - "[[0004-simdMultiTypeSupportAndBuildIntegration]]"
  - "[[0032-dualCoreEkfStateEstimationAttitudeRingBufferArchitecture]]"
  - "[[0037-threeStateVerticalVelocityAltitudeEkfAndBaroAccelFusionArchitecture]]"
  - "[[0040-fsmCalibrationTerminalStateAndRebootBoundaryDecision]]"
  - "[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]"
  - "[[0042-layer5ExclusiveTaskSuspensionAuthorityAndOtaDecoupling]]"
  - "[[0043-layer2DriverDecouplingFromLayer4MathAndDirectSimdScaling]]"
  - "[[0044-systemPhysicalParametersAndMassBudget]]"
  - "[[0045-rcReceiverCommandBlackboxSdCardLoggingArchitecture]]"
  - "[[0046-fsmDirectEventReportingAndControlledLayerInversionException]]"
  - "[[0047-layer1RmtPpmSyncGapBleedAndPulseRxDecoupling]]"
  - "[[0048-halSpiInterfaceSegregationAndSdCardDriverDecoupling]]"
  - "[[0049-firmwareRefactoringAuditSessionSummaryAndVerification]]"
  - "[[0050-pureOnDemandBleOtaMigrationAndBootWindowRetirement]]"
  - "[[0051-gpsGnssModuleSelectionAndAntennaPhysics]]"
  - "[[0052-ina226RemovalMatekPdbAndFiveGatePreflightPipeline]]"
  - "[[0053-layer3IpcAccessorSplitTaskRegistrySerializationAndHalOtaBoundary]]"
  - "[[0054-baselineCommitWorktreeRetirementAndOnedriveGitHazard]]"
  - "[[0055-esp32OnlyTargetStrategyAndStm32PortRetirement]]"
  - "[[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]"
  - "[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]"
  - "[[0058-systemViewTeardownPsramSdSoleTimingTransport]]"
  - "[[0059-asyncI2cImuBurstPsramSdBenchPhase]]"
  - "[[0060-remoteBuildLabServer]]"
---

# FC_v01 Firmware Architecture & Structure Specification

## 1. Executive Summary & Architectural Philosophy

The `FC_v01` flight controller firmware is designed for hard real-time, deterministic quadrotor flight control. Built on FreeRTOS and optimized for target microcontrollers (such as the Espressif ESP32-S3), the system guarantees predictable loop execution, strict OSAL/middleware isolation, target-agnostic physical hardware abstraction, and hardware-accelerated SIMD math computation.

### Core Architectural Principles
1. **Strict 500 Hz IMU Flight Loop Rate**: Primary sensor Data Acquisition (DAQ), sensor preprocessing, and the roll/pitch attitude estimator run at deterministic intervals (2.0 ms execution budget); the motor output loop runs at 250 Hz. **The control law (cascaded PID / INDI) and the motor mixer are not implemented yet** — `src/core/control/` is a reserved stub, see the Layer 4 listing under §2.
2. **Zero Dynamic Memory Allocation During Flight**: All RTOS tasks, ring buffers, queues, semaphores, and math structures are allocated statically during initialization. Zero `malloc()`, `free()`, `new`, or `delete` calls are permitted inside the flight execution loop.
3. **Strict Downward Dependency Hierarchy**: Higher application and flight core layers may consume lower layer abstractions, but lower layers (drivers, middleware, HAL) must never import or depend on higher layers.
4. **Target Hardware Isolation**: Driver, middleware, and core math modules across Layers 2 through 5 are entirely target-agnostic and consume standard HAL interfaces (`HAL_I2C`, `hal_simd`). Target-specific SDK headers and target primitives belong to Layer 1 (`src/platforms/targets/`); what Layers 2 through 5 must never do is expose a target-specific type in a public header or function signature. This replaces the former blanket header-import ban, retired 2026-11-18 (Gate A, see §1 preamble and `.agents/AGENTS.md` §0).

**Rule precedence.** This document is normative except where a non-superseded Zettel narrows it under the gates defined in `.agents/AGENTS.md` §0 Rule Precedence: Gate A (explicit supersession), Gate B (physical impossibility), Gate C (registered exception). Any amendment made under a gate MUST name the gate it used. Where no gate applies, the code conforms to this document.

---

## 2. 5-Layer Firmware Architecture & Directory Layout

The codebase is organized into **5 decoupled structural layers**:

```
+-------------------------------------------------------------+
| Layer 5: Application Layer (`src/app/`, `src/main.cpp`)     |
+-------------------------------------------------------------+
| Layer 4: Flight Core & Algorithms                           |
|          (`src/core/sensor/`, `src/core/control/`,          |
|           `src/core/actuator/`, `src/core/math/`,           |
|           `src/core/safety/`, `src/core/telemetry/`,        |
|           `src/core/blackbox/`, `src/core/interface/`)      |
+-------------------------------------------------------------+
| Layer 3: Middleware & Inter-Task IPC Layer                  |
|          (`src/middleware/`)                                |
+-------------------------------------------------------------+
| Layer 2: Sensor & Peripheral Drivers Layer                  |
|          (`src/drivers/imu/`, `src/drivers/baro/`,          |
|           `src/drivers/rc_rx/`, `src/drivers/led/`,         |
|           `src/drivers/storage/`,                           |
|           `src/drivers/telemetry/`, `src/drivers/motor/`)   |
+-------------------------------------------------------------+
| Layer 1: Platform HAL & Hardware Target Drivers             |
|          (`src/platforms/hal/`,                             |
|           `src/platforms/targets/espressif/`)               |
+-------------------------------------------------------------+
```

### Layer Specifications & Directory Mapping

#### Layer 5: Application Layer
- **Directory**: [`src/app/`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/app), [`src/main.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/main.cpp)
- **Role**: Entry point (`app_main()` / `setup()` & `loop()`) and high-level Finite State Machine (FSM) control (`app.cpp`, `fsm.cpp`). Triggers system initialization, IPC handle creation, and FreeRTOS task spawning.

#### Layer 4: Flight Core & Algorithms Layer
- **Directory**: [`src/core/`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core)
  - `src/core/sensor/`: Unified sensor Data Acquisition (DAQ) sampling loops, sensor preprocessing loops (calibration application and noise filtering), and sensor calibration routines ([`daq_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/sensor/daq_tasks.cpp), [`sensor_preprocess_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/sensor/sensor_preprocess_tasks.cpp), [`calib.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/sensor/calib.cpp), [`calib_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/sensor/calib_tasks.cpp)).
  - `src/core/control/`: **Reserved — no controller is implemented.** Planned home of the cascaded PID rate/attitude controllers and the motor mixer; [`control_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/control/control_tasks.cpp) currently contains only a reservation comment, and the mixer in `src/core/actuator/motor_tasks.cpp` is a commented-out design sketch.
  - `src/core/math/`: 1st-order discrete low-pass filter algorithms ([`lpf.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/lpf.h)), 3D ellipsoid fitting ([`ellipsoid_fit.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/ellipsoid_fit.h)), and state estimators (AttitudeEKFEngine & AltitudeEKFEngine in [`estimators.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/estimators.h) and [`estimator_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/estimator_tasks.cpp)). The vector/matrix engine itself is defined in Layer 1 ([`hal_matrix.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/hal/hal_matrix.h)) and re-exported here by the [`matrix.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/matrix.h) facade — see §5.
  - `src/core/actuator/`: Motor/ESC output task runner and the (currently commented-out) mixer ([`motor_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/actuator/motor_tasks.cpp), [`motor_tasks.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/actuator/motor_tasks.h)).
  - `src/core/safety/`: Pre-flight gate evaluation and safety-status aggregation ([`preflight_checks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/safety/preflight_checks.cpp), [`safety_types.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/safety/safety_types.h)).
  - `src/core/telemetry/`: Telemetry streaming protocols and wireless OTA update management ([`ble_telem_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/telemetry/ble_telem_tasks.cpp), [`ble_ota_tasks.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/telemetry/ble_ota_tasks.cpp)).
  - `src/core/blackbox/`: High-frequency flight data storage and SD card snapshot logger ([`sd_logger_task.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/blackbox/sd_logger_task.cpp), [`sd_logger_task.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/blackbox/sd_logger_task.h)); also hosts the timing-trace SD pump ([`trace_sd_task.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/blackbox/trace_sd_task.cpp), priority 1, bench capture only — see §3).
  - `src/core/interface/`: Human-machine and status indication — the status-LED pattern worker (`interface_tasks.cpp`, 100 Hz pattern service fed by `led_cmd_queue`) and user-button debounce/ISR wiring.

#### Layer 3: Middleware & Centralized Inter-Task IPC Layer
- **Directory**: [`src/middleware/`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware)
  - Centralizes all inter-task communication primitives, hardware ISR routing, and lock-free thread-safe queues ([`ipc.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.h), [`ipc.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.cpp)).
  - Contains thread-safe lock-free static ring buffers ([`ring_buffer.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ring_buffer.h)) and critical section macros ([`critical_section.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/critical_section.h)).
  - Hosts the sole timing-trace transport: the `TRACE_START`/`TRACE_END` hook header ([`trace_hooks.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/trace_hooks.h)) and the PSRAM ring behind it ([`trace_sd.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/trace_sd.h), [`trace_sd.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/trace_sd.cpp)) — see §3 and `[0058]`. There is no JTAG/SystemView transport.
  - Owns the IMU burst completion bridge (`middleware/imu_burst_bridge.*`): the `on_trans_done` callback that latches the MPU6050 burst result and notifies `ACCEL_GYRO_DAQ` lives in this layer, never in Layer 2 or Layer 4 (§4, `[0059]`). The IDF path (`HAL_I2C_IDF`) is the shipped transport in `fc-v01`; the `Wire` branch remains available behind `ENABLE_IMU_ASYNC_BURST 0`.

#### Layer 2: Sensor & Peripheral Drivers Layer
- **Directory**: [`src/drivers/`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers)
  - Sensor-specific drivers: IMU ([`mpu6050`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/imu/mpu6050.h), [`hmc5883l`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/imu/hmc5883l.h)), Barometer ([`bmp180`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/baro/bmp180.h); BMP280 and MS5611 are planned, not implemented), RC RX ([`rc_rx`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/rc_rx)).
  - Actuator and storage drivers: LED output ([`ws2812`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/led/ws2812.h)), motor driver ([`motor_driver`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/motor/motor_driver.h)), MicroSD/FATFS ([`sd_card_driver`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/storage/sd_card_driver.h)) and flash persistence ([`flash_storage_driver`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/storage/flash_storage_driver.h)).
  - Telemetry transport: BLE/NimBLE GATT transport and OTA packet encoding ([`ble_driver`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/telemetry/ble_driver.h), [`ble_packet.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/telemetry/ble_packet.h), [`ble_ota_packet.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/telemetry/ble_ota_packet.h)).
  - Hardware peripheral drivers are strictly stateless/class-based drivers; FreeRTOS task creation is forbidden inside Layer 2.

#### Layer 1: Platform HAL & Hardware Target Drivers Layer
- **Directory**: [`src/platforms/`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms)
  - `src/platforms/hal/`: Target-agnostic C++ pure abstract interfaces ([`hal_i2c.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/hal/hal_i2c.h), [`hal_i2c_idf.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/hal/hal_i2c_idf.h), [`hal_simd.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/hal/hal_simd.h)).
  - `src/platforms/targets/espressif/`: Physical ESP32-S3 implementations (I2C driver, RMT transmitter/receiver, ESP-DSP vector SIMD routines, OTA partition access). **This is the only maintained target** — the firmware is ESP32-S3-only by the 2026-11-21 development-strategy decision in `[0055]`; no STM32 port exists, is scaffolded, or is planned. Adding another target is a future project that starts by creating `src/platforms/targets/<target>/`, not by reserving a directory now.

---

## 3. Centralized Task Management & Scheduling Rules

To eliminate scheduler fragmentation and priority inversion, all FreeRTOS task configurations are managed centrally in [`include/config.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/include/config.h).

### Structured Task Parameter Enums
Hardcoding magic numbers for priorities, stack sizes, or frequencies is strictly prohibited. Task identity, core pinning, priorities, frequencies, and stack sizes are each declared as their own enum group in `include/config.h`: `TaskIDs`, `TaskCores`, `TaskPriorities`, `TaskFrequenciesHz`, `TaskSizesBytes`.

```cpp
// include/config.h - verbatim excerpt (one named constant per task)
enum TaskPriorities : UBaseType_t {
  TASK_MOTOR_PRIORITY                 = 4, // Realtime motor output loop (250 Hz)
  TASK_ACCEL_GYRO_DAQ_PRIORITY        = 3, // Realtime IMU DAQ loop (500 Hz)
  TASK_EKF_ROLL_PITCH_PRIORITY        = 3, // Realtime attitude estimator (500 Hz)
  TASK_FSM_PRIORITY                   = 3, // High-medium FSM coordination (100 Hz)
  TASK_BARO_DAQ_PRIORITY              = 2, // Medium sensor DAQ
  TASK_MAG_DAQ_PRIORITY               = 2, // Medium sensor DAQ
  TASK_BLE_TELEM_PRIORITY             = 1, // Low telemetry dispatcher
  TASK_SD_LOGGER_PRIORITY             = 1  // Low blackbox logger
  // ... one named constant per task; the full list is in include/config.h
};

enum TaskFrequenciesHz : uint32_t {
  TASK_ACCEL_GYRO_DAQ_FREQ_HZ        = 500,
  TASK_MOTOR_FREQ_HZ                 = 250,
  TASK_MAG_DAQ_FREQ_HZ               = 100,
  TASK_BARO_DAQ_FREQ_HZ              = 50
  // ... one named constant per task
};
```

Priority values span **4 logical levels** — `1` LOW, `2` MEDIUM, `3` HIGH, `4` REALTIME — but there is **no** `TASK_PRIORITY_LOW/MED/HIGH/REALTIME` enum: each task carries its own named constant whose value is the level ([Note 0002]). The magnetometer DAQ frequency is **100 Hz**, not 75 Hz.

### Deterministic Periodic Delay Policy
All periodic sensor tasks and control loops MUST use `vTaskDelayUntil(&last_wake_time, period_ticks)` rather than standard `vTaskDelay()`. This ensures zero execution phase drift across iterations.

### Timing Instrumentation & Trace Transport (`TRACE_START` / `TRACE_END`)
All per-task timing evidence is produced by **one** transport. Task code opens `TRACE_START(<TASK>_ID)` at the top of its loop body and closes `TRACE_END(<TASK>_ID)` after it; [`trace_hooks.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/trace_hooks.h) forwards those macros to `trace_sd_start/end` ([`trace_sd.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/trace_sd.cpp)) when `ENABLE_SD_TRACE = 1`, and makes them inline no-ops otherwise ([`include/config.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/include/config.h)).

- **Full-loop iteration boundary**: a marker wraps the *complete* iteration — internal I2C/SPI yields and preemptions included — never an internal sub-slice. Period and frequency are computed from consecutive full-loop starts, jitter is the standard deviation of the full-loop period, durations are reported in microseconds and frequencies in hertz ([Note 0007] §5).
- **Coverage is per `TaskIDs` entry**: every task ID carries exactly one `TRACE` pair **and** one name row in `k_trace_task_names[]` (`src/middleware/trace_sd.cpp`), enforced by a `static_assert(... == TASK_COUNT)`. A missing row is a compile error, not a silently unnamed channel — calibration workers included ([Note 0007] §9, `[0041]` retired).
- **Blocking waits stay outside the marker**, and exactly one `TRACE_END` closes each `TRACE_START` on every executed path ([Note 0007] §9 Rules 2-3).
- **Capture is non-blocking by construction**: `trace_sd_end()` appends one 12-byte `TraceRec` to a 4 MB PSRAM ring, dropping (and counting) records instead of ever stalling a loop; [`trace_sd_task.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/blackbox/trace_sd_task.cpp) drains the ring to MicroSD, and `analyzers/lib/trace_sd.py` parses the result on the host.
- **Bench only**: the flight environment builds with `ENABLE_SD_TRACE = 0`; a trace build is never flashed for flight (`[0057]` §5.3).
- **There is no JTAG/SystemView tier.** The former SEGGER SystemView-over-TRAX transport, its analyzers (`sysview_report.py`, SVDat/CSV artifacts) and every `CONFIG_APPTRACE_*` / `CONFIG_SYSVIEW_*` option were deleted outright on 2026-12-12 — see `[0058]`; the measured TRAX bandwidth ceiling that motivated the deletion is `[0057]` §3.5. The OISP competition report/poster still describe those captures and are intentionally left as historical text.

---

## 4. Middleware Isolation & Inter-Task IPC (`src/middleware/`)

### Centralized IPC Registration (`ipc.h` / `ipc.cpp`)
All shared inter-task communication handles—including FreeRTOS mutexes (`i2c0_mutex`, `i2c1_mutex`), queues, semaphores, and static ring buffers (`imu_ring_buffer`)—are declared in [`src/middleware/ipc.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.h) and allocated in [`src/middleware/ipc.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.cpp). System IPC handles are initialized globally during boot via `init_ipc()`.

### I2C Bus Mutex Synchronization Rule
Driver tasks sharing physical I2C buses (Bus 0 / Bus 1) MUST wrap all read/write transactions with `xSemaphoreTake()` and `xSemaphoreGive()` using centralized bus mutex handles:

```cpp
if(xSemaphoreTake(i2c0_mutex, pdMS_TO_TICKS(10)) == pdTRUE){
  mpu.read_raw(&accel_raw, &gyro_raw);
  xSemaphoreGive(i2c0_mutex);
}
```

### ISR & Completion Callback Routing
Hardware ISR **bodies** and their GPIO registration live in Layer 3 ([`src/middleware/ipc.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.cpp)): `[Note 0001]` assigns ISR ownership there, and an ISR cannot exist without target primitives. The **interpretation** — debounce, 3-second hold classification, event bitmask, FreeRTOS notification — also lives in Layer 3, and is exposed through a target-neutral `uint8_t` event API (`ipc_pop_btn_events()`). Asynchronous transaction completion callbacks MUST likewise be defined inside Layer 3 (`src/middleware/`), not in high-level driver or application code. Declaring raw ISRs in `src/app/` or `src/drivers/` remains forbidden.

The former "no target headers in Layers 1 to 4" rule was retired on 2026-11-18 (Gate A, explicit supersession) because it was unsatisfiable as written and contradicted this section; see §1 item 4 and `.agents/AGENTS.md` §0 Rule Precedence.

---

## 5. Layer 1 SIMD HAL & Multi-Type Acceleration

### Layer 1 Hardware Purity & Zero-Fallback Rule
Target SIMD files ([`src/platforms/targets/espressif/simd.cpp`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/targets/espressif/simd.cpp)) serve strictly as physical hardware execution drivers:
- **No `#else` Fallbacks**: Layer 1 SIMD functions must NOT contain scalar `#else` fallback implementations.
- **Hardware-Only Scope**: Layer 1 `hal_simd` provides routines exclusively for types supported directly by hardware SIMD instructions (`float`, `int16_t`, `int8_t`).

### Layer 1 Matrix Engine (`hal_matrix.h`) & Layer 4 Facade (`matrix.h`)
The vector/matrix engine is defined in **Layer 1** ([`src/platforms/hal/hal_matrix.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/platforms/hal/hal_matrix.h)) and owns compilation flag checking (`ENABLE_SIMD_ACCELERATION`) and type dispatching. Layer 4 exposes it through a one-line facade ([`src/core/math/matrix.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/core/math/matrix.h)) so that no Layer 4 call site changed when the definitions moved down.

**Why Layer 1:** `Vec3<T>` / `Vec4` are needed by Layer 2 ([`ble_packet.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/drivers/telemetry/ble_packet.h)) and Layer 3 ([`ipc.h`](file:///d:/OneDrive_MSFT/Work/Drone_Research/firmware/FC_v01/src/middleware/ipc.h)). A lower layer must never import a higher layer, so the type definitions have to sit below both. Layer 4 keeps its own import path; Layer 2 and Layer 3 MUST include `platforms/hal/hal_matrix.h` directly.

- **`Matrix<T, ROWS, COLS>`**: Unified template class for linear algebra calculations.
- **`Vec3<T>` Inheritance & Union**: Inherits `Matrix<T, 3, 1>` with an anonymous union (`union { T m[3]; struct { T x, y, z; }; }`), supporting both vector member access (`x, y, z`) and contiguous array buffer indexing (`m[i]`).
- **Preprocessor Block Ordering**:
  - Top Block (`#if (!ENABLE_SIMD_ACCELERATION)`): Portable C++ scalar loops.
  - Bottom Block (`#else`): Hardware SIMD dispatch via `if constexpr` for `float`, `int16_t`, `int8_t`. Types lacking target SIMD support (`int32_t`, `double`) gracefully execute scalar fallbacks inside the engine.

### ESP-DSP Hardware Primitive Integration
For ESP32-S3 targets, SIMD primitives map directly to Espressif ESP-DSP assembly routines:
- **32-Bit Float (`float`)**: `dsps_dotprod_f32`, `dsps_add_f32`, `dsps_sub_f32`, `dsps_mulc_f32`, `dspm_mult_f32`.
- **16-Bit Integer (`int16_t`)**: 128-bit packed SIMD via `dsps_dotprod_s16`, `dsps_add_s16`, `dsps_sub_s16`, `dsps_mulc_s16`.
- **8-Bit Integer (`int8_t`)**: 128-bit packed SIMD via `dsps_dp_s8`, `dsps_add_s8`, `dsps_sub_s8`.

---

## 6. Hardware Peripheral Integration

### RMT PPM RC Receiver Decoding (ESP32-S3)
Pulse Position Modulation (PPM) decoding for RC receivers is offloaded to the ESP32-S3 **RMT (Remote Control Transceiver)** hardware peripheral on RX channel 0. Measuring pulse edge timings in hardware eliminates CPU interrupt starvation and preserves execution cycles for the 500 Hz flight loop.

---

## 7. System Coding Style & Formatting Rules

To maintain high readability and clean git diffs across developers, all C++ code in `FC_v01` strictly adheres to the following formatting rules:

1. **Single-Line Control Flow Bracing**: Omit curly braces `{}` for single-line control flow bodies:
   ```cpp
   if(condition) return false;
   for(uint8_t i = 0; i < N; ++i) sum += data[i];
   ```
2. **Function Declaration Bracing**: No space between closing parenthesis and opening brace:
   ```cpp
   void calculate_pid(){
     // ...
   }
   ```
3. **Control Flow Keyword & Opening Brace Spacing**: No space between keyword and parenthesis, and no space around `else`:
   ```cpp
   if(condition){
     // ...
   }else{
     // ...
   }
   ```
4. **Namespace Indentation**: Indent all contents inside `namespace` blocks by 2 spaces (1 level):
   ```cpp
   namespace hal_simd {
     void add_f32(const float* a, const float* b, float* out, uint16_t len);
   }
   ```
5. **Absolute Prohibition of `auto`**: Variable type deduction (`auto`) is strictly forbidden across all layers. Every variable must explicitly state its concrete type.
6. **Explicit Physical SI Units**: Standard SI units must be annotated in variable declaration comments (e.g., `float accel; // m/s^2`, `float gyro; // rad/s`).

---

## 8. Zettelkasten Traceability Index

| Zettel ID | Note Title | Main Architecture Section |
|---|---|---|
| `[0000]` | Firmware 5-Layer Architectural Decision & Directory Layout | Section 2 (5-Layer Architecture) |
| `[0001]` | Centralized Task Config, Middleware ISR Callbacks & RMT PPM Decoding | Section 3 (Task Config), Section 4 (ISRs), Section 6 (RMT PPM) |
| `[0002]` | System 4 Priority Levels, Enum Task Config, Target-Agnostic HAL, Explicit Typing, Deterministic Delays & Centralized IPC | Section 3 (Enums & Delays), Section 4 (IPC), Section 7 (Coding Style) |
| `[0003]` | Layer 1 SIMD HAL Architecture & Zero-Fallback Rule | Section 5 (SIMD Zero-Fallback & Layer Purity) |
| `[0004]` | Multi-Type SIMD Hardware Acceleration & ESP-DSP Integration | Section 5 (Multi-Type SIMD, Matrix, ESP-DSP) |
| `[0006]` | Centralized Task Parameter Enums, Mandatory TaskIDs & Direct Driver Pointer Argument Passing | Section 3 (Task Config & TaskIDs) |
| `[0007]` | RTOS Loop Profiling Conventions & Trace Instrumentation (SystemView/JTAG Capture Tier Retired) | Section 3 (Timing Instrumentation & Trace Transport) |
| `[0008]` | Layer 4 Sensor Preprocessing & Calibration Pipeline Architecture | Section 3 (Sensor Preprocessing & Core Tasks) |
| `[0009]` | Distinct BLE GATT Characteristic UUID Isolation per Telemetry & OTA Stream Decision | Section 4 (BLE Telemetry Architecture) |
| `[0010]` | BLE Minimum Packet Frequency and Dual-Trigger Flush Architecture | Section 4 (Telemetry Timing & Flushes) |
| `[0011]` | Variable BLE Telemetry Packet Parsing and Zero-Handshake Design | Section 4 (FCDatMon Telemetry Protocol) |
| `[0012]` | WS2812 RGB LED External Hardware Isolation and Centralized Mutex Encapsulation Rule | Section 2 (Hardware Composition) & Section 4 (IPC Mutexes) |
| `[0013]` | Unified HAL_SPI Abstraction, 100 Hz Snapshot Logging & Multi-Rate MicroSD Storage | Section 1 (HAL), Section 2 (Storage), Section 3 (Logging Task) |
| `[0015]` | BLE OTA Lifecycle Architecture, Resource Stewardship & Host Stack Decoupling | Section 3 (OTA Task Config), Section 4 (BLE Architecture) |
| `[0016]` | Layer 4 Core Directory Compaction, Submodule Consolidation & Task Renaming Specification | Section 2 (Layer 4 Architecture) & Section 3 (Task Organization) |
| `[0017]` | BMP180 Non-Blocking Two-Phase I2C DAQ Architecture, Pipelined Conversion & Vertical Velocity Fusion Specification | Section 3 (Baro DAQ Task) & Section 4 (IPC) |
| `[0018]` | MicroSD Flight Logging Architecture, POSIX Metadata Sync, User Button Shutdown & Binary Log Specification | Section 2 (Storage), Section 3 (Logging Task), Section 4 (Shutdown ISR) |
| `[0019]` | Universal Flight Data Analyzer Architecture, Binary Telemetry 4-Byte Struct Alignment & Offline Multi-Rate Signal Processing Pipeline | Section 2 (Blackbox Protocol & Tooling), Section 3 (Log Formats) |
| `[0020]` | Finite State Machine (FSM) Backbone, Pre-Flight Sensor Checks & Active Calibration Architecture Specification | Section 2 (Layer 5 App Domain), Section 3 (Task Config & FSM), Section 4 (Preflight Checks & Safety Gating) |
| `[0021]` | BLE Telemetry Dispatcher Consolidation, Subscription-Aware Gating & FCDatMon Stride Specification | Section 2 (Layer 4 Telemetry), Section 3 (Task Config & BLE Dispatcher), Section 4 (GATT Streaming Protocol) |
| `[0022]` | Unified Pressure Ring Buffer, Filtered Sensor Variable Consolidation & Phantom Attitude Task Removal | Section 3 (Task Enums & Phantom Task Removal), Section 4 (IPC Ring Buffers & Baro Unification) |
| `[0023]` | FSM-Centric Sensor Calibration Orchestration and RGB LED Status Architecture Specification | Section 2 (Layer 5 App Domain), Section 3 (FSM), Section 4 (LED & Calib IPC) |
| `[0024]` | Internal Flash NVS Storage HAL, FlashStorageDriver & Diagonal Soft-Iron SIMD Calibration Persistence Specification | Section 1 (HAL Flash), Section 2 (FlashStorageDriver), Section 4 (IPC calib_data) |
| `[0025]` | 3D Rotated Ellipsoid Magnetometer Calibration (SIMD Adam), EKF Unit-Sphere Normalization, Task-Stack Memory Lifecycle & FSM LED Coordination | Section 3 (Calib Mag Task), Section 4 (IPC calib_data & mag), Section 5 (SIMD Math Engine) |
| `[0026]` | 6-Point Accelerometer Calibration via SIMD-Accelerated 6-Parameter Axis-Aligned Ellipsoid Fit, Autonomous Stationary Gating & FSM LED Coordination | Section 3 (Calib Accel Task), Section 4 (IPC calib_data & accel), Section 5 (SIMD Math Engine) |
| `[0027]` | Pre-Flight Sensor Data Stream Health Check, Multi-Rate Latency Verification & FSM Transition Gate Architecture | Section 2 (Layer 5 App Domain), Section 3 (Preflight Checks), Section 4 (IPC Stream Latency & Health) |
| `[0028]` | INA226 Power Module I2C1 DAQ, Shunt Resistor Calibration, Millis Scale Metrics & Battery Health Monitoring Architecture | Section 1 (I2C1 HAL), Section 2 (INA226 Driver), Section 3 (Power DAQ & Config), Section 4 (IPC & Telemetry), Section 5 (FSM Battery Gating) |
| `[0029]` | Unification of Inter-Task Ring Buffer Capacity Constant | Section 3 (OSAL Config), Section 4 (Layer 3 IPC Ring Buffers), Section 4 (SD Logger Snapshot Buffers) |
| `[0030]` | ESP32-S3 Hardware RMT PPM Receiver Decoding (Flysky FS-iA6B), Layer 1-4 Decoupled Architecture & BLE Real-Time Telemetry Pipeline | Section 1 (HAL Pulse RX & RMT Target), Section 2 (FS-iA6B Driver), Section 3 (Task Config & RC DAQ), Section 4 (IPC rc_data & BLE Telemetry), Section 5 (FSM Preflight Gating) |
| `[0031]` | Six-Gate Pre-Flight Safety Pipeline, Terminal Development Mode, Subsystem Task Encapsulation & Battery Enforcement Architecture | Section 2 (Layer 5 App Domain), Section 3 (Task Encapsulation & SSM Lifecycle), Section 4 (Preflight Gating, Failover & Battery Arming) |
| `[0032]` | RC Receiver Command MicroSD Blackbox Logging Architecture, 4-Byte Struct Alignment & Ring Buffer Snapshot Extraction | Section 1 (HAL Pulse RX), Section 2 (FS-iA6B Driver), Section 3 (SD Logger Task), Section 4 (IPC rc_data & Snapshot Buffers), Section 5 (Config & Packet Mask) |
| `[0033]` | PlatformIO Toolchain Package Pruning, Arduino Framework Scope, and Multi-Generation Dependency Audit | Section 1 (Platform & Build Environment), Section 2 (Layer 0 Entrypoint), Section 4 (BLE Telemetry & NimBLE Dependencies) |
| `[0034]` | Motor Driver LEDC HAL Abstraction, Normalized [0.0, 1.0] PWM Mapping & Actuator Task Architecture | Section 1 (LEDC PWM HAL), Section 2 (Motor Driver), Section 3 (Actuator Task Config & IPC), Section 4 (Core Actuator Domain) |
| `[0035]` | Emergency Motor Disarm, Mediator Orchestration & Law of Demeter Architectural Decision | Section 2 (Layer 5 App Arming Authority), Section 3 (Mediator motor_cmd_queue & Direct Notification), Section 4 (Layer 2 MotorDriver & Layer 4 Actuator Task) |
| `[0036]` | Layer 4 Safety Domain Scoping, Universal SafetyStatus & Pre-Flight Gates Decoupling Specification | Section 2 (Layer 4 Safety Domain), Section 3 (Preflight Checks), Section 4 (FSM Safety Gating) |
| `[0037]` | 3-State Vertical Velocity & Altitude Extended Kalman Filter (AltitudeEKFEngine), Dependency Injection & Layer 4 RTOS Task Architecture Specification | Section 3 (Altitude EKF Task & Math Engine), Section 4 (IPC alt_state & alt_timestamp) |
| `[0038]` | Layer 3 OSAL & IPC Boundary Enforcement, Domain Struct Decoupling, and Interface Tasks Consolidation | Section 3 (Layer 4 Interface Tasks), Section 4 (Layer 3 IPC & OSAL Boundaries) |
| `[0039]` | On-Demand BLE OTA Architecture in DEVELOPMENT State & Dependency Inversion | Section 3 (OTA Task Lifecycle), Section 4 (BLE OTA Gating) |
| `[0040]` | FSM Calibration Terminal State & Mandatory Reboot Boundary Architectural Decision | Section 2 (Layer 5 App Domain), Section 3 (FSM), Section 4 (Calibration Persistence & Lifecycle) |
| `[0041]` | SEGGER SystemView Tracing Scope & Exclusion of Maintenance and Calibration Tasks (Retired) | Section 3 (Timing Instrumentation & Trace Transport) — retired; the calibrator exclusion is reversed |
| `[0042]` | Layer 5 Exclusive Task Suspension Authority & Layer 4 OTA Decoupling Architecture | Section 2 (Layer 5 App Authority), Section 3 (Task Lifecycle), Section 4 (BLE OTA Architecture) |
| `[0043]` | Layer 2 Driver Decoupling from Layer 4 Math and Direct Layer 1 SIMD Scaling Architecture | Section 2 (Drivers Layer), Section 5 (SIMD HAL Integration) |
| `[0044]` | System Physical Parameters, Mass Budget & Plant Inertia Estimation | Section 1 (Physical System Constants & Airframe Model) |
| `[0045]` | RC Receiver Command MicroSD Blackbox Logging Architecture, 4-Byte Struct Alignment & Ring Buffer Snapshot Extraction | Section 2 (Storage), Section 3 (SD Logger Task) |
| `[0046]` | FSM Direct Event Reporting, State Notification Pathways & Controlled Layer Inversion Exception | Section 2 (Layer 5 App Domain), Section 4 (FSM Event Dispatch) |
| `[0047]` | Layer 1 RMT PPM Sync-Gap Bleed & Pulse RX Decoupling Architecture | Section 1 (HAL Pulse RX & RMT Target) |
| `[0048]` | HAL SPI Interface Segregation & SD Card Driver Filesystem Decoupling | Section 1 (HAL SPI), Section 2 (SDCardDriver Lifecycle) |
| `[0049]` | Firmware Architecture Audit, Refactoring Session Summary & Build Verification | Section 2 (5-Layer Boundaries & Refactoring Audit) |
| `[0050]` | Pure On-Demand BLE OTA Architecture & Legacy Boot Window Retirement | Section 2 (Layer 5 Authority), Section 3 (Task Spawning), Section 4 (Memory Reclaim) |
| `[0051]` | Multirotor GNSS Module Taxonomy, Antenna Physics, Elevated Mast Isolation & FC_v01 Integration Specification | Section 1 (HAL UART), Section 2 (GNSS Driver), Section 3 (GPS & Pos EKF Tasks) |
| `[0052]` | Complete INA226 Decommissioning, Matek PDB XT60 Transition & Five-Gate Pre-Flight Safety Pipeline | Section 2 (5-Layer Pruning), Section 4 (5-Gate Preflight FSM) |
| `[0053]` | Layer 3 IPC Accessor Split, Task-Registry Serialization & HAL_OTA Boundary | Section 2 (Layer 3 Middleware), Section 4 (IPC & Contracts), Section 5 (HAL Boundaries) |
| `[0054]` | Single Baseline Commit, Worktree Retirement & OneDrive-Resident Git Hazard | Not architectural — repository history, branch/worktree lifecycle and `.git` residency |
| `[0055]` | ESP32-S3-Only Target Strategy & Retirement of the STM32 Port Placeholder | Section 2 (Layer 1 Target Directories), Section 1 (Target Hardware Isolation) |
| `[0056]` | Logging Is Advisory — SD Storage Health Never Gates Flight | Section 4 (Pre-Flight Gating & Safety Domain), Section 2 (Blackbox) |
| `[0057]` | SystemView JTAG Capture Is a Short-Snapshot Tool; Full-System Statistics Require PSRAM/SD | Section 3 (Timing Instrumentation & Trace Transport), Section 2 (Layer 4 Blackbox) — capture procedure historical |
| `[0058]` | SystemView Deleted: PSRAM-SD Tracer Is the Sole Timing Transport | Section 3 (Timing Instrumentation & Trace Transport), Section 2 (Layer 3 Middleware; Layer 4 Blackbox) |
| `[0059]` | Asynchronous I2C IMU Burst: ACCEL_GYRO_DAQ on the ESP-IDF Master Driver (MPU-only) | Section 2 (Layer 1 Target, Layer 3 Middleware, Layer 4 Sensor DAQ), Section 4 (ISR & Completion Callback Routing, I2C Bus Mutex) |
| `[0060]` | Remote Build on the Lab Server (Windows, metrology-lab-hp400g9) | Not architectural — build tooling (`tools/remote_build.ps1`, `platformio.ini` platform pin `espressif32@8.0.0`) |



