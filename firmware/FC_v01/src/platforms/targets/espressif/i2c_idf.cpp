#include "platforms/targets/espressif/i2c_idf.h"
#include <esp_attr.h>
#include <esp_err.h>
#include <esp_log.h>
#include <cstring>
#include "config.h"

static const char* TAG = "ESP32_I2C_IDF";

// Port 0 device map (mirrors the driver constants; added once, never re-added).
static constexpr uint8_t I2C_ADDR_MPU6050  = 0x68;  // the single async device
static constexpr uint8_t I2C_ADDR_HMC5883L = 0x1E;
static constexpr uint8_t I2C_ADDR_BMP180   = 0x77;

ESP32_I2C_IDF::ESP32_I2C_IDF(int port, int sda_pin, int scl_pin)
  : _port(port), _sda_pin(sda_pin), _scl_pin(scl_pin), _frequency_hz(400000), _initialized(false){}

ESP32_I2C_IDF::~ESP32_I2C_IDF(){
  for(size_t i = 0; i < _slot_count; i++){
    if(_slots[i].handle != nullptr)
      i2c_master_bus_rm_device(_slots[i].handle);
    if(_slots[i].done != nullptr)
      vSemaphoreDelete(_slots[i].done);
    _slots[i] = DeviceSlot();
  }
  _slot_count = 0;

  if(_bus_handle != nullptr){
    i2c_del_master_bus(_bus_handle);
    _bus_handle = nullptr;
  }
  _initialized = false;
}

bool ESP32_I2C_IDF::init(uint32_t frequency_hz){
  if(_initialized) return true;
  _frequency_hz = frequency_hz;

  i2c_master_bus_config_t bus_config = {};
  bus_config.i2c_port = static_cast<i2c_port_num_t>(_port);
  bus_config.sda_io_num = static_cast<gpio_num_t>(_sda_pin);
  bus_config.scl_io_num = static_cast<gpio_num_t>(_scl_pin);
  bus_config.clk_source = I2C_CLK_SRC_DEFAULT;
  bus_config.glitch_ignore_cnt = 7;
  bus_config.trans_queue_depth = 2;   // required for the IMU burst; makes every transfer on this bus queued
  bus_config.flags.enable_internal_pullup = 1;

  esp_err_t err = i2c_new_master_bus(&bus_config, &_bus_handle);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "i2c_new_master_bus failed: %s", esp_err_to_name(err));
    _bus_handle = nullptr;
    return false;
  }

  // Device handles are created once here; no transfer path adds or removes devices.
  if(!add_device(I2C_ADDR_MPU6050) || !add_device(I2C_ADDR_HMC5883L) || !add_device(I2C_ADDR_BMP180)){
    ESP_LOGE(TAG, "device registration on port %d failed", _port);
    return false;
  }

  _initialized = true;
  return true;
}

bool ESP32_I2C_IDF::add_device(uint8_t dev_addr){
  if(_bus_handle == nullptr || _slot_count >= MAX_DEVICES) return false;
  if(slot_by_addr(dev_addr) != nullptr) return true;

  i2c_device_config_t dev_cfg = {};
  dev_cfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
  dev_cfg.device_address = dev_addr;
  dev_cfg.scl_speed_hz = _frequency_hz;

  DeviceSlot& slot = _slots[_slot_count];
  esp_err_t err = i2c_master_bus_add_device(_bus_handle, &dev_cfg, &slot.handle);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "add_device 0x%02X failed: %s", dev_addr, esp_err_to_name(err));
    slot.handle = nullptr;
    return false;
  }

  slot.addr = dev_addr;
  slot.owner = this;
  slot.done = xSemaphoreCreateBinary();
  if(slot.done == nullptr){
    ESP_LOGE(TAG, "no memory for the completion latch of 0x%02X", dev_addr);
    i2c_master_bus_rm_device(slot.handle);
    slot = DeviceSlot();
    return false;
  }

  _slot_count++;
  return register_completion_callback(slot);
}

// Every device handle gets the completion callback: for the attached IMU device it
// is the async completion, for HMC/BMP it releases the blocking latch. The IDF ISR
// dispatches by device address, so a completion can only reach its own slot.
bool ESP32_I2C_IDF::register_completion_callback(DeviceSlot& slot){
  i2c_master_event_callbacks_t cbs = {};
  cbs.on_trans_done = on_trans_done_isr;

  esp_err_t err = i2c_master_register_event_callbacks(slot.handle, &cbs, &slot);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "register_event_callbacks 0x%02X failed: %s", slot.addr, esp_err_to_name(err));
    return false;
  }
  return true;
}

ESP32_I2C_IDF::DeviceSlot* ESP32_I2C_IDF::slot_by_addr(uint8_t dev_addr){
  for(size_t i = 0; i < _slot_count; i++){
    if(_slots[i].addr == dev_addr) return &_slots[i];
  }
  return nullptr;
}

// Completion callback installed on every port-0 device.
bool IRAM_ATTR ESP32_I2C_IDF::on_trans_done_isr(i2c_master_dev_handle_t i2c_dev,
                                                const i2c_master_event_data_t* evt_data, void* arg){
  (void)i2c_dev;
  DeviceSlot* slot = static_cast<DeviceSlot*>(arg);
  if(slot == nullptr || slot->owner == nullptr) return false;

  if(slot->cb != nullptr)
    return slot->owner->dispatch_burst_done(evt_data->event == I2C_EVENT_DONE);

  BaseType_t higher_prio_woken = pdFALSE;
  if(slot->done != nullptr)
    xSemaphoreGiveFromISR(slot->done, &higher_prio_woken);
  return higher_prio_woken == pdTRUE;
}

