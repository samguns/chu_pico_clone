/*
 * Chu Pico Slider Keys
 * WHowe <github.com/whowechina>
 * 
 * MPR121 CapSense based Keys
 */

#include "slider.h"

#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <stdbool.h>
#include <string.h>
#include "hardware/gpio.h"
#include "hardware/i2c.h"

#include "bus.h"

#include "config.h"
#include "mpr121.h"

static uint16_t readout[36];
static uint16_t touch[TOUCH_COUNT];
static unsigned touch_count[36];

static void configure_sensor(int m)
{
    mpr121_debounce(MPR121_ADDR + m, chu_cfg->sense.debounce_touch,
                                     chu_cfg->sense.debounce_release);
    mpr121_sense(MPR121_ADDR + m, chu_cfg->sense.global,
                                  chu_cfg->sense.keys + m * 12,
                                  m != 2 ? 12 : 8);
    mpr121_filter(MPR121_ADDR + m, chu_cfg->sense.filter >> 6,
                                   (chu_cfg->sense.filter >> 4) & 0x03,
                                   chu_cfg->sense.filter & 0x07);
}

static void probe_sensor(int m)
{
    device_stats_t *d = &devices[m];
    device_begin(d);
    bool ok = mpr121_init(MPR121_ADDR + m);
    if (ok) configure_sensor(m);
    device_finish(d, ok, time_us_64());
}

static uint16_t sample_sensor(int m)
{
    device_stats_t *d = &devices[m];
    if (!d->online && time_us_64() >= d->retry_at) probe_sensor(m);
    if (!d->online) return 0;
    device_begin(d);
    uint16_t value = mpr121_touched(MPR121_ADDR + m);
    return device_finish(d, true, time_us_64()) ? value : 0;
}

void slider_init()
{
    bus_init();

    for (int m = 0; m < TOUCH_COUNT; m++) {
        probe_sensor(m);
    }
}

const char *slider_sensor_status()
{
    static char status[64];
    snprintf(status, sizeof(status), "Sensors: %02X:%s %02X:%s %02X:%s",
             MPR121_ADDR, devices[0].online ? "OK" : "ERR",
             MPR121_ADDR + 1, devices[1].online ? "OK" : "ERR",
             MPR121_ADDR + 2, devices[2].online ? "OK" : "ERR");
    return status;
}

void slider_update()
{
    static uint16_t last_touched[TOUCH_COUNT];

    for (int m = 0; m < TOUCH_COUNT; m++) {
        touch[m] = sample_sensor(m);
        uint16_t just_touched = touch[m] & ~last_touched[m];
        last_touched[m] = touch[m];
        for (int i = 0; i < 12; i++) {
            if (just_touched & (1 << i)) {
                touch_count[m * 12 + i]++;
            }
        }
    }
}

const uint16_t *slider_raw()
{
    for (int m = 0; m < TOUCH_COUNT; m++) {
        device_stats_t *d = &devices[m];
        uint16_t *out = readout + 12 * m;
        if (!d->online) {
            memset(out, 0, 12 * sizeof(*out));
            continue;
        }
        device_begin(d);
        mpr121_raw(MPR121_ADDR + m, out, 12);
        device_finish(d, true, time_us_64());
    }
    return readout;
}

bool slider_touched(unsigned key)
{
    if (key >= 32) {
        return 0;
    }

    unsigned electrode = slider_electrode(key);
    return touch[electrode / 12] & (1u << (electrode % 12));
}

unsigned slider_count(unsigned key)
{
    if (key >= 32) {
        return 0;
    }
    return touch_count[slider_electrode(key)];
}

void slider_reset_stat()
{
    memset(touch_count, 0, sizeof(touch_count));
}

void slider_update_config()
{
    for (int m = 0; m < TOUCH_COUNT; m++) {
        device_stats_t *d = &devices[m];
        if (!d->online) continue;
        device_begin(d);
        configure_sensor(m);
        device_finish(d, true, time_us_64());
    }
}
