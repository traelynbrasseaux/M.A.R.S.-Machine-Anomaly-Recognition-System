#include <Arduino.h>
#include "fpga_link_test.h"
#include "uplink.h"

namespace {
constexpr int kSck = 16, kMosi = 17, kMiso = 19, kCs = 21;
uint8_t transfer(uint8_t value) {
  uint8_t result = 0;
  for (int bit = 7; bit >= 0; --bit) {
    digitalWrite(kMosi, (value >> bit) & 1);
    delayMicroseconds(25);
    digitalWrite(kSck, HIGH);
    delayMicroseconds(25);
    result = static_cast<uint8_t>((result << 1) | digitalRead(kMiso));
    digitalWrite(kSck, LOW);
  }
  return result;
}
}
void fpgaLinkTest() {
  digitalWrite(kCs, HIGH); pinMode(kCs, OUTPUT);
  digitalWrite(kSck, LOW); pinMode(kSck, OUTPUT);
  digitalWrite(kMosi, LOW); pinMode(kMosi, OUTPUT);
  pinMode(kMiso, INPUT_PULLDOWN);
  delay(1);
  unsigned errors = 0, total = 0;
  for (unsigned transaction = 0; transaction < 64; ++transaction) {
    digitalWrite(kCs, LOW);
    uint8_t expected = 0xA5;
    for (unsigned n = 0; n < 33; ++n) {
      const uint8_t sent = static_cast<uint8_t>(transaction * 37 + n * 73);
      const uint8_t got = transfer(sent);
      if (got != expected) {
        if (errors < 4) logf("fpga mismatch transaction %u byte %u got %02X expected %02X", transaction, n, got, expected);
        ++errors;
      }
      expected = sent ^ 0x5A;
      ++total;
    }
    digitalWrite(kCs, HIGH);
    delay(1);
  }
  logf("fpga link test: %s, %u bytes, %u errors, 64 CS resets", errors ? "FAIL" : "PASS", total, errors);
  // Leave unselected; release outputs when the diagnostic finishes.
  pinMode(kSck, INPUT); pinMode(kMosi, INPUT); pinMode(kCs, INPUT);
}

void fpgaWireProbe() {
  digitalWrite(kCs, HIGH); pinMode(kCs, OUTPUT);
  digitalWrite(kSck, LOW); pinMode(kSck, OUTPUT);
  digitalWrite(kMosi, LOW); pinMode(kMosi, OUTPUT);
  for (int pattern = 0; pattern < 8; ++pattern) {
    digitalWrite(kSck, pattern & 1);
    digitalWrite(kMosi, (pattern >> 1) & 1);
    digitalWrite(kCs, (pattern >> 2) & 1);
    pinMode(kMiso, INPUT_PULLDOWN); delay(5);
    int down = digitalRead(kMiso);
    pinMode(kMiso, INPUT_PULLUP); delay(5);
    int up = digitalRead(kMiso);
    logf("fpga wire probe SCK=%d MOSI=%d CS=%d expected=%d read_down=%d read_up=%d", pattern&1, (pattern>>1)&1, (pattern>>2)&1, ((pattern&1)^((pattern>>1)&1)^((pattern>>2)&1)), down, up);
  }
  digitalWrite(kCs, HIGH);
  pinMode(kSck, INPUT); pinMode(kMosi, INPUT); pinMode(kCs, INPUT); pinMode(kMiso, INPUT);
}
