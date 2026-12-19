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
#ifdef CHU_NATIVE
#include "tuning.h"
#include "protocol/sega_transport.h"
#endif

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
#if defined(CHU_NATIVE) && defined(BOARD_TOUCH_PAD)
    // U40 only routes ELE0..7.
    uint16_t value = m == 2 ? mpr121_touch_low(MPR121_ADDR + m) :
                              mpr121_touched(MPR121_ADDR + m);
#else
    uint16_t value = mpr121_touched(MPR121_ADDR + m);
#endif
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

#ifdef CHU_NATIVE
enum { GROUP_WIDTH = 4, GROUP_COUNT = SLIDER_KEYS / GROUP_WIDTH,
       CALIBRATION_ROUNDS = 32, BASELINE_INTERVAL = 4 };
static uint16_t filtered[SLIDER_KEYS];
static uint8_t baseline[SLIDER_KEYS], refresh[GROUP_COUNT];
static unsigned group, rounds;
static bool analog;
static noise_window window[SLIDER_KEYS];

static uint32_t electrode_mask(void)
{
    return (touch[0] & 0xfffu) | ((touch[1] & 0xfffu) << 12) |
           ((uint32_t)(touch[2] & 0xffu) << 24);
}

static uint32_t keys;

uint32_t slider_keys(void)
{
    return keys;
}

// Budget one extra register transaction per scan. Keep the round-robin
// cursor across frames so a held chord cannot starve its last electrode.
static void sample_active(void)
{
    static unsigned cursor;
    static uint32_t tick, due[SLIDER_KEYS];
    ++tick;
    uint32_t active = electrode_mask();
    if (!active) return;
    for (unsigned i = 0; i < SLIDER_KEYS; ++i) {
        unsigned e = cursor;
        cursor = (cursor + 1) % SLIDER_KEYS;
        if (!(active & (1u << e))) continue;
        if (filtered[e]) {
            int32_t age = (int32_t)(tick - due[e]);
            // A 94-byte lamp payload spans two USB packets. Only a held
            // electrode may yield to them. Never postpone first contact.
            if (age < 0 || (age < 2 && native_rx_pending())) continue;
        }
        unsigned m = e < 12 ? 0 : e < 24 ? 1 : 2;
        unsigned index = e - 12 * m;
        device_stats_t *d = &devices[m];
        device_begin(d);
        if (!baseline[e]) {
            baseline[e] = mpr121_baseline_one(MPR121_ADDR + m, index);
        } else {
            filtered[e] = mpr121_filtered_one(MPR121_ADDR + m, index);
            due[e] = tick + GROUP_COUNT;
        }
        if (!device_finish(d, true, time_us_64())) {
            touch[m] = 0;
            baseline[e] = filtered[e] = 0;
        }
        return;
    }
}

static void sample_group(void)
{
    if (!rounds && !native_diagnostics()) {
        if (analog) sample_active();
        return;
    }
    unsigned first = group * GROUP_WIDTH, m = first / 12;
    device_stats_t *d = &devices[m];
    if (d->online) {
        device_begin(d);
        mpr121_group(MPR121_ADDR + m, first % 12, filtered + first);
        // Refresh each group's hardware baseline once per four filtered scans.
        if (!refresh[group] || !baseline[first]) {
            mpr121_baseline_group(MPR121_ADDR + m, first % 12, baseline + first);
        }
        refresh[group] = (refresh[group] + 1) % BASELINE_INTERVAL;
        device_finish(d, true, time_us_64());
    }
    if (!d->online) {
        touch[m] = 0;
        memset(baseline + m * 12, 0, m == 2 ? 8 : 12);
        memset(filtered + m * 12, 0, (m == 2 ? 8 : 12) * sizeof(*filtered));
    }
    group = (group + 1) % GROUP_COUNT;
    if (!rounds) return;
    if (!devices[0].online || !devices[1].online || !devices[2].online ||
        touch[0] || touch[1] || touch[2]) {
        rounds = 0;
        puts("Calibration aborted: touch or offline sensor");
        return;
    }
    for (unsigned i = first; i < first + GROUP_WIDTH; i++) {
        if (!baseline[i] || !noise_add(&window[i], filtered[i])) {
            rounds = 0;
            puts("Calibration aborted: invalid or noisy input");
            return;
        }
    }
    if (group || --rounds) return;
    for (unsigned i = 0; i < 32; i++) {
        chu_cfg->tuning.base[i] = window[i].sum / CALIBRATION_ROUNDS;
        chu_cfg->tuning.noise[i] = window[i].max - window[i].min + 1;
    }
    chu_cfg->tuning.calibrated = 1;
    config_changed();
    puts("Calibration complete");
}

