#pragma once
#include <cstdint>
#include "config.h"

// =============================================================================
// PSRAM TRACE PUMP (trace build only, C10)
// =============================================================================
// Single reader/drainer of the PSRAM trace ring (middleware/trace_sd.h) and the
// only SD-card writer in the trace build: app.cpp creates this task INSTEAD of
// sd_logger_task so exactly one writer owns the card/FATFS.
//
// Creation parameters live here rather than in config.h because the trace work
// does not edit config.h; they mirror the plan (C1): priority 1, 8 KB stack,
// pinned to core 0 (avoids cross-core PSRAM cache questions in phase 1).
constexpr const char* TRACE_SD_PUMP_NAME       = "TRACE_SD";
constexpr uint32_t    TRACE_SD_PUMP_STACK_SIZE = 8192;
constexpr UBaseType_t TRACE_SD_PUMP_PRIORITY   = 1;
constexpr BaseType_t  TRACE_SD_PUMP_CORE       = 0;

// Autostart pump: waits TRACE_SD_AUTOSTART_DELAY_MS, arms one capture, drains it
// to /sd/TRACE_xxxx.BIN, closes and parks. arg = SDCardDriver*.
void trace_sd_task(void* arg);