bool IRAM_ATTR ESP32_I2C_IDF::dispatch_burst_done(bool success){
  imu_burst_cb_t cb = _pending_cb;
  if(cb == nullptr) return false;

  _pending_cb = nullptr;   // one completion per kick
  cb(success, _pending_arg);
  return true;
}

void ESP32_I2C_IDF::drain_done(DeviceSlot& slot){
  while(xSemaphoreTake(slot.done, 0) == pdTRUE){}
}

bool ESP32_I2C_IDF::wait_done(DeviceSlot& slot){
  if(xSemaphoreTake(slot.done, pdMS_TO_TICKS(XFER_TIMEOUT_MS)) == pdTRUE) return true;

  ESP_LOGE(TAG, "device 0x%02X did not complete within %d ms", slot.addr, XFER_TIMEOUT_MS);
  return false;
}

bool ESP32_I2C_IDF::probe(uint8_t dev_addr){
  if(!_initialized || _bus_handle == nullptr) return false;
  return i2c_master_probe(_bus_handle, dev_addr, XFER_TIMEOUT_MS) == ESP_OK;
}

bool ESP32_I2C_IDF::write_reg(uint8_t dev_addr, uint8_t reg_addr, uint8_t data){
  return write_reg_multi(dev_addr, reg_addr, &data, 1);
}

bool ESP32_I2C_IDF::write_reg_multi(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len){
  DeviceSlot* slot = slot_by_addr(dev_addr);
  if(slot == nullptr || slot->cb != nullptr) return false;   // blocking API never runs on the burst device
  if(len + 1 > WRITE_STAGE_BYTES || (len > 0 && buf == nullptr)) return false;

  _write_stage[0] = reg_addr;
  if(len > 0)
    memcpy(&_write_stage[1], buf, len);

  drain_done(*slot);
  esp_err_t err = i2c_master_transmit(slot->handle, _write_stage, len + 1, XFER_TIMEOUT_MS);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "transmit 0x%02X failed: %s", dev_addr, esp_err_to_name(err));
    return false;   // NACK/timeout before the transaction was queued
  }

  // The bus is queued in this configuration, so the call above only submitted the
  // transfer. Wait on this device's latch to keep the blocking HAL contract.
  if(!wait_done(*slot)){
    bus_reset();   // stop the hardware before the staging buffer can be reused
    return false;
  }
  return true;
}

bool ESP32_I2C_IDF::read_reg(uint8_t dev_addr, uint8_t reg_addr, uint8_t* out_data){
  return read_reg_multi(dev_addr, reg_addr, out_data, 1);
}

bool ESP32_I2C_IDF::read_reg_multi(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len){
  DeviceSlot* slot = slot_by_addr(dev_addr);
  if(slot == nullptr || slot->cb != nullptr) return false;
  if(buf == nullptr || len == 0) return false;

  _write_stage[0] = reg_addr;
  drain_done(*slot);
  esp_err_t err = i2c_master_transmit_receive(slot->handle, _write_stage, 1, buf, len, XFER_TIMEOUT_MS);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "transmit_receive 0x%02X failed: %s", dev_addr, esp_err_to_name(err));
    return false;
  }

  if(!wait_done(*slot)){
    ESP_LOGE(TAG, "transmit_receive 0x%02X did not complete", dev_addr);
    bus_reset();   // the read buffer is still owned by the hardware on timeout
    return false;
  }
  return true;
}

bool ESP32_I2C_IDF::imu_burst_start(uint8_t dev_addr, uint8_t reg_addr, uint8_t* buf, size_t len,
                                    imu_burst_cb_t cb, void* user_arg){
  DeviceSlot* slot = slot_by_addr(dev_addr);
  if(slot == nullptr || slot->cb == nullptr) return false;   // only the attached IMU device
  if(buf == nullptr || len == 0) return false;

  // Both the register byte and buf are read by the hardware after this returns,
  // so they must live in static/instance storage, never on a task stack.
  _burst_reg = reg_addr;
  _pending_cb = (cb != nullptr) ? cb : slot->cb;
  _pending_arg = (cb != nullptr) ? user_arg : slot->cb_arg;

  esp_err_t err = i2c_master_transmit_receive(slot->handle, &_burst_reg, 1, buf, len, XFER_TIMEOUT_MS);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "burst 0x%02X failed: %s", dev_addr, esp_err_to_name(err));
    _pending_cb = nullptr;
    return false;
  }
  return true;
}

bool ESP32_I2C_IDF::attach_imu_burst_device(uint8_t dev_addr, imu_burst_cb_t cb, void* user_arg){
  DeviceSlot* slot = slot_by_addr(dev_addr);
  if(slot == nullptr || cb == nullptr) return false;

  // One burst device per bus: the pending callback is bus-wide state.
  for(size_t i = 0; i < _slot_count; i++){
    if(_slots[i].cb != nullptr) return false;
  }

  slot->cb = cb;
  slot->cb_arg = user_arg;
  return true;
}

bool ESP32_I2C_IDF::bus_reset(){
  if(_bus_handle == nullptr) return false;

  esp_err_t err = i2c_master_bus_reset(_bus_handle);
  if(err != ESP_OK){
    ESP_LOGE(TAG, "bus reset failed: %s", esp_err_to_name(err));
    return false;
  }
  return true;
}

HAL_I2C_IDF& get_i2c0_bus_idf(){
  static ESP32_I2C_IDF i2c0_inst(IMU_I2C_BUS_NUM, I2C0_SDA_PIN, I2C0_SCL_PIN);
  return i2c0_inst;
}
