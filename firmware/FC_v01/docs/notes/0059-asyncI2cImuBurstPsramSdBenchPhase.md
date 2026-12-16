---
id: "0059"
title: "Asynchronous I2C IMU Burst: ACCEL_GYRO_DAQ on the ESP-IDF Master Driver (MPU-only)"
author: "Drone Research Team / OpenCode"
date: 2026-12-13
time: 09:00:00 +07:00
tags: ["#zettelkasten", "#firmware", "#architecture", "#fc_v01", "#i2c", "#hal", "#imu", "#mpu6050", "#freertos", "#isr", "#espressif", "#trace_sd", "#psram", "#sd"]
references:
  - "[[0001-taskConfigMiddlewareIsrDecision]]"
  - "[[0002-taskEnumsAndHalAbstractionDecision]]"
  - "[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]"
  - "[[0017-bmp180TwoStepI2cTransactionAndBaroDaqArchitecture]]"
  - "[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]"
  - "[[0058-systemViewTeardownPsramSdSoleTimingTransport]]"
---

# Zettel 0059: Asynchronous I2C IMU Burst — ACCEL_GYRO_DAQ on the ESP-IDF Master Driver (MPU-only)

## 1. Metadata & Scope
- **ID**: `0059`
- **Author**: Drone Research Team / OpenCode
- **Date**: 2026-12-13 — **Time**: 09:00:00 +07:00
- **Status**: Implemented in the single `fc-v01` environment (2026-12-13). `ENABLE_SD_TRACE = 0`, so the tracer is not linked; the separate trace environment was dropped. The bench A/B verdict is **PENDING** and is a follow-up (§6 holds the gate, not the evidence).
- **Rule precedence (`.agents/AGENTS.md` §0)**: no gate (A/B/C) is invoked and nothing is superseded. This note is the first *use* of two standing rules at the HAL boundary — `[[0001-taskConfigMiddlewareIsrDecision]]` §2.B (asynchronous completion callbacks live in Layer 3) and `[[0002-taskEnumsAndHalAbstractionDecision]]` Rule 3 (an asynchronous I2C HAL at the boundary) — which until now had no real implementation behind them.
- **Scope**: the Layer 1 target I2C implementation (`src/platforms/targets/espressif/i2c_idf.*`, `i2c.*`), the Layer 2 MPU6050 driver, the Layer 3 completion bridge, the body of `accel_gyro_daq_task`, and the `include/config.h` switch that selects between them. MAG/BARO *semantics*, task periods and priorities, the trace record format and the blackbox path are out of scope.
- **Plan of record**: the approved 2026-12-13 phase-1 async-I2C implementation plan (IMU-only, ESP-IDF `driver/i2c_master.h`, TRACE A/B gate). The approved message flow is the archify artifact `analyzers/artifacts/0001_async_i2c_sequence.html`.

---

## 2. Problem & Context

**Measured, not assumed.** `ACCEL_GYRO_DAQ` (500 Hz) does not have a work problem, it has a waiting problem. From the TRC_0008 capture (20 s, 47,216 records, dropped = 0 — `[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]` §5) and the forensic breakdown in `[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]` §4.3:

1. **Runtime mean `1045 µs` of a `2000 µs` period** — `52.3 %` of core 1 is spent inside one iteration of a loop that is supposed to leave the core free for the attitude estimator and the motor loop.
2. **WCET `2177 µs`** — the worst iteration overruns the 2 ms period outright.
3. **Where the worst case goes** (0007 §4.3, on its `1678 µs` worst-case iteration): `826 µs` (`49.2 %`) blocked on `i2c0_mutex` behind `MAG_DAQ` while priority inheritance escalated it; `340 µs` (`20.3 %`) blocked inside the I2C hardware transfer; only `370 µs` (`22.0 %`) is real driver/compute work, plus `142 µs` (`8.5 %`) of preemption and ISR servicing.

That is `1166 µs` of `1678 µs` — roughly **70 %** of the worst iteration — spent waiting for a bus the task does not own. Today every transfer is Arduino `Wire`, blocking, under a global `i2c0_mutex`; the ~315–450 µs the 14-byte burst occupies on the wire is charged to the flight loop every 2 ms, and there is no way to spend it on anything else because the task cannot issue the next instruction until the burst drains.