uint16_t slider_filtered(unsigned key)
{
    if (key >= 32) return 0;
    unsigned e = slider_electrode(key);
    return devices[e / 12].online ? filtered[e] : 0;
}

uint8_t slider_strength(unsigned key)
{
    if (key >= 32) return 0;
    if (!slider_touched(key)) return 0;
    if (!analog || !chu_cfg->tuning.calibrated) return 128;
    unsigned e = slider_electrode(key);
    return intensity(baseline[e] << 2, slider_filtered(key),
                     chu_cfg->tuning.noise[e], chu_cfg->tuning.gain[e]);
}

static bool number(const char *arg, int low, int high, int *value)
{
    char *end;
    long n = strtol(arg, &end, 10);
    if (arg == end || *end || n < low || n > high) return false;
    *value = n;
    return true;
}

void tuning_command(int argc, char **argv)
{
    int key, value;
    if (argc == 1 && !strcmp(argv[0], "calibrate")) {
        memset(window, 0, sizeof window);
        memset(refresh, 0, sizeof refresh);
        group = 0;
        rounds = CALIBRATION_ROUNDS;
        return;
    }
    if (argc == 1 && !strcmp(argv[0], "binary")) {
        analog = false;
        return;
    }
    if (argc == 1 && !strcmp(argv[0], "analog") && chu_cfg->tuning.calibrated) {
        if (!analog) {
            memset(filtered, 0, sizeof filtered);
            memset(baseline, 0, sizeof baseline);
            memset(refresh, 0, sizeof refresh);
        }
        analog = true;
        return;
    }
    if (argc == 3 && !strcmp(argv[0], "air") && number(argv[1], 0, 4, &key)
        && number(argv[2], -100, 100, &value)) {
        chu_cfg->tuning.trim_mm[key] = value;
        config_changed();
        return;
    }
    if (argc == 3 && !strcmp(argv[0], "gain") && number(argv[1], 0, 31, &key)
        && number(argv[2], 1, 255, &value)) {
        chu_cfg->tuning.gain[slider_electrode(key)] = value;
        config_changed();
        return;
    }
    if (argc == 1 && !strcmp(argv[0], "show")) {
        printf("analog=%d calibrated=%u rounds=%u\n", analog, chu_cfg->tuning.calibrated, rounds);
        for (int i = 0; i < 5; i++) printf("air%d=%d mm\n", i, chu_cfg->tuning.trim_mm[i]);
        for (int i = 0; i < 32; i++) {
            unsigned e = slider_electrode(i);
            int base = baseline[e] << 2, raw = slider_filtered(i);
            printf("%d idle=%u base=%d raw=%d delta=%d noise=%u gain=%u out=%u touched=%d\n",
                   i, chu_cfg->tuning.base[e], base, raw, base - raw, chu_cfg->tuning.noise[e],
                   chu_cfg->tuning.gain[e], slider_strength(i), slider_touched(i));
        }
        return;
    }
    puts("tune calibrate|analog (requires calibration)|binary|show|gain key value|air channel mm");
}
#endif

void slider_update()
{
    static uint16_t last_touched[TOUCH_COUNT];

    for (int m = 0; m < TOUCH_COUNT; m++) {
        touch[m] = sample_sensor(m);
#ifdef CHU_NATIVE
        if (!devices[m].online) {
            memset(baseline + m * 12, 0, m == 2 ? 8 : 12);
            memset(filtered + m * 12, 0, (m == 2 ? 8 : 12) * sizeof(*filtered));
        }
#endif
        uint16_t just_touched = touch[m] & ~last_touched[m];
        last_touched[m] = touch[m];
        for (int i = 0; i < 12; i++) {
            if (just_touched & (1 << i)) {
#ifdef CHU_NATIVE
                // Do not reuse the previous contact's strength before the next sample.
                if (analog && m * 12 + i < SLIDER_KEYS) {
                    filtered[m * 12 + i] = 0;
                    baseline[m * 12 + i] = 0;
                }
#endif
                touch_count[m * 12 + i]++;
            }
        }
    }
#ifdef CHU_NATIVE
    sample_group();
    // Take the snapshot after sampling, which can also invalidate a sensor.
    static uint32_t previous;
    uint32_t active = electrode_mask();
    if (active != previous) {
        previous = active;
        keys = 0;
        for (unsigned k = 0; k < SLIDER_KEYS; ++k)
            if (active & (1u << slider_electrode(k))) keys |= 1u << k;
    }
#endif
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

#ifdef CHU_NATIVE
    return (keys >> key) & 1u;
#else
    unsigned electrode = slider_electrode(key);
    return touch[electrode / 12] & (1u << (electrode % 12));
#endif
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
