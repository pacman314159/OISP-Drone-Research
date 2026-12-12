#include "middleware/trace_sd.h"

#include <Arduino.h>
#include <cstring>
#include <esp_heap_caps.h>
#include <esp_timer.h>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>

#include "middleware/critical_section.h"

// =============================================================================
// LAYER 3 MIDDLEWARE — PSRAM TRACE RING
// =============================================================================
// Producer/consumer split, single writer per task id, single consumer (pump):
//   - ring lives in PSRAM (4 MB, power-of-two, runtime fallback 2 MB)
//   - head/tail/ledgers live in internal SRAM as volatile counters
//   - the producer copies 12 bytes and advances head inside the codebase's
//     shared spinlock (SYS_ENTER_CRITICAL / critical_section.h), so the trace
//     path adds no new locking primitive and no unbounded latency.
// When the ring is full a record is dropped (never blocked): a dropped sample is
// preferable to a stalled 500 Hz control loop.
// -----------------------------------------------------------------------------

constexpr size_t TRACE_SD_RING_BYTES_FALLBACK = (2u << 20); // Retry size when the 4 MB ring cannot be honoured

// Per-task start snapshot, written by trace_sd_start and consumed by trace_sd_end.
struct TraceStartEntry {
  uint32_t start_us;   // esp_timer_get_time() low 32 bits at TRACE_START
  uint8_t  start_core; // xPortGetCoreID() at TRACE_START
  bool     valid;      // false = no unmatched start pending
};

// Task name table: one row per TaskIDs entry. The static_assert below turns
// "added a task but forgot to name its trace channel" into a compile error
// instead of a silently unnamed trace channel on the card.
static const char* const k_trace_task_names[TRACE_SD_TASK_COUNT] = {
  TASK_ACCEL_GYRO_DAQ_NAME,
  TASK_ACCEL_GYRO_PREPROCESS_NAME,
  TASK_BARO_DAQ_NAME,
  TASK_MAG_DAQ_NAME,
  TASK_MAG_PREPROCESS_NAME,
  TASK_BLE_TELEM_NAME,
  TASK_SD_LOGGER_NAME,
  TASK_BLE_OTA_NAME,
  TASK_FSM_NAME,
  TASK_STATUS_LED_NAME,
  TASK_CALIB_GYRO_NAME,
  TASK_CALIB_ACCEL_NAME,
  TASK_CALIB_MAG_NAME,
  TASK_CALIB_BARO_NAME,
  TASK_RC_RECEIVER_NAME,
  TASK_EKF_ROLL_PITCH_NAME,
  TASK_EKF_YAW_NAME,
  TASK_EKF_ALTITUDE_NAME,
  TASK_MOTOR_NAME
};
static_assert(sizeof(k_trace_task_names) / sizeof(k_trace_task_names[0]) == TASK_COUNT,
              "Every TaskIDs entry must have a trace task-table name (trace format v1).");

// ---- Ring storage (PSRAM) & indices (internal SRAM) -------------------------
static uint8_t* s_ring      = nullptr; // PSRAM ring base, allocated once at boot
static size_t   s_ring_size = 0;       // power-of-two bytes actually allocated
static uint32_t s_ring_mask = 0;       // s_ring_size - 1

static volatile uint32_t s_head = 0;    // monotonic byte counter, advanced by producers
static volatile uint32_t s_tail = 0;    // monotonic byte counter, advanced by the pump
static volatile uint32_t s_records = 0; // TraceRec entries stored since arm
static volatile uint32_t s_dropped = 0; // TraceRec entries dropped since arm

// ---- Capture state ----------------------------------------------------------
static volatile bool     s_armed = false;
static volatile bool     s_recording = false;
static uint32_t          s_duration_ms = 0;
static uint32_t          s_start_us = 0;
static volatile uint32_t s_begin_us = 0;
static volatile uint32_t s_stop_reason = TRACE_STOP_REASON_NONE;
static volatile uint32_t s_pending_stop_reason = TRACE_STOP_REASON_NONE;

static TraceStartEntry s_start_table[TRACE_SD_TASK_COUNT];

// Largest power of two <= v (0 stays 0). Keeps the ring index masking cheap.
static size_t round_down_pow2(size_t v){
  while(v & (v - 1)) v &= v - 1;
  return v;
}

