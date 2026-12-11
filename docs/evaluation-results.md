# Evaluation results

Newest entry first. Each entry records the code it was run on and what hardware it does or does not cover.

## 2026-12-10: HDC against Mahalanobis, on accuracy, compute cost and memory errors

**Status: public datasets, a PC, and the FPGA build tools.** Code at the commit that adds `host/scripts/robustness.py`, on top of `b59a3b8`. No recordings from the real rig. Accuracy and memory-error runs use the Python models (`host/mhm`). Timings use the node's C++ (`firmware/node/lib/ml`) built for a PC. FPGA resources come from yosys and nextpnr on `rtl/spi-hdc`.

This entry asks three questions. Why does HDC trail Mahalanobis on rotor imbalance? Is HDC cheaper to run? And what, if anything, does HDC do better?

### Accuracy over 20 train and test splits

`robustness.py splits` repeats the protocol of the 2026-10-18 entry with split seeds 0 to 19, and adds two controls:

- **Mahalanobis, no correlations:** the sum of squared z-scores, `DiagonalMahalanobis`. Like HDC, it judges each feature against its own normal range and ignores how features vary together.
- **HDC binary, prototype per recording:** `MultiPrototypeHdc`, one prototype per normal training recording and the nearest one scores. Each MAFAULDA record runs at one shaft speed, so this is one prototype per speed. All prototypes share one quantizer.

**MAFAULDA imbalance** (all windows)

| Model | Mean AUC | Range | Mean pAUC | Recall | FPR |
|-------|----------|-------|-----------|--------|-----|
| Mahalanobis | **0.976** | 0.948 to 1.000 | 0.907 | 0.93 | 0.14 |
| Mahalanobis, no correlations | 0.927 | 0.864 to 0.972 | 0.724 | 0.79 | 0.14 |
| HDC binary | 0.917 | 0.852 to 0.966 | 0.688 | 0.78 | 0.15 |
| HDC bipolar | 0.911 | 0.843 to 0.957 | 0.663 | 0.76 | 0.15 |
| HDC binary, prototype per recording | **0.968** | 0.941 to 0.997 | 0.835 | 0.90 | 0.20 |

**MIMII pump, 6 dB, `id_00`** (every 4th window, to keep 20 splits affordable)

| Model | Mean AUC | Range | Mean pAUC | Recall | FPR |
|-------|----------|-------|-----------|--------|-----|
| Mahalanobis | 0.989 | 0.988 to 0.991 | 0.968 | 0.97 | 0.07 |
| Mahalanobis, no correlations | 1.000 | 0.999 to 1.000 | 0.996 | 1.00 | 0.10 |
| HDC binary | **1.000** | 1.000 to 1.000 | 0.999 | 1.00 | 0.09 |
| HDC bipolar | 1.000 | 0.999 to 1.000 | 0.997 | 1.00 | 0.10 |
| HDC binary, prototype per recording | 1.000 | 0.999 to 1.000 | 0.996 | 1.00 | 0.11 |

Recall and FPR are means at each split's calibration threshold, the 95th percentile of its calibration normals.

1. **HDC's deficit on rotors is real.** HDC binary scored below Mahalanobis on all 20 splits.
2. **The deficit comes from feature correlations.** Without its correlations, Mahalanobis falls to HDC's level (0.927 against 0.917). Bipolar HDC, which skips the rounding to bits, is no better (0.911), so binarization is not the cause. HDC's prototype holds each feature's typical level, and its Hamming distance adds up per-feature disagreements. It cannot represent "this band is only this loud when that band is too". That matters on MAFAULDA, whose normal records span shaft speeds of about 12 to 61 Hz: the 1x vibration peak moves between frequency bands with speed, so each feature's normal range is wide.
3. **One prototype per speed closes most of the gap.** It closes 87% of the gap in mean AUC (0.968 against 0.976), less of it at low false alarm rates (pAUC 0.835 against 0.907), and raises false alarms at the calibrated threshold (FPR 0.20 against 0.14). This tests finding 3 of the 2026-10-18 entry after the fact, rather than tuning for it. On the node, it would mean learning once per operating speed. The FPGA core holds one prototype per stream, so that needs RTL changes.
4. **On pump audio, HDC leads on every split** (1.000 against 0.989). There, dropping the correlations helps Mahalanobis (0.989 to 1.000). One possible cause, not tested: the 13 MFCCs are linear combinations of the 32 log mel bands, so the audio covariance is nearly singular, and the ridge only partly steadies its inverse.