**The async HAL was a name, not a behaviour.** `HAL_I2C_ASYNC` has been a declared contract since `0002` Rule 3 and a target implementation since the ESP32 target existed — but that implementation is a synchronous shim: `read_reg_multi_async()` performs a blocking `i2c_master_transmit_receive()` and then invokes the user callback *inline* before returning, adds and removes a device handle on every single transfer, and silently drops any payload of 15 bytes or more. Nothing in the firmware ever overlapped work with a transfer, and the completion-callback ownership rule of `0001` §2.B had no user. The pose was correct and the substance was missing; this note is about giving it substance rather than about a new interface.

---

## 3. Decision

**The MPU6050 14-byte burst (`0x3B`–`0x48`) in `ACCEL_GYRO_DAQ` becomes asynchronous on the ESP-IDF new `i2c_master` driver.**

1. **The mechanism is callback registration, not an API variant.** `i2c_master_register_event_callbacks()` installs `on_trans_done` once; from that point `i2c_master_transmit_receive()` on that device handle returns without waiting and the callback fires in ISR context. IDF 5.5.5 (pinned in `dependencies.lock`) ships exactly this; no `*_async()` function exists and none is invented.
2. **One asynchronous *transfer* per bus.** The MPU6050 is the only device whose transfer is asynchronous; HMC5883L and BMP180 are blocking. All three handles carry the driver's completion callback, because the blocking pair needs it to release its own latch — the IDF ISR dispatches by device address, and only the MPU slot dispatches the burst callback.
3. **Bus configuration**: port 0, GPIO 21/14, 400 kHz, `trans_queue_depth > 0` (2), `glitch_ignore_cnt = 7` — the pins, speed and pull-up behaviour do not change.
4. **The switch is independent and named for its scope.** `ENABLE_IMU_ASYNC_BURST` (default `1`) selects the IDF bus and the MPU burst; it no longer derives from `ENABLE_SD_TRACE`. Tracing is off in every build and the separate trace environment was dropped (2026-12-13): the async path ships in the single `fc-v01` environment.
5. **`Wire` and an IDF master bus cannot share port 0.** In IDF mode the whole `ESP32_I2C` target implementation moves onto the IDF bus (`HAL_I2C_IDF`, `ESP32_I2C_IDF`), and the HMC/BMP synchronous methods become blocking calls on their own handles. Because `trans_queue_depth > 0` makes every transfer on the bus queued, their blocking semantics are restored by waiting on a **per-device completion latch** released by that device's `on_trans_done` callback — the IDF bus-flush helper counts only the queue path and cannot be used for a transfer that starts directly from an idle bus (verified against the pinned `i2c_master.c`). The ISR dispatches by device address, so a completion can only release its own slot. Same registers, same transaction shapes, same task bodies. `Wire` survives only inside the `ENABLE_IMU_ASYNC_BURST == 0` branch.
6. **Handles are created once.** One bus, three device handles, all added at boot — the per-transfer `i2c_master_bus_add_device()` / `i2c_master_bus_rm_device()` churn disappears, and with it the truncation bug that made long payloads a silent failure mode.

---

## 4. Code Contract (what must remain true)

### 4.1 Bus, device and error-path ownership
- `i2c_new_master_bus()` once at init; `i2c_master_bus_add_device()` once per device (MPU, HMC, BMP). No handle creation or destruction inside a transfer.
- Recovery is bus-level: `i2c_master_bus_reset()`, never a device-level remove/re-add dance.
- The HAL contract is narrowed to what exists: `HAL_I2C_IDF` extends `HAL_I2C` and adds exactly `imu_burst_start()` (kick), `attach_imu_burst_device()` (marks the single burst device and installs its callback) and `bus_reset()`. The previous `read/write_reg_*_async()` fan-out is gone; the callback type is `imu_burst_cb_t(bool success, void* user_arg)`. Blocking devices get the driver completion callback only to release their per-slot latch. Payload length is honoured up to the driver's limit; the shim's `len ≥ 15` drop is gone.

