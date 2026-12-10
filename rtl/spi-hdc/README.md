# ESP32 / UPduino binary HDC bridge

Hardware: ESP32 RX2/GPIO16 -> UPduino23 SCK; TX2/GPIO17 -> 25 MOSI; D19 -> 26 MISO; D21 -> 32 active-low CS; GND -> GND. Power both boards separately by USB. Sensor wiring remains I2C SDA23/SCL18 and microphone 26/25/33 on the ESP32.

The core and SPRAM wrappers in `../src` come from upstream `feat/fpga-rtl`, commit `1e8020e93aac11c86ab778d516f4b99fd33fae9f`. The core has two independent binary HDC contexts, 4096 dimensions, 16 levels, 45 available feature IDs, and seed 0x1234ABCD. Context 0 is acceleration; context 1 is audio.

The ESP32 extracts floating point features and learns quantizer ranges. It sends each feature's exact quantized level (0..15), avoiding saturation or boundary differences from converting raw features to Q16.16. The core's comparison thresholds are initialized to the integers 1..15 so its quantizer preserves those levels. FPGA operations perform clear, bundle, finish, and Hamming scoring. Mahalanobis and bipolar HDC remain on the ESP32. Software binary HDC also runs as a reference: every FPGA score must match it exactly before it enters calibration, reporting, or LED decisions. This version validates offload; it does not remove the software-reference cost.

At ESP32 boot, the driver probes for the versioned protocol. If available, both detectors attach to the FPGA and the alert LED selects binary HDC. If absent, boot explicitly logs software mode. During a hardware-backed run, transport failure or score disagreement stops the affected detector; it does not silently switch scoring backends. A new `learn` clears FPGA contexts and can recover after restoring a connection. FPGA configuration and firmware persist, but learned models are volatile. Keep FPGA power on through the run.

## SPI protocol v1

Mode 0, MSB first, 100 kHz, 64 bytes per operation CS assertion (16 bytes for read-only status polls); allow at least 5 us after asserting/deasserting CS. Multibyte fields are little endian. CRC16/CCITT-FALSE: initial FFFF, polynomial 1021.

Request bytes: 0 magic A5; 1 command (0 status, 1 clear, 2 bundle, 3 finish, 4 score); 2 context 0/1; 3 feature count (1..45 for bundle/score, otherwise 0); 4..5 request sequence; 6..50 quantized features; padding zeros through 61; 62..63 CRC over bytes 0..61. Requests with invalid size, magic, or CRC are ignored. Operations are sent only when idle. Repeating the last completed sequence is ignored, preserving its result; retries must reuse the same sequence and identical payload. The driver makes up to three attempts, with 40 ms polling per attempt, and reports retries and bad response CRCs. Poll status until ready and the completed sequence matches. Invalid operation parameters return error 1. Requests while busy are not queued. Read-only polls need only 16 bytes: they obtain the response snapshot and do not submit an operation.

Response is a snapshot at CS assertion: bytes 0 magic 5A; 1 version 1; 2 ready (0/1); 3 error; 4..5 completed sequence; 6..7 Hamming mismatches (0..4096); 8..13 reserved zero; 14..15 CRC over bytes 0..13. Remaining response bytes are zero. Divide mismatches by 4096 for the binary distance. Never use the response to the request itself as that operation's result: it predates the request.

FPGA LED: green idle, blue busy/initializing, red rejected command. It is not the anomaly indicator. ESP32 blue LED flashes while active and is solid on the selected model's anomaly.

## Build and verify

From repository root, with OSS CAD Suite on PATH:

```
yosys -p 'read_verilog rtl/src/mem/ice40/spram.v rtl/src/hdc_core.v rtl/spi-hdc/bridge.v rtl/spi-hdc/top.v; synth_ice40 -top top -json logs/spi-hdc.json'
nextpnr-ice40 --up5k --package sg48 --freq 24 --json logs/spi-hdc.json --pcf rtl/spi-hdc/pins.pcf --asc logs/spi-hdc.asc
icepack logs/spi-hdc.asc logs/spi-hdc.bin
iceprog -d i:0x0403:0x6014 logs/spi-hdc.bin
```

Simulation uses behavioral SPRAM, exercises the physical SPI protocol, and compares independent Python item-memory scores for both contexts, including boundary levels, even-vote ties, corrupt CRC rejection, duplicate-sequence suppression, and context-clear isolation:

```
host/.venv/bin/python rtl/spi-hdc/make_vectors.py
iverilog -g2012 -s tb -o logs/spi-hdc-sim rtl/src/mem/spram.v rtl/src/hdc_core.v rtl/spi-hdc/bridge.v rtl/spi-hdc/tb.v
vvp logs/spi-hdc-sim
```

Firmware builds with `uv tool run platformio run -d firmware/node -e esp32dev`. Send `status` to see FPGA operation/score/transport-failure counts and detector fault state. The old `fpga-wire` and `fpga-test` commands are disabled in the integrated firmware to avoid changing SPI pin modes while the scoring backend owns them.

## Hardware acceptance result

The final 128-second connected-board validation completed 60 seconds of learning, approximately 30 seconds of calibration, and live detection on both streams. All 2,000 hardware scores matched the ESP32 reference. The capture had zero CRC errors and zero missing frames; sensor overruns, I2C errors, and ML drops remained zero. A temporary near-zero alert margin produced binary alerts and reported the ESP32 LED solid; margin 1.20 was restored and both detectors stopped, with LED off.

The breadboard SPI link required recovery: 73 request retries and 44 bad response packets across 2,989 completed operations, with zero exhausted retries or score mismatches. This is not a claim of an electrically clean link or validated real-machine fault classification. Keep the jumpers secure and both boards powered. Reference scoring remains enabled to reject any disagreement.

Evidence: `logs/fpga-final-check.log`, `logs/fpga-final-check-summary.json`, and `data/diagnostics/fpga-final-check.bin` (ignored local diagnostic artifacts). Earlier validation also completed with 2,133 matched scores, but its Mac capture lost frames; the final capture used immediate available-byte reads, as the standard host recorder already does. The forced-threshold LED segment is diagnostic data and must not be labeled as a physical machine fault.

Simulation passed 22 operations against Python, including duplicate suppression and corruption rejection. The existing 49 host tests and the new native hardware-failure regression passed. The routed design meets 24 MHz timing. Flashed FPGA SHA256: `695f227ed721ae56fab44d59ce1c8f321a905caacc298a93595e040e07652100`; ESP32 firmware SHA256: `0e2e2ca319e2aac271a47861a2bcf2f2bbceb616f59c0099b775ac20c0e84d81`.