### Compute cost

`benchmark_models.py` times the node's C++ on a PC (AMD Ryzen 7 7800X3D, Windows 11, `-O2`), the fastest of 5 runs of 2,000 windows each. An ESP32 is slower, but the comparison between models should hold. ESP32 timings are not measured yet.

| Step | Mahalanobis, 33 vibration features | HDC, 33 vibration features | Mahalanobis, 45 audio features | HDC, 45 audio features |
|------|------|------|------|------|
| Score one window | 0.27 µs | 53 µs | 0.55 µs | 71 µs |
| Learn from one window | 0.14 µs | 51 µs (bundling) | 0.23 µs | 68 µs (bundling) |
| Finish learning, once | 7 µs (matrix inverse) | 4.5 µs | 17 µs (matrix inverse) | 4.5 µs |

HDC's score includes the bipolar score, which the node computes alongside the binary one. A window arrives every 32 ms for audio (512 samples at 16 kHz) and every 640 ms for vibration (512 samples at 800 Hz).

**On a processor, HDC is the slower model, by about 130 times per audio window.** A CPU handles HDC's 4,096-bit patterns about one bit at a time, while Mahalanobis needs about 2,000 multiply-adds. Both models use a small fraction of the time between windows, so speed on a processor is not an argument for HDC.

**On the FPGA, HDC needs no multipliers.** `rtl/spi-hdc` (the HDC core plus its SPI bridge to the ESP32), built for the UPduino's iCE40 UP5K:

| Resource | Used |
|----------|------|
| Logic cells | 2,041 of 5,280 (39%) |
| DSP multiplier blocks | 0 of 8 |
| SPRAM blocks | 2 of 4 |
| Block RAM (EBR) | 2 of 30 |
| Timing | meets 24 MHz, 29.1 MHz maximum |

The core learns by counting votes and scores with XOR and bit counts. Its constant multiplications compile to shifts and adds, and the build passes no `-dsp` flag to `synth_ice40`. The upstream RTL notes (`feat/fpga-rtl`) put the core at about 2 ms per window at 24 MHz, using one 16-bit datapath to save logic. Each 64-byte SPI message takes about 5 ms at 100 kHz.

Mahalanobis could also go on this FPGA: scoring 45 features takes 2,025 multiply-adds per window, which its 8 DSP blocks could handle. The hard part would be learning on the device, which needs a 45 by 45 matrix inverse, in double precision on the ESP32 today, done in fixed-point logic instead. Nobody has built that, so this is a harder design, not an impossible one.

### Memory errors

`robustness.py bit-errors` trains each model once (split seed 0, every 8th window), sets its threshold from the calibration normals, then flips random bits in everything the model reads while scoring and scores the test set again. Each bit flips independently with the given probability, once, after learning. There are 12 random corruptions per rate.

- **Mahalanobis** (67,680 bits for audio): mean, 1/std and the precision matrix, as float32.
- **HDC binary** (260,928 bits for audio): the prototype, the quantizer's edges and widths as float32, and the whole item memory (feature IDs, level patterns, tiebreak pattern). HDC takes about 4 times as many flips at each rate.

Median AUC, with the worst of the 12 trials in brackets:

| Bits flipped | Pump: Mahalanobis | Pump: HDC binary | Rotor: Mahalanobis | Rotor: HDC binary |
|---|---|---|---|---|
| None | 0.990 | 1.000 | 0.966 | 0.917 |
| 1 in 100,000 | 0.990 (0.987) | 1.000 (1.000) | 0.966 (0.966) | 0.917 (0.917) |
| 1 in 10,000 | **0.534** (0.000) | 1.000 (1.000) | **0.784** (0.441) | 0.917 (0.917) |
| 1 in 1,000 | 0.220 (0.000) | 1.000 (0.996) | 0.431 (0.182) | 0.915 (0.880) |
| 1 in 100 | 0.500 (0.005) | 1.000 (0.995) | 0.500 (0.343) | 0.906 (0.847) |
| 1 in 10 | 0.500 (0.500) | 0.923 (0.132) | 0.500 (0.500) | 0.619 (0.350) |

