---
id: "0057"
title: "SystemView JTAG Capture Is a Short-Snapshot Tool; Full-System Statistics Require PSRAM/SD"
author: "Drone Research Team / OpenCode"
date: 2026-11-22
time: 00:25:00 +07:00
tags: ["#zettelkasten", "#firmware", "#profiling", "#fc_v01", "#sysview", "#openocd", "#jtag", "#freertos", "#bandwidth", "#sd"]
references:
  - "[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]"
  - "[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]"
  - "[[0052-ina226RemovalMatekPdbAndFiveGatePreflightPipeline]]"
  - "[[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]"
  - "[[0058-systemViewTeardownPsramSdSoleTimingTransport]]"
---

# Zettel 0057: SystemView JTAG Capture Is a Short-Snapshot Tool; Full-System Statistics Require PSRAM/SD

## 1. Metadata & Scope
- **ID**: `0057`
- **Author**: Drone Research Team / OpenCode
- **Date**: 2026-11-22 — **Time**: 00:25:00 +07:00
- **Status**: The PSRAM/SD escalation in §3.5 was proposed at that date and is **implemented and used on the bench** (see §5). The JTAG/SystemView *procedure* recorded below (§3.2-§3.3) is **historical since 2026-12-12**: the transport was deleted outright and the SD tracer is now the sole timing transport — see `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`. The measurements (§3.4, §3.5) remain the evidence that motivated that deletion.
- **Amends**: `[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]` — amends its hardware assumption (custom PCB native USB) and its "12 KB sweet spot" as a *general* recipe.
- **Superseded (capture tier) by**: `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]` — the JTAG ceiling concluded here is the reason SystemView was removed rather than kept behind a flag.
- **Scope**: bench profiling of `FC_v01` with SEGGER SystemView over the ESP32-S3 built-in USB-JTAG. Covers hardware wiring, firmware prerequisites, the capture procedure, and the measured bandwidth ceiling. No flight-code change.

---

## 2. Problem Statement & Context

- The last usable dataset (`[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]`, 2026-09-25) came from a **3-task, DAQ-only build**: 12 KB snapshot, ~26 ms of trace. Current firmware runs **19 task IDs with one `SYSVIEW` marker pair per ID** (`0007` §9), so its event rate is a different regime, not a scaled-up version of that dataset.
- **I2C1 is not free for USB.** The 2026-11-20 audit flipped `DISABLE_I2C1_FOR_JTAG` to `0` to "keep + reserve" I2C1 on GPIO19/20. Those pins are the ESP32-S3 USB D-/D+: the USB-JTAG peripheral stops enumerating. Restored to `1`.
- **Neither custom FC PCB exposes the native USB.** `FC_v01` routes IO19/IO20 to `/SDA1` and `/SCL1` (INA226); `FC_v02` routes them to `J6` (MX1.25, silkscreen "I2C1") with `R22`/`R23` = 10K pull-ups to 3V3. The working profiling hardware is the **ESP32-S3-DevKitC-1 native USB port**.
- **Observed 2026-11-22**: 12 KB *and* 4 KB capture requests both overran the 16 KB TRAX buffer. OpenOCD reported `Incomplete block` / `SEGGER: Unsupported predef event 0`, then crashed with an Xtensa assertion; the USB-JTAG adapter stayed wedged until a physical replug/power cycle.
- **Valid prefix of the last capture**: 262 events over **11.29 ms** on core 0 (**23.2k events/s**). Files written: 129,110 bytes core 0 and 20,267 bytes core 1. First corruption at ~4.9 KB of host output — i.e. the failure is in the host/USB path, well before the nominal 12 KB limit.

---

## 3. Core Decision & Specification

**Decision: treat JTAG SystemView capture as a short-snapshot forensics tool with a measured ceiling, never as the source of full-system statistics. Statistics over ≥1e4 loop iterations need a PSRAM burst buffer flushed to SD.**

### 3.1 Hardware Contract
- Use an **ESP32-S3-DevKitC-1**. Two USB cables: **UART/CP2102 on COM7**, plus the **native port labelled `USB`** (this one carries trace).
- Windows must enumerate `VID_303A&PID_1001` (`MI_00` = CDC, `MI_02` = JTAG). Device Manager shows *"USB JTAG/serial debug unit"*.
- On `libusb_open() failed` / `IN buffer overflow` / `IR capture error`: replug the native USB cable; power-cycle if it is still wedged. `pnputil /restart-device` needs admin.

