#include "trace_sd_task.h"

#include "config.h"

#if ENABLE_SD_TRACE

#include <Arduino.h>
#include <cstdio>
#include <cstring>
#include <esp_heap_caps.h>
#include <esp_timer.h>

#include "middleware/ipc.h"
#include "middleware/sysview_tracing.h"
#include "middleware/trace_sd.h"
#include "core/blackbox/sd_logger_task.h"
#include "drivers/storage/sd_card_driver.h"

// =============================================================================
// PSRAM TRACE PUMP — PSRAM RING -> SD CONTAINER (trace build only)
// =============================================================================
// Structural twin of sd_logger_task (same skeleton: one low-priority task, an
// endless loop paced by vTaskDelayUntil, Serial.printf logging, spi_bus_mutex
// around every card access). Differences are dictated by the trace contract:
//   - single reader of the ring (trace_sd_read) -> no sector assembly buffer
//   - container layout written in order: header, task table, records, footer
//   - one capture per boot (autostart), then the task parks
//
// States:  RECORDING -> DRAINING -> CLOSED
//   RECORDING: terminal-condition check, then a bounded dump per wake
//   DRAINING : drain the remaining records (bounded by TRACE_SD_DRAIN_TIMEOUT_MS)
//   CLOSED   : footer written, container closed, ledger printed, task parks
// -----------------------------------------------------------------------------

// Card-absent retry cadence (C8: keep recording into PSRAM, try the file again).
constexpr uint32_t TRACE_SD_OPEN_RETRY_MS    = 2000;  // 16 pump periods of TRACE_SD_PUMP_PERIOD_MS
// Hard ceiling on the final drain: a 4 MB ring drains in ~2 s at the per-wake
// budget below, so this only fires when the card itself has stopped moving.
constexpr uint32_t TRACE_SD_DRAIN_TIMEOUT_MS = 10000;

enum TracePumpState : uint8_t {
  TRACE_PUMP_RECORDING = 0,
  TRACE_PUMP_DRAINING,
  TRACE_PUMP_CLOSED
};

// Pump-owned bookkeeping (single writer: this task).
struct TracePumpStats {
  uint32_t bytes_written;   // Container bytes handed to the card (header+table+records+footer)
  uint32_t bytes_since_sync; // C5: pumped bytes since the last periodic fsync
  bool     file_open;       // Container currently open
  bool     card_unusable;   // Open failure latched: stop trying to open this capture
  bool     write_failed;    // Trace write failure latched: stop the capture with ERROR
  bool     retry_logged;    // At most one "card absent" Serial line per capture
  char     file_name[40];   // "/sd/TRACE_xxxx.BIN" for the C9 close line
};
static TracePumpStats s_pump{};

// 8 KB drain buffer in internal SRAM, allocated once at task start (never in the
// pumping loop, conventions §2). Shared by every read/write of the capture.
static uint8_t* s_drain_buf = nullptr;

// ---- Card access (spi_bus_mutex is the bus owner, pattern from sd_logger) ----
static bool trace_pump_write(SDCardDriver* sd_driver, const uint8_t* data, size_t len){
  // A single fwrite can fail transiently while the card runs its internal GC or
  // answers a slow command; the flight logger never saw it because it writes
  // 512 B packets, ours writes 8 KB chunks at sustained rate. Retry only the
  // bytes that did not land (a short write already advanced the file), so a
  // retried chunk can never be written twice.
  constexpr uint8_t k_write_attempts = 3;
  size_t offset = 0;
  uint8_t attempt = 0;

  while(offset < len && attempt < k_write_attempts){
    if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
      offset += sd_driver->write_trace_bytes(data + offset, len - offset);
      xSemaphoreGive(spi_bus_mutex);
    }
    if(offset < len){
      ++attempt;
      if(attempt < k_write_attempts){
        Serial.printf("[TRACE] SD write attempt %u/%u failed (%u B left) - retrying\n",
                      static_cast<unsigned>(attempt), static_cast<unsigned>(k_write_attempts),
                      static_cast<unsigned>(len - offset));
        vTaskDelay(pdMS_TO_TICKS(20));
      }
    }
  }

  s_pump.bytes_written += static_cast<uint32_t>(offset);
  return (offset == len);
}

