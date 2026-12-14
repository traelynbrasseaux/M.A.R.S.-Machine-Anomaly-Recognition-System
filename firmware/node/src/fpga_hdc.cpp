#include "fpga_hdc.h"

#include <Arduino.h>
#include <SPI.h>
#include <string.h>

#include "uplink.h"

namespace {

SPIClass bus(HSPI);
SemaphoreHandle_t spiLock = nullptr;
constexpr int kCs = 21;
constexpr uint32_t kSpiHz = 50000;
constexpr unsigned kMaxAttempts = 8;
constexpr uint32_t kPollUs = 150000;

uint16_t sequence = 0;
uint32_t operations = 0, scores = 0, failures = 0, retries = 0, badReplies = 0;
bool available = false;
bool soaking = false;

uint16_t crc(const uint8_t* data, size_t n) {
  uint16_t c = 0xffff;
  while (n--) {
    c ^= uint16_t(*data++) << 8;
    for (int i = 0; i < 8; ++i) c = c & 0x8000 ? (c << 1) ^ 0x1021 : c << 1;
  }
  return c;
}

bool exchange(uint8_t cmd, uint8_t ctx, const uint8_t* q, size_t n, uint16_t seq, uint8_t* reply) {
  uint8_t tx[64] = {0}, rx[64] = {0};
  tx[0] = 0xA5;
  tx[1] = cmd;
  tx[2] = ctx;
  tx[3] = static_cast<uint8_t>(n);
  tx[4] = seq;
  tx[5] = seq >> 8;
  if (q && n) memcpy(tx + 6, q, n);
  const uint16_t c = crc(tx, 62);
  tx[62] = c;
  tx[63] = c >> 8;

  if (spiLock) xSemaphoreTake(spiLock, portMAX_DELAY);
  bus.beginTransaction(SPISettings(kSpiHz, MSBFIRST, SPI_MODE0));
  digitalWrite(kCs, LOW);
  delayMicroseconds(50);
  bus.transferBytes(tx, rx, cmd == 0 ? 16 : sizeof tx);
  delayMicroseconds(50);
  digitalWrite(kCs, HIGH);
  bus.endTransaction();
  delayMicroseconds(50);
  if (spiLock) xSemaphoreGive(spiLock);

  memcpy(reply, rx, 16);
  return rx[0] == 0x5A && rx[1] == 1 &&
         crc(rx, 14) == (uint16_t(rx[14]) | (uint16_t(rx[15]) << 8));
}

bool waitComplete(uint16_t seq, uint8_t* r) {
  const uint32_t start = micros();
  do {
    delayMicroseconds(200);
    if (!exchange(0, 0, nullptr, 0, 0, r)) {
      ++badReplies;
      continue;
    }
    const uint16_t completed = uint16_t(r[4]) | (uint16_t(r[5]) << 8);
    if (r[2] == 1 && completed == seq) return true;
  } while (micros() - start < kPollUs);
  return false;
}

bool operation(uint8_t op, uint8_t context, const uint8_t* levels, size_t count, uint16_t& score) {
  uint8_t r[16] = {0};
  const uint16_t seq = ++sequence;
  for (unsigned attempt = 0; attempt < kMaxAttempts; ++attempt) {
    if (attempt) ++retries;
    if (!exchange(op, context, levels, count, seq, r)) ++badReplies;
    if (!waitComplete(seq, r)) continue;
    if (r[3]) {
      logf("fpga HDC rejected op %u, error %u", op, r[3]);
      return false;
    }
    score = uint16_t(r[6]) | (uint16_t(r[7]) << 8);
    ++operations;
    if (op == 4) ++scores;
    if (score > 4096) return false;
    return true;
  }
  logf("fpga HDC timed out op %u seq %u, ready %u completed %u error %u", op, seq, r[2],
       unsigned(r[4]) | (unsigned(r[5]) << 8), r[3]);
  return false;
}

// Prove the 64-byte request path before attaching detectors. Short status polls can pass
// while longer MOSI bursts still fail on this breadboard.
bool soak() {
  soaking = true;
  uint8_t levels[45] = {0};
  for (unsigned i = 0; i < 45; ++i) levels[i] = i & 0x0f;
  bool ok = true;
  for (unsigned round = 0; ok && round < 4; ++round) {
    uint16_t score = 0;
    ok = operation(1, round & 1, nullptr, 0, score) &&
         operation(2, round & 1, levels, round & 1 ? 45 : 39, score);
  }
  for (unsigned ctx = 0; ok && ctx < 2; ++ctx) {
    uint16_t score = 0;
    ok = operation(1, ctx, nullptr, 0, score);
  }
  soaking = false;
  return ok;
}

}  // namespace

bool fpgaHdcBegin() {
  if (!spiLock) spiLock = xSemaphoreCreateMutex();
  digitalWrite(kCs, HIGH);
  pinMode(kCs, OUTPUT);
  bus.begin(16, 19, 17, kCs);

  uint8_t r[16];
  const uint32_t start = millis();
  do {
    if (exchange(0, 0, nullptr, 0, 0, r) && r[2] == 1) {
      sequence = uint16_t(r[4]) | (uint16_t(r[5]) << 8);
      available = true;
      if (!soak()) {
        available = false;
        ++failures;
        logf("fpga HDC link unstable under load; using ESP32 software models");
        return false;
      }
      logf("fpga HDC ready: SPI %u Hz, CS ESP21 -> UPduino32, binary hardware + software verification",
           unsigned(kSpiHz));
      return true;
    }
    delay(10);
  } while (millis() - start < 1500);

  logf("fpga HDC not detected; using ESP32 software models");
  return false;
}

void fpgaHdcDisable(const char* reason) {
  if (!available) return;
  available = false;
  ++failures;
  logf("fpga HDC disabled: %s; send learn again for software models", reason ? reason : "error");
}

bool fpgaHdcAvailable() { return available; }

bool fpgaHdcOperation(uint8_t op, uint8_t context, const uint8_t* levels, size_t count,
                      uint16_t& score) {
  if (!available || count > 45 || context > 1) return false;
  if (operation(op, context, levels, count, score)) return true;
  if (!soaking) fpgaHdcDisable("transport timeout");
  return false;
}

void fpgaHdcStatus() {
  logf("fpga HDC: %s, operations %u, scores %u, failures %u, retries %u, bad replies %u",
       available ? "enabled" : "unavailable", operations, scores, failures, retries, badReplies);
}