bool trace_sd_init(void){
  if(s_ring != nullptr) return true; // idempotent: one allocation per boot

  // PSRAM diagnostics: if CONFIG_SPIRAM is off (stale sdkconfig.<env> overriding
  // sdkconfig.defaults) every allocation fails and this is the first visible sign.
  Serial.printf("[TRACE_SD] PSRAM heap: total %u B, free %u B, largest block %u B\n",
                static_cast<unsigned>(heap_caps_get_total_size(MALLOC_CAP_SPIRAM)),
                static_cast<unsigned>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)),
                static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM)));

  size_t want = round_down_pow2(static_cast<size_t>(TRACE_SD_RING_BYTES));
  if(want < 2 * sizeof(TraceRec)){
    Serial.printf("[TRACE_SD] Invalid ring request (%u bytes), trace disabled\n", static_cast<unsigned>(want));
    return false;
  }

  if(heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM) < want / 2){
    Serial.println("[TRACE_SD] WARNING: PSRAM heap looks disabled or exhausted - check "
                   "CONFIG_SPIRAM in sdkconfig.<env>; delete the generated sdkconfig to "
                   "re-apply sdkconfig.defaults.");
  }

  uint8_t* ring = static_cast<uint8_t*>(heap_caps_malloc(want, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));

  if(ring == nullptr){
    const size_t fallback = round_down_pow2(TRACE_SD_RING_BYTES_FALLBACK);
    if(fallback < want){
      Serial.printf("[TRACE_SD] %u-byte PSRAM ring unavailable, retrying with %u bytes\n",
                    static_cast<unsigned>(want), static_cast<unsigned>(fallback));
      want = fallback;
      ring = static_cast<uint8_t*>(heap_caps_malloc(want, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT));
    }
  }

  if(ring == nullptr){
    Serial.println("[TRACE_SD] FATAL: PSRAM ring allocation failed, trace disabled");
    return false;
  }

  s_ring      = ring;
  s_ring_size = want;
  s_ring_mask = static_cast<uint32_t>(want - 1);
  s_head      = 0;
  s_tail      = 0;
  s_records   = 0;
  s_dropped   = 0;

  Serial.printf("[TRACE_SD] PSRAM ring ready: %u bytes (%u records), largest free PSRAM block %u bytes\n",
                static_cast<unsigned>(want),
                static_cast<unsigned>(want / sizeof(TraceRec)),
                static_cast<unsigned>(heap_caps_get_largest_free_block(MALLOC_CAP_SPIRAM)));
  return true;
}

bool trace_sd_arm(uint32_t duration_ms){
  if(!trace_sd_init()) return false;
  if(duration_ms == 0) duration_ms = TRACE_SD_DURATION_MS;

  s_recording = false; // no producer races the reset below
  s_armed     = false;

  SYS_ENTER_CRITICAL();
  s_head    = 0;
  s_tail    = 0;
  s_records = 0;
  s_dropped = 0;
  SYS_EXIT_CRITICAL();

  memset(s_start_table, 0, sizeof(s_start_table));

  s_duration_ms         = duration_ms;
  s_start_us            = static_cast<uint32_t>(esp_timer_get_time());
  s_begin_us            = 0;
  s_stop_reason         = TRACE_STOP_REASON_NONE;
  s_pending_stop_reason = TRACE_STOP_REASON_NONE;
  s_armed               = true;

  Serial.printf("[TRACE_SD] Armed: duration %u ms, ring %u bytes\n",
                static_cast<unsigned>(s_duration_ms), static_cast<unsigned>(s_ring_size));
  return true;
}

bool trace_sd_begin(void){
  if(!s_armed || s_ring == nullptr) return false;
  if(s_recording) return true;  // idempotent
  if(s_stop_reason != TRACE_STOP_REASON_NONE) return false; // already stopped, needs a new arm

  memset(s_start_table, 0, sizeof(s_start_table));
  s_begin_us  = static_cast<uint32_t>(esp_timer_get_time());
  s_recording = true;
  Serial.println("[TRACE_SD] Recording started");
  return true;
}

void trace_sd_start(uint16_t task_id){
  if(!s_recording) return;                     // cheapest reject first (one volatile read)
  if(task_id >= TRACE_SD_TASK_COUNT) return;

  TraceStartEntry& entry = s_start_table[task_id];
  entry.start_us   = static_cast<uint32_t>(esp_timer_get_time());
  entry.start_core = static_cast<uint8_t>(xPortGetCoreID());
  entry.valid      = true;
}

void trace_sd_end(uint16_t task_id){
  if(!s_recording) return;
  if(task_id >= TRACE_SD_TASK_COUNT) return;

  TraceStartEntry& entry = s_start_table[task_id];
  if(!entry.valid) return;                     // stray END without START
  entry.valid = false;                         // one record per START/END pair

  TraceRec rec = {};
  rec.start_us   = entry.start_us;
  rec.end_us     = static_cast<uint32_t>(esp_timer_get_time());
  rec.task_id    = task_id;
  rec.start_core = entry.start_core;
  rec.end_core   = static_cast<uint8_t>(xPortGetCoreID());

  trace_sd_push(rec);
}