static bool trace_pump_sync(SDCardDriver* sd_driver){
  bool sync_ok = false;
  if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
    sync_ok = sd_driver->sync_trace_file();
    xSemaphoreGive(spi_bus_mutex);
  }
  return sync_ok;
}

static void trace_pump_close(SDCardDriver* sd_driver){
  if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
    sd_driver->close_trace_file();
    xSemaphoreGive(spi_bus_mutex);
  }
  s_pump.file_open = false;
}

// Container head: 64 B TraceHeader then the 20 B TraceTask table.
static bool trace_pump_write_container_head(SDCardDriver* sd_driver){
  TraceHeader header = {};
  memcpy(header.magic, TRACE_SD_MAGIC, sizeof(header.magic));
  header.version     = TRACE_SD_FORMAT_VERSION;
  header.record_size = TRACE_SD_RECORD_SIZE;
  header.task_count  = trace_sd_task_count();
  header.duration_ms = trace_sd_duration_ms();
  header.ring_bytes  = static_cast<uint32_t>(trace_sd_ring_bytes());
  header.start_us    = trace_sd_start_us();

  if(!trace_pump_write(sd_driver, reinterpret_cast<const uint8_t*>(&header), sizeof(TraceHeader)))
    return false;

  const uint16_t task_count = trace_sd_task_count();
  for(uint16_t task_id = 0; task_id < task_count; ++task_id){
    TraceTask task = {};
    task.id = static_cast<uint8_t>(task_id);
    trace_sd_get_task_name(task_id, task.name);
    if(!trace_pump_write(sd_driver, reinterpret_cast<const uint8_t*>(&task), sizeof(TraceTask)))
      return false;
  }

  return true;
}

// Reserve header+table+ring so FATFS never extends the file mid-drain. The footer
// may land 12 B past the preallocation when the ring was exactly full; the parser
// tolerates that (it locates the footer from the record count).
static bool trace_pump_preallocate(SDCardDriver* sd_driver){
  const uint32_t container_bytes = static_cast<uint32_t>(sizeof(TraceHeader)
    + static_cast<size_t>(trace_sd_task_count()) * sizeof(TraceTask)
    + trace_sd_ring_bytes());

  bool prealloc_ok = false;
  if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
    prealloc_ok = sd_driver->preallocate_trace(container_bytes);
    xSemaphoreGive(spi_bus_mutex);
  }
  return prealloc_ok;
}

// Opens the container once per capture (header + table + preallocation).
// Returns false while no usable card/file is available; the caller retries.
static bool trace_pump_open_container(SDCardDriver* sd_driver){
  if(s_pump.file_open) return true;
  if(s_pump.card_unusable) return false;

  char filename[40] = {0};
  bool open_ok = false;
  if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
    open_ok = sd_driver->open_trace_file(filename, sizeof(filename));
    xSemaphoreGive(spi_bus_mutex);
  }else{
    Serial.println("[TRACE] open skipped: spi_bus_mutex timeout");
  }

  if(!open_ok){
    if(!s_pump.retry_logged){
      s_pump.retry_logged = true;
      Serial.printf("[TRACE] SD card/file unavailable - capture continues into PSRAM, retrying every %u ms.\n",
                    static_cast<unsigned>(TRACE_SD_OPEN_RETRY_MS));
    }
    return false;
  }

  snprintf(s_pump.file_name, sizeof(s_pump.file_name), "%s", filename);
  s_pump.file_open = true;

  if(!trace_pump_write_container_head(sd_driver)){
    Serial.printf("[TRACE] Container head write failed on %s - capture kept in PSRAM only.\n", s_pump.file_name);
    trace_pump_close(sd_driver);
    s_pump.card_unusable = true;
    return false;
  }

  if(!trace_pump_preallocate(sd_driver))
    Serial.println("[TRACE] Container preallocation unavailable - continuing without reservation.");

  Serial.printf("[TRACE] Container opened: %s (header %u B, task table %u B, ring %u B)\n",
                s_pump.file_name,
                static_cast<unsigned>(sizeof(TraceHeader)),
                static_cast<unsigned>(trace_sd_task_count() * sizeof(TraceTask)),
                static_cast<unsigned>(trace_sd_ring_bytes()));
  return true;
}

