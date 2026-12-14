// Physical-link probe for ESP32 <-> UPduino SPI.
// Does not touch I2C/I2S sensor pins. Speak ASCII commands over 115200 serial:
//   p = static parity (needs wire-parity bitstream)
//   i = isolate which pin fails under clocking (needs spi-echo bitstream)
//   e = SPI echo stress (needs spi-echo bitstream)
//   h = HDC short/long transfer soak (needs spi-hdc bitstream)
#include <Arduino.h>
#include <SPI.h>
#include <string.h>

SPIClass bus(HSPI);
constexpr int kSck = 16;
constexpr int kMosi = 17;
constexpr int kMiso = 19;
constexpr int kCs = 21;

uint16_t crc16(const uint8_t* data, size_t n) {
  uint16_t c = 0xffff;
  while (n--) {
    c ^= uint16_t(*data++) << 8;
    for (int i = 0; i < 8; ++i) c = c & 0x8000 ? (c << 1) ^ 0x1021 : c << 1;
  }
  return c;
}

void releasePins() {
  pinMode(kSck, INPUT);
  pinMode(kMosi, INPUT);
  pinMode(kMiso, INPUT);
  pinMode(kCs, INPUT);
}

void parityTest() {
  // RESULT lines are parsed by the host script.
  Serial.println("PHASE parity");
  releasePins();
  digitalWrite(kSck, LOW);
  digitalWrite(kMosi, LOW);
  digitalWrite(kCs, HIGH);
  pinMode(kSck, OUTPUT);
  pinMode(kMosi, OUTPUT);
  pinMode(kCs, OUTPUT);

  unsigned pass = 0;
  for (int v = 0; v < 8; ++v) {
    digitalWrite(kSck, v & 1);
    digitalWrite(kMosi, (v >> 1) & 1);
    digitalWrite(kCs, (v >> 2) & 1);
    const int expected = (v & 1) ^ ((v >> 1) & 1) ^ ((v >> 2) & 1);
    pinMode(kMiso, INPUT_PULLDOWN);
    delay(5);
    const int down = digitalRead(kMiso);
    pinMode(kMiso, INPUT_PULLUP);
    delay(5);
    const int up = digitalRead(kMiso);
    const bool driven = (down == up);
    const bool ok = driven && down == expected;
    if (ok) ++pass;
    Serial.printf(
        "RESULT parity pattern=%u sck=%d mosi=%d cs=%d expected=%d down=%d up=%d driven=%d ok=%d\n",
        v, v & 1, (v >> 1) & 1, (v >> 2) & 1, expected, down, up, driven, ok);
  }
  releasePins();
  Serial.printf("SUMMARY parity pass=%u/8\n", pass);
  Serial.println("DONE parity");
}

uint8_t bitbangByte(uint8_t out, unsigned halfUs) {
  uint8_t in = 0;
  for (int bit = 7; bit >= 0; --bit) {
    digitalWrite(kMosi, (out >> bit) & 1);
    delayMicroseconds(halfUs);
    digitalWrite(kSck, HIGH);
    delayMicroseconds(halfUs);
    in = (in << 1) | (digitalRead(kMiso) & 1);
    digitalWrite(kSck, LOW);
  }
  return in;
}