At the threshold set before the corruption, pump audio:

| Bits flipped | Mahalanobis: recall | Mahalanobis: FPR | HDC: recall | HDC: FPR |
|---|---|---|---|---|
| None | 0.98 | 0.08 | 1.00 | 0.09 |
| 1 in 10,000 | 0.48 | 0.34 | 1.00 | 0.14 |
| 1 in 1,000 | 0.35 | 0.32 | 1.00 | 0.98 |
| 1 in 10 | 0.00 | 0.00 | 1.00 | 1.00 |

1. **Mahalanobis breaks at error rates HDC shrugs off.** On pump audio, its median AUC falls to 0.53 at 1 bit in 10,000, and some trials at 3 in 100,000 already fall to 0.24. HDC keeps a median of 0.999 or better through 3 bits in 100, despite holding 4 times as many bits.
2. **Why:** one flipped high exponent bit in one of Mahalanobis's 2,025 matrix entries makes that entry enormous, and it then dominates every score. AUCs below 0.5 mean the ranking has turned upside down. HDC spreads each feature across 4,096 bits, so one bad bit moves a score by 1/4,096.
3. **The two fail differently.** At the old threshold, HDC keeps catching every fault but adds false alarms, because a corrupted item memory pushes every score up. Its ranking survives, so running `learn` again restores it. Mahalanobis starts missing faults while also raising false alarms. At high rates its scores become NaN, which never crosses a threshold, so it goes silent and misses everything. For a safety monitor, false alarms are the better way to fail.
4. **This matters for future hardware, not today's node.** At normal voltage, memory errors on the ESP32 are rare, so none of this changes how the current node behaves. Error rates in this range appear when memory runs at reduced voltage to save energy, as a custom chip might. This entry measures no hardware error rates. On the FPGA, a reset regenerates the item memory from the LFSR, though not a learned prototype.

Caveats: one split, every 8th window, and a single round of corruption after learning rather than errors that keep arriving. A NaN quantizer edge reads as level 0, a choice, because the node's C++ leaves that cast undefined.

### What this means for the design

- On a processor, Mahalanobis is cheaper. It is also more accurate on variable-speed rotors, unless HDC learns a prototype per speed.
- HDC's case is about where the detector runs next. It needs no multipliers and no matrix inverse to learn, it fits in 39% of a small FPGA with every score matching the ESP32's, and it fails safe when its memory fails.
- It matches or beats Mahalanobis on pump audio, which is the demo's target.

### Reproducing

```bash
cd host
uv run python scripts/robustness.py splits mafaulda
uv run python scripts/robustness.py splits mimii --stride 4
uv run python scripts/robustness.py bit-errors mafaulda
uv run python scripts/robustness.py bit-errors mimii
uv run python scripts/benchmark_models.py
uv run python scripts/make_figures.py --only tradeoffs
```

FPGA resources, from the repository root with OSS CAD Suite on PATH:

```bash
yosys -p 'read_verilog rtl/src/mem/ice40/spram.v rtl/src/hdc_core.v rtl/spi-hdc/bridge.v rtl/spi-hdc/top.v; synth_ice40 -top top -json logs/spi-hdc.json'
nextpnr-ice40 --up5k --package sg48 --freq 24 --json logs/spi-hdc.json --pcf rtl/spi-hdc/pins.pcf --asc logs/spi-hdc.asc
```

## 2026-10-18: pre-hardware baseline

**Status: pre-hardware.** Code at commit `708a4e8`. Martin has the ESP32 board wired to both sensors and streaming, but no recordings from the real rig are in these results, and the on-device ML firmware has not yet run on the board. Every number below comes from public datasets or the simulator, computed on a PC, both in Python (`host/mhm`) and with the node's C++ (`firmware/node/lib/ml`) built for the PC.

