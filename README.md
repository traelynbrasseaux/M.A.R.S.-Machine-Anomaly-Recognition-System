# M.A.R.S. (Machine Anomaly Recognition System)

[![tests](https://github.com/traelynbrasseaux/M.A.R.S.-Machine-Anomaly-Recognition-System/actions/workflows/tests.yml/badge.svg)](https://github.com/traelynbrasseaux/M.A.R.S.-Machine-Anomaly-Recognition-System/actions/workflows/tests.yml)

A sensor node that learns a machine's normal vibration and sound signature and flags anomalies such as rotor unbalance, loose mounting, and pump intake clogs. Built by Traelyn Brasseaux and Martin Cook (Team MARS, UL Lafayette) for the Nexus Technology Cup (finals December 14 to 16, 2026).

**Project site:** <https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/>

The node is an ELEGOO ESP-WROOM-32 dev board (original ESP32 with a CP2102 USB-UART chip) carrying an ADXL345 accelerometer (800 Hz over I2C; 3,200 Hz in the SPI design) and an INMP441 microphone (16 kHz, I2S). It learns a machine's normal and detects faults on the board, its blue LED going solid on an alert, and a UPduino's iCE40 UP5K FPGA runs the binary HDC learning and scoring, with every score checked against the ESP32. Next come LoRa alerts and a casing with a magnetic mount; later, custom silicon (an ASIC).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/system-diagram-dark.png">
  <img alt="Pipeline from a machine, through an accelerometer and microphone, feature extraction and an HDC detector, to an alert: the blue LED now, LoRa alerts next. The node's part runs on an ESP32 and an iCE40 FPGA now, and later on custom silicon." src="docs/img/system-diagram.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/detection-timeline-dark.png">
  <img alt="HDC anomaly score over 140 seconds. After about a minute of learning, the score sits near 5 percent, under a 7.6 percent alert threshold, with no false alarms. Unbalance starts at 100 seconds, the score jumps to about 15 percent, and the first alert comes at 100.5 seconds." src="docs/img/detection-timeline.png">
</picture>

The timeline is simulated: a 25 Hz motor whose 1x shaft vibration becomes 4 times stronger at 100 s, replayed through the node's own C++ detector with 40 s of learning and 20 s of calibration. Rebuild every figure on this page with `uv run python scripts/make_figures.py` from `host/`, or some of them with `--only`, for example `--only tradeoffs`. The same run writes phone-sized versions of the wide charts for the project site (`*-mobile.png`), and LinkedIn-sized versions, an MP4 of the timeline, and the repo's social preview card to `host/results/social/`.

## Status

- [x] Node firmware streams accelerometer (800 Hz over I2C, 3,200 Hz in the SPI design) and microphone (16 kHz) frames over UART
- [x] Host tools: capture, simulator, frame loader, and MIMII and MAFAULDA dataset loaders
- [x] Features and models in Python: HDC and a Mahalanobis baseline, evaluated on public datasets
- [x] Features and models ported to C++ for the node, matching the Python (HDC binary bit for bit)
- [x] On-device learning, calibration and detection in the node firmware, with commands, score frames, button and LED
- [x] Binary HDC learning and scoring in Verilog on an iCE40 UP5K FPGA (UPduino), with every score checked against the ESP32
- [x] HDC compared with Mahalanobis on accuracy, compute cost and memory errors ([why HDC](#why-hdc-and-not-mahalanobis))
- [ ] Recordings and false alarms per hour on the real rig
- [ ] LoRa alerts
- [ ] Casing and magnetic mount
- [ ] Fixed-point golden model for the RTL
- [ ] Feature extraction in Verilog
- [ ] Custom silicon (ASIC)

## Live anomaly UI

Run from `host/` with the ESP32 connected over USB:

```bash
uv run mhm dashboard --port /dev/cu.usbserial-0001
```

Open **http://127.0.0.1:8765/** in your browser. Replace the serial port as needed (`COM5` on Windows, for example). Starting the server automatically starts a live run: keep the sensor still for 60 seconds of learning and about 30 seconds of calibration. Detection then continues without a time limit.

- **Movement** and **Audio** each show a bar per second: blue means training/calibration, green means no model flagged an anomaly, red means at least one model flagged an anomaly, and gray means idle.
- **Start** begins a fresh learning cycle and clears the displayed history. **Stop** sends the device's stop command and closes the serial connection.
- With this branch's firmware flashed, **BOOT** starts learning when idle and stops detection when active. The UI does not yet reliably reflect a physical-button stop; use the UI Stop control to end its connection.
- The current firmware uses **ESP32-only scoring**; FPGA offload is deliberately bypassed while its breadboard link is investigated. The UI aggregates all three detector alert bits, so a red bar need not match the ESP32 LED's selected model.

Preview without hardware:

```bash
uv run mhm dashboard --demo --http-port 8765
```

Demo mode uses synthetic repeating patterns, not sensor readings. The dashboard is a live-view prototype: it **does not save recordings** (`--out-dir` is currently unused), expose transport error counts, or reliably invalidate stale readings when data stops arriving. Do not run another serial tool on the same port while it is open. Use `mhm capture` separately when you need a saved recording.

Diagnostics, with the dashboard stopped:

```bash
uv run python scripts/check_device.py --port /dev/cu.usbserial-0001
```

This requests status and prints startup/health logs; opening the port may reset the ESP32. Advanced FPGA link testing is documented in [Physical link diagnosis](rtl/link-test/DIAGNOSE.md). That procedure temporarily flashes diagnostic programs and requires locally built FPGA artifacts.

## How the HDC detector works

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/hdc-explainer-dark.png">
  <img alt="Four steps with real bit patterns. Quantize: a feature is rounded to one of 16 levels, level 6 for a normal window and 15 for an unbalanced one. Bind: the feature's random ID pattern is XORed with its level's pattern. Bundle: a majority vote over all 33 bound patterns gives the window's pattern. Compare: 5.2 percent of bits differ from the learned normal for a normal window, 15.4 percent for an unbalanced one." src="docs/img/hdc-explainer.png">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/results-dark.png">
  <img alt="Dot plot of AUC. On MIMII pump audio, HDC binary scores 0.999 and the Mahalanobis baseline 0.992. On MAFAULDA rotor imbalance, HDC binary scores 0.914 and the baseline 0.963." src="docs/img/results.png">
</picture>

HDC needs only XOR, counting and comparing, which is what makes it a hardware target. It edges out the Mahalanobis baseline on pump audio and trails it on rotor imbalance, for reasons the next section tests. See the [evaluation results](docs/evaluation-results.md) for the full numbers and caveats. The results chart reads `host/results/*_device_metrics.csv`, so run `evaluate.py mimii` and `evaluate.py mafaulda` with `--backend device` before rebuilding it.

## Why HDC and not Mahalanobis

Mahalanobis distance is the classical baseline for this job, and on a processor it is the cheaper model. HDC earns its place where the detector goes next: off the processor, into a small FPGA and later a custom chip. The [2026-12-10 evaluation entry](docs/evaluation-results.md#2026-12-10-hdc-against-mahalanobis-on-accuracy-compute-cost-and-memory-errors) has every number and caveat behind this section.

**Accuracy.** Over 20 train and test splits, HDC leads on pump audio (mean AUC 1.000 against 0.989) and trails on rotor imbalance (0.917 against 0.976). The rotor gap comes from feature correlations: without them, Mahalanobis falls to HDC's level. HDC judges each feature against its own normal range, and MAFAULDA's normal records span shaft speeds of 12 to 61 Hz, which makes each feature's normal range wide. Learning one HDC prototype per speed closes 87% of the gap.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/rotor-gap-dark.png">
  <img alt="Dot plot of AUC on 20 train and test splits of MAFAULDA rotor imbalance. Mahalanobis averages 0.976. Mahalanobis without feature correlations averages 0.927, and HDC binary with one prototype 0.917. HDC binary with one prototype per recording, which is one per shaft speed, averages 0.968." src="docs/img/rotor-gap.png">
</picture>

**Compute cost.** On a processor, HDC is the slower model. On an FPGA, it needs no multipliers.

| | Mahalanobis | HDC binary |
|---|---|---|
| Score one audio window on a PC (node's C++) | 0.55 µs | 71 µs |
| Finish learning on a PC | 17 µs, a 45 by 45 matrix inverse | 4.5 µs, a majority vote |
| On the UPduino's iCE40 UP5K FPGA | not built: needs multipliers, and a matrix inverse to learn on the device | 2,041 of 5,280 logic cells (39%), 0 of 8 multiplier blocks, every score matching the ESP32's |

An audio window arrives every 32 ms, so either model keeps up easily on a processor. Speed is not the argument for HDC.

**Memory errors.** Flip random bits in each trained model's memory, and Mahalanobis breaks at error rates HDC shrugs off. One flipped exponent bit in one of its 2,025 matrix entries can swamp every score. HDC spreads each feature across 4,096 bits, so one bad bit moves a score by 1/4,096. At the threshold set before the corruption, HDC keeps catching faults but adds false alarms, while Mahalanobis starts missing faults. This matters for low-voltage memory in a future chip, not for the ESP32 at normal voltage.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/bit-errors-dark.png">
  <img alt="AUC against the share of stored bits flipped, from 1 in a million to 1 in 10, for pump audio and rotor vibration. On pump audio, Mahalanobis falls from 0.99 to a median of 0.53 at 1 bit in 10,000, while HDC stays at 1.000 up to 1 bit in 100 and 0.92 at 1 in 10. On rotor vibration, Mahalanobis falls from 0.97 to 0.78 at 1 in 10,000 and 0.5 from 1 in 300 on, while HDC holds about 0.91 to 1 in 100 and drops to 0.62 at 1 in 10." src="docs/img/bit-errors.png">
</picture>

For the demo table, [`docs/img/why-hdc-poster.png`](docs/img/why-hdc-poster.png) puts all three on one 1920 by 1080 slide ([dark version](docs/img/why-hdc-poster-dark.png)). To reproduce the numbers, from `host/`:

```bash
uv run python scripts/robustness.py splits mafaulda
uv run python scripts/robustness.py splits mimii --stride 4
uv run python scripts/robustness.py bit-errors mafaulda
uv run python scripts/robustness.py bit-errors mimii
uv run python scripts/benchmark_models.py
uv run python scripts/make_figures.py --only tradeoffs
```

## Current I2C hardware run (protocol version 2)

This branch includes PR #1's right-slot microphone fix and supports the existing
ADXL345 wiring: SDA=23, SCL=18, CS=3V3, SDO=GND. No SPI rewiring is needed.
The UART runs at **460800 baud** for USB reliability on this Mac.
The accelerometer runs at **800 Hz** over 400 kHz I2C (25 frames/s); the microphone
remains 16 kHz (62.5 frames/s). Host and firmware must both use this branch.
Protocol version 2 prevents the old 3200 Hz tools from misinterpreting new captures.
Use the original branch to read version 1 captures. Vibration bandwidth is now
400 Hz; feature bands above that contain no usable signal.

From `host/`, record a normal computer baseline:

```bash
uv run mhm capture --port /dev/cu.usbserial-0001 --machine computer --condition normal --speed unknown --run 1 --duration 120 --send "learn 60 30"
```

Secure the accelerometer to the case and leave it still during baseline capture.
The detector now runs on the board: its model storage is allocated in smaller
blocks to fit the ESP32's heap regions. Keep the machine normal through roughly
60 seconds of learning and 30 seconds of calibration; then detection continues
on both streams. The blue LED blinks throughout learning, calibration, and normal detection,
and stays solid on an
alert. BOOT starts the same sequence without a host command. Models are held
in RAM, so after power loss or reset, learn again. USB capture saves raw data and
on-device scores; it does not perform the device's calculations.

`--send` waits for valid node frames and a one-second startup interval so an
adapter-triggered reset does not lose the command. Closing capture stops only
host recording; the board continues detection while powered. Reopening USB
may reset this board, so start a fresh learning run after reconnecting.
Calibration counts actual window duration at 800 Hz (about 30.72 seconds for
a requested 30 seconds), instead of assuming each score block is one second. Increase
`--run` for each recording. A normal computer recording is a baseline, not a
validated fault-detection result. The original SPI design notes below describe
the upstream hardware; this branch's I2C configuration takes precedence.

## Layout

| Path | What lives there |
|------|------------------|
| `firmware/node/` | PlatformIO project for the node: sampling and UART framing. Pins are in `include/pins.h`. |
| `host/` | Python package `mhm` (uv, Python 3.12): capture tool, simulator, features, models, dataset loaders |
| `host/scripts/` | Dataset download scripts, `evaluate.py`, `robustness.py` (splits and memory errors), `benchmark_models.py`, and `make_figures.py` for the README figures |
| `rtl/` | Verilog: the binary HDC core and its SPI bridge to the ESP32, for the iCE40 FPGA |
| `site/` | The [project site](https://traelynbrasseaux.github.io/M.A.R.S.-Machine-Anomaly-Recognition-System/), deployed to GitHub Pages; see [site/README.md](site/README.md) |
| `docs/` | [Node to host interface](docs/interface.md), [capture conventions](docs/capture-conventions.md), and [evaluation results](docs/evaluation-results.md); README figures in `docs/img/` |
| `data/`, `logs/` | Captures, datasets, and logs (gitignored) |

## Setup

```bash
cd host
uv sync
uv run pre-commit install    # ruff check and format on every commit
```

Run the commands below from `host/`. Captures go to `data/captures/` and plots to `host/results/`, both relative to the repo root, wherever you run them from.

## Simulator to evaluation, end to end

`mhm simulate` emits valid frames like a real node: a shaft rotating at 25 Hz with harmonics and noise on the accelerometer, blade-pass tones on the microphone, and `--unbalance` boosting the 1x order. Piping it into `mhm capture` exercises the same parser, log format, and loader the hardware will use.

```bash
for run in 1 2 3 4 5; do
  uv run mhm simulate --fast --duration 60 --seed $run |
    uv run mhm capture --port - --machine sim --condition normal --speed 1500rpm --run $run
done
for run in 1 2; do
  uv run mhm simulate --fast --duration 60 --unbalance --seed $((10 + run)) |
    uv run mhm capture --port - --machine sim --condition unbalance --speed 1500rpm --run $run
done
uv run python scripts/evaluate.py captures --stream accel
uv run python scripts/evaluate.py captures --stream audio
```

- Pipes need bash (Git Bash on Windows), cmd, or PowerShell 7.4+. Windows PowerShell 5.1 re-encodes binary pipes and corrupts the frames.
- Drop `--fast` to stream in real time and watch the live summary. Add `--drop-rate 0.02 --corrupt-rate 0.02` to see dropped frames and CRC errors counted.
- To use a virtual serial port instead of a pipe, create a pair (`socat -d -d pty,raw,echo=0 pty,raw,echo=0` on Linux or macOS, com0com on Windows), then `mhm simulate --port <one end>` and `mhm capture --port <other end>`.

`evaluate.py` holds out whole runs for test and threshold calibration, fits each model on normal windows only, and reports ROC AUC, pAUC (FPR up to 0.1, DCASE 2020 definition), and detection and false alarm rates at a threshold set from the calibration normals.

## Capturing from the node

```bash
uv run mhm capture --port COM5 --machine fan1 --condition normal --speed 1500rpm --run 1 --duration 120 --send "learn 60 30"
```

The live summary shows frames per second per stream (expect 100 accel and 62.5 audio), CRC errors, and dropped frames. Lines starting with `[node]` are log frames from the firmware, for example a sensor that failed to come up. Naming, vocabulary, and the recording routine are in [capture-conventions.md](docs/capture-conventions.md).

`--port` also takes pyserial URLs such as `socket://host:port` or `rfc2217://host:port`, so capture and `--send` work unchanged through a serial-over-network bridge.

## On-device detection

The node runs the same features and models as `host/mhm`, ported to C++ in `firmware/node/lib/ml`, and learns normal from live data. A test run:

```bash
uv run mhm capture --port COM5 --machine fan1 --condition normal --speed 1500rpm --run 1 \
  --duration 300 --send "learn 60 30"
```

The node learns for 60 s (30 s measuring each feature's range, 30 s building the HDC prototype and Mahalanobis statistics), calibrates its thresholds for 30 s, then detects. `[ml]` lines in the live output show each phase change and any alert, and the capture keeps the node's per-second scores alongside the raw data. The BOOT button starts the same sequence when idle and stops detection when active. The LED blinks while running and lights solid on an alert. All commands are in [interface.md](docs/interface.md#commands).

Checking the C++ on the PC, no board needed:

- `uv run pytest` builds `lib/ml` for the PC (`pio run -e native`) and checks it against the Python: features match to float32 rounding, HDC binary scores bit for bit, Mahalanobis within 0.1%. Without `pio` on PATH those tests skip.
- `uv run python scripts/evaluate.py mimii --backend device` runs an evaluation through the C++ instead of the Python.
- `uv run mhm replay data/captures/<file>.bin --learn 60 --calibrate 30` feeds a raw capture through the node's own detector and reports what it would have flagged. Use it to try other learn times or margins on a real recording without recording again.

## Live microphone playback

To hear the microphone through the computer's default audio output, run from `host/`:

```bash
uv run python scripts/listen.py --port COM3
```

Use headphones or low speaker volume to avoid feedback. Press Ctrl+C to stop.
Optional `--gain 4` sets playback amplification and `--duration 20` limits playback
to 20 seconds. Close the listener before running capture on the same serial port.
The current hardware checkout receives audio using `I2S_CHANNEL_FMT_ONLY_RIGHT`;
if changing the microphone's L/R wiring, match the firmware channel to the active slot.


## Public datasets

```bash
uv run python scripts/download_mimii.py       # pump, 6 dB, id_00: 150 normal + 100 abnormal, about 0.47 GB
uv run python scripts/download_mafaulda.py    # 49 normal + 18 imbalance records, about 0.44 GB
uv run python scripts/evaluate.py mimii
uv run python scripts/evaluate.py mafaulda
```

Both scripts read the archive's index over HTTP range requests and fetch only the chosen files, so the multi-GB zips are never downloaded whole. They print the size first and refuse anything over `--max-gb` (default 1.0).

## Tests and lint

```bash
cd host
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Firmware

```bash
cd firmware/node
pio run                  # build for the board
pio run -t upload        # flash over USB
pio run -e native        # build lib/ml for the PC, which the host tests use
```

Windows and macOS may need the Silicon Labs CP210x driver before the board shows up as a serial port. Pins are in `include/pins.h`, and the wiring table is in [interface.md](docs/interface.md#pin-map). At boot the node reports each sensor in a log frame; if one fails its check (for example the ADXL345 ID read), the node says so and keeps streaming the other.

### UPduino-assisted runs

**Current demo firmware bypasses FPGA offload and uses ESP32-only scoring.** The hardware path below describes the earlier integrated mode; its code and diagnostics remain available while the physical link is investigated.

The integrated UPduino binary HDC backend is in [`rtl/spi-hdc`](rtl/spi-hdc/README.md). Power both boards by USB, keeping the tested jumper mapping (especially ESP32 D21 -> UPduino32). At boot, `fpga HDC ready` confirms hardware mode; `status` reports operations, scoring, retries, and failures. The firmware selects binary HDC for the ESP32 blue anomaly LED when the FPGA is available. Press BOOT or send `learn` for the usual 60-second learning plus roughly 30-second calibration cycle.

The FPGA performs binary HDC learning and scoring on ESP32-quantized features. Every returned score is checked against software before use. Mahalanobis and bipolar HDC remain on ESP32. Missing FPGA at boot is explicitly reported as software mode; a failure during a hardware-backed run stops the affected detector. Mac recording still requires starting the host capture tool.
