---
id: "0058"
title: "SystemView Deleted: PSRAM-SD Tracer Is the Sole Timing Transport"
author: "Drone Research Team / OpenCode"
date: 2026-12-12
time: 10:00:00 +07:00
tags: ["#zettelkasten", "#firmware", "#profiling", "#fc_v01", "#trace_sd", "#psram", "#sd", "#sysview", "#openocd", "#jtag", "#freertos"]
references:
  - "[[0006-taskCreationConfigEnumsAndTaskArgsPassingDecision]]"
  - "[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]"
  - "[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]"
  - "[[0049-firmwareRefactoringAuditSessionSummaryAndVerification]]"
  - "[[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]"
  - "[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]"
---

# Zettel 0058: SystemView Deleted: PSRAM-SD Tracer Is the Sole Timing Transport

## 1. Metadata & Scope
- **ID**: `0058`
- **Author**: Drone Research Team / OpenCode
- **Date**: 2026-12-12 — **Time**: 10:00:00 +07:00
- **Status**: Approved by the owner (teardown plan approved 2026-12-12). Implemented in the same change as this note.
- **Supersedes (Gate A, `.agents/AGENTS.md` §0)**: `[[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]` §2 (JTAG/OpenOCD capture tier), §3 (`sysview_tracing.*` middleware), §7 (SystemView analyzer suite), §8 (anti-choking `sdkconfig` guardrails), §9 Rule 4 (`CONFIG_APPTRACE_SV_MAX_TASKS`); and `[[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]` in full. The *measurement rules* of `0007` §5 and the *marker-coverage contract* of `0007` §9 Rules 1-3 and 5 survive unchanged — only their macro spelling changed.
- **Scope**: the firmware's **timing instrumentation transport** (Layer 3 middleware + the `core/blackbox` pump task), the trace analyzer assets, and the documents that describe them. No change to any flight loop's work, to the 100 Hz blackbox record format, or to the 5-gate pre-flight pipeline.
- **Plan of record**: `C:\Users\Admin\.commandcode\plans\2026-12-12-systemview-teardown.md` (approved). This note is the architectural record of its Steps 1-3.

---

## 2. Problem & Context

`FC_v01` ran **two mutually exclusive timing transports** behind two compile-time flags (`ENABLE_SYSVIEW_TRACING`, `ENABLE_SD_TRACE`): SEGGER SystemView streamed over the ESP32-S3 on-chip USB-JTAG/TRAX interface, and the PSRAM ring flushed to microSD (`[[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]` §3.5).

Three findings made the pair untenable:

1. **TRAX has a measured ceiling and it is far below full-system statistics.** `0057` measured 23.2k events/s on core 0 with a **11.29 ms** valid window before host-side corruption; a dual-core stream at ~280 KB/s wraps the 16 KB TRAX buffer in ~57 ms. The "12 KB sweet spot" (`0007` §4, §8 rule 7) is a *small-task-set* recipe, not a full-system one. Captures over ≥10⁴ loop iterations were simply not obtainable over JTAG.
2. **The PSRAM→SD path is bench-proven.** TRC_0008: 20 s capture, **47,216 records (~2,360 records/s), dropped = 0**, 4 MB PSRAM ring, SD flush after capture — never inside a flight loop (`0057` §5).
3. **The "SystemView" naming was a lie in the live path.** Since the escalation, `SYSVIEW_START`/`SYSVIEW_END` already routed to `trace_sd_start/end`; `middleware/sysview_tracing.{h,cpp}` survived only as a transport selector plus a marker-name table, and the SD path borrowed that translation unit only because `sdkconfig` still advertised `CONFIG_APPTRACE_SV_ENABLE`. Flight code therefore referenced a third-party transport it did not use, and every reader had to know which of two paths was live before trusting a marker.

Keeping a dead transport behind a flag is not free: it keeps a whole vocabulary, a second `sdkconfig` dialect and a compiler-visible second path alive, and it makes the surviving path look optional.

---

## 3. Decision

**The SEGGER SystemView / JTAG-TRAX transport is deleted outright. The PSRAM→SD tracer is the sole timing transport in `FC_v01`.**

1. **Deletion, not disablement.** No SEGGER SystemView code, no apptrace destination, no SystemView analyzer, and no SystemView-named macro remains in the firmware. Nothing is kept "for later" behind a flag.
2. **One flag.** `include/config.h` keeps only `ENABLE_SD_TRACE`; `ENABLE_SYSVIEW_TRACING` and the "never set both" selector wording are gone.
3. **The marker API is renamed to say what it does.** `SYSVIEW_START/END` → `TRACE_START/TRACE_END` at all 19 task-file call sites. The macros are the tracer's public API, not a third-party product's.
4. **Marker naming is owned by the tracer.** `k_trace_task_names[]` and its `static_assert` live solely in `middleware/trace_sd.cpp`. `ipc.cpp` no longer registers markers at runtime (`sysview_init_markers()` is gone), so there is no boot-order coupling between IPC and the trace path.
5. **Retired analyzer IDs are never reused.** The SVD/SVC artifact prefixes are retired in the analyzer ledger; the JTAG captures stay in the graveyard, not in the live data tree.
6. **Historical text stays historical.** The competition documents (OISP report, poster, speech) still describe the SystemView captures that were valid at the time; they are intentionally **not** rewritten.

