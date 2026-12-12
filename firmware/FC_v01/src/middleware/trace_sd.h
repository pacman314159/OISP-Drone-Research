#pragma once
#include <cstddef>
#include <cstdint>
#include "config.h"

// =============================================================================
// LAYER 3 MIDDLEWARE — PSRAM TRACE RING (PRODUCER) & SD DRAIN CONTRACT
// =============================================================================
// On-board replacement for the JTAG/SystemView transport (C10: the two paths are
// compile-time mutually exclusive, see middleware/sysview_tracing.h).
//
//   Producer path (any task, any core):
//     trace_sd_start(id) -> trace_sd_end(id)   [via SYSVIEW_START/SYSVIEW_END]
//   Consumer path (SD pump task only):
//     trace_sd_level() -> trace_sd_read()      -> SD card
//
// This module owns the ring, the ledgers and the on-disk container layout. It
// performs NO file I/O: the pump (core/blackbox) writes header, task table,
// records and footer to the card in this exact order:
//
//   [TraceHeader 64 B][TraceTask x task_count, 20 B each][TraceRec ...][TraceFooter 12 B]
//
// All multi-byte fields are little-endian (ESP32-S3 native), all records are
// packed. One allocation is made at boot (trace_sd_init) — no malloc in flight
// loops (coding conventions §2).

// One record per COMPLETED task iteration — 12 bytes
struct __attribute__((packed)) TraceRec {
  uint32_t start_us;   // esp_timer_get_time() at trace_sd_start
  uint32_t end_us;     // esp_timer_get_time() at trace_sd_end
  uint16_t task_id;    // 0..18 (TaskIDs enum in config.h)
  uint8_t  start_core; // xPortGetCoreID() at start
  uint8_t  end_core;   // xPortGetCoreID() at end
};
static_assert(sizeof(TraceRec) == 12, "TraceRec must be exactly 12 packed bytes (trace format v1)");

// File header — 64 bytes, at offset 0
struct __attribute__((packed)) TraceHeader {
  char     magic[4];        // "FCTR"
  uint8_t  version;         // 1
  uint8_t  record_size;     // 12
  uint16_t task_count;      // 19
  uint32_t duration_ms;     // planned capture duration
  uint32_t ring_bytes;      // actual PSRAM ring size
  uint32_t start_us;        // esp_timer at arm
  uint32_t reserved[11];    // pad to 64
};
static_assert(sizeof(TraceHeader) == 64, "TraceHeader must be exactly 64 packed bytes (trace format v1)");

// Task table: task_count entries immediately after the header
struct __attribute__((packed)) TraceTask {
  uint8_t  id;
  uint8_t  reserved[3];
  char     name[16];        // NUL-padded task name from TaskIDs
};
static_assert(sizeof(TraceTask) == 20, "TraceTask must be exactly 20 packed bytes (trace format v1)");

// Footer — last 12 bytes of the file
struct __attribute__((packed)) TraceFooter {
  uint32_t records;      // records successfully stored
  uint32_t dropped;      // records dropped because the ring was full
  uint32_t stop_reason;  // 0=duration, 1=manual, 2=ring_full, 3=high_water, 4=error
};
static_assert(sizeof(TraceFooter) == 12, "TraceFooter must be exactly 12 packed bytes (trace format v1)");

// Container vocabulary shared with the pump and the analyzers
constexpr char     TRACE_SD_MAGIC[4]        = {'F', 'C', 'T', 'R'};
constexpr uint8_t  TRACE_SD_FORMAT_VERSION  = 1;
constexpr uint8_t  TRACE_SD_RECORD_SIZE     = 12;
constexpr size_t   TRACE_SD_TASK_NAME_LEN   = 16;
constexpr uint16_t TRACE_SD_TASK_COUNT      = static_cast<uint16_t>(TASK_COUNT);

// Footer stop_reason codes
enum TraceStopReason : uint32_t {
  TRACE_STOP_REASON_DURATION   = 0, // planned duration elapsed
  TRACE_STOP_REASON_MANUAL     = 1, // user / FSM requested
  TRACE_STOP_REASON_RING_FULL  = 2, // producer dropped a record
  TRACE_STOP_REASON_HIGH_WATER = 3, // ring level reached TRACE_SD_HIGH_WATER_PCT
  TRACE_STOP_REASON_ERROR      = 4, // pump / SD failure
  TRACE_STOP_REASON_NONE       = 0xFF // nothing requested yet (not a valid footer value)
};

// ---- Lifecycle --------------------------------------------------------------
// Allocate the PSRAM ring (idempotent). Boot-time call only.
bool trace_sd_init(void);

// Reset counters/ledgers, latch the planned duration and mark the capture armed
// (armed != recording). duration_ms == 0 selects TRACE_SD_DURATION_MS.
bool trace_sd_arm(uint32_t duration_ms);

// Promote an armed capture to recording. Producers are no-ops until this runs.
// Idempotent; returns false when the module is not armed.
bool trace_sd_begin(void);

// Stop recording: producers become no-ops immediately. reason is one of
// TraceStopReason; the first terminal reason wins (later calls are ignored).
void trace_sd_stop(uint32_t reason);

// ---- Producer path (cheap, lock-light) --------------------------------------
// SYSVIEW_START target: latch start_us + start_core for this task id.
void trace_sd_start(uint16_t task_id);

// SYSVIEW_END target: emit exactly one TraceRec for the matching start.
void trace_sd_end(uint16_t task_id);

// Raw append of one record. Returns false without blocking when the ring is
// full (drops the record and latches stop_reason = RING_FULL).
bool trace_sd_push(const TraceRec& r);

// ---- Consumer path (SD pump task only, single reader) ----------------------
// Copy up to max_bytes of whole records out of the ring (oldest first) and
// release them. Returns the number of bytes copied (multiple of 12), 0 if empty.
size_t trace_sd_read(void* dst, size_t max_bytes);

// ---- Ledgers ----------------------------------------------------------------
uint32_t trace_sd_records(void);            // records successfully stored
uint32_t trace_sd_dropped(void);            // records dropped (ring full)
size_t   trace_sd_level(void);              // bytes currently queued (head - tail)
size_t   trace_sd_ring_bytes(void);         // actual PSRAM ring size (power of two)
uint32_t trace_sd_duration_ms(void);        // planned capture duration
uint32_t trace_sd_start_us(void);           // esp_timer low 32 bits latched at arm
uint32_t trace_sd_recording_start_us(void); // esp_timer low 32 bits latched at begin (0 before)
uint32_t trace_sd_stop_reason(void);        // terminal reason, NONE while running
uint32_t trace_sd_pending_stop_reason(void); // latched by the producer path (RING_FULL)
bool     trace_sd_is_armed(void);           // arm() done, begin() not necessarily
bool     trace_sd_is_recording(void);       // producers are currently writing

// ---- Task table helper ------------------------------------------------------
// task_count for the file header (== TASK_COUNT).
uint16_t trace_sd_task_count(void);

// Fill out[16] with the NUL-padded task name. Names longer than 15 characters
// are truncated (trace format v1 field width); unknown ids leave out zeroed.
void trace_sd_get_task_name(uint16_t task_id, char out[TRACE_SD_TASK_NAME_LEN]);
