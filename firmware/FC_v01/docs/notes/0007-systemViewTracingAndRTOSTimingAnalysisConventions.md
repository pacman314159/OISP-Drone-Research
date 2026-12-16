---
id: "0007"
title: RTOS Loop Profiling Conventions & Trace Instrumentation (SystemView/JTAG Capture Tier Retired)
author: Drone Research Team / Developer
date: 2026-09-25
time: 09:54:00 +07:00
tags: ["#zettelkasten", "#firmware", "#profiling", "#fc_v01", "#trace_sd", "#openocd", "#freertos", "#jitter", "#wcet"]
references:
  - "[[0001-taskConfigMiddlewareIsrDecision]]"
  - "[[0006-taskCreationConfigEnumsAndTaskArgsPassingDecision]]"
  - "[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]"
  - "[[0058-systemViewTeardownPsramSdSoleTimingTransport]]"
---

# Zettel 0007: RTOS Loop Profiling Conventions & Trace Instrumentation (SystemView/JTAG Capture Tier Retired)

## 1. Metadata & Context
- **ID**: `0007`
- **Author**: Drone Research Team / Developer
- **Date**: 2026-09-25 — **Amended**: 2026-12-12
- **Time**: 09:54:00 +07:00
- **Status**: Measurement rules (§5) and marker-coverage contract (§9) **Approved & Enforced**, now spelled `TRACE_START`/`TRACE_END`. The SEGGER SystemView / JTAG-TRAX **capture tier** (§2, §4 item 4, §8 rules 1-4, 6-7) and the SystemView analyzer suite (§7) are **historical** — deleted on 2026-12-12 by `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`; the sole timing transport is the PSRAM→SD tracer (§3, `[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]` §5).
- **Target Hardware**: ESP32-S3 (Xtensa Dual-Core LX7, 240 MHz)
- **References**: `[Note 0001]`, `[Note 0006]`
- **Historical naming**: this note was written when the marker macros were `SYSVIEW_START/END` and the middleware file was `src/middleware/sysview_tracing.*`. Both names are retired; occurrences below are annotated where they describe the *live* contract.

---

## 2. PlatformIO & OpenOCD JTAG Tracing Infrastructure

> [!WARNING] Historical — JTAG/TRAX capture tier retired 2026-12-12
> Everything in this section describes the SEGGER SystemView-over-USB-JTAG transport. It was **deleted outright** by `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]` because of the bandwidth ceiling measured in `[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]`. The `sdkconfig` options named below no longer exist; `sdkconfig.defaults` now pins `CONFIG_APPTRACE_DEST_NONE=y`, `CONFIG_APPTRACE_SV_ENABLE=n`, `CONFIG_SYSVIEW_ENABLE=n` so ESP-IDF defaults cannot re-enable them. Read this section as the record of *why* the anti-choking rules were needed, not as instructions.

### Unified PlatformIO Environment
To eliminate dual-compilation rebuild delays (saving ~150 seconds per debug cycle), `platformio.ini` is unified under the `[env:esp32-s3-devkitc-1-n8]` profile:
- Flashing & Console: Standard UART on `COM7` (`upload_protocol = esptool`, `monitor_port = COM7`).
- Debugging & Trace: On-chip USB-JTAG interface (`debug_tool = esp-builtin`).

### Kconfig / SDKConfig Prerequisites & Anti-Choking Configuration (historical)
The ESP-IDF runtime required specific tracing buffers and FreeRTOS hooks enabled inside `sdkconfig.defaults` and `sdkconfig.esp32-s3-devkitc-1-n8`. To prevent JTAG buffer saturation, CPU stalls, and corrupted trace files (`Incomplete block`, `Unsupported predef event`), the following settings were strictly enforced. **Every item below is historical as of 2026-12-12 (`0058`): the options were removed from the tree, not merely disabled.**

1. **Zero-Wait Buffer Timeout (Flight Safety Guard)**:
   - `CONFIG_SYSVIEW_BUF_WAIT_TMO=0`
   - `CONFIG_APPTRACE_SV_BUF_WAIT_TMO=0`
   - *Rationale*: Never allow the tracing engine to halt or stall CPU cores when trace buffers fill up. In flight control firmware, dropped trace packets are always preferable to stalling real-time control loops.