### 4.2 `i2c0_mutex` is held across the whole async window
- The mutex is taken before the kick and released only after the sample is consumed (or the watchdog has fired): **kick → ISR completion → scale/push → give**. Never released at kick time.
- This is what keeps the design safe by construction: MAG/BARO can never observe a half-issued burst, and no driver below Layer 4 has to learn that transfers are asynchronous. Priority inheritance still binds whoever holds the mutex, but a boosted IMU task cannot make the wire go faster — the ISR, not the boosted task, ends the window. `[[0001-taskConfigMiddlewareIsrDecision]]` §2.D and §3 Rule 4 stay in force verbatim.
- The hold is now *mostly blocked wall-clock time* rather than CPU time — that is the point of the change, not a side effect. `[[0017-bmp180TwoStepI2cTransactionAndBaroDaqArchitecture]]` §2.A's mutex-budget rule (no multi-millisecond hold, the BMP conversion gap never under the lock) is unaffected and remains the reason the barometer is two-phase.

### 4.3 Exactly one outstanding transfer
- `i2c0_mutex` serialises every transfer on port 0, so at most one completion can be pending; each blocking call drains its device latch immediately before issuing and waits on it after, and the burst device is the only one with a burst callback.
- The 14-byte destination buffer is `s_async_burst`, a file-static in `mpu6050.cpp` — never a task stack frame that could block — and is not touched between the kick and the callback (the driver requires it stay valid and unmodified).

### 4.4 The ISR callback is latch + notify only
- Callback body: store the transfer result and `vTaskNotifyGiveFromISR()` on the ACCEL_GYRO_DAQ handle, then `portYIELD_FROM_ISR()` only when the notify requested a switch. The driver's ISR forwards nothing of ours, so the yield is explicit here. The driver writes the 14 bytes straight into the static burst buffer; the callback copies nothing. **No** float math, **no** scaling, **no** ring push, **no** logging, **no** non-`FromISR` FreeRTOS call.
- It is defined in Layer 3 (`src/middleware/imu_burst_bridge.cpp`), per `0001` §2.B and `Firmware Structure.md` §4 — not in the MPU6050 driver and not in the Layer 4 task file.
- `CONFIG_I2C_ISR_IRAM_SAFE=y` in `sdkconfig.defaults`: the callback and everything it touches must execute with the flash cache disabled. That is a build-config invariant, not a code-review habit. `IRAM_ATTR` is on both the declaration and the definition.
- A burst that NACKs or times out never reaches the callback (the IDF ISR fires `on_trans_done` only on `I2C_EVENT_DONE`); it takes the watchdog path below.

### 4.5 Watchdog: 1.5 periods, then reset and count
- No notification within 1.5 periods → `i2c_master_bus_reset()` **while `i2c0_mutex` is still held**, error counter increment, the sample is dropped, then the mutex is given. The give is the last statement on every path, so MAG/BARO can never observe a reset racing their in-flight transfer.
- A failed *kick* (nothing was ever in flight) increments the counter only — it does not reset a healthy bus.
- The counter is read by `ble_telem_task` (`imu_burst_bridge_error_count()`), which logs a delta line; there is no separate consumer task.

### 4.6 Layer discipline
- `MPU6050::start_burst_async()` kicks the burst and returns; scaling, filtering and publishing stay in Layer 4. `[0043]`'s rule that Layer 2 owns no flight-loop cadence and no math is intact, and the mutex bounding stays in `daq_tasks.cpp` (Layer 4), not in the driver.

---

## 5. Phase-1 Boundaries (explicit non-goals)