// One dump step: pull one chunk out of the ring and hand it to the card.
// The ring read never nests inside spi_bus_mutex (producer path stays cheap).
static bool trace_pump_dump_once(SDCardDriver* sd_driver){
  const size_t got = trace_sd_read(s_drain_buf, TRACE_SD_CHUNK_BYTES);
  if(got == 0) return false;

  if(!s_pump.file_open)          // No container: the records are already lost, keep draining.
    return true;

  if(!trace_pump_write(sd_driver, s_drain_buf, got)){
    Serial.println("[TRACE] SD write failed - capture stopped with ERROR.");
    s_pump.card_unusable = true;
    s_pump.write_failed  = true;
    trace_sd_stop(TRACE_STOP_REASON_ERROR); // first terminal reason wins
    return false;
  }

  // C5: TRACE_SD_FSYNC_EVERY_BYTES == 0 means "fsync only at close".
  s_pump.bytes_since_sync += static_cast<uint32_t>(got);
  if constexpr(TRACE_SD_FSYNC_EVERY_BYTES > 0){
    if(s_pump.bytes_since_sync >= TRACE_SD_FSYNC_EVERY_BYTES){
      trace_pump_sync(sd_driver);
      s_pump.bytes_since_sync = 0;
    }
  }

  return true;
}

// Container tail: footer at the current position, fsync, close, C9 ledger line.
static void trace_pump_finalize(SDCardDriver* sd_driver){
  uint32_t stop_reason = trace_sd_stop_reason();
  if(stop_reason == TRACE_STOP_REASON_NONE) stop_reason = TRACE_STOP_REASON_ERROR; // never a valid footer value

  if(s_pump.file_open){
    TraceFooter footer = {};
    footer.records     = trace_sd_records();
    footer.dropped     = trace_sd_dropped();
    footer.stop_reason = stop_reason;

    if(!trace_pump_write(sd_driver, reinterpret_cast<const uint8_t*>(&footer), sizeof(TraceFooter)))
      Serial.println("[TRACE] Footer write failed - container may be truncated.");

    // Chop the preallocated tail so the card shows the true size (and no
    // uninitialised cluster content survives after the footer).
    const uint32_t exact_bytes = static_cast<uint32_t>(
        sizeof(TraceHeader) + static_cast<size_t>(trace_sd_task_count()) * sizeof(TraceTask)
        + static_cast<size_t>(trace_sd_records()) * sizeof(TraceRec) + sizeof(TraceFooter));
    if(xSemaphoreTake(spi_bus_mutex, pdMS_TO_TICKS(BUS_MUTEX_TIMEOUT_MS)) == pdTRUE){
      sd_driver->truncate_trace_file(exact_bytes);
      xSemaphoreGive(spi_bus_mutex);
    }

    trace_pump_sync(sd_driver);              // C5: fsync at close
    trace_pump_close(sd_driver);
    Serial.printf("[TRACE] Container closed: %u bytes, footer at %u B\n",
                  static_cast<unsigned>(exact_bytes),
                  static_cast<unsigned>(exact_bytes - sizeof(TraceFooter)));
  }

  Serial.printf("[TRACE] records=%u dropped=%u bytes=%lu file=%s stop=%u\n",
                static_cast<unsigned>(trace_sd_records()),
                static_cast<unsigned>(trace_sd_dropped()),
                static_cast<unsigned long>(s_pump.bytes_written),
                (s_pump.file_name[0] != '\0') ? s_pump.file_name : "(none)",
                static_cast<unsigned>(stop_reason));
  Serial.printf("[TRACE] ring=%u B level=%u B duration=%u ms\n",
                static_cast<unsigned>(trace_sd_ring_bytes()),
                static_cast<unsigned>(trace_sd_level()),
                static_cast<unsigned>(trace_sd_duration_ms()));
}