### 3.2 Firmware Contract

> [!NOTE] Historical (retired 2026-12-12)
> Every `APPTRACE_*` / `SYSVIEW_*` `sdkconfig` option in this subsection no longer exists in the tree: the transport was deleted by `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`, and `sdkconfig` now pins `CONFIG_APPTRACE_DEST_NONE=y` / `CONFIG_APPTRACE_SV_ENABLE=n` / `CONFIG_SYSVIEW_ENABLE=n` so IDF defaults cannot re-enable it. Only the first bullet below still applies.

- `include/config.h`: `DISABLE_I2C1_FOR_JTAG 1`, so GPIO19/20 stay free for USB-JTAG (see §2, `[[0052-ina226RemovalMatekPdbAndFiveGatePreflightPipeline]]`).
- *(historical)* `sdkconfig`: `CONFIG_APPTRACE_DEST_JTAG=y`, `CONFIG_APPTRACE_SV_ENABLE=y`, `CONFIG_SYSVIEW_ENABLE=y`, `CONFIG_FREERTOS_USE_TRACE_FACILITY=y`, `CONFIG_APPTRACE_SV_MAX_TASKS=32`, `CONFIG_SYSVIEW_BUF_WAIT_TMO=0`, `CONFIG_APPTRACE_SV_BUF_WAIT_TMO=0`, `CONFIG_APPTRACE_PENDING_DATA_SIZE_MAX=65536`; ISR and timer events **off**.
- *(historical)* For full-system captures `CONFIG_APPTRACE_SV_EVT_TASK_START_READY_ENABLE` and `CONFIG_APPTRACE_SV_EVT_TASK_STOP_READY_ENABLE` must both be `n` — they reduce the highest-volume event class; `sdkconfig.defaults` carried `n`.
- *(historical)* The generated **`sdkconfig.fc-v01` and `sdkconfig.fc-v01-ota` persist and override `sdkconfig.defaults`** — change both, or delete them to regenerate.
- *(historical)* `sysview_init_markers()` registered IDs 1..19; every `TaskIDs` entry had a pair (`0007` §9). Registration is now compile-time: `k_trace_task_names[]` + its `static_assert` in `middleware/trace_sd.cpp`, with `TRACE_START/TRACE_END` (`trace_hooks.h`) as the call-site API.

### 3.3 Capture Procedure

> [!NOTE] Historical (retired 2026-12-12)
> This procedure and `analyzers/tools/sysview_report.py` are deleted. The live capture path is `trace_sd_arm()`/`trace_sd_begin()` → PSRAM ring → `core/blackbox/trace_sd_task.cpp` → SD, parsed by `analyzers/lib/trace_sd.py`; see `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]` and §5. Keep the rules below only as a record of what the JTAG tier cost.

- Build/flash over UART: `pio run -e fc-v01 -j 4 -v -t upload`.
- Let the FSM reach steady state (`PREFLIGHT`/`READY`; `DEVELOPMENT` also runs tasks, but SD logging is halted).
- From the capture directory: `openocd -f board/esp32s3-builtin.cfg -c "adapter speed 20000"`. 20 MHz is applied **before** the scan; 40 MHz produced IN buffer overflow and IR capture errors.
- Telnet `localhost 4444`, then: `esp sysview start file://core0.SVDat file://core1.SVDat 1 12000 -1` (only for a small task set), then `esp sysview stop`, and wait for `Tracing is STOPPED`.
- Export each `.SVDat` in SEGGER SystemView: **File → Export Data (Ctrl+E) → CSV**.
- *(deleted)* Analyze: `python analyzers\tools\sysview_report.py --core0 <c0.csv> --core1 <c1.csv> --output-dir <dir>`.
- **Rules**: argument 3 poll period is `1`, never `-1`. Do not attach GDB or issue `reset halt` — `esp sysview start` performs the halt/resume. In the tested OpenOCD build the 4th argument did **not** cap the host write: a 4 KB request produced 129 KB before the crash. Stop manually and expect a corrupt tail.

