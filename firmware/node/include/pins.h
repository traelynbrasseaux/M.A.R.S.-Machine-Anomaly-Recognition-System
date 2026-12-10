// Node wiring by the GPIO numbers on the dev board's silkscreen; mirrors docs/interface.md.
#pragma once

// ADXL345 on I2C: module CS=3V3, SDO=GND (address 0x53).
constexpr int PIN_ADXL_SCL = 18;
constexpr int PIN_ADXL_SDA = 23;

// INMP441 on I2S; the active receive slot is configured in inmp441.cpp.
constexpr int PIN_MIC_SCK = 26;
constexpr int PIN_MIC_WS = 25;
constexpr int PIN_MIC_SD = 33;

// Onboard parts, not used by the firmware yet.
constexpr int PIN_LED = 2;
constexpr int PIN_BUTTON = 0;  // BOOT button, usable as an input after startup

// Kept free for an optional LoRa module on HSPI (a stretch goal; alerts use Wi-Fi), skipping GPIO 12 (high at boot blocks startup).
constexpr int PIN_LORA_SCK = 14;
constexpr int PIN_LORA_MISO = 27;
constexpr int PIN_LORA_MOSI = 13;
constexpr int PIN_LORA_CS = 4;
constexpr int PIN_LORA_RST = 32;
constexpr int PIN_LORA_IRQ = 35;
constexpr int PIN_LORA_BUSY = 39;  // SX1262 only