void isolatePins() {
  // Uses spi-echo bitstream. Separates CS/MISO/SCK/MOSI failures.
  Serial.println("PHASE isolate");
  releasePins();

  // 1) CS gate: with CS high MISO should float; with CS low echo FPGA drives A5 MSB=1.
  digitalWrite(kSck, LOW);
  digitalWrite(kMosi, LOW);
  digitalWrite(kCs, HIGH);
  pinMode(kSck, OUTPUT);
  pinMode(kMosi, OUTPUT);
  pinMode(kCs, OUTPUT);

  pinMode(kMiso, INPUT_PULLDOWN);
  delay(5);
  const int highDown = digitalRead(kMiso);
  pinMode(kMiso, INPUT_PULLUP);
  delay(5);
  const int highUp = digitalRead(kMiso);
  const bool highFloats = highDown != highUp;

  digitalWrite(kCs, LOW);
  delay(5);
  pinMode(kMiso, INPUT_PULLDOWN);
  delay(5);
  const int lowDown = digitalRead(kMiso);
  pinMode(kMiso, INPUT_PULLUP);
  delay(5);
  const int lowUp = digitalRead(kMiso);
  const bool lowDriven = (lowDown == lowUp);
  const bool lowIsOne = lowDriven && lowDown == 1;
  Serial.printf(
      "RESULT isolate cs_gate cs_high_floats=%d cs_low_driven=%d cs_low_msb1=%d high_down=%d high_up=%d low_down=%d low_up=%d\n",
      highFloats, lowDriven, lowIsOne, highDown, highUp, lowDown, lowUp);

  // 2) SCK+MISO: bitbang first byte with MOSI held 0; expect 0xA5 identity byte.
  pinMode(kMiso, INPUT);
  digitalWrite(kCs, LOW);
  delayMicroseconds(100);
  unsigned a5Pass = 0;
  uint8_t firstSamples[8] = {0};
  for (unsigned t = 0; t < 8; ++t) {
    digitalWrite(kCs, HIGH);
    delayMicroseconds(50);
    digitalWrite(kCs, LOW);
    delayMicroseconds(50);
    const uint8_t got = bitbangByte(0x00, 50);  // ~10 kHz
    firstSamples[t] = got;
    if (got == 0xA5) ++a5Pass;
  }
  Serial.printf(
      "RESULT isolate first_byte expect=A5 pass=%u/8 samples=%02X%02X%02X%02X%02X%02X%02X%02X\n",
      a5Pass, firstSamples[0], firstSamples[1], firstSamples[2], firstSamples[3], firstSamples[4],
      firstSamples[5], firstSamples[6], firstSamples[7]);

  // 3) MOSI path: after identity, next byte must be previous MOSI ^ 0x5A.
  unsigned mosiPass = 0;
  const uint8_t payloads[] = {0x00, 0xFF, 0xF0, 0x0F, 0xA5, 0x5A, 0x3C, 0xC3};
  for (uint8_t payload : payloads) {
    digitalWrite(kCs, HIGH);
    delayMicroseconds(50);
    digitalWrite(kCs, LOW);
    delayMicroseconds(50);
    const uint8_t b0 = bitbangByte(payload, 50);
    const uint8_t b1 = bitbangByte(0x00, 50);
    const bool ok = (b0 == 0xA5) && (b1 == uint8_t(payload ^ 0x5A));
    if (ok) ++mosiPass;
    Serial.printf("RESULT isolate mosi_probe payload=%02X b0=%02X b1=%02X expect_b1=%02X ok=%d\n",
                  payload, b0, b1, uint8_t(payload ^ 0x5A), ok);
  }

  // 4) Duration: many slow bytes — intermittents show up as mid-stream corruption.
  digitalWrite(kCs, HIGH);
  delayMicroseconds(50);
  digitalWrite(kCs, LOW);
  delayMicroseconds(50);
  unsigned longPass = 0;
  uint8_t prev = 0;
  bool sawFirst = false;
  for (unsigned i = 0; i < 64; ++i) {
    const uint8_t out = uint8_t(i * 17);
    const uint8_t got = bitbangByte(out, 50);
    bool ok = false;
    if (!sawFirst) {
      ok = got == 0xA5;
      sawFirst = true;
    } else {
      ok = got == uint8_t(prev ^ 0x5A);
    }
    if (ok) ++longPass;
    else
      Serial.printf("RESULT isolate long_fail index=%u out=%02X got=%02X\n", i, out, got);
    prev = out;
  }
  Serial.printf("RESULT isolate long_bitbang pass=%u/64\n", longPass);

  // 5) Hardware SPI raw dump at 10 kHz (compare to bitbang).
  uint8_t tx[8], rx[8];
  for (int i = 0; i < 8; ++i) tx[i] = uint8_t(0xA0 + i);
  memset(rx, 0, sizeof rx);
  bus.begin(kSck, kMiso, kMosi, kCs);
  digitalWrite(kCs, HIGH);
  pinMode(kCs, OUTPUT);
  bus.beginTransaction(SPISettings(10000, MSBFIRST, SPI_MODE0));
  digitalWrite(kCs, LOW);
  delayMicroseconds(50);
  bus.transferBytes(tx, rx, 8);
  delayMicroseconds(50);
  digitalWrite(kCs, HIGH);
  bus.endTransaction();
  bus.end();
  Serial.printf("RESULT isolate hwspi10k rx=%02X%02X%02X%02X%02X%02X%02X%02X expect0=A5 expect1=%02X\n",
                rx[0], rx[1], rx[2], rx[3], rx[4], rx[5], rx[6], rx[7], uint8_t(tx[0] ^ 0x5A));

  releasePins();

  const bool csOk = highFloats && lowIsOne;
  const bool sckMisoOk = a5Pass >= 6;
  const bool mosiOk = mosiPass >= 6;
  const bool longOk = longPass >= 60;
  const char* suspect = "unknown";
  if (!csOk && !lowDriven)
    suspect = "CS(D21<->32) or MISO(D19<->26) — FPGA never drives on CS low";
  else if (!csOk && lowDriven && !lowIsOne)
    suspect = "CS(D21<->32) polarity/wiring or wrong bitstream";
  else if (csOk && !sckMisoOk)
    suspect = "SCK(RX2/GPIO16<->23) — identity byte A5 not received when clocking";
  else if (csOk && sckMisoOk && !mosiOk)
    suspect = "MOSI(TX2/GPIO17<->25) — FPGA does not see data bits";
  else if (csOk && sckMisoOk && mosiOk && !longOk)
    suspect = "intermittent contact under longer transfers — reseat all four jumpers/ground";
  else if (csOk && sckMisoOk && mosiOk && longOk)
    suspect = "bitbang path OK; issue may be ESP32 HW SPI timing or HDC load — not a static open";

  Serial.printf("SUMMARY isolate cs=%d sck_miso=%d mosi=%d long=%d suspect=%s\n", csOk, sckMisoOk,
                mosiOk, longOk, suspect);
  Serial.println("DONE isolate");
}