### What was evaluated

| Model | How it scores a window | Why it is here |
|-------|------------------------|----------------|
| Mahalanobis | Distance from the average normal feature vector, in units of normal variation, including how features vary together | Classical baseline that HDC has to match |
| HDC binary | Each feature rounded to one of 16 levels, encoded as 4,096-bit patterns, merged by majority vote; Hamming distance to one normal prototype | Hardware target: only XOR, counting and comparing |
| HDC bipolar | Same encoding, but keeps vote totals instead of rounding them; cosine distance to the prototype | Shows what binary's rounding gives up |

- **Features:** 1,024-sample windows every 512 samples. Vibration gives 33 numbers per window: per axis, 8 log band energies from 5 to 1,600 Hz, RMS, kurtosis and crest factor. Audio gives 45: 32 log mel band energies and 13 MFCCs.
- **Protocol:** models learn from normal data only. Normal recordings are dealt out whole (a clip, a record, or a capture run) into training, calibration and test sets, so no recording is split across them. A recording's score is the mean of its window scores. The alarm threshold is the 95th percentile of the calibration recordings' scores. The test set is the held-out normals plus all faulty recordings. Split seed 0.
- **Backends:** `python` runs `host/mhm`. `device` runs the node's C++, which learns as the node does: feature ranges from the first half of the training windows and the HDC prototype from the second half. Mahalanobis uses all of them.

### Metrics

- **AUC:** the chance that a random faulty recording scores higher than a random normal one. 1.0 separates perfectly, 0.5 is a coin flip. It does not depend on the threshold.
- **pAUC:** AUC over false positive rates of 10% or less, scaled to 0 to 1 (DCASE 2020 definition, no McClish correction).
- **Recall** (detection rate) and **FPR** (false alarm rate) at the calibration threshold.
- **Precision, F1, accuracy** at the same threshold. These depend on the test mix, which here is 50% to 57% faulty, far more than a real machine sees. The TP / FN / FP / TN counts let you recompute any of them.

### Datasets and how they apply

| Dataset | What it is | Subset used | Tests our target fault | Caveats |
|---------|------------|-------------|------------------------|---------|
| MIMII (Hitachi, 2019) | Factory recordings of pumps, fans, valves and slide rails, normal and faulty, with background noise mixed in at 6, 0 and -6 dB | Pump `id_00`, 6 dB, microphone channel 0 at 16 kHz: 150 normal and 100 abnormal clips of 10 s | Pump intake clog (MIMII pump faults include clogging, leakage and contamination), audio stream | Lab microphone array, not a mic on the machine; the cleanest noise level; the first 150 normal files, likely one session; fault types not labelled separately |
| MAFAULDA (UFRJ) | Bench rig with a motor-driven rotor on two bearings, industrial accelerometers at 50 kHz, faults set up by hand | Underhang bearing, 3 axes, downsampled to 3,125 Hz to match the ADXL345: all 49 normal records plus 6 imbalance records each at 6, 20 and 35 g, 5 s each | Rotor unbalance, vibration stream; the rig is close to Martin's motor rig | Lab accelerometers far quieter than our MEMS part; shaft speed varies from about 12 to 61 Hz across records; small test set |
| Simulator (`mhm simulate`) | Our frame format with a 25 Hz shaft, vibration at 1x, 2x and 3x the shaft speed, blade-pass tones and noise; unbalance makes 1x 4 times stronger | 5 normal and 2 unbalance runs of 60 s, cut into 5 s segments | Pipeline checks only | Faults are obvious by construction |

No dataset covers loose mounting; that needs our own captures.

### Results

**MIMII pump, 6 dB, `id_00`** (train 60, calibration 15, test 75 normal + 100 abnormal)

