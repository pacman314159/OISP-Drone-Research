#pragma once
#include <cstdint>
#include "config.h"

// =============================================================================
// TRACE HOOKS (C10) — the only timing transport is the PSRAM->SD profiler
// =============================================================================
// Every instrumented task iteration is wrapped in one TRACE_START(id) /
// TRACE_END(id) pair; id is a TaskIDs entry from config.h. Records go to the
// PSRAM ring in middleware/trace_sd.h and are drained by core/blackbox's pump
// task. With ENABLE_SD_TRACE=0 the hooks compile to no-ops, so call sites stay
// unconditional and the release build pays nothing.
//
// The macros MUST stay macros: ENABLE_SD_TRACE is a preprocessor flag (config.h)
// so the call sites never see the tracer's headers and cannot drift.

#if ENABLE_SD_TRACE
  #include "middleware/trace_sd.h"

  #define TRACE_START(id) trace_sd_start((uint16_t)(id))
  #define TRACE_END(id)   trace_sd_end((uint16_t)(id))
#else
  inline void TRACE_START(uint32_t task_id){ (void)task_id; }
  inline void TRACE_END(uint32_t task_id){ (void)task_id; }
#endif
