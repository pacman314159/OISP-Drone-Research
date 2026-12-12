#pragma once
#include <cstdint>
#include "config.h"

// =============================================================================
// TRACE TRANSPORT SELECTOR (C10)
// =============================================================================
// Exactly one timing transport is compiled in:
//   ENABLE_SYSVIEW_TRACING = 1 -> SEGGER SystemView markers over JTAG (legacy)
//   ENABLE_SD_TRACE        = 1 -> PSRAM ring drained to the SD card (on-board)
// Both flags in config.h, both default-off-except-one. Setting both is a build
// error by design: the two paths would double-instrument every task iteration.

#if ENABLE_SYSVIEW_TRACING && ENABLE_SD_TRACE
  #error "ENABLE_SYSVIEW_TRACING and ENABLE_SD_TRACE are mutually exclusive (C10)"
#endif

#if ENABLE_SYSVIEW_TRACING

  #if (defined(CONFIG_SYSVIEW_ENABLE) && CONFIG_SYSVIEW_ENABLE) || (defined(CONFIG_SEGGER_SYSVIEW_ENABLE) && CONFIG_SEGGER_SYSVIEW_ENABLE) || (defined(CONFIG_APPTRACE_SV_ENABLE) && CONFIG_APPTRACE_SV_ENABLE)
    #include "SEGGER_SYSVIEW.h"

    void sysview_init_markers();

    inline void SYSVIEW_START(uint32_t task_id){
      SEGGER_SYSVIEW_OnUserStart(task_id + 1);
    }

    inline void SYSVIEW_END(uint32_t task_id){
      SEGGER_SYSVIEW_OnUserStop(task_id + 1);
    }
  #else
    inline void sysview_init_markers(){}
    inline void SYSVIEW_START(uint32_t task_id){ (void)task_id; }
    inline void SYSVIEW_END(uint32_t task_id){ (void)task_id; }
  #endif

#elif ENABLE_SD_TRACE
  #include "middleware/trace_sd.h"

  // Legacy TU compatibility: sysview_tracing.cpp is keyed on the IDF CONFIG_*
  // SYSVIEW/APPTRACE macros rather than on ENABLE_SYSVIEW_TRACING, so while
  // sdkconfig still advertises apptrace that TU keeps compiling its marker
  // table. It therefore owns sysview_init_markers(); the SD path only declares
  // it (inherited from ipc.cpp init) and never calls a SEGGER function.
  #if (defined(CONFIG_SYSVIEW_ENABLE) && CONFIG_SYSVIEW_ENABLE) || (defined(CONFIG_SEGGER_SYSVIEW_ENABLE) && CONFIG_SEGGER_SYSVIEW_ENABLE) || (defined(CONFIG_APPTRACE_SV_ENABLE) && CONFIG_APPTRACE_SV_ENABLE)
    #include "SEGGER_SYSVIEW.h"
    void sysview_init_markers();
  #else
    inline void sysview_init_markers(){}
  #endif

  #define SYSVIEW_START(id) trace_sd_start((uint16_t)(id))
  #define SYSVIEW_END(id)   trace_sd_end((uint16_t)(id))

#else
  inline void sysview_init_markers(){}
  inline void SYSVIEW_START(uint32_t task_id){ (void)task_id; }
  inline void SYSVIEW_END(uint32_t task_id){ (void)task_id; }
#endif