---

## 4. Code Contract (what must remain true)

### 4.1 Transport selection
- `include/config.h` exposes the single flag `ENABLE_SD_TRACE` (flight env `0`; trace env `1`). There is no second selector.
- `middleware/trace_hooks.h` is the only instrumentation include for task code:
  - `ENABLE_SD_TRACE == 1` → `TRACE_START(id)` / `TRACE_END(id)` expand to `trace_sd_start((uint16_t)(id))` / `trace_sd_end((uint16_t)(id))`;
  - otherwise both are inline no-ops, so the flight binary carries no trace cost and no dead symbols.
- `sdkconfig.defaults` (and the generated `sdkconfig.fc-v01`, `sdkconfig.fc-v01-ota`) carry explicit `CONFIG_APPTRACE_DEST_NONE=y`, `CONFIG_APPTRACE_SV_ENABLE=n`, `CONFIG_SYSVIEW_ENABLE=n`. These overrides exist so an ESP-IDF default cannot silently re-enable JTAG tracing.

### 4.2 Measurement semantics (inherited from `0007` §5 — unchanged)
- **Full-loop iteration boundary**: `TRACE_START(id)` opens the marker immediately before the iteration's work and `TRACE_END(id)` closes it after the work, so the recorded duration includes internal I2C/SPI yields and preemptions. Runtime, average and WCET are measured **only** across a complete `TRACE_START → TRACE_END` pair, never over fragmented sub-slices.
- **Period & frequency**: computed from consecutive full-loop **starts**.
- **Jitter**: standard deviation σ of the full-loop period.
- **Units**: durations in microseconds (µs), frequencies in hertz (Hz), never mixed.
- **Blocking waits stay outside the marker** (`0007` §9 Rule 2): a `portMAX_DELAY`/timed-queue/delay wait is scheduler idleness, not work.
- **Exactly one `TRACE_END` per `TRACE_START` per executed path** (`0007` §9 Rule 3); early exits close the marker before leaving the iteration.

### 4.3 Marker coverage rule
- Every value of `enum TaskIDs` (`include/config.h`) MUST carry a `TRACE_START(<TASK>_ID)` / `TRACE_END(<TASK>_ID)` pair **and** a matching name row in `k_trace_task_names[]` (`src/middleware/trace_sd.cpp`).
- Enforcement is a compile-time `static_assert` in `trace_sd.cpp` (`sizeof(k_trace_task_names)/sizeof(k_trace_task_names[0]) == TASK_COUNT`). Adding a task ID without a name row is a **build error**, not a silently unnamed trace channel. This replaces the `sysview_tracing.cpp` assert one-for-one — the rule moved with the table, it did not weaken.
- Coverage is per subsystem, not per flight path (`0007` §9 Rule 5): calibration workers are traced too, since the trace is also the tool that proves *why* something did not run.

### 4.4 Record & capture path (unchanged by the teardown)
- `TraceRec` is 12 packed bytes: `start_us`, `end_us`, `task_id`, `start_core`, `end_core` (`middleware/trace_sd.h`). One record per **completed** iteration; a task that never reaches `TRACE_END` produces no record.
- `trace_sd_start()` is a cheap latch in internal RAM; `trace_sd_end()` appends one record to the 4 MB PSRAM ring (2 MB runtime fallback) and never blocks — a full ring drops the record and latches `TRACE_STOP_REASON_RING_FULL`.
- The capture is armed by `trace_sd_arm()` and only records after `trace_sd_begin()`; `core/blackbox/trace_sd_task.cpp` is the single pump/consumer that writes `[header][task table][records][footer]` to SD in 8 KB chunks and fsyncs at close.
- Host-side parsing and verdicts: `analyzers/lib/trace_sd.py`.
- The trace environment is a **bench environment**: `ENABLE_SD_TRACE=0` in the flight env, and a trace build is never flashed for flight (`0057` §5.3 M5).

---

## 5. What Was Deleted

