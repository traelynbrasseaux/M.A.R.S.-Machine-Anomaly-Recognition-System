#pragma once

#include <stddef.h>
#include <stdint.h>

bool fpgaHdcBegin();
bool fpgaHdcAvailable();
void fpgaHdcDisable(const char* reason);
bool fpgaHdcOperation(uint8_t op, uint8_t context, const uint8_t* levels, size_t count,
                      uint16_t& score);
void fpgaHdcStatus();
