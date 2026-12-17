#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

typedef struct {
    uint64_t last;
    uint32_t bad_sum, bad_escape, timeouts;
    unsigned pos;
    uint8_t cmd, len, sum, data[255];
    bool escaped;
} sega_decoder;

size_t sega_encode(uint8_t cmd, const uint8_t *data, size_t len, uint8_t *out, size_t cap);
// On true consume cmd, len and data before feeding the next byte.
bool sega_feed(sega_decoder *d, uint8_t byte, uint64_t now);