bool spiEchoOnce(uint32_t hz, size_t nbytes, uint32_t& bitErrors) {
  uint8_t tx[64];
  uint8_t rx[64];
  for (size_t i = 0; i < nbytes; ++i) tx[i] = uint8_t(0xA5 ^ (i * 17 + (hz & 0xff)));
  memset(rx, 0, sizeof rx);

  bus.begin(kSck, kMiso, kMosi, kCs);
  digitalWrite(kCs, HIGH);
  pinMode(kCs, OUTPUT);
  bus.beginTransaction(SPISettings(hz, MSBFIRST, SPI_MODE0));
  digitalWrite(kCs, LOW);
  delayMicroseconds(50);
  bus.transferBytes(tx, rx, nbytes);
  delayMicroseconds(50);
  digitalWrite(kCs, HIGH);
  bus.endTransaction();
  bus.end();
  releasePins();

  // Echo protocol: first byte after CS is A5, later bytes are previous RX XOR 5A.
  // With simultaneous full-duplex, byte i's reply is produced from prior state.
  // Validate: rx[0]==0xA5 and for i>=1, rx[i] == tx[i-1] ^ 0x5A.
  bitErrors = 0;
  if (rx[0] != 0xA5) bitErrors += 8;
  for (size_t i = 1; i < nbytes; ++i) {
    const uint8_t expect = tx[i - 1] ^ 0x5A;
    const uint8_t diff = uint8_t(rx[i] ^ expect);
    for (int b = 0; b < 8; ++b)
      if (diff & (1 << b)) ++bitErrors;
  }
  return bitErrors == 0;
}

void echoTest() {
  Serial.println("PHASE echo");
  const uint32_t speeds[] = {10000, 50000, 100000, 500000};
  const size_t lengths[] = {2, 8, 16, 32, 64};
  unsigned cases = 0, passes = 0;
  for (uint32_t hz : speeds) {
    for (size_t n : lengths) {
      uint32_t errors = 0;
      unsigned localPass = 0;
      for (unsigned trial = 0; trial < 20; ++trial) {
        uint32_t e = 0;
        if (spiEchoOnce(hz, n, e))
          ++localPass;
        else
          errors += e;
      }
      ++cases;
      if (localPass == 20) ++passes;
      Serial.printf(
          "RESULT echo hz=%u bytes=%u pass=%u/20 bit_errors=%u ok=%d\n",
          unsigned(hz), unsigned(n), localPass, errors, localPass == 20);
      delay(5);
    }
  }
  Serial.printf("SUMMARY echo pass=%u/%u\n", passes, cases);
  Serial.println("DONE echo");
}

