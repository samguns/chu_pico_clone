/*
 * Chu Pico Slider Keys
 * WHowe <github.com/whowechina>
 */

#ifndef SLIDER_H
#define SLIDER_H

#include <stdint.h>
#include <stdbool.h>

// Logical key 0..31 -> flat electrode index (chip * 12 + ELE).
// Keep calibration in electrode order for compatibility with saved settings.
static inline unsigned slider_electrode(unsigned key)
{
    static const uint8_t indices[32] = {
        11, 10, 9, 8, 7, 6, 4, 5, 2, 3, 0, 1,       // U2
        23, 22, 21, 20, 19, 18, 16, 17, 14, 15, 12, 13, // U39
        31, 30, 28, 29, 26, 27, 24, 25,             // U40 (ELE0..7)
    };
    return indices[key];
}

void tuning_command(int argc, char **argv);
uint8_t slider_strength(unsigned key);
#ifdef CHU_NATIVE
uint32_t slider_keys(void);
#endif
uint16_t slider_filtered(unsigned key);
void slider_init();
void slider_update();
bool slider_touched(unsigned key);
const uint16_t *slider_raw();
void slider_update_config();
unsigned slider_count(unsigned key);
void slider_reset_stat();
const char *slider_sensor_status();

#endif
