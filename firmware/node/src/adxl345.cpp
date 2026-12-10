#include "adxl345.h"
uint8_t Adxl345::begin(int sda, int scl) {
  Wire.begin(sda, scl, 400000);
  Wire.setTimeOut(20);
  uint8_t id = 0;
  for (uint8_t address : {uint8_t(0x53), uint8_t(0x1D)}) {
    address_ = address;
    if (read(0x00, &id, 1) && id == kDevId) break;
  }
  if (id != kDevId) return id;
  if (!write(0x2D, 0) || !write(0x2C, 0x0D) || !write(0x31, 0x0B) ||
      !write(0x38, 0) || !write(0x38, 0x80) || !write(0x2D, 0x08)) return 0;
  uint8_t rate = 0, format = 0, power = 0;
  if (!read(0x2C, &rate, 1) || !read(0x31, &format, 1) || !read(0x2D, &power, 1) ||
      rate != 0x0D || format != 0x0B || power != 0x08) return 0;
  return id;
}
uint8_t Adxl345::fifoEntries() {
  uint8_t status = 0;
  if (!read(0x39, &status, 1)) return 0;
  return status & 0x3F;
}
bool Adxl345::readSample(AccelSample& out) {
  uint8_t raw[6];
  if (!read(0x32, raw, sizeof raw)) return false;
  out.x = static_cast<int16_t>(raw[0] | (raw[1] << 8));
  out.y = static_cast<int16_t>(raw[2] | (raw[3] << 8));
  out.z = static_cast<int16_t>(raw[4] | (raw[5] << 8));
  delayMicroseconds(5);
  return true;
}
bool Adxl345::write(uint8_t reg, uint8_t value) {
  Wire.beginTransmission(address_);
  Wire.write(reg); Wire.write(value);
  if (Wire.endTransmission() != 0) { ++errors_; return false; }
  return true;
}
bool Adxl345::read(uint8_t reg, uint8_t* buf, size_t len) {
  Wire.beginTransmission(address_); Wire.write(reg);
  if (Wire.endTransmission(false) != 0) { ++errors_; return false; }
  if (Wire.requestFrom(address_, static_cast<uint8_t>(len)) != len) {
    while (Wire.available()) Wire.read();
    ++errors_; return false;
  }
  for (size_t i = 0; i < len; ++i) buf[i] = Wire.read();
  return true;
}