1. **No MAG/BARO async.** No second async device on port 0, no asynchronous BMP180 two-phase conversion, no asynchronous HMC read. Their transaction shapes and 100 Hz / 50 Hz cadences are untouched; only the entry point under them changes (blocking IDF call instead of `Wire`).
2. **No DRDY interrupt.** `IMU_MAG_DRDY_PIN` stays reserved; the wake source for the IMU task is the transfer-complete callback and nothing else.
3. **Tracing is off and the async path ships in `fc-v01`.** `ENABLE_SD_TRACE = 0` in every build; the tracer and the trace pump are not linked and `sd_logger_task` remains the SD writer. There is one environment pair (`fc-v01`, `fc-v01-ota`), both flight builds, both carrying the async burst (2026-12-13 owner decision). The bench A/B that would have preceded a flight flip is therefore a **follow-up**: either validate on the hover bench, or take one temporary local trace build for the measurement and revert `ENABLE_SD_TRACE` to 0 before committing.
4. **No trace or blackbox changes.** Marker pairs, the 12-byte `TraceRec`, the 4 MB PSRAM ring and the SD pump's 8 KB chunk / fsync-at-close policy are untouched (`0058` §4.2–4.4; `[0056]` advisory-logging boundary).
5. **No mutex-protocol redesign.** Still one `i2c0_mutex`, still bounded in Layer 4. No priority ceiling, no recursive lock, no per-bus split.

---

## 6. Verification (the gate) — TRACE A/B, PENDING

The gate is an **A/B on the same board**, and it is a follow-up to the shipped change (tracing is off in the committed tree):

1. Build both environments (`fc-v01`, `fc-v01-ota`); both carry the async burst.
2. For the measurement arm, temporarily set `ENABLE_SD_TRACE = 1` in a **local** build, flash the bench board and take a **20 s PSRAM→SD capture** (`TRACE_START/END` full-loop markers as-is); revert to 0 before committing. The baseline arm is TRC_0008.
3. Parse with `analyzers/lib/trace_sd.py` and read the full-loop `ACCEL_GYRO_DAQ` statistics per `0007` §5.

**Target table** (baseline figures quoted from TRC_0008 / `0007` §4.3):

| Metric | Baseline (TRC_0008) | Phase-1 target | Async measured |
|---|---|---|---|
| `ACCEL_GYRO_DAQ` runtime mean | 1045 µs | **< 100 µs** | PENDING |
| `ACCEL_GYRO_DAQ` WCET | 2177 µs | **< 500 µs** | PENDING |
| Period jitter σ | 163.9 µs | **< 100 µs** | PENDING |
| Core 1 occupancy | 52.3 % | **< 15 %** | PENDING |
| `MAG_DAQ` / `BARO_DAQ` WCET | 2987 / 2776 µs | no regression | PENDING |
| Watchdog errors / dropped records (20 s) | n/a (no watchdog) | 0 | PENDING |

- **The "Async measured" column is empty on purpose.** These are the numbers the bench run that closes this phase must produce; none of them is predicted, extrapolated or filled in here, and no build size, RAM/flash delta, commit id or capture ID is quoted anywhere in this note. When the capture exists it receives its own `TRC_` ID in the analyzer ledger, and the change that produces it completes this table — this note contributes the target, not the result.
- **Functional checks** (same gate): accel/gyro values match the sync path on a bench rotation (preprocess rings and EKF output sane, `dropped = 0` records); `grep -ri wire firmware/FC_v01/src` returns hits only inside the `ENABLE_IMU_ASYNC_BURST == 0` branch; `fc-v01` and `fc-v01-ota` build with the sync configuration (`ENABLE_IMU_ASYNC_BURST 0`) as well as the shipped one.
- **Vault audit**: `0059` present in `documents/Firmware Structure.md` §8, and every wikilink in this note resolves to an existing note file.

---

## 7. Consequences, Risks & Re-decision