bool trace_sd_push(const TraceRec& r){
  if(!s_recording || s_ring == nullptr) return false;

  bool stored = false;

  // Producer critical section: 12-byte copy + head advance, bounded and short.
  // Reuses the codebase-wide spinlock (critical_section.h) on purpose: no new
  // locking primitive, no priority-inversion surprise against ring_buffer.h.
  SYS_ENTER_CRITICAL();
  {
    const uint32_t used = s_head - s_tail;

    if(used + sizeof(TraceRec) > static_cast<uint32_t>(s_ring_size)){
      s_dropped++;
      s_pending_stop_reason = TRACE_STOP_REASON_RING_FULL;
    }else{
      const uint32_t offset = s_head & s_ring_mask;
      size_t first = sizeof(TraceRec);
      if(offset + first > static_cast<uint32_t>(s_ring_size))
        first = static_cast<size_t>(s_ring_size - offset); // record straddles the wrap

      memcpy(&s_ring[offset], &r, first);
      if(first < sizeof(TraceRec))
        memcpy(&s_ring[0], reinterpret_cast<const uint8_t*>(&r) + first, sizeof(TraceRec) - first);

      s_head = s_head + static_cast<uint32_t>(sizeof(TraceRec));
      s_records++;
      stored = true;
    }
  }
  SYS_EXIT_CRITICAL();

  return stored;                               // never blocks: full ring = dropped record
}

size_t trace_sd_read(void* dst, size_t max_bytes){
  if(dst == nullptr || s_ring == nullptr) return 0;

  // Whole records only: the container is a fixed 12-byte grid.
  size_t n = max_bytes - (max_bytes % sizeof(TraceRec));
  if(n == 0) return 0;

  SYS_ENTER_CRITICAL();
  const uint32_t head = s_head;
  const uint32_t tail = s_tail;
  SYS_EXIT_CRITICAL();

  const size_t level = static_cast<size_t>(head - tail); // release/acquire pair
  if(level == 0) return 0;
  if(n > level) n = level;

  // Single consumer (pump): everything in [tail, tail + n) is below head, and the
  // producer never overwrites queued bytes, so the copy may run outside the lock.
  uint8_t* out = static_cast<uint8_t*>(dst);
  const size_t offset = static_cast<size_t>(tail) & s_ring_mask;
  size_t first = s_ring_size - offset;
  if(first > n) first = n;

  memcpy(out, &s_ring[offset], first);
  if(first < n) memcpy(out + first, s_ring, n - first);

  SYS_ENTER_CRITICAL();
  s_tail = tail + static_cast<uint32_t>(n);
  SYS_EXIT_CRITICAL();

  return n;
}

void trace_sd_stop(uint32_t reason){
  s_recording = false; // producers become no-ops from the next iteration on
  if(s_stop_reason == TRACE_STOP_REASON_NONE)
    s_stop_reason = reason;                    // first terminal reason wins

  Serial.printf("[TRACE_SD] Stopped: reason %u, records %u, dropped %u\n",
                static_cast<unsigned>(s_stop_reason),
                static_cast<unsigned>(s_records),
                static_cast<unsigned>(s_dropped));
}

uint32_t trace_sd_records(void){ return s_records; }
uint32_t trace_sd_dropped(void){ return s_dropped; }

size_t trace_sd_level(void){
  SYS_ENTER_CRITICAL();
  const uint32_t level = s_head - s_tail;
  SYS_EXIT_CRITICAL();
  return static_cast<size_t>(level);
}

size_t trace_sd_ring_bytes(void){ return s_ring_size; }
uint32_t trace_sd_duration_ms(void){ return s_duration_ms; }
uint32_t trace_sd_start_us(void){ return s_start_us; }
uint32_t trace_sd_recording_start_us(void){ return s_begin_us; }
uint32_t trace_sd_stop_reason(void){ return s_stop_reason; }
uint32_t trace_sd_pending_stop_reason(void){ return s_pending_stop_reason; }
bool trace_sd_is_armed(void){ return s_armed; }
bool trace_sd_is_recording(void){ return s_recording; }

uint16_t trace_sd_task_count(void){ return TRACE_SD_TASK_COUNT; }

void trace_sd_get_task_name(uint16_t task_id, char out[TRACE_SD_TASK_NAME_LEN]){
  if(out == nullptr) return;

  memset(out, 0, TRACE_SD_TASK_NAME_LEN);      // NUL-padded field, always terminated
  if(task_id >= TRACE_SD_TASK_COUNT) return;

  const char* name = k_trace_task_names[task_id];
  if(name == nullptr) return;

  size_t len = strlen(name);
  if(len > TRACE_SD_TASK_NAME_LEN - 1) len = TRACE_SD_TASK_NAME_LEN - 1; // truncate, format v1 width
  memcpy(out, name, len);
}
