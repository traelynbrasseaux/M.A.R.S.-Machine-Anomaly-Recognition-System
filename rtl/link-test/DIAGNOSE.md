# Physical link diagnosis

Use this when FPGA handshake works but live scoring fails, or when MISO looks dead.

## What the evidence already says

Successful hardware validation previously matched thousands of FPGA scores against the ESP32 reference. That establishes that the core has worked on hardware; it does not rule out startup, protocol, or integration bugs.

The recurring failure mode is: short status replies succeed, then 64-byte bundle requests stop completing (`ready=1`, `completed` stuck). That pattern is consistent with a marginal SPI/wiring path, but software timing and protocol handling must also be checked.

## Automated checker

Stop any live capture first, then from repo root:

```bash
cd host
uv run python scripts/check_fpga_link.py --port /dev/cu.usbserial-0001
```

It will:

1. Flash a static parity bitstream and check whether FPGA26 drives ESP32 D19 for all SCK/MOSI/CS patterns.
2. Flash an SPI echo bitstream and measure bit errors across speeds and transfer lengths.
3. Reflash the HDC bitstream and compare short status polls vs full clear/bundle ops.
4. Restore `logs/spi-hdc.bin` and the previous ESP32 application image.
5. Write `logs/linkprobe/last-link-check.json` with a verdict.

## How to read the verdict

| Result | Meaning |
|---|---|
| Parity undriven | Open/wrong MISO wire, or FPGA I/O not powered/configured |
| Parity mismatch | Swapped or shorted SCK/MOSI/CS |
| Echo fails as length/speed rise | Breadboard contact / shared ground / crosstalk |
| Short HDC OK, long HDC fail | Investigate link integrity and long-request protocol/timing |
| All phases pass | Link healthy in isolation; look for load/timing intermittents during dual-stream learning |