| Area | Removed |
|---|---|
| Firmware middleware | `src/middleware/sysview_tracing.h`, `src/middleware/sysview_tracing.cpp` (transport selector, `k_marker_names[]`, `sysview_init_markers()`) |
| Firmware call sites | `sysview_init_markers()` call + include in `src/middleware/ipc.cpp`; `SYSVIEW_START/END` spelling in 19 task files and in `trace_sd` comments |
| Firmware config | `ENABLE_SYSVIEW_TRACING` in `include/config.h`; the APPTRACE/SYSVIEW block in `sdkconfig.defaults` (replaced by `DEST_NONE`/`SV off` overrides); same overrides in the generated `sdkconfig.fc-v01` and `sdkconfig.fc-v01-ota`; legacy-path comment in `platformio.ini` |
| Analyzers | `tools/sysview_report.py`, root `sysview_core0_analyzer.py` / `sysview_dual_core_analyzer.py`, `data/SVD_0000..0007.SVDat`, `data/SVC_0000..0002.csv`, `artifacts/legacy/sysview/`, the untracked retired `SysView data/` and `binary_black_box_data/` trees |
| Analyzer ledger | SVD/SVC prefix rows and the SystemView parser/tool rows in `analyzers/INDEX.md` + `analyzers/AGENTS.md` — prefixes **retired, never reused**; root `.agents/AGENTS.md` drops the SystemView CSV parser mention |
| Documentation | `0007` §2/§3/§7/§8/§9 Rule 4 marked historical; `0041` retired; `0057` capture procedure and `sdkconfig` contract marked historical; this note |

Not deleted, deliberately: the OISP competition report/poster (historical text describing the captures valid at their date) and `analyzers/archive/migration/*` (the graveyard stays).

---

## 6. Verification

- **Verified as part of the same change, not by this note.** The code worker that executes the teardown holds the gate and its evidence; no build number, size figure or commit id is invented or quoted here. The gate is §Verification of the approved plan `C:\Users\Admin\.commandcode\plans\2026-12-12-systemview-teardown.md`: `pio run -j 2` for both environments must be SUCCESS (RAM/flash compared against the 866 KB baseline), and a grep for `sysview|APPTRACE` across `firmware/FC_v01/src`, `include`, `sdkconfig*` and `platformio.ini` must return zero hits, with the generated sdkconfigs showing `APPTRACE_SV_ENABLE` unset/`n`.
- **Analyzer regression**: the SD parser verdict path (`analyzers/lib/trace_sd.py`) is unaffected by the deletions — it never read SystemView CSV. The reference capture remains TRC_0008 (20 s, 47,216 records, 0 dropped).
- **Vault audit**: 0 orphan notes, 0 broken wikilinks, `0058` present in the `documents/Firmware Structure.md` §8 index.

---

## 7. Consequences & Non-Goals

- **No JTAG escape hatch remains, by design.** Re-introducing SystemView or any TRAX-based transport is a **new decision** that must name this note (Gate A). It is not a config flag to flip.
- **TRAX evidence is not invalidated, only demoted.** `0057`'s bandwidth numbers and `0007` §4's wrap-around forensics remain the reason this decision exists; they are no longer a procedure anyone should follow.
- **Flight code is unchanged semantically.** The same iterations are wrapped by the same marker pairs at the same boundaries; only the macro name and the owning translation unit changed.
- **The trace stream is not the blackbox.** The 100 Hz flight blackbox stays advisory (`[[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]`) and must not inherit the trace path's rate, chunking or fsync policy, and vice versa.
- **One vocabulary from here on.** A reader who greps for SystemView in the firmware finds nothing; a reader who greps for SystemView in the *documents* finds history, labelled as such.

---

## 8. Cross-References & Traceability
- [[0007-systemViewTracingAndRTOSTimingAnalysisConventions]]: source of the measurement rules (§5) and the marker-coverage contract (§9) this note keeps verbatim in meaning; its JTAG capture tier, `sysview_tracing` middleware, analyzer suite and `sdkconfig` anti-choking guardrails are **historical** as of this note.
- [[0057-systemViewJtagShortSnapshotCeilingAndPsramSdEscalation]]: measured the TRAX bandwidth ceiling and escalated to PSRAM/SD — the direct cause of the deletion. Its §5 tracer design is the implementation this note now names as the only transport.
- [[0041-seggerSystemViewExclusionForSetupAndCalibrationTasks]]: **retired in full.** Its "zero SystemView instrumentation in calibration tasks" rule is subsumed by the per-`TaskIDs` coverage rule (§4.3): every task ID, calibration included, carries exactly one `TRACE` pair, which can only be correct if the marker wraps the iteration's work and not a settling delay.
- [[0056-loggingOptionalAdvisoryStorageHealthAndNonGatingFlightPolicy]]: SD logging is advisory and self-contained; the trace stream is a separate, bench-only high-rate channel.
- [[0049-firmwareRefactoringAuditSessionSummaryAndVerification]]: audit closeout whose SystemView instrumentation item (§2.2 item 7) is retired by this teardown.
- [[0006-taskCreationConfigEnumsAndTaskArgsPassingDecision]]: `TaskIDs` is the centralized enum whose membership defines marker coverage and the trace task table.
- **Code**: `include/config.h` (`ENABLE_SD_TRACE`), `src/middleware/trace_hooks.h` (macro contract), `src/middleware/trace_sd.{h,cpp}` (ring, ledgers, `k_trace_task_names[]` + `static_assert`), `src/core/blackbox/trace_sd_task.{h,cpp}` (SD pump), `src/middleware/ipc.cpp` (no trace registration), `analyzers/lib/trace_sd.py` (parser).