bool hdcExchange(uint32_t hz, uint8_t cmd, const uint8_t* levels, size_t n, uint16_t seq,
                 uint8_t* reply, size_t xfer) {
  uint8_t tx[64] = {0}, rx[64] = {0};
  tx[0] = 0xA5;
  tx[1] = cmd;
  tx[2] = 0;
  tx[3] = uint8_t(n);
  tx[4] = seq;
  tx[5] = seq >> 8;
  if (levels && n) memcpy(tx + 6, levels, n);
  const uint16_t c = crc16(tx, 62);
  tx[62] = c;
  tx[63] = c >> 8;

  bus.begin(kSck, kMiso, kMosi, kCs);
  digitalWrite(kCs, HIGH);
  pinMode(kCs, OUTPUT);
  bus.beginTransaction(SPISettings(hz, MSBFIRST, SPI_MODE0));
  digitalWrite(kCs, LOW);
  delayMicroseconds(50);
  bus.transferBytes(tx, rx, xfer);
  delayMicroseconds(50);
  digitalWrite(kCs, HIGH);
  bus.endTransaction();
  bus.end();
  releasePins();

  memcpy(reply, rx, 16);
  return rx[0] == 0x5A && rx[1] == 1 &&
         crc16(rx, 14) == (uint16_t(rx[14]) | (uint16_t(rx[15]) << 8));
}

void hdcTest() {
  Serial.println("PHASE hdc");
  uint8_t reply[16];
  uint8_t levels[45];
  for (unsigned i = 0; i < 45; ++i) levels[i] = i & 0x0f;

  unsigned shortOk = 0, longOk = 0;
  const unsigned trials = 40;
  for (unsigned t = 0; t < trials; ++t) {
    if (hdcExchange(50000, 0, nullptr, 0, 0, reply, 16) && reply[2] == 1) ++shortOk;
    delay(2);
  }
  uint16_t seq = 1;
  for (unsigned t = 0; t < trials; ++t) {
    // clear + bundle exercises the full 64-byte request path
    bool ok = hdcExchange(50000, 1, nullptr, 0, seq++, reply, 64);
    if (ok) {
      const uint32_t start = millis();
      bool done = false;
      while (millis() - start < 200) {
        if (hdcExchange(50000, 0, nullptr, 0, 0, reply, 16) && reply[2] == 1 &&
            (uint16_t(reply[4]) | (uint16_t(reply[5]) << 8)) == uint16_t(seq - 1)) {
          done = reply[3] == 0;
          break;
        }
        delay(2);
      }
      if (done) {
        ok = hdcExchange(50000, 2, levels, 39, seq++, reply, 64);
        if (ok) {
          const uint32_t start2 = millis();
          done = false;
          while (millis() - start2 < 200) {
            if (hdcExchange(50000, 0, nullptr, 0, 0, reply, 16) && reply[2] == 1 &&
                (uint16_t(reply[4]) | (uint16_t(reply[5]) << 8)) == uint16_t(seq - 1)) {
              done = reply[3] == 0;
              break;
            }
            delay(2);
          }
          ok = done;
        }
      } else {
        ok = false;
      }
    }
    if (ok) ++longOk;
    delay(5);
  }
  Serial.printf("RESULT hdc short_status pass=%u/%u ok=%d\n", shortOk, trials, shortOk == trials);
  Serial.printf("RESULT hdc long_ops pass=%u/%u ok=%d\n", longOk, trials, longOk == trials);
  Serial.printf("SUMMARY hdc short=%u/%u long=%u/%u\n", shortOk, trials, longOk, trials);
  Serial.println("DONE hdc");
}

void setup() {
  Serial.begin(115200);
  releasePins();
  delay(1500);
  Serial.println("PROBE READY commands=p|i|e|h");
}

void loop() {
  if (!Serial.available()) {
    delay(10);
    return;
  }
  const char c = Serial.read();
  if (c == 'p' || c == 'P') {
    Serial.println("ACK p");
    parityTest();
  } else if (c == 'i' || c == 'I') {
    Serial.println("ACK i");
    isolatePins();
  } else if (c == 'e' || c == 'E') {
    Serial.println("ACK e");
    echoTest();
  } else if (c == 'h' || c == 'H') {
    Serial.println("ACK h");
    hdcTest();
  } else if (c == '?' || c == '\n' || c == '\r') {
    Serial.println("PROBE READY commands=p|i|e|h");
  }
}
