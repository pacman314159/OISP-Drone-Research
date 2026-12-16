#pragma once
#include <cstdint>
#include <cstddef>
#include "platforms/hal/hal_i2c.h"

// Completion callback of the MPU6050 burst (the only asynchronous transfer on
// port 0). success: true when the burst completed with ACK.
typedef void (*imu_burst_cb_t)(bool success, void* user_arg);

// IDF master-bus interface. It extends HAL_I2C because in this mode the IDF
// driver owns port 0 (Arduino Wire cannot share it): the blocking register API
// is served by the same bus object, and only the IMU burst is asynchronous.
class HAL_I2C_IDF : public HAL_I2C {
public:
  ~HAL_I2C_IDF() override = default;

  virtual bool init(uint32_t frequency_hz = 400000) = 0;

  // Kick the IMU burst and return immediately; cb runs in I2C ISR context.
  // Valid only for the device attached with attach_imu_burst_device().
  virtual bool imu_burst_start(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len,
                               imu_burst_cb_t cb, void* user_arg) = 0;

  // Install the hardware completion callback of the single async device.
  virtual bool attach_imu_burst_device(uint8_t dev_addr, imu_burst_cb_t cb, void* user_arg) = 0;

  // Reset a stuck bus after a missing completion. Device handles stay valid.
  virtual bool bus_reset() = 0;
};

// Global Target Bus Accessor for the IDF interface (same bus object as get_i2c0_bus())
HAL_I2C_IDF& get_i2c0_bus_idf();