### 3.4 Measured Valid Window (2026-11-22, core 0 only)
- `EKF_ROLL_PITCH`: 6 loops, avg **435.7 µs**, WCET **505.0 µs**.
- `ACCEL_GYRO_PREP`: 6 loops, 72.3 µs, WCET 91.0 µs. `MOTOR`: 3 loops, 72.0 µs, WCET 78.0 µs.
- `MAG_DAQ`: 1 loop, 112.0 µs. `MAG_PREPROCESS`: 1 loop, 69.0 µs. `EKF_ALTITUDE`: 1 loop, 186.0 µs. `Idle`: 156 events.
- **Do not quote the report's frequency/jitter columns.** 3-6 loops, plus the analyzer's fallback clustering because its marker map still only knows the old three tasks. `ACCEL_GYRO_DAQ` was not in core 0's valid prefix.
- **What is valid**: marker names, task names, stack watermarks, per-iteration runtimes. The `0007` §5 measurement rules still apply — full-loop markers, microseconds and hertz, jitter = standard deviation of the full-loop period.

### 3.5 Bandwidth Ceiling & PSRAM/SD Escalation
- Measured **23.2k events/s on core 0**. An 8-byte packed record (`u32 t_us`, `u8 task_id`, `u8 event`, `u8 core`, `u8 flags`) gives ~186 KB/s; a full dual-core event stream is ~**280 KB/s**.
- A 16 KB TRAX buffer at 280 KB/s wraps in **~57 ms**; the observed valid window was **11.29 ms**. The 12 KB "sweet spot" is a *small-task-set* recipe, not a full-system recipe.
- For **≥1e4 loops**, use a PSRAM burst buffer (4-6 MB of the 8 MB OPI PSRAM) and flush to SD after capture. Rates: loop boundaries only ~5.1k ev/s = 41 KB/s (0.8 MB per 20 s); non-idle switches ~10k ev/s = 80 KB/s (1.6 MB per 20 s); all events ~35k ev/s = 280 KB/s (5.6 MB per 20 s).
- **SD path**: SPI at 20 MHz (`SD_SPI_FREQ_HZ=20000000`), 2.5 MB/s theoretical, 0.5-1.5 MB/s practical. The current SD logger writes 512 B per 10 ms = 51 KB/s with fsync spikes of 3-30 ms, so it **cannot** absorb the trace stream. A trace writer must use 8-16 KB chunks, a preallocated file, **no per-chunk fsync**, and a dropped-record counter.
- PSRAM is volatile: flush before power loss.

---

## 4. Cross-References & Traceability
- `[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]`: this note operationalizes its capture rules (poll period, halt ownership, tail sanitization) and amends its hardware and 12 KB assumptions.
- `[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]`: its calibration-marker exclusion is superseded in practice by `0007` §9 (one pair per task ID); calibration workers are dormant outside `CALIB`, so they do not affect this capture.
- `[[0052-ina226RemovalMatekPdbAndFiveGatePreflightPipeline]]`: the INA226 removal left I2C1 on GPIO19/20 — the reason `DISABLE_I2C1_FOR_JTAG` must stay `1`.
- `[[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]`: SD logging is advisory; the SD trace stream is a separate high-rate path, not the flight blackbox.
- `[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`: **supersedes this note's capture tier.** The ceiling measured in §3.5 is the reason the SEGGER/JTAG transport was deleted outright on 2026-12-12 and the PSRAM→SD tracer (§5) became the sole timing transport; the marker macros are now `TRACE_START`/`TRACE_END` and the JTAG capture procedure in §3.2-§3.3 is historical.
- **Code** *(as of 2026-11-22; `sysview_tracing.cpp` and `sysview_report.py` are since deleted, see `0058`)*: `include/config.h` (`DISABLE_I2C1_FOR_JTAG`), `sdkconfig.defaults` (+ generated `sdkconfig.fc-v01`, `sdkconfig.fc-v01-ota`), `src/middleware/sysview_tracing.cpp` (marker registry), `src/app/app.cpp` (spawn/steady state), `analyzers/tools/sysview_report.py` (marker map still limited to the original three tasks). Live path now: `src/middleware/trace_hooks.h`, `src/middleware/trace_sd.{h,cpp}`, `src/core/blackbox/trace_sd_task.{h,cpp}`, `analyzers/lib/trace_sd.py`.

---

