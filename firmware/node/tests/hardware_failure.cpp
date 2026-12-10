// Native regression: failed hardware operations and mismatched scores stop detection.
#include <assert.h>
#include <stdint.h>
#include "detector.h"
static unsigned scoreCalls;
static bool failClear;
static bool backend(uint8_t op, uint8_t, const uint8_t*, size_t, uint16_t& score) {
  if (op == 1 && failClear) return false;
  if (op == 4) { ++scoreCalls; score = 65535; } // impossible Hamming count
  return true;
}
int main() {
  ml::ItemMemory memory;
  memory.generate(ml::kSeed);
  ml::FeatureExtractor features;
  ml::StreamDetector detector(ml::Kind::Accel, memory, features);
  assert(detector.ready());
  detector.setHardware(backend);
  failClear = true;
  detector.learn(2, 1);
  assert(detector.phase() == ml::Phase::Idle && detector.hardwareFault());
  assert(!detector.detect());
  failClear = false;
  detector.learn(2, 1);
  assert(!detector.hardwareFault());
  uint32_t rng = 71;
  int16_t samples[32 * 3];
  ml::BlockResult result;
  for (unsigned block = 0; block < 500 && !detector.hardwareFault(); ++block) {
    for (auto& sample : samples) {
      rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
      sample = static_cast<int16_t>(rng & 2047);
    }
    detector.push(samples, 32, result);
  }
  assert(scoreCalls > 0);
  assert(detector.hardwareFault() && detector.phase() == ml::Phase::Idle);
  assert(!detector.detect());
}
