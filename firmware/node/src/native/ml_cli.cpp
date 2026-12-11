// Command line wrapper around lib/ml for the PC, so host tests can check it against the Python.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <chrono>
#include <string>
#include <vector>

#include "detector.h"
#include "feature_extractor.h"
#include "frame.h"
#include "hdc.h"
#include "mahalanobis.h"

namespace {

template <typename T>
std::vector<T> readAll(const char* path) {
  FILE* f = fopen(path, "rb");
  if (!f) {
    fprintf(stderr, "cannot open %s\n", path);
    exit(2);
  }
  fseek(f, 0, SEEK_END);
  const long bytes = ftell(f);
  fseek(f, 0, SEEK_SET);
  std::vector<T> data(static_cast<size_t>(bytes) / sizeof(T));
  if (fread(data.data(), sizeof(T), data.size(), f) != data.size()) {
    fprintf(stderr, "short read on %s\n", path);
    exit(2);
  }
  fclose(f);
  return data;
}

template <typename T>
void writeAll(const char* path, const std::vector<T>& data) {
  FILE* f = fopen(path, "wb");
  if (!f || fwrite(data.data(), sizeof(T), data.size(), f) != data.size()) {
    fprintf(stderr, "cannot write %s\n", path);
    exit(2);
  }
  fclose(f);
}

// features <accel|audio> <fs> <in.f32> <out.f32>: windows of kWindow every kHop samples.
int features(char** argv) {
  static ml::FeatureExtractor fx;
  const std::string kind = argv[2];
  const float fs = static_cast<float>(atof(argv[3]));
  const std::vector<float> x = readAll<float>(argv[4]);
  const bool accel = kind == "accel";
  const size_t channels = accel ? 3 : 1;
  const size_t width = accel ? ml::kVibrationFeatures : ml::kAudioFeatures;
  const size_t n = x.size() / channels;
  const size_t windows = n < ml::kWindow ? 0 : 1 + (n - ml::kWindow) / ml::kHop;
  std::vector<float> out(windows * width);
  for (size_t w = 0; w < windows; w++) {
    const float* window = x.data() + w * ml::kHop * channels;
    if (accel) {
      fx.vibration(window, fs, &out[w * width]);
    } else {
      fx.audio(window, &out[w * width]);
    }
  }
  writeAll(argv[5], out);
  return 0;
}

// score <n> <stats.f32> <bundle.f32> <test.f32> <out.f32>: learn in the node's two phases, then
// write mahalanobis, hdc binary and hdc bipolar scores for each test window.
int score(char** argv) {
  static ml::ItemMemory memory;
  static ml::HdcModel hdc;
  static ml::MahalanobisModel mahalanobis;
  const size_t n = static_cast<size_t>(atoi(argv[2]));
  const std::vector<float> stats = readAll<float>(argv[3]);
  const std::vector<float> bundle = readAll<float>(argv[4]);
  const std::vector<float> test = readAll<float>(argv[5]);

  memory.generate(ml::kSeed);
  hdc.begin(n);
  mahalanobis.begin(n);
  for (size_t i = 0; i + n <= stats.size(); i += n) {
    hdc.observe(&stats[i]);
    mahalanobis.observe(&stats[i]);
  }
  hdc.finishRanges();
  for (size_t i = 0; i + n <= bundle.size(); i += n) {
    hdc.bundle(memory, &bundle[i]);
    mahalanobis.observe(&bundle[i]);
  }
  hdc.finish(memory);
  if (!mahalanobis.finish()) {
    fprintf(stderr, "covariance is not positive definite\n");
    return 3;
  }

  std::vector<float> out;
  for (size_t i = 0; i + n <= test.size(); i += n) {
    float binary = 0;
    float bipolar = 0;
    hdc.score(memory, &test[i], binary, bipolar);
    out.push_back(mahalanobis.score(&test[i]));
    out.push_back(binary);
    out.push_back(bipolar);
  }
  writeAll(argv[6], out);
  return 0;
}

// replay <accel|audio> <in.i16> <learn_s> <calibrate_s> <margin> <out.f32>: the firmware's own
// detector, fed in the firmware's block sizes and learning from t = 0. One row per finished block:
// t, phase, alerts, three scores, three thresholds.
int replay(char** argv) {
  static ml::ItemMemory memory;
  static ml::FeatureExtractor fx;
  const bool accel = std::string(argv[2]) == "accel";
  static ml::StreamDetector detector(accel ? ml::Kind::Accel : ml::Kind::Audio, memory, fx);
  const std::vector<int16_t> x = readAll<int16_t>(argv[3]);
  const size_t channels = accel ? 3 : 1;
  const size_t block = accel ? frame::kAccelSamples : frame::kAudioSamples;
  const float fs = accel ? ml::kAccelFs : ml::kAudioFs;

  memory.generate(ml::kSeed);
  detector.setMargin(static_cast<float>(atof(argv[6])));
  detector.learn(static_cast<float>(atof(argv[4])), static_cast<float>(atof(argv[5])));
  std::vector<float> out;
  ml::BlockResult r;
  for (size_t i = 0; (i + block) * channels <= x.size(); i += block) {
    if (!detector.push(&x[i * channels], block, r)) continue;
    out.push_back((i + block) / fs);
    out.push_back(static_cast<float>(r.phase));
    out.push_back(r.alerts);
    for (size_t m = 0; m < ml::kModels; m++) out.push_back(r.scores[m]);
    for (size_t m = 0; m < ml::kModels; m++) out.push_back(r.thresholds[m]);
  }
  writeAll(argv[7], out);
  return 0;
}

// Average microseconds per call of f(0) .. f(reps - 1).
template <typename F>
double microseconds(size_t reps, F f) {
  const std::chrono::steady_clock::time_point start = std::chrono::steady_clock::now();
  for (size_t i = 0; i < reps; i++) f(i);
  const std::chrono::duration<double, std::micro> took = std::chrono::steady_clock::now() - start;
  return took.count() / static_cast<double>(reps);
}

// bench <n> <windows>: time each model's steps on this computer, one "model,step,us" line each.
// Learn and score steps report microseconds per window, finish steps microseconds per call. The
// features are pseudorandom, since their values do not change the work. HDC's score computes the
// binary and bipolar scores together, as the node does.
int bench(char** argv) {
  static ml::ItemMemory memory;
  static ml::HdcModel hdc;
  static ml::MahalanobisModel mahalanobis;
  const size_t n = static_cast<size_t>(atoi(argv[2]));
  const size_t windows = static_cast<size_t>(atoi(argv[3]));
  if (n < 2 || n > ml::kMaxFeatures || windows < n + 1) {
    fprintf(stderr, "bench needs 2 to %u features and more windows than features\n",
            static_cast<unsigned>(ml::kMaxFeatures));
    return 2;
  }
  std::vector<float> x(windows * n);
  uint32_t state = 1;  // xorshift32, so every run times the same numbers
  for (size_t i = 0; i < x.size(); i++) {
    state ^= state << 13;
    state ^= state >> 17;
    state ^= state << 5;
    x[i] = static_cast<float>(state) / 4294967296.0f;
  }
  const float* w = x.data();
  volatile float sink = 0;  // keeps the compiler from dropping unused scores

  memory.generate(ml::kSeed);
  mahalanobis.begin(n);
  hdc.begin(n);
  const double mLearn = microseconds(windows, [&](size_t i) { mahalanobis.observe(w + i * n); });
  bool ok = true;
  const double mFinish = microseconds(100, [&](size_t) { ok = ok && mahalanobis.finish(); });
  if (!ok) {
    fprintf(stderr, "covariance is not positive definite\n");
    return 3;
  }
  const double mScore =
      microseconds(windows, [&](size_t i) { sink = sink + mahalanobis.score(w + i * n); });
  const double hRanges = microseconds(windows, [&](size_t i) { hdc.observe(w + i * n); });
  hdc.finishRanges();
  const double hBundle = microseconds(windows, [&](size_t i) { hdc.bundle(memory, w + i * n); });
  const double hFinish = microseconds(100, [&](size_t) { hdc.finish(memory); });
  const double hScore = microseconds(windows, [&](size_t i) {
    float binary = 0;
    float bipolar = 0;
    hdc.score(memory, w + i * n, binary, bipolar);
    sink = sink + binary + bipolar;
  });

  printf("mahalanobis,learn,%.4f\n", mLearn);
  printf("mahalanobis,finish,%.4f\n", mFinish);
  printf("mahalanobis,score,%.4f\n", mScore);
  printf("hdc,learn ranges,%.4f\n", hRanges);
  printf("hdc,learn bundle,%.4f\n", hBundle);
  printf("hdc,finish,%.4f\n", hFinish);
  printf("hdc,score,%.4f\n", hScore);
  return 0;
}

}  // namespace

int main(int argc, char** argv) {
  if (argc == 6 && strcmp(argv[1], "features") == 0) return features(argv);
  if (argc == 7 && strcmp(argv[1], "score") == 0) return score(argv);
  if (argc == 8 && strcmp(argv[1], "replay") == 0) return replay(argv);
  if (argc == 4 && strcmp(argv[1], "bench") == 0) return bench(argv);
  fprintf(stderr,
          "usage: ml_cli features <accel|audio> <fs> <in.f32> <out.f32>\n"
          "       ml_cli score <n> <stats.f32> <bundle.f32> <test.f32> <out.f32>\n"
          "       ml_cli replay <accel|audio> <in.i16> <learn_s> <calibrate_s> <margin> <out.f32>\n"
          "       ml_cli bench <n> <windows>\n");
  return 1;
}
