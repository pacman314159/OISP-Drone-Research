#include "middleware/imu_burst_bridge.h"

#if (ENABLE_IMU_ASYNC_BURST)
#include <esp_attr.h>
#include <esp_log.h>
#include "drivers/imu/mpu6050.h"

static const char* TAG = "IMU_BURST_BRIDGE";

// ISR-visible state: internal RAM only (CONFIG_I2C_ISR_IRAM_SAFE).
struct ImuBridgeCtx {
  volatile bool     ok;
  volatile uint32_t errors;
};

static ImuBridgeCtx    s_ctx = {false, 0};
static HAL_I2C_IDF*    s_bus = nullptr;
static TaskHandle_t    s_daq_task = nullptr;

bool imu_burst_bridge_init(HAL_I2C_IDF& bus){
  s_bus = nullptr;
  if(!bus.attach_imu_burst_device(MPU6050_I2C_ADDR, imu_burst_bridge_done, nullptr)){
    ESP_LOGE(TAG, "attaching the MPU6050 burst device failed");
    return false;
  }
  s_bus = &bus;
  return true;
}

void imu_burst_bridge_bind_task(TaskHandle_t daq_task){
  s_daq_task = daq_task;
}

void imu_burst_bridge_arm(){
  s_ctx.ok = false;
}

bool imu_burst_bridge_completed(){
  return s_ctx.ok;
}

// ISR context: latch the result and wake ACCEL_GYRO_DAQ. No float math, no ring
// pushes, no non-FromISR API — the task does all of that after the notify.
void IRAM_ATTR imu_burst_bridge_done(bool success, void* user_arg){
  (void)user_arg;

  s_ctx.ok = success;

  TaskHandle_t task = s_daq_task;
  if(task == nullptr) return;

  BaseType_t higher_prio_woken = pdFALSE;
  vTaskNotifyGiveFromISR(task, &higher_prio_woken);
  if(higher_prio_woken == pdTRUE)
    portYIELD_FROM_ISR();   // explicit: the driver does not forward our notify's yield
}

void imu_burst_bridge_recover(){
  s_ctx.errors = s_ctx.errors + 1;
  if(s_bus != nullptr)
    s_bus->bus_reset();
}

void imu_burst_bridge_note_error(){
  s_ctx.errors = s_ctx.errors + 1;
}

uint32_t imu_burst_bridge_error_count(){
  return s_ctx.errors;
}
#endif