| Backend | Model | AUC | pAUC | Recall | FPR | Precision | F1 | Accuracy | TP / FN / FP / TN |
|---------|-------|-----|------|--------|-----|-----------|----|----------|-------------------|
| python | Mahalanobis | 0.992 | 0.972 | 0.98 | 0.15 | 0.90 | 0.94 | 0.93 | 98 / 2 / 11 / 64 |
| python | HDC binary | 0.999 | 0.995 | 1.00 | 0.13 | 0.91 | 0.95 | 0.94 | 100 / 0 / 10 / 65 |
| python | HDC bipolar | 1.000 | 0.996 | 1.00 | 0.09 | 0.93 | 0.97 | 0.96 | 100 / 0 / 7 / 68 |
| device | Mahalanobis | 0.992 | 0.972 | 0.98 | 0.15 | 0.90 | 0.94 | 0.93 | 98 / 2 / 11 / 64 |
| device | HDC binary | 0.999 | 0.995 | 1.00 | 0.09 | 0.93 | 0.97 | 0.96 | 100 / 0 / 7 / 68 |
| device | HDC bipolar | 0.999 | 0.995 | 1.00 | 0.11 | 0.93 | 0.96 | 0.95 | 100 / 0 / 8 / 67 |

**MAFAULDA imbalance** (train 25, calibration 6, test 18 normal + 18 abnormal)

| Backend | Model | AUC | pAUC | Recall | FPR | Precision | F1 | Accuracy | TP / FN / FP / TN |
|---------|-------|-----|------|--------|-----|-----------|----|----------|-------------------|
| python | Mahalanobis | 0.963 | 0.944 | 0.83 | 0.00 | 1.00 | 0.91 | 0.92 | 15 / 3 / 0 / 18 |
| python | HDC binary | 0.920 | 0.833 | 0.56 | 0.00 | 1.00 | 0.71 | 0.78 | 10 / 8 / 0 / 18 |
| python | HDC bipolar | 0.914 | 0.833 | 0.50 | 0.00 | 1.00 | 0.67 | 0.75 | 9 / 9 / 0 / 18 |
| device | Mahalanobis | 0.963 | 0.944 | 0.83 | 0.00 | 1.00 | 0.91 | 0.92 | 15 / 3 / 0 / 18 |
| device | HDC binary | 0.914 | 0.833 | 0.61 | 0.00 | 1.00 | 0.76 | 0.81 | 11 / 7 / 0 / 18 |
| device | HDC bipolar | 0.920 | 0.802 | 0.44 | 0.00 | 1.00 | 0.62 | 0.72 | 8 / 10 / 0 / 18 |

**Simulated captures** (train 24, calibration 12, test 24 normal + 24 unbalance segments of 5 s)

| Stream | Backend | Model | AUC | pAUC | Recall | FPR | Precision | F1 | Accuracy | TP / FN / FP / TN |
|--------|---------|-------|-----|------|--------|-----|-----------|----|----------|-------------------|
| accel | python | Mahalanobis | 1.000 | 1.000 | 1.00 | 0.12 | 0.89 | 0.94 | 0.94 | 24 / 0 / 3 / 21 |
| accel | python | HDC binary | 1.000 | 1.000 | 1.00 | 0.33 | 0.75 | 0.86 | 0.83 | 24 / 0 / 8 / 16 |
| accel | python | HDC bipolar | 1.000 | 1.000 | 1.00 | 0.25 | 0.80 | 0.89 | 0.88 | 24 / 0 / 6 / 18 |
| accel | device | Mahalanobis | 1.000 | 1.000 | 1.00 | 0.12 | 0.89 | 0.94 | 0.94 | 24 / 0 / 3 / 21 |
| accel | device | HDC binary | 1.000 | 1.000 | 1.00 | 0.29 | 0.77 | 0.87 | 0.85 | 24 / 0 / 7 / 17 |
| accel | device | HDC bipolar | 1.000 | 1.000 | 1.00 | 0.25 | 0.80 | 0.89 | 0.88 | 24 / 0 / 6 / 18 |
| audio | python | Mahalanobis | 1.000 | 1.000 | 1.00 | 0.17 | 0.86 | 0.92 | 0.92 | 24 / 0 / 4 / 20 |
| audio | python | HDC binary | 1.000 | 1.000 | 1.00 | 0.08 | 0.92 | 0.96 | 0.96 | 24 / 0 / 2 / 22 |
| audio | python | HDC bipolar | 1.000 | 1.000 | 1.00 | 0.04 | 0.96 | 0.98 | 0.98 | 24 / 0 / 1 / 23 |
| audio | device | Mahalanobis | 1.000 | 1.000 | 1.00 | 0.17 | 0.86 | 0.92 | 0.92 | 24 / 0 / 4 / 20 |
| audio | device | HDC binary | 1.000 | 1.000 | 1.00 | 0.08 | 0.92 | 0.96 | 0.96 | 24 / 0 / 2 / 22 |
| audio | device | HDC bipolar | 1.000 | 1.000 | 1.00 | 0.08 | 0.92 | 0.96 | 0.96 | 24 / 0 / 2 / 22 |

