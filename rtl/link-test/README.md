# UPduino / ESP32 wiring diagnostic

This replaces the UPduino HDC self-test with a SPI wiring test. It does not perform inference. The green FPGA LED is constant and does not indicate a link pass; use the ESP32 log result.

Power both boards by USB and connect GND. ESP32 RX2/GPIO16 -> FPGA23 (SCK), TX2/GPIO17 -> FPGA25 (MOSI), D19 -> FPGA26 (MISO), D21 -> FPGA32 (CS). Sensor wiring stays unchanged.

Mode 0, MSB first. Each CS assertion starts with response A5. Each subsequent response is the previous received byte XOR 5A. The ESP32 `fpga-test` command checks 2112 bytes across 64 transactions, using 25 us half-clock delays. This is a low-speed wiring check, not a throughput test. It blocks command/LED servicing briefly while sensor tasks continue. Run with detection idle.

Build using Yosys `synth_ice40 -top top`, nextpnr-ice40 `--up5k --package sg48 --pcf pins.pcf`, and icepack. `tb.v` verifies the protocol using Icarus Verilog. Program the resulting binary with iceprog. The original supplied HDC self-test can be restored by flashing `upduino-selftest.bin` from Downloads/mars-board-test.

## Static wire probe

`wire_probe.v` is an alternate diagnostic, built instead of `top.v` with the same PCF. It drives MISO to SCK XOR MOSI XOR CS without clocks or registers. The `fpga-wire` ESP32 command sweeps all eight input states and reads MISO with each internal pull direction. A driven return should match the expected parity with either pull. A return that follows the pull direction suggests an open or undriven signal. FPGA RGB channels mirror SCK/MOSI/CS; these colors do not report HDC results. Reflash `top.v` to use `fpga-test` again.

Hardware verification: with CS moved to UPduino32, all eight static parity patterns matched with both ESP32 pull directions. The SPI diagnostic then passed 2112 bytes with zero errors across 64 CS resets. Results: logs/fpga-wire-pin32-test.log and logs/fpga-link-pin32-test.log. The FPGA is left running the SPI diagnostic, not HDC inference.

The integrated HDC firmware now disables the two standalone diagnostic commands to protect SPI ownership. To run these older probes again, use a dedicated diagnostic firmware build with the corresponding command handler enabled, and flash its matching diagnostic bitstream. Restore the SPI HDC bitstream and integrated firmware before a live scoring run.
