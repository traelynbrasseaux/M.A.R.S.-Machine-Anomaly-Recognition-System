# FPGA RTL

The UPduino v3.1 binary HDC backend is implemented in [spi-hdc](spi-hdc/README.md). The ESP32 extracts and quantizes sensor features, and the FPGA learns separate acceleration/audio binary prototypes and returns Hamming scores. Each hardware score is checked against the ESP32 reference before use. Mahalanobis and bipolar scoring still run on the ESP32.

The HDC core and SPRAM wrappers in `src/` are imported unchanged from upstream `feat/fpga-rtl` commit `1e8020e93aac11c86ab778d516f4b99fd33fae9f`. The SPI bridge adds checksummed messages, sequence-based duplicate suppression, and bounded host retries. See the backend README for wiring, protocol, builds, and verification.

[link-test](link-test/README.md) contains the earlier standalone wiring diagnostics. Those bitstreams replace the HDC backend and must not be used during a scoring run. The working chip-select connection is ESP32 D21 -> UPduino32.

FPGA FFT/feature extraction and direct sensor acquisition are still future work. The Python references remain in `host/mhm/features/` and `host/mhm/models/hdc.py`.