- **What the change buys, if the A/B is green**: the flight loop stops paying for the wire. Kicking a 14-byte burst and waiting for a notification costs tens of microseconds of CPU; the ~315–450 µs of physical transfer happens while the task is blocked and the core is free. That is the difference between a 52 % core and a sensor loop that fits inside its budget (§6 targets).
- **Risk 1 — the mutex hold becomes longer in wall-clock terms even as the CPU cost collapses.** MAG/BARO queue behind a window they cannot inspect. This is accepted for phase 1 *because* the window is bounded by the watchdog (§4.5), and the A/B measures the MAG/BARO WCET side of the trade explicitly instead of assuming it.
- **Risk 2 — an ISR-context latch now sits on the critical path of every 2 ms iteration.** IRAM safety (`CONFIG_I2C_ISR_IRAM_SAFE`) is a build invariant; moving any work other than latch + notify into the callback would silently convert a scheduling problem into a cache-miss problem. §4.4 is the line that must not drift.
- **Tracing off means the A/B must be arranged deliberately.** The committed tree has no tracer; the measurement arm needs a temporary local `ENABLE_SD_TRACE = 1` build (§6). Until that capture exists, the async path is shipped on bench evidence of the design, not on a measured A/B — recorded here so no one mistakes the absence of a `TRC_` id for a green gate.
- **The async path is no longer a placeholder.** `HAL_I2C_IDF` now has a real implementation, reachable in the shipped environment, with a real completion callback in Layer 3, so nothing in the vault should describe it as a stub or as unused scaffolding. `documents/Firmware Structure.md` §2 (Layer 3) and §8 record the completion bridge and this decision; `.agents/AGENTS.md` never characterised the async path as fake — its trace rule stays true trivially (no build has the tracer).
- **Phase 2 is not authorized here.** MAG/BARO async conversion, DRDY wiring and any per-device async queueing need their own note; this one ends at one device, one burst, one bench.

---

## 8. Cross-References & Traceability
- [[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]: source of the measurement rules the A/B is read with (§5) and of the §4.3 forensic breakdown that justifies the change. Its contention figure (`826 µs` on the mutex vs `340 µs` on the wire vs `370 µs` of work) is the argument: the target is the *waiting*, not the work.
- [[0058-systemViewTeardownPsramSdSoleTimingTransport]]: defines the only timing transport that can judge this change — full-loop marker boundary (§4.2), 12-byte record and non-blocking ring (§4.4), PSRAM→SD capture path. Without it a 20 s, 47k-iteration A/B would not exist.
- [[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]: TRC_0008 (20 s, 47,216 records, dropped = 0) is the baseline arm.
- [[0001-taskConfigMiddlewareIsrDecision]]: §2.B places asynchronous completion callbacks in Layer 3 (this note gives that rule its first real callback), §2.D and §3 Rule 4 mandate the bus-mutex bounding that §4.2 keeps across the async window.
- [[0002-taskEnumsAndHalAbstractionDecision]]: Rule 3 (an asynchronous I2C HAL at the boundary, no target types in public signatures) is the mandate this note implements; Rules 5 and 7 (`vTaskDelayUntil`, task scoping) are unchanged. The HAL is named `HAL_I2C_IDF` because only the IMU burst is asynchronous.
- [[0017-bmp180TwoStepI2cTransactionAndBaroDaqArchitecture]]: the mutex-budget and pipelined-conversion model that keeps the barometer out of the mutex across its conversion gap — the reason BARO is not part of phase 1, and the budget MAG/BARO must still respect while queueing behind an async window.
- **Code**: `include/config.h` (`ENABLE_IMU_ASYNC_BURST`), `src/platforms/hal/hal_i2c_idf.h` (`imu_burst_cb_t`, `HAL_I2C_IDF`), `src/platforms/targets/espressif/i2c_idf.{h,cpp}` (bus + device handles, per-device completion latches, `on_trans_done_isr`, bus reset), `src/drivers/imu/mpu6050.{h,cpp}` (`start_burst_async()`, `s_async_burst`), `src/middleware/imu_burst_bridge.{h,cpp}` (latch + notify, error counter), `src/core/sensor/daq_tasks.cpp` (`accel_gyro_daq_task` kick/notify/watchdog), `src/core/telemetry/ble_telem_tasks.cpp` (counter consumer), `src/app/app.cpp` (bus → devices → callback registration → task start), `sdkconfig.defaults` (`CONFIG_I2C_ISR_IRAM_SAFE=y`).
- **Artifact**: `analyzers/artifacts/0001_async_i2c_sequence.html` — the approved message flow this note implements (mutex held, kick, hardware drains the burst, ISR latch, notify, push, release).