## 5. Implementation plan snapshot — PSRAM burst trace logger (2026-11-22)

The original plan is preserved here after the `plans/` folder was retired. Paths are normalized to the 2026-12-12 `analyzers/` refactor. Status: **implemented on the bench**; TRC_0007–TRC_0012 were produced with it, and TRC_0008 (20 s, 47,216 records, 0 dropped) is the reference capture. This is the design that survived the 2026-12-12 teardown as the **only** timing transport (`[[0058-systemViewTeardownPsramSdSoleTimingTransport]]`).

### 5.1 Goal

- Capture **20 s** (default) or **100 s** of per-task timing with **zero dropped records**.
- Record only start time, end time, task, start core, end core — no sensor payload.
- Produce frequency, period median/p99/max, jitter σ, WCET and per-core runtime share on the host.
- Leave the flight firmware and its 100 Hz blackbox behaviour untouched.

### 5.2 Record

```c
struct TraceRec {          // 12 bytes, __attribute__((packed))
  uint32_t start_us;       // esp_timer_get_time() at TRACE_START
  uint32_t end_us;         // esp_timer_get_time() at TRACE_END
  uint16_t task_id;        // 0..18
  uint8_t  start_core;     // xPortGetCoreID() at START
  uint8_t  end_core;       // xPortGetCoreID() at END
};
```

- `TRACE_START` stores `start_us`/`start_core` in a 19-entry internal-RAM table; `TRACE_END` writes one combined record.
- Holding time = `end_us - start_us`; period = consecutive `start_us`; migration = `start_core != end_core`.
- 2,550 records/s × 12 B = **30.6 KB/s**; 20 s = 612 KB, 100 s = 3.06 MB; a 4 MB ring holds ~130 s.
- SD stalls happen after capture, never inside the flight loops.

Rejected: direct streaming to SD (fsync stalls), separate START/END records (pairing loss risk), scheduler switch hooks in phase 1 (~80 KB/s, conflicts with apptrace), larger JTAG captures (16 KB TRAX is the ceiling).

### 5.3 Milestones (as planned)

- **M1 — ring, file, parser**: trace constants in `config.h`; `src/middleware/trace_sd.h/.cpp` (PSRAM ring, start table, 4→2 MB fallback, SPSC head/tail in internal RAM, drop-never-block); SD trace-container methods in `sd_card_driver`; `src/core/blackbox/trace_sd_task.cpp` (priority 1, 8 KB stack, core 0, 8 KB chunks, fsync at close); `app.cpp` spawns the pump instead of `sd_logger_task`; `analyzers/lib/trace_sd.py` parses/validates and emits `trace_sd_report.md`, `trace_sd_table.csv`, `trace_sd_period_hist.png`.
- **M2 — markers and 20 s capture**: `TRACE_START/END` (then spelled `SYSVIEW_START/END`; renamed by `0058`) route to `trace_sd_start/end`; bench 10 s then 20 s full set; A/B tracing-on vs off within 1 %.
- **M3 — long run**: 100 s capture within the 4 MB ring; 100 Hz tasks reach ≈10⁴ loops.
- **M4 — optional context switches**: separate `PROFILE_SD_SWITCHES` flag; deferred.
- **M5 — document and freeze**: measured rates/drop counts recorded; flight env unchanged and trace env never flashed for flight.

### 5.4 Risks recorded at approval

- **PSRAM cache coherency**: pin producer and pump to core 0 in phase 1, use fences; fallback `esp_cache_msync`.
- **SD card quality**: cheap cards have long GC stalls; the burst design hides them, but verify a full 3–4 MB flush.
- **FATFS fragmentation**: preallocate the file; format FAT32 with 32 KB clusters.
- **Power loss**: PSRAM is volatile; data is durable only after the SD flush and `fsync`.
- **Hook cost**: `esp_timer_get_time()` + one 12-byte PSRAM write ≈ 0.3 % CPU at 2,550 records/s; verify by A/B.
- **Incomplete iteration**: a task that never reaches END produces no record; the parser warns on count mismatch.
- **Timestamp wrap**: 32-bit µs wraps at ~71 min; parser handles it; captures are <100 s.
- **FSM preflight**: skipping `sd_logger_task` may park the FSM in DEVELOPMENT on the bench; acceptable, note it in the run log.