### C++ port checks

These run in `uv run pytest`, which builds `lib/ml` for the PC first.

| Check | Measured | Test tolerance |
|-------|----------|----------------|
| Vibration features vs Python | max abs difference 1.8e-6 | 1e-4 |
| Audio features vs Python | max abs difference 6.0e-7 | 1e-4 |
| HDC binary scores | identical, bit for bit | exact |
| HDC bipolar scores | max abs difference 3.7e-9 | 1e-6 |
| Mahalanobis scores | max relative difference 4.9e-5 | 1e-3 |

The node's full detector (learning, calibration and 1 s detection blocks) was replayed on the PC with `learn 60 30` and the default margin of 1.2, over 130 s of normal simulated data followed by 30 s of unbalance:

- **No false alarms:** 0 alarms in 42 normal accel blocks and 40 normal audio blocks, for all three models.
- **Full detection:** every unbalance block was flagged, 30 of 30 accel and 29 of 29 audio, for all three models.
- **Reaction time:** `mhm replay` on a capture whose unbalance starts at 100 s, run with `--learn 40 --calibrate 20`, raised the first alert between 100.5 and 101.5 s, with none before.

### Findings

1. **The C++ matches the Python.** Mahalanobis gives identical results on both datasets. HDC is within 0.006 AUC, a difference that comes from the node's two-phase learning.
2. **All three models separate the MIMII pump faults** (AUC 0.99 or better), with HDC slightly ahead.
3. **On MAFAULDA, Mahalanobis leads** (0.963 against 0.91 to 0.92). A likely cause, not yet tested: the records span shaft speeds of about 12 to 61 Hz, and one averaged HDC prototype represents a multi-speed "normal" less well than a covariance model does. Prototypes per speed range would test that. *Tested in the 2026-12-10 entry: one prototype per speed closes 87% of the AUC gap.*
4. **Thresholds, more than separation, limit recall and false alarms.** MAFAULDA recall was 0.44 to 0.83 at zero false alarms, because the threshold came from only 6 calibration records. On the simulator, false alarms ran from 4% to 33% in this table, and from 0% to 33% across split seeds, depending on which run calibrated.
5. **False alarms per hour is the number that matters on the real machine.** A false alarm rate near 10% on 10 s clips would mean about 30 false alarms an hour.

### Not yet measured (needs the board)

- **Memory headroom:** the ML needs about 200 KB of the ESP32's roughly 300 KB heap, estimated from object sizes. The node's 10 s health log reports free and largest-block heap.
- **ML speed:** about 20% of one core, estimated. The health log reports the worst processing time per frame and any dropped ML blocks.
- **Real-rig performance:** false alarms per hour after remounting, and detection of unbalance, loose mounting and pump clogs.
- **Threshold margin:** what margin works on real captures, tried with `mhm replay` on recorded runs.

### Reproducing

```bash
cd host
uv run python scripts/download_mimii.py
uv run python scripts/download_mafaulda.py
uv run python scripts/evaluate.py mimii                      # add --backend device for the C++
uv run python scripts/evaluate.py mafaulda
uv run python scripts/evaluate.py captures --stream accel    # after the simulator loop in the README
uv run python scripts/evaluate.py captures --stream audio
```

`evaluate.py` prints AUC, pAUC, recall and false alarm rate, and saves ROC and score plots to `host/results/`. Precision, F1 and accuracy above were computed from the TP / FN / FP / TN counts at the same thresholds.
