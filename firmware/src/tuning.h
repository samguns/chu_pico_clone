#pragma once
#include <stdint.h>
#include <stdbool.h>

typedef struct {
    unsigned min, max, sum;
} noise_window;

static inline bool noise_add(noise_window *w, unsigned raw)
{
    if (!raw || raw > 1023) return false;
    if (!w->sum || raw < w->min) w->min = raw;
    if (raw > w->max) w->max = raw;
    w->sum += raw;
    return w->max - w->min < 255;
}

static inline uint8_t intensity(int base, int raw, int noise, int gain)
{
    int value = (base - raw - noise) * gain;
    if (!raw || value <= 0) return 0;
    return value > 255 ? 255 : value;
}

static inline uint8_t air_layer(int distance, int trim_mm, int offset, int pitch)
{
    if (distance <= 0 || distance >= 40950 || pitch <= 0) return 0;
    int delta = distance + trim_mm * 10 - offset;
    if (delta < 0 || delta >= 6 * pitch) return 0;
    return 1u << (delta / pitch);
}