void trace_sd_task(void* arg){
  if(arg == nullptr) return;

  SDCardDriver* sd_driver = static_cast<SDCardDriver*>(arg);

  s_drain_buf = static_cast<uint8_t*>(heap_caps_malloc(TRACE_SD_CHUNK_BYTES, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
  if(s_drain_buf == nullptr){
    Serial.println("[TRACE] Pump buffer allocation failed - trace capture disabled.");
    // Park: we never suspend or delete ourselves (0042).
    for(;;) xTaskNotifyWait(0, 0, nullptr, portMAX_DELAY);
  }

  // Autostart (no button in v1): one capture per boot, delayed past the boot storm.
  vTaskDelay(pdMS_TO_TICKS(TRACE_SD_AUTOSTART_DELAY_MS));
  Serial.printf("[TRACE] Autostart after %u ms: arming capture\n",
                static_cast<unsigned>(TRACE_SD_AUTOSTART_DELAY_MS));

  if(!trace_sd_arm(0) || !trace_sd_begin()){
    Serial.println("[TRACE] Capture could not start (PSRAM ring unavailable) - pump parked.");
    for(;;) xTaskNotifyWait(0, 0, nullptr, portMAX_DELAY);
  }

  const TickType_t period_ticks     = pdMS_TO_TICKS(TRACE_SD_PUMP_PERIOD_MS);
  const TickType_t open_retry_ticks = pdMS_TO_TICKS(TRACE_SD_OPEN_RETRY_MS);
  const size_t high_water_bytes     = trace_sd_ring_bytes() * TRACE_SD_HIGH_WATER_PCT / 100;

  TracePumpState state = TRACE_PUMP_RECORDING;
  TickType_t last_wake_time  = xTaskGetTickCount();
  TickType_t last_open_tick  = xTaskGetTickCount();
  TickType_t drain_deadline  = 0;

  // First attempt at once: the card is usually already mounted by now (C8).
  trace_pump_open_container(sd_driver);

  while(true){
    TickType_t now = xTaskGetTickCount();
    if((now - last_wake_time) > (period_ticks * 2))
      last_wake_time = now;
    vTaskDelayUntil(&last_wake_time, period_ticks);

    if(state == TRACE_PUMP_CLOSED){
      // One capture per boot: idle forever (never suspend/delete ourselves, 0042).
      for(;;) xTaskNotifyWait(0, 0, nullptr, portMAX_DELAY);
    }

    SYSVIEW_START(TASK_SD_LOGGER_ID);

    now = xTaskGetTickCount();

    if(state == TRACE_PUMP_RECORDING){
      // 1) Terminal conditions, cheapest first: producer latch, pump latch, user
      //    button, high water, duration. All time math is uint32 subtraction
      //    (wrap-safe).
      const uint32_t pending_reason = trace_sd_pending_stop_reason();
      const uint32_t latched_reason = trace_sd_stop_reason();
      const uint32_t begin_us       = trace_sd_recording_start_us();
      const uint32_t now_us         = static_cast<uint32_t>(esp_timer_get_time());

      uint32_t reason = TRACE_STOP_REASON_NONE;
      const char* trigger = "none";
      if(pending_reason != TRACE_STOP_REASON_NONE){
        reason = pending_reason;                                   // RING_FULL
        trigger = "PSRAM ring full (producer latch)";
      }else if(latched_reason != TRACE_STOP_REASON_NONE){
        reason = latched_reason;                                   // latched by the pump
        trigger = "producer latch (ring full / explicit stop)";
      }else if(sd_stop_logging_requested){
        // POSTFLIGHT handshake (C11), sole manual-stop path by design: the trace
        // build is flashed only for data flights, and the FSM is the authority
        // for "this session is over" (POSTFLIGHT / CRASHED / FREEFALL all assert
        // the latch in fsm_on_state_transition). A 3 s button hold reaches the
        // pump through the FSM, not through a duplicate GPIO poll here.
        reason = TRACE_STOP_REASON_MANUAL;
        trigger = "FSM safe-shutdown latch (POSTFLIGHT/CRASHED/FREEFALL)";
        Serial.println("[TRACE] POSTFLIGHT requested via sd_stop_logging_requested - finalizing capture.");
      }else if(trace_sd_level() >= high_water_bytes){
        reason = TRACE_STOP_REASON_HIGH_WATER;
        trigger = "PSRAM high water";
      }else if(begin_us != 0 && (now_us - begin_us) >= (trace_sd_duration_ms() * 1000u)){
        reason = TRACE_STOP_REASON_DURATION;
        trigger = "duration elapsed";
      }

      if(reason != TRACE_STOP_REASON_NONE){
        trace_sd_stop(reason);
        Serial.printf("[TRACE] Stop detected (reason %u) trigger=%s at level %u B - draining\n",
                      static_cast<unsigned>(reason), trigger,
                      static_cast<unsigned>(trace_sd_level()));
        // Last chance for the container: the capture may have ended card-less.
        if(!s_pump.file_open && !s_pump.card_unusable)
          trace_pump_open_container(sd_driver);
        drain_deadline = xTaskGetTickCount() + pdMS_TO_TICKS(TRACE_SD_DRAIN_TIMEOUT_MS);
        state = TRACE_PUMP_DRAINING;
      }else{
        // Card retry cadence while C8 recording continues (records stay in PSRAM).
        if(!s_pump.file_open && !s_pump.card_unusable && (now - last_open_tick) >= open_retry_ticks){
          last_open_tick = now;
          trace_pump_open_container(sd_driver);
        }

        // 2) Bounded dump: at most TRACE_SD_MAX_CHUNKS_PER_WAKE chunks per wake.
        uint8_t chunks = 0;
        while(s_pump.file_open &&
              trace_sd_level() >= TRACE_SD_DUMP_TRIGGER_BYTES &&
              chunks < TRACE_SD_MAX_CHUNKS_PER_WAKE){
          if(!trace_pump_dump_once(sd_driver)) break;
          ++chunks;
          if constexpr(TRACE_SD_THROTTLE_PUMP)
            vTaskDelay(pdMS_TO_TICKS(TRACE_SD_THROTTLE_DELAY_MS)); // drill only: fall behind on purpose
        }
      }
    }

    if(state == TRACE_PUMP_DRAINING){
      // 3) Post-stop drain: loop until the ring is empty, one wake's budget at a
      //    time so the pump never starves the IDLE task. ERROR if the card stalls
      //    past the deadline.
      uint8_t chunks = 0;
      while(trace_sd_level() > 0 && chunks < TRACE_SD_MAX_CHUNKS_PER_WAKE){
        if(!trace_pump_dump_once(sd_driver)) break; // write failure or empty
        ++chunks;
      }

      const bool drained = (trace_sd_level() == 0);
      const bool stalled = s_pump.write_failed
                        || (static_cast<int32_t>(xTaskGetTickCount() - drain_deadline) >= 0);

      if(drained || stalled){
        if(stalled && !drained){
          Serial.printf("[TRACE] Drain incomplete with %u B still queued - closing with ERROR.\n",
                        static_cast<unsigned>(trace_sd_level()));
          trace_sd_stop(TRACE_STOP_REASON_ERROR);
        }
        trace_pump_finalize(sd_driver);
        state = TRACE_PUMP_CLOSED;
      }
    }

    SYSVIEW_END(TASK_SD_LOGGER_ID);
  }
}

#endif // ENABLE_SD_TRACE
