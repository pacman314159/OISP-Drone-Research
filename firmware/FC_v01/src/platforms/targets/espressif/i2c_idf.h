#pragma once
#include "platforms/hal/hal_i2c_idf.h"
#include <driver/i2c_master.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>

class ESP32_I2C_IDF : public HAL_I2C_IDF {
public:
  ESP32_I2C_IDF(int port, int sda_pin, int scl_pin);
  ~ESP32_I2C_IDF() override;

  bool init(uint32_t frequency_hz = 400000) override;

  // Blocking register API (HMC5883L / BMP180). A bus created with
  // trans_queue_depth > 0 is asynchronous for every transfer and the IDF "flush"
  // helper does not count the direct-start path, so each blocking call waits on
  // its own device completion latch before returning.
  bool probe(uint8_t dev_addr) override;
  bool write_reg(uint8_t dev_addr, uint8_t reg_addr, uint8_t data) override;
  bool write_reg_multi(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len) override;
  bool read_reg(uint8_t dev_addr, uint8_t reg_addr, uint8_t* out_data) override;
  bool read_reg_multi(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len) override;

  // IMU burst API (MPU6050, the sole async device)
  bool imu_burst_start(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len,
                       imu_burst_cb_t cb, void* user_arg) override;
  bool attach_imu_burst_device(uint8_t dev_addr, imu_burst_cb_t cb, void* user_arg) override;
  bool bus_reset() override;

private:
  static constexpr size_t MAX_DEVICES       = 4;
  static constexpr size_t WRITE_STAGE_BYTES = 8;
  static constexpr int    XFER_TIMEOUT_MS   = 10;   // matches the Wire timeout of the sync implementation

  struct DeviceSlot {
    uint8_t                 addr{0};
    i2c_master_dev_handle_t handle{nullptr};
    SemaphoreHandle_t       done{nullptr};   // blocking-API completion latch
    imu_burst_cb_t          cb{nullptr};     // only the attached IMU device has one
    void*                   cb_arg{nullptr};
    ESP32_I2C_IDF*          owner{nullptr};
  };

  // ISR half of the completion path; runs in I2C ISR context (IRAM-safe build).
  static bool IRAM_ATTR on_trans_done_isr(i2c_master_dev_handle_t i2c_dev,
                                          const i2c_master_event_data_t* evt_data, void* arg);
  bool IRAM_ATTR dispatch_burst_done(bool success);

  DeviceSlot* slot_by_addr(uint8_t dev_addr);
  bool add_device(uint8_t dev_addr);
  bool register_completion_callback(DeviceSlot& slot);
  void drain_done(DeviceSlot& slot);
  bool wait_done(DeviceSlot& slot);

  int                     _port;
  int                     _sda_pin;
  int                     _scl_pin;
  uint32_t                _frequency_hz;
  bool                    _initialized;
  i2c_master_bus_handle_t _bus_handle{nullptr};
  DeviceSlot              _slots[MAX_DEVICES];
  size_t                  _slot_count{0};

  // Transfer targets that must outlive a non-blocking kick: the register address
  // of the live burst and the staging buffer of staged writes.
  uint8_t                 _burst_reg{0};
  uint8_t                 _write_stage[WRITE_STAGE_BYTES]{0};
  imu_burst_cb_t          _pending_cb{nullptr};
  void*                   _pending_arg{nullptr};
};
