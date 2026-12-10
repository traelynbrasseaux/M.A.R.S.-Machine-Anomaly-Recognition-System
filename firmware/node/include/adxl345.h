// ADXL345 over I2C at 800 Hz, FIFO stream mode.
#pragma once
#include <Arduino.h>
#include <Wire.h>
struct AccelSample { int16_t x, y, z; };
class Adxl345 {
 public:
  static constexpr uint8_t kDevId = 0xE5;
  static constexpr uint8_t kFifoDepth = 32;
  uint8_t begin(int sda, int scl);
  uint8_t fifoEntries();
  bool readSample(AccelSample& out);
  uint32_t errors() const { return errors_; }
 private:
  bool write(uint8_t reg, uint8_t value);
  bool read(uint8_t reg, uint8_t* buf, size_t len);
  uint8_t address_ = 0x53;
  uint32_t errors_ = 0;
};
