/*
 * GP2Y0E Distance measurement sensor
 * WHowe <github.com/whowechina>
 */

#ifndef GP2Y0E_H
#define GP2Y0E_H

#include <stdint.h>
#include "bus.h"

#define GP2Y0E_DEF_ADDR 0x40

static inline bool gp2y03_init(device_stats_t *d)
{
    const uint8_t setup[][2] = {{0xa8, 0}, {0x3f, 0x30}, {0x13, 5}};
    for (unsigned i = 0; i < 3; i++) {
        if (!bus_write(d, GP2Y0E_DEF_ADDR, setup[i], 2, false)) return false;
    }
    return true;
}

static inline uint16_t gp2y0e_dist16_mm(device_stats_t *d)
{
    uint8_t data[2];
    if (!bus_read(d, GP2Y0E_DEF_ADDR, 0x5e, data, 2)) return 0;
    return ((data[0] << 4) | data[1]) * 10 / 64;
}

#endif