# MARS Tech Cup video script

A 60-second video for the Nexus Technology Cup college track. Traelyn Brasseaux films the intro and outro. Martin Cook films the hardware and demo where the pump sits. Each person films their own part on a phone held vertical, not from a video call recording. The finished video must mention the live demo on Tuesday, December 15.

## Script (about 140 words, about 60 s)

Spoken at about 2.5 words a second, each part runs 15 to 20 seconds.

### 1. Traelyn: intro (about 18 s, on camera)

> "Hi, I'm Trae Brasseaux with team MARS from UL Lafayette. Machines shake and sound different before they fail. MARS learns what's normal for each machine and flags anything that isn't. I built the detection model: on public factory pump recordings, it flagged all 100 faulty ones."

Optional cutaway during the last sentence: `docs/img/results.png`.

### 2. Martin: hardware and demo (about 20 s, talking over the pump clips)

> "I'm Martin, and I built the hardware. The ESP32 picks up this pump's vibration and sound, and the FPGA does the learning and scoring. Press BOOT, and it learns normal in about 90 seconds. Then we turn the flow down… and the light goes solid. MARS caught it."

Use this ending instead if the reduced-flow alert does not hold up in rehearsal (see the notes below):

> "…Press BOOT, and it learns normal in about 90 seconds. Every score from the FPGA is checked by the ESP32. In testing, all two thousand matched."

### 3. Traelyn: outro (about 18 s, on camera)

> "We chose HDC because it needs no multipliers, so it runs on a tiny FPGA, and it fails safe when its memory gets corrupted. Next, we're adding LoRa alerts and a casing with a magnetic mount. Come see it live at our demo on Tuesday, December 15. Thanks!"

Optional cutaway during the first sentence: `docs/img/bit-errors.png`, or the middle panel of `docs/img/why-hdc-poster.png`.

This outro replaces the first draft's, which opened with "MARS needs no fault data and no cloud". If that version was already filmed, rerecord this part.

## Clips for Martin (3 to 5 s each, phone vertical)

1. Wide shot: tote, pump running, water returning, MARS on the brace
2. Close-up of the ESP32, the sensors and the UPduino
3. A finger pressing BOOT, with the blue LED blinking
4. Normal flow, LED blinking
5. Reduced flow after the water settles, LED solid

## Notes before filming

- **Only show the alert if it is real.** Point the camera at the ESP32's blue LED. The UPduino's own LED (green when idle, blue when busy) does not show anomalies. [The sump demo guide](tech-cup-sump-demo.md#train-and-rehearse) says to claim reduced-flow detection only if the light stays solid after the flow settles. If it goes solid only while the pump restarts, use the fallback ending.
- **Do not use test alerts as fault footage.** The FPGA acceptance run made the light go solid by setting the alert threshold almost to zero. [The FPGA README](../rtl/spi-hdc/README.md#hardware-acceptance-result) says that footage must not be shown as a machine fault.
- **Unplug the pump before touching the flow control.** Cut the video between unplugging and replugging.
- **Re-learn after any reset.** If MARS loses power or the USB is reconnected, it forgets the learned normal. Press BOOT and wait about 90 seconds before filming again.
- **Captions** for the key lines (for example "Learning normal…" and "Anomaly detected") help viewers who watch with the sound off.

## Where the numbers come from

| Line | Source |
|------|--------|
| "flagged all 100 faulty ones" | HDC binary on MIMII pump `id_00`, 6 dB: 100 of 100 abnormal clips flagged. The same test also flagged 7 of 75 normal clips (9%). See [evaluation results](evaluation-results.md). |
| "learns normal in about 90 seconds" | 60 s of learning plus about 30 s of calibration. See the [README](../README.md#current-i2c-hardware-run-protocol-version-2). |
| "all two thousand matched" | 2,000 of 2,000 FPGA scores matched the ESP32 reference in the final connected-board run. See [the FPGA README](../rtl/spi-hdc/README.md#hardware-acceptance-result). |
| "the FPGA does the learning and scoring" | Shortened. The FPGA bundles and scores binary HDC on features the ESP32 extracts and quantizes. Mahalanobis and bipolar HDC stay on the ESP32. |
| "it needs no multipliers, so it runs on a tiny FPGA" | The HDC design uses 0 of the iCE40 UP5K's 8 multiplier blocks and 2,041 of its 5,280 logic cells (39%). See [evaluation results](evaluation-results.md#compute-cost). |
| "it fails safe when its memory gets corrupted" | With random bits flipped in each trained model's memory, HDC keeps catching every pump fault but adds false alarms. From 1 bit in 10,000 to 1 in 100, Mahalanobis misses half or more of the pump faults while also flagging a third or more of normal clips. At 1 bit in 10, its scores become invalid and it never alerts. See [evaluation results](evaluation-results.md#memory-errors). This matters for low-voltage memory in a future chip, not for the ESP32 today. |

## If judges ask why HDC and not Mahalanobis

Show `docs/img/why-hdc-poster.png` and say:

> "On a processor, Mahalanobis is faster, and it's more accurate on variable-speed rotors. HDC is how the detector gets off the processor: it uses no multipliers, fits in 39% of a small FPGA, and fails safe when its memory gets corrupted. It also leads on pump faults, which is what we're demoing. On rotors, learning one prototype per speed closes most of the gap, at the cost of a few more false alarms."

Do not say HDC is faster or more accurate in general. On a PC it takes 71 µs per audio window against 0.55 µs for Mahalanobis. The numbers behind the answer, over 20 data splits:

- **Pump faults:** HDC leads on every split, mean AUC 1.000 against 0.989.
- **Rotor imbalance:** HDC 0.917 against Mahalanobis 0.976. One prototype per speed brings HDC to 0.968, but at the calibrated threshold it flags 20% of normal recordings, against 14% for Mahalanobis.