2. **Expanded Trace Memory**:
   - `CONFIG_APPTRACE_DEST_JTAG=y`: Routes trace streaming via JTAG memory-mapped ring buffers.
   - `CONFIG_APPTRACE_SV_ENABLE=y`: Enables Segger SystemView trace backend.
   - `CONFIG_SYSVIEW_ENABLE=y`: Activates SystemView API hooks in ESP-IDF.
   - `CONFIG_FREERTOS_USE_TRACE_FACILITY=y`: Enables RTOS task switcher hooks.
   - `CONFIG_APPTRACE_PENDING_DATA_SIZE_MAX=65536`: Expands pending buffer to 64 KB in internal SRAM to absorb multi-core trace bursts.

3. **High-Frequency ISR & Timer Event Suppression**:
   - `CONFIG_SYSVIEW_ENABLE_ISR_ENTER=n`
   - `CONFIG_SYSVIEW_ENABLE_ISR_EXIT=n`
   - `CONFIG_SYSVIEW_ENABLE_ISR_TO_SCHED=n`
   - `CONFIG_SYSVIEW_ENABLE_TIMER_START=n`
   - `CONFIG_SYSVIEW_ENABLE_TIMER_STOP=n`
   - *Rationale*: Suppressing interrupt and timer entry/exit events cuts trace bandwidth by ~75%, retaining only task execution events (`TASK_START_EXEC`, `TASK_STOP_EXEC`, `TASK_START_READY`, `TASK_STOP_READY`, `TASK_CREATE`) and user markers (`SYSVIEW_START`/`SYSVIEW_END`). This prevents USB-JTAG stream choking.

### Dual-Core OpenOCD Trace Capture Syntax & Sizing Sweet Spot
Because the ESP32-S3 is an asymmetric dual-core SoC, OpenOCD requires explicit output paths for both cores simultaneously. 

The command signature in Espressif OpenOCD is:
```text
esp sysview start <out0> <out1> [poll_period_ms] [trace_size_bytes] [stop_timeout_s]
```

> [!WARNING] Parameter Inversion Hazard
> Never pass `-1` as the 3rd argument (`poll_period_ms`). OpenOCD parses unsigned `-1` as `4294967295 ms` (~49.7 days), which completely disables background JTAG buffer polling and halts trace draining. The 3rd parameter must always be `1` (1 ms active polling).

#### Standard Telnet Trace Session:
```bash
# 1. Telnet into OpenOCD (localhost:4444)
telnet localhost 4444

# 2. Maximize JTAG adapter clock speed (20 MHz)
adapter speed 20000

# 3. Capture clean steady-state snapshot (12 KB sweet spot)
esp sysview start file://core0.SVDat file://core1.SVDat 1 12000 -1

# 4. Optional manual stop (if stop_timeout or size limit is not reached)
esp sysview stop
```

---

## 3. Firmware Tracing Middleware (`src/middleware/trace_hooks.h` → `trace_sd.*`)

> [!NOTE] Rewritten 2026-12-12
> `src/middleware/sysview_tracing.{h,cpp}` is deleted by `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`; `ipc.cpp` no longer calls `sysview_init_markers()`. The live contract is below. The PSRAM→SD design it forwards to is `[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]` §5.

### Live Marker API (`trace_hooks.h`)

| Macro | `ENABLE_SD_TRACE == 1` | `ENABLE_SD_TRACE == 0` |
|---|---|---|
| `TRACE_START(id)` | `trace_sd_start((uint16_t)(id))` — latch start µs + core in internal RAM | inline no-op |
| `TRACE_END(id)` | `trace_sd_end((uint16_t)(id))` — append one 12-byte `TraceRec` | inline no-op |

- `id` is always a `TaskIDs` enumerator from `include/config.h`; ids ≥ `TRACE_SD_TASK_COUNT` are ignored by the tracer.
- Task code includes **only** `middleware/trace_hooks.h` and never `trace_sd.h` directly: the hook header is the boundary that keeps the flight build free of the tracer (single flag `ENABLE_SD_TRACE`, no second transport selector).
- `TRACE_END` never blocks. Producers are no-ops until `trace_sd_begin()`; the capture is armed by `trace_sd_arm()` and drained by `core/blackbox/trace_sd_task.cpp`. A full 4 MB PSRAM ring drops the record and latches `TRACE_STOP_REASON_RING_FULL` rather than stalling a flight loop.
- Marker **naming** is compile-time and self-contained in `middleware/trace_sd.cpp` (`k_trace_task_names[]` + `static_assert`, §9 Rule 1).

