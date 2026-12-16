#pragma once
#include <cstdint>
#include <freertos/FreeRTOS.h>
#include <freertos/task.h>
#include "config.h"

#if (ENABLE_IMU_ASYNC_BURST)
#include "platforms/hal/hal_i2c_idf.h"

// =============================================================================
// LAYER 3 — IMU BURST COMPLETION BRIDGE (MPU6050 burst -> ACCEL_GYRO_DAQ)
// =============================================================================
// The I2C completion callback must live in Layer 3 (note 0001): the driver only
// moves bytes, the task owns scaling and publishing. The callback runs in ISR
// context, so it latches nothing but the transfer result and wakes the DAQ task.

// Attach the completion callback to the MPU6050 device of an initialised IDF bus.
bool imu_burst_bridge_init(HAL_I2C_IDF& bus);

// ACCEL_GYRO_DAQ registers its own handle once, before the first kick.
void imu_burst_bridge_bind_task(TaskHandle_t daq_task);

// Clear the completion state of the previous burst before a new kick.
void imu_burst_bridge_arm();

// Result of the armed burst: true when the callback reported a completed transfer.
bool imu_burst_bridge_completed();

// ISR completion callback handed to the driver (IRAM-safe, notify-only).
void IRAM_ATTR imu_burst_bridge_done(bool success, void* user_arg);

// Completion timeout: reset the bus and count the error. Caller holds i2c0_mutex.
void imu_burst_bridge_recover();

// Kick failure (nothing in flight): count the error, do not touch the bus.
void imu_burst_bridge_note_error();

// Errors since boot: read by the status task (no separate consumer task).
uint32_t imu_burst_bridge_error_count();
#endif
