#include "drivers/storage/sd_card_driver.h"
#include <Arduino.h>
#include <SPI.h>
#include <FS.h>
#include <SD.h>
#include <cerrno>
#include <dirent.h>
#include <unistd.h>
#include <cstring>
#include <cstdlib>
#include <cctype>

SDCardDriver::SDCardDriver(HAL_SPI& spi_bus, int cs_pin, int cd_pin)
  : _spi(spi_bus), _cs_pin(cs_pin), _cd_pin(cd_pin){}

SDCardDriver::~SDCardDriver(){
  close();
  unmount();
}

bool SDCardDriver::is_card_inserted(){
  if(_cd_pin < 0) return true;
  pinMode(_cd_pin, INPUT_PULLUP);
  return (digitalRead(_cd_pin) == LOW);
}

bool SDCardDriver::init(){
  if(_mounted) return true;

  // Card-detect is advisory only: several FC_v01 boards leave the CD line
  // floating (pull-up reads HIGH = "no card") even with a card seated. Attempt
  // the mount regardless — SD.begin() fails fast and harmlessly when the slot is
  // truly empty.
  const bool cd_says_inserted = is_card_inserted();

  pinMode(_cs_pin, OUTPUT);
  digitalWrite(_cs_pin, HIGH);

  SPIClass* native_spi = static_cast<SPIClass*>(_spi.get_native_handle());
  if(native_spi == nullptr){
    Serial.println("[SD] init: SPI native handle unavailable");
    return false;
  }

  _mounted = SD.begin(static_cast<uint8_t>(_cs_pin), *native_spi, SD_SPI_FREQ_HZ, SD_MOUNT_POINT);
  if(!_mounted){
    Serial.printf("[SD] init: mount FAILED (card-detect reads %s, CS=%d)\n",
                  cd_says_inserted ? "INSERTED" : "NOT INSERTED", _cs_pin);
  }else{
    Serial.printf("[SD] init: mounted OK at %s, free %llu B\n", SD_MOUNT_POINT,
                  static_cast<unsigned long long>(get_free_bytes()));
  }
  return _mounted;
}

void SDCardDriver::unmount(){
  if(_mounted){
    SD.end();
    _mounted = false;
  }
}

uint64_t SDCardDriver::get_total_bytes(){
  if(!_mounted) return 0;
  return SD.totalBytes();
}

uint64_t SDCardDriver::get_free_bytes(){
  if(!_mounted) return 0;
  uint64_t total = SD.totalBytes();
  uint64_t used  = SD.usedBytes();
  return (total > used) ? (total - used) : 0;
}

uint16_t SDCardDriver::find_highest_log_id(const char* dir_path){
  DIR* dir = opendir(dir_path);
  if(dir == nullptr) return 0;

  uint16_t max_id = 0;
  struct dirent* entry = nullptr;

  while((entry = readdir(dir)) != nullptr){
    if(strlen(entry->d_name) == 12){
      if(strncasecmp(entry->d_name, "LOG_", 4) == 0 &&
         strncasecmp(&entry->d_name[8], ".BIN", 4) == 0){
        bool valid_digits = true;
        for(uint8_t i = 4; i <= 7; ++i){
          if(!isdigit(static_cast<unsigned char>(entry->d_name[i]))){
            valid_digits = false;
            break;
          }
        }

        if(valid_digits){
          char id_str[5] = {entry->d_name[4], entry->d_name[5], entry->d_name[6], entry->d_name[7], '\0'};
          uint16_t id_val = static_cast<uint16_t>(atoi(id_str));
          if(id_val > max_id) max_id = id_val;
        }
      }
    }
  }

  closedir(dir);
  return max_id;
}

bool SDCardDriver::open_next_log_file(char* out_filename, size_t max_len, uint16_t& out_session_id){
  if(!_mounted && !init()) return false;

  uint16_t max_id = find_highest_log_id(SD_MOUNT_POINT);
  out_session_id = max_id + 1;

  snprintf(out_filename, max_len, "%s/LOG_%04u.BIN", SD_MOUNT_POINT, out_session_id);
  _file = fopen(out_filename, "wb");
  _bytes_written = 0;

  return (_file != nullptr);
}

bool SDCardDriver::write_header(const LogFileHeader& header){
  if(_file == nullptr) return false;
  size_t written = fwrite(&header, 1, sizeof(LogFileHeader), _file);
  _bytes_written += written;
  fflush(_file);
  return (written == sizeof(LogFileHeader));
}

bool SDCardDriver::write_sector(const uint8_t* sector_data, size_t count){
  if(_file == nullptr || sector_data == nullptr) return false;
  size_t written = fwrite(sector_data, 1, count, _file);
  _bytes_written += written;
  return (written == count);
}

void SDCardDriver::flush(){
  if(_file != nullptr){
    fflush(_file);
    fsync(fileno(_file));
  }
}

void SDCardDriver::close(){
  if(_file != nullptr){
    fflush(_file);
    fsync(fileno(_file));
    fclose(_file);
    _file = nullptr;
  }
}

bool SDCardDriver::is_open() const {
  return (_file != nullptr);
}

uint32_t SDCardDriver::get_bytes_written() const {
  return _bytes_written;
}