### Historical: SEGGER API mapping (deleted)
The former middleware wrapped the official SEGGER / ESP-IDF SystemView APIs — `SEGGER_SYSVIEW_OnUserStart(marker_id)`, `SEGGER_SYSVIEW_OnUserStop(marker_id)` and `SEGGER_SYSVIEW_NameResource(resource_id, name)` — and registered the 19 marker names once at boot from `ipc.cpp:138` via `sysview_init_markers()`. No SEGGER symbol remains in the firmware; see `0058` §5 for the deletion ledger.

### Task Runner Instrumentation & Anti-Windup Overrun Guard
In accordance with `[Note 0006]`, tasks in Layer 4 (`src/core/`) access their assigned `TASK_*_ID` from `include/config.h` and wrap the complete loop body.

Additionally, all high-frequency tasks governed by `vTaskDelayUntil()` MUST incorporate an **anti-windup overrun guard** to prevent catch-up bursts when resuming after a debugger halt or any bench-induced stall (the rule survived the teardown unchanged — it protects the flight loop's schedule, not the tracer):

```cpp
void accel_gyro_daq_task(void* arg){
  if(arg == nullptr) return;
  MPU6050* mpu = static_cast<MPU6050*>(arg);
  const uint32_t task_id = TASK_ACCEL_GYRO_DAQ_ID;
  const TickType_t period_ticks = pdMS_TO_TICKS(1000 / TASK_ACCEL_GYRO_DAQ_FREQ_HZ);
  TickType_t last_wake_time = xTaskGetTickCount();

  while(true){
    // Anti-windup overrun guard against halt/stall latencies
    TickType_t now = xTaskGetTickCount();
    if((now - last_wake_time) > (period_ticks * 2)){
      last_wake_time = now;
    }
    vTaskDelayUntil(&last_wake_time, period_ticks);

    TRACE_START(task_id);
    mpu->read_sensor_data();
    // Signal estimators / publish telemetry
    TRACE_END(task_id);
  }
}
```

---

## 4. RTOS Execution Phenomena & Forensic Analysis

### 1. Sub-slice Fragmentation vs. Full Loop
- In FreeRTOS, non-blocking peripheral drivers (e.g. I2C) yield execution to the scheduler while waiting for hardware transfer completion (`I2C_EXT0` interrupt).
- This creates multiple internal execution **sub-slices** per task iteration (e.g., ~$113 \ \mu\text{s}$, ~$95 \ \mu\text{s}$, ~$137 \ \mu\text{s}$).
- Raw scheduler-event counts (as the SystemView tier reported them) measure every scheduler switch, which yielded misleading sub-slice rates (~$3708 \ \text{Hz}$ / ~$270 \ \mu\text{s}$ interval). The actual flight loop runs deterministically at $500 \ \text{Hz}$ ($2000 \ \mu\text{s}$ period) and must be measured exclusively between `TRACE_START` markers. The SD tracer records one row per completed iteration by construction, so this failure mode is now structurally excluded rather than merely warned about.

### 2. Startup Catch-Up Burst & Trace Buffer Saturation
- If `last_wake_time` falls behind the RTOS tick counter during lengthy hardware initialization, `vTaskDelayUntil()` executes consecutive back-to-back zero-delay loops at ~$812 \ \mu\text{s}$ (~$1231 \ \text{Hz}$) until synchronized.
- This transient burst saturates the $16 \ \text{KB}$ JTAG ring buffer, causing OpenOCD `Incomplete block` warnings.
- **Remedy**: Always initialize `last_wake_time = xTaskGetTickCount()` immediately prior to entering the `while(true)` flight loop, combined with the anti-windup overrun guard.

### 3. Worst-Case Execution Time (WCET) Forensic Breakdown
A forensic analysis of the worst-case `ACCEL_GYRO_DAQ` iteration ($1678 \ \mu\text{s}$ elapsed duration) under contention revealed four distinct execution components:
1. **Mutex Contention (Shared I2C Bus)**: $826 \ \mu\text{s}$ ($49.2\%$). Blocked waiting on `MAG_DAQ` while priority inheritance escalated `MAG_DAQ` priority.
2. **I2C Hardware Wait**: $340 \ \mu\text{s}$ ($20.3\%$). Task blocked in semaphore waiting for the I2C peripheral FIFO interrupt.
3. **Active CPU Execution**: $370 \ \mu\text{s}$ ($22.0\%$). True computation and driver processing across sub-slices.
4. **Preemption & ISR Servicing**: $142 \ \mu\text{s}$ ($8.5\%$). Preemption by high-priority interrupts and `btController`.

### 4. Espressif Dual-Core JTAG Wrap-Around Bug (Issue #10604 / IDFGH-9216) — historical, transport deleted
> Retained as forensics: this bug is one of the reasons the TRAX tier was retired (`0057` §3.5, `0058`). No live analyzer implements the mitigation below any more.
- **Root Cause**: On the ESP32-S3, the internal hardware TRAX trace memory buffer is $16 \ \text{KB}$. Dual-core OpenOCD streaming runs cleanly from byte 0 up to ~12 KB. However, when trace generation exceeds the $16 \ \text{KB}$ capacity and wraps around to byte 0 (`wr 7`), OpenOCD loses SEGGER packet boundary synchronization.
- **Symptoms**:
  - OpenOCD console reports: `Error: Incomplete block sz X, wr Y` and `Error: SEGGER: Unsupported predef event 0!`.
  - Exported CSV traces exhibit an unparseable wrap-around tail where timestamps jump discontinuously (e.g. jumping from ~40 ms to ~3.35 billion $\mu\text{s}$).
- **Two-Tier Mitigation**:
  1. **Capture Tier (12 KB Sweet Spot)**: Set `trace_size_bytes = 12000` in `esp sysview start file://core0.SVDat file://core1.SVDat 1 12000 -1`. This captures ~50 to 100 complete flight loop iterations and automatically terminates capture *before* buffer wrap-around occurs.
  2. **Analysis Tier (Sanitization Filter)**: Python analyzer scripts incorporate `clean_trace_tail()`, which discards any trailing records whose timestamps jump by $> 1 \ \text{s}$ or exceed $10^8 \ \mu\text{s}$ in millisecond-scale profiling sessions.

---

## 5. Standardized RTOS Timing Analysis Rules

All analyzer tools and developer reports MUST adhere to the following definitions:

1. **Average Runtime & WCET**:
   - Must measure the **full loop iteration** from `TRACE_START` to `TRACE_END` (total elapsed time including internal I2C/SPI yields and preemptions during that iteration).
   - Never measure runtime over isolated internal sub-slices.

2. **Loop Period & Running Frequency**:
   - Task Period ($T$) and Frequency ($f$) must be calculated between consecutive full loop iteration start timestamps (`Start Marker` or wake-up tick).

3. **Jitter Definition**:
   - Jitter is strictly defined as the **standard deviation ($\sigma$) of the full-loop period**:
     $$\text{Jitter} = \sigma_T = \sqrt{\frac{1}{N - 1} \sum_{i=1}^{N} (T_i - \bar{T})^2}$$

4. **Strict Uniform Units**:
   - All timing durations (Runtime, WCET, Period, Jitter, Blocked time) must be expressed in **microseconds ($\mu\text{s}$)**.
   - All frequencies must be expressed in **Hertz ($\text{Hz}$)**.
   - Mixed units (e.g. milliseconds alongside microseconds) are strictly prohibited.

5. **Trace Tail Wrap-Around Sanitization** *(retired 2026-12-12 — `0058`)*:
   - This rule existed to strip TRAX ring-buffer corruption. With the SD tracer there is no host-side stream to corrupt: the file is `[header][task table][records][footer]` and `analyzers/lib/trace_sd.py` validates it (`TraceFile.ok`, salvage mode, footer lookup) instead of silently truncating. What survives is the *timestamp* concern: records carry 32-bit µs values, so the parser rebuilds 64-bit monotonic time with `TimestampUnwrapper` and treats a single iteration's duration as a local modular difference — keep that in the parser, never hand-sanitize a capture.

---

## 6. Steady-State Flight Loop Benchmarks (Early Baseline — Preliminary DAQ Phase)

> [!CAUTION] Historical Benchmark Status Clarification
> The benchmark metrics listed below represent **historical preliminary profiling** captured during the early phase of firmware development (September 2026).
> - **Scope of Early Session**: At the time of this trace capture, **only the basic sensor Data Acquisition (DAQ) modules** (`ACCEL_GYRO_DAQ`, `MAG_DAQ`, and a basic mock task `BLE_VEC3_TRANS_`) were implemented.
> - **Omitted Subsystems**: Higher-level flight algorithms and background I/O were **not yet running**: no Attitude/Altitude EKFs, no SPI MicroSD high-frequency blackbox logging, no BLE stack transmission dispatch, no 6-gate safety FSM, and no 250 Hz motor actuator pipeline.
> - **Engineering Notice**: These figures must **not** be quoted as steady-state benchmarks of the modern comprehensive 20-task firmware. A full-system re-profiling across both cores under full flight workload (EKFs + Logging + Telemetry + Actuation) is scheduled for subsequent validation rounds.

Profiling clean steady-state traces (`core0.csv` and `core1.csv`) captured with the 12 KB sweet spot confirms robust real-time flight performance:

| Task Name | Core | Target Rate | Measured Freq | Measured Period ($T$) | Jitter ($\sigma$) | Avg Runtime | WCET | CPU Core Headroom |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`ACCEL_GYRO_DAQ`** | Core 0 | $500 \ \text{Hz}$ | **$498.6 \ \text{Hz}$** | $2005.7 \ \mu\text{s}$ | **$51.2 \ \mu\text{s}$** | $720.6 \ \mu\text{s}$ ($36.1\%$) | $934.0 \ \mu\text{s}$ ($46.7\%$) | **$53.3\%$** ($1066.0 \ \mu\text{s}$) |
| **`MAG_DAQ`** | Core 1 | $100 \ \text{Hz}$ | **$100.0 \ \text{Hz}$** | $10000.0 \ \mu\text{s}$ | **$0.0 \ \mu\text{s}$** | $1583.0 \ \mu\text{s}$ ($15.8\%$) | $1583.0 \ \mu\text{s}$ ($15.8\%$) | **$84.2\%$** |
| **`BLE_VEC3_TRANS_`** | Core 0/1 | $100 \ \text{Hz}$ | **$100.0 \ \text{Hz}$** | $10000.0 \ \mu\text{s}$ | **$0.0 \ \mu\text{s}$** | $14.5 \ \mu\text{s}$ ($0.15\%$) | $15.0 \ \mu\text{s}$ ($0.15\%$) | **$> 99\%$** |

### Ground-Truth Cross-Verification
The SystemView JTAG measurements align closely with the onboard FreeRTOS hardware timer microsecond telemetry printed to the Serial Monitor:
- **Serial Monitor Ground Truth**: $T = 1999.06 \ \mu\text{s}$ ($f = 500.23 \ \text{Hz}$), Jitter $\sigma = 9.38 \ \mu\text{s}$.
- **SystemView JTAG Measurement** (transport since deleted; figures kept as the September 2026 record): $T = 2005.7 \ \mu\text{s}$ ($f = 498.6 \ \text{Hz}$), Jitter $\sigma = 51.2 \ \mu\text{s}$.
- **Headroom Margin**: Even under peak worst-case execution ($934.0 \ \mu\text{s}$), the 500 Hz flight loop retains $1066.0 \ \mu\text{s}$ ($53.3\%$) of CPU Core 0 headroom, guaranteeing ample execution margin for attitude estimators and cascaded PID rate controllers.

---

## 7. Python Profiling & Visualization Suite (`/analyzers`)

> [!NOTE] Retired 2026-12-12 (`0058`)
> The SystemView analyzer suite described below — `analyzers/tools/sysview_report.py` (single- and dual-core modes), its `clean_trace_tail()` sanitizer, `sysview_analysis_report.md` / `sysview_dual_core_report.md` and the SVDat/CSV data tree — is deleted. The live trace tooling is **`analyzers/lib/trace_sd.py`**: it validates the `[header][task table][records][footer]` container, rebuilds 64-bit time from 32-bit µs timestamps, and emits `trace_sd_report.md`, `trace_sd_table.csv`, `trace_sd_period_hist.png`. `analyzers/probes/0000_slice_view.py` remains as a forensic timeline probe but no longer parses a deleted CSV format.

The historical suite, for the record:
- `analyzers/tools/sysview_report.py` parsed exported SystemView CSV traces for Core 0 and, in dual-core mode, both cores simultaneously (`core0.csv`, `core1.csv`): full-loop periods, WCET, jitter (σ), cross-core migration and dual-CPU load, plus `clean_trace_tail()` to strip TRAX ring-buffer corruption.
- `analyzers/probes/0000_slice_view.py` rendered sub-slice segmentation / mutex contention / ISR preemption timelines.

---

## 8. Trace Instrumentation Guardrails

> [!WARNING] Rewritten 2026-12-12 (`0058`)
> Rules 1-4 and 6-7 of the original SystemView anti-choking list are **historical**: every `CONFIG_SYSVIEW_*` / `CONFIG_APPTRACE_*` option they name has been removed from the tree, no OpenOCD session is involved in a capture, and the 12 KB "sweet spot" was already demoted by `0057`. They are kept below in one block only so a reader meeting an old capture log can identify what it was fighting. The **anti-windup guard (rule 5) survives unchanged** — it protects the flight schedule, not the tracer.

Historical guardrails (retired, do not apply):
1. `CONFIG_SYSVIEW_BUF_WAIT_TMO=0` / `CONFIG_APPTRACE_SV_BUF_WAIT_TMO=0` — never let the tracing engine halt a core on a full buffer.
2. `CONFIG_APPTRACE_PENDING_DATA_SIZE_MAX=65536` — 64 KB pending buffer in internal SRAM.
3. Disable `ISR_ENTER/EXIT/TO_SCHED` and `TIMER_*` events; keep only task execution events and user markers (~75 % bandwidth cut).
4. `esp sysview start` poll period must be `1`, never `-1` (unsigned `-1` = 49.7 days of no draining).
6. `adapter speed 20000` before a capture.
7. `trace_size_bytes` 12000-14000 to stop before the 16 KB TRAX buffer wraps.

Live guardrails:
1. **A producer never blocks.** `TRACE_START`/`TRACE_END` are lock-light and bounded: `trace_sd_end()` appends one 12-byte record and, on a full 4 MB PSRAM ring, **drops** it and latches `TRACE_STOP_REASON_RING_FULL`. Dropped records are always preferable to a stalled control loop — the same principle as historical rule 1, enforced in the tracer instead of in `sdkconfig`.
2. **The drain is a low-priority task.** `core/blackbox/trace_sd_task.cpp` (priority 1, core 0) copies 8 KB chunks and fsyncs only at close (`TRACE_SD_FSYNC_EVERY_BYTES = 0`); SD stalls therefore happen after the capture, never inside a flight loop.
3. **FreeRTOS Overrun / Anti-Windup Guard** (unchanged): any high-frequency task using `vTaskDelayUntil` must reset its schedule when lagging by more than 2 periods:
   ```cpp
   TickType_t now = xTaskGetTickCount();
   if((now - last_wake_time) > (period_ticks * 2)){
     last_wake_time = now;
   }
   vTaskDelayUntil(&last_wake_time, period_ticks);
   ```
4. **The trace build is a bench build.** `ENABLE_SD_TRACE = 0` in the flight environment, where the macros are inline no-ops; a trace build is never flashed for flight.

---

## 9. Marker Coverage Contract (added 2026-11-20)

The sections above mandate *how* a marker must be placed, but never required that every task *has* one. An audit of the tree found four Layer 4 workers (`CALIB_GYRO/ACCEL/MAG/BARO`) with no marker at all and one (`BLE_OTA`) named but unmarked, i.e. entire subsystems were invisible in the timeline while §6 implied full coverage. The following contract closes that hole. **It survives the 2026-12-12 teardown in meaning; only the macro spelling (`TRACE_START`/`TRACE_END`) and the owning file (`middleware/trace_sd.cpp`) changed — see `0058` §4.3.**

### Rule 1: One marker pair per `TaskIDs` entry
- Every value in `enum TaskIDs` (`include/config.h`) MUST have a `TRACE_START(<TASK>_ID)` / `TRACE_END(<TASK>_ID)` pair around its steady-state work.
- Enforcement: `src/middleware/trace_sd.cpp` holds `k_trace_task_names[]` plus
  `static_assert(sizeof(k_trace_task_names)/sizeof(k_trace_task_names[0]) == TASK_COUNT, ...)`.
  Adding a task ID without adding its name row is a **compile error**, not a silently unnamed channel.
- The table moved with the tracer: `ipc.cpp` no longer registers marker names at boot, so coverage is checked when the tracer compiles, not when the firmware boots.

### Rule 2: Blocking waits stay outside the marker
- A marker MUST NOT enclose a blocking call whose duration is scheduler idleness rather than work: `xQueueReceive` with a real timeout, `ulTaskNotifyTake(portMAX_DELAY)`, `vTaskDelay`, or any `portMAX_DELAY` wait.
- Event-driven tasks therefore open the marker **after** the blocking wait returns and close it before looping back. Rationale: the marker is a WCET/runtime instrument (§5 rule 1); wrapping a 20 ms or infinite block reports ~100 % CPU for a task that costs microseconds.
- Applied to `STATUS_LED` and `BLE_OTA` on 2026-11-20; doubly important now that one marker pair produces one trace row (a wrapped wait would inflate a record, not just a report row).

### Rule 3: Exactly one `TRACE_END` per `TRACE_START`, on every path
- Early-exit branches (`continue`, `break`, park-and-wait) MUST close the marker before leaving the iteration, or open it only after the exit test.
- Paths that can exit mid-iteration (`motor_task`, `sd_logger_task`, `ble_ota_task`) may therefore contain more `TRACE_END` statements than `TRACE_START` statements — that is legal; what matters is one-end-per-start **per executed path**.
- Removed `sd_logger_task.cpp` shutdown-path `SYSVIEW_END` that ran before that iteration's `SYSVIEW_START` (double-stop, corrupts the user-marker duration statistics). The SD tracer's `trace_sd_end()` consumes the latched start, so a stray end can no longer fabricate a record with a bogus duration.

### Rule 4: Task table must be large enough for every task (historical)
- `CONFIG_APPTRACE_SV_MAX_TASKS` MUST be ≥ 32 while the firmware runs 19 application tasks plus the IDF/BLE system tasks (`main`, `ipc0/ipc1`, `esp_timer`, `loopTask`, `btController`, `BTC_TASK`, NimBLE host).
- The ESP-IDF default was **16**. Beyond the limit `SYSVIEW_AddTask()` dropped the record: the task still appeared in the timeline (task IDs are TCB pointers) but **without a name and without its stack high-water mark** — and because the limit was consumed in creation order, the tasks dropped first were the ones created last: `FSM`, `MOTOR`, `EKF_YAW`, `EKF_ALTITUDE`, `SD_LOGGER`, `BLE_TELEM`, i.e. the flight-critical set.
- **Retired 2026-12-12 (`0058`)**: the option no longer exists. The equivalent guarantee is now compile-time and cannot regress at runtime — a missing `k_trace_task_names[]` row is a build error, and the task table written to SD is sized `TRACE_SD_TASK_COUNT == TASK_COUNT`.

### Rule 5: Coverage is per subsystem, not per flight path
- Calibration workers, OTA and the LED renderer are traced even though they never run during a flight: the trace is also the tool used to prove *why* something did not run, and an invisible task makes an invisible bug.
- This is why `[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]` is **retired** rather than merely amended: calibration workers carry their pair like every other task ID.

---

## 10. Cross-References & Traceability
- [[0058-systemViewTeardownPsramSdSoleTimingTransport]]: **the current architecture.** It deletes the SystemView/JTAG transport described in §2, §4 item 4, §7 and §8, moves the marker table into `middleware/trace_sd.cpp`, renames the macros to `TRACE_START`/`TRACE_END` (defined in `middleware/trace_hooks.h`), and names the PSRAM→SD tracer as the sole timing transport. §5 and §9 remain normative under this note's new naming.
- [[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]: measured the ceiling that motivated the deletion — 23.2k events/s, a 11.29 ms valid window, 16 KB TRAX wrapping in ~57 ms at 280 KB/s — and demoted the 12 KB sweet spot from a general recipe to a small-task-set recipe. Its §5 is the tracer design that survived.
- [[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]: retired in full by `0058`; its exclusion contradicts §9 Rule 5.