void SDCardDriver::reset_file_pointer_to_data_start(){
  if(_file != nullptr){
    fseek(_file, sizeof(LogFileHeader), SEEK_SET);
    _bytes_written = sizeof(LogFileHeader);
  }
}

// =============================================================================
// PSRAM TRACE CONTAINER (/sd/TRC_%04u.BIN)
// =============================================================================
// Same FATFS idiom as the flight log: one FILE*, fwrite for bulk data, one
// fflush+fsync at close. The trace container is preallocated so FATFS does not
// fragment/extend during the drain (see plan §5). Format: middleware/trace_sd.h.
//
// NAME MUST BE 8.3: this firmware builds FATFS with CONFIG_FATFS_LFN_NONE, so
// "TRACE_0001.BIN" (10-char stem) made fopen() fail with EINVAL. "TRC_0001.BIN"
// is 8+3 and therefore legal; the flight log name "LOG_0001.BIN" is already 8.3.

// Mirror of find_highest_log_id(): the session number is derived from the card,
// not from NVRAM (the codebase has no persisted session counter).
uint16_t SDCardDriver::find_highest_trace_id(const char* dir_path){
  DIR* dir = opendir(dir_path);
  if(dir == nullptr) return 0;

  uint16_t max_id = 0;
  struct dirent* entry = nullptr;

  while((entry = readdir(dir)) != nullptr){
    // "TRC_0001.BIN" = 12 chars, 8.3-legal under CONFIG_FATFS_LFN_NONE.
    if(strlen(entry->d_name) == 12){
      if(strncasecmp(entry->d_name, "TRC_", 4) == 0 &&
         strncasecmp(&entry->d_name[8], ".BIN", 4) == 0){
        bool valid_digits = true;
        for(uint8_t i = 4; i <= 7; ++i){
          if(!isdigit(static_cast<unsigned char>(entry->d_name[i]))){
            valid_digits = false;
            break;
          }
        }

        if(valid_digits){
          char id_str[5] = {entry->d_name[4], entry->d_name[5], entry->d_name[6], entry->d_name[7], '\0'};
          uint16_t id_val = static_cast<uint16_t>(atoi(id_str));
          if(id_val > max_id) max_id = id_val;
        }
      }
    }
  }

  closedir(dir);
  return max_id;
}

bool SDCardDriver::open_trace_file(char* out_filename, size_t max_len){
  if(!_mounted && !init()) return false;

  uint16_t next_id = find_highest_trace_id(SD_MOUNT_POINT) + 1;

  snprintf(out_filename, max_len, "%s/TRC_%04u.BIN", SD_MOUNT_POINT, next_id);
  _trace_file = fopen(out_filename, "wb");
  _trace_bytes_written = 0;

  if(_trace_file == nullptr){
    Serial.printf("[SD] open_trace_file: fopen('%s') failed, errno=%d (mounted=%d, free=%llu B)\n",
                  out_filename, errno, _mounted ? 1 : 0,
                  static_cast<unsigned long long>(get_free_bytes()));
    return false;
  }

  return true;
}

// Extend the container to total_bytes, then return to the current write position
// (the record region start) instead of offset 0: the header and the task table
// are already written and the caller continues appending there.
bool SDCardDriver::preallocate_trace(uint32_t total_bytes){
  if(_trace_file == nullptr || total_bytes == 0) return false;

  const long resume_pos = ftell(_trace_file);
  if(resume_pos < 0) return false;
  if(static_cast<long>(total_bytes) <= resume_pos) return true; // already big enough

  if(fseek(_trace_file, static_cast<long>(total_bytes) - 1, SEEK_SET) != 0) return false;
  if(fputc(0, _trace_file) == EOF) return false;
  fflush(_trace_file);

  return (fseek(_trace_file, resume_pos, SEEK_SET) == 0);
}

size_t SDCardDriver::write_trace_bytes(const uint8_t* data, size_t len){
  if(_trace_file == nullptr || data == nullptr) return 0;
  size_t written = fwrite(data, 1, len, _trace_file);
  _trace_bytes_written += written;
  if(written != len){
    Serial.printf("[SD] write_trace_bytes: short write %u/%u B, errno=%d\n",
                  static_cast<unsigned>(written), static_cast<unsigned>(len), errno);
  }
  return written;
}

bool SDCardDriver::sync_trace_file(){
  if(_trace_file == nullptr) return false;
  if(fflush(_trace_file) != 0) return false;
  return (fsync(fileno(_trace_file)) == 0);
}

// Chop the preallocated (never written) tail so the container ends exactly after
// the footer. Makes the real capture size visible on the card and removes the
// uninitialised FATFS cluster content the parser has to ignore.
bool SDCardDriver::truncate_trace_file(uint32_t bytes){
  if(_trace_file == nullptr) return false;
  fflush(_trace_file);
  return (ftruncate(fileno(_trace_file), static_cast<off_t>(bytes)) == 0);
}

void SDCardDriver::close_trace_file(){
  if(_trace_file != nullptr){
    fflush(_trace_file);
    fsync(fileno(_trace_file));
    fclose(_trace_file);
    _trace_file = nullptr;
  }
}
