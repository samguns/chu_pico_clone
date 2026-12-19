/*
 * Chu Pico Air Sensor
 * WHowe <github.com/whowechina>
 * 
 * Use ToF (Sharp GP2Y0E03) to detect air keys
 */

#include "air.h"

#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>

#include "hardware/gpio.h"
#include "hardware/adc.h"

#include "bus.h"
#include "config.h"

#include "tuning.h"
#include "gp2y0e.h"
#ifndef BOARD_TOUCH_PAD
#include "vl53l0x.h"
#endif
#include "i2c_hub.h"

static const uint8_t TOF_LIST[] = TOF_MUX_LIST;
static_assert(count_of(TOF_LIST) == AIR_COUNT, "AIR diagnostics must match mux layout");
static_assert(TOF_READS_PER_FRAME > 0 && TOF_READS_PER_FRAME <= AIR_COUNT,
              "Invalid AIR polling budget");
static unsigned next_tof;
enum { TOF_OFFLINE, TOF_VL53, TOF_SHARP };
static uint8_t tof_model[count_of(TOF_LIST)];
static uint16_t distances[count_of(TOF_LIST)];

static const uint8_t IR_ABC[] = IR_GROUP_ABC_GPIO;
static const uint8_t IR_SIG[] = IR_SIG_ADC_CHANNEL;
static_assert(count_of(IR_ABC) == 3, "IR should have 3 groups");
static_assert(count_of(IR_SIG) == 2, "IR should use 2 analog signals");
static uint16_t ir_raw[6];
static bool ir_blocked[6];
#define IR_DEBOUNCE_PERCENT 90

static void air_init_tof()
{
    // Slider already owns I2C0. Reinitializing here can interrupt its final STOP.
    i2c_hub_init();
#ifndef BOARD_TOUCH_PAD
    vl53l0x_init(I2C_PORT, 0);
#endif
    next_tof = 0;

    for (int i = 0; i < count_of(TOF_LIST); i++) {
        distances[i] = 0;
        tof_model[i] = TOF_OFFLINE;
        devices[AIR_BASE + i].retry_at = 0;
    }
}

static bool probe_tof(int i, device_stats_t *d)
{
#ifndef BOARD_TOUCH_PAD
    device_stats_t before = *d;
    if (vl53l0x_is_present(i)) {
        if (!vl53l0x_init_tof(i) || d->failed) return false;
        vl53l0x_start_continuous(i);
        tof_model[i] = TOF_VL53;
        return !d->failed;
    }
    if (d->timeouts != before.timeouts || d->short_io != before.short_io) return false;
    *d = before;
#endif
    uint8_t id;
    if (!bus_read(d, GP2Y0E_DEF_ADDR, 0x5e, &id, 1) || !gp2y03_init(d)) return false;
    tof_model[i] = TOF_SHARP;
    return !d->failed;
}

static void air_init_ir()
{
    for (int i = 0; i < count_of(IR_ABC); i++) {
        gpio_init(IR_ABC[i]);
        gpio_set_dir(IR_ABC[i], GPIO_OUT);
        gpio_put(IR_ABC[i], 0);
    }
    for (int i = 0; i < count_of(IR_SIG); i++) {
        adc_init();
        adc_gpio_init(26 + IR_SIG[i]);
    }
}

void air_init()
{
    if (chu_cfg->ir.enabled == 0) {
        air_init_tof();
    } else {
        air_init_ir();
    }
}

size_t air_tof_num()
{
    return count_of(TOF_LIST);
}

#ifdef CHU_NATIVE
static uint8_t channel_bits(unsigned i)
{
    return air_layer(distances[i], chu_cfg->tuning.trim_mm[i],
                     chu_cfg->tof.offset * 10, chu_cfg->tof.pitch * 10);
}
#else
static inline uint8_t air_bits(int dist, int offset)
{
    if ((dist < offset) || (dist == 4095)) {
        return 0;
    }

    int pitch = chu_cfg->tof.pitch * 10;
    int index = (dist - offset) / pitch;
    if (index >= 6) {
        return 0;
    }

    return 1 << index;
}

static uint8_t channel_bits(unsigned i)
{
    int offset = chu_cfg->tof.offset * 10;
    return air_bits(distances[i], offset) |
           air_bits(distances[i], offset + chu_cfg->tof.pitch * 10);
}
#endif

static uint8_t tof_bitmap()
{
    uint8_t bitmap = 0;
    for (int i = 0; i < count_of(TOF_LIST); i++) {
        bitmap |= channel_bits(i);
    }
    return bitmap;
}

static uint8_t ir_bitmap()
{
    uint8_t bitmap = 0;
    for (int i = 0; i < count_of(ir_blocked); i++) {
        bitmap |= ir_blocked[i] << i;
    }
    return bitmap;
}

uint8_t air_bitmap()
{
    return chu_cfg->ir.enabled ? ir_bitmap() : tof_bitmap();
}

unsigned air_tof_value(uint8_t index)
{
    if (index >= count_of(TOF_LIST)) {
        return 0;
    }
    uint8_t bitmap = channel_bits(index);

    for (int i = 0; i < 6; i++) {
        if (bitmap & (1 << i)) {
            return i + 1; // lowest detected position
        }
    }

    return 0;
}

uint16_t air_tof_raw(uint8_t index)
{
    if (index >= count_of(TOF_LIST)) {
        return 0;
    }
    return distances[index];
}

uint16_t air_ir_raw(uint8_t index)
{
    if (index >= count_of(ir_raw)) {
        return 0;
    }
    return ir_raw[index];
}

static void air_update_tof()
{
    // Keep touch on every frame. At 400 kHz two mux + range transactions
    // fit alongside three touch reads. Each online channel waits 2 or 3 frames.
    bool probed = false;
    unsigned budget = TOF_READS_PER_FRAME;
    for (unsigned visited = 0; visited < count_of(TOF_LIST) && budget; visited++) {
        unsigned i = next_tof;
        next_tof = (next_tof + 1) % count_of(TOF_LIST);
        device_stats_t *d = &devices[AIR_BASE + i];
        if (tof_model[i] == TOF_OFFLINE && (probed || time_us_64() < d->retry_at)) continue;
        budget--;
        device_begin(d);
        bool ok = i2c_select(1u << TOF_LIST[i]);
        if (ok && tof_model[i] == TOF_OFFLINE) {
            probed = true;
            ok = probe_tof(i, d);
        }
        uint16_t mm = 0;
        if (ok) {
#ifndef BOARD_TOUCH_PAD
            if (tof_model[i] == TOF_VL53) mm = readRangeContinuousMillimeters(i);
            else
#endif
                mm = gp2y0e_dist16_mm(d);
        }
        if (device_finish(d, ok, time_us_64())) {
            loop_stats.air_reads[i]++;
            distances[i] = mm <= 6553 ? mm * 10 : 0;
        } else {
            distances[i] = 0;
            tof_model[i] = TOF_OFFLINE;
            if (!devices[HUB].online) {
                // The mux is shared. Do not retain hits on unvisited channels.
                for (unsigned j = 0; j < count_of(TOF_LIST); j++) distances[j] = 0;
                break;
            }
        }
    }
}

static void ir_read()
{
    for (int i = 0; i < count_of(IR_ABC); i++) {
        gpio_put(IR_ABC[i], 1);
        sleep_us(9);

        adc_select_input(IR_SIG[0]);
        sleep_us(1);
        ir_raw[i * 2] = adc_read();

        adc_select_input(IR_SIG[1]);
        sleep_us(1);
        ir_raw[i * 2 + 1] = adc_read();

        gpio_put(IR_ABC[i], 0);
        sleep_us(1);
    }
}

static void ir_judge()
{
    for (int i = 0; i < count_of(ir_raw); i++) {
        int offset = chu_cfg->ir.base[i] - ir_raw[i];
        int threshold = chu_cfg->ir.base[i] * chu_cfg->ir.trigger[i] / 100;

        if (ir_blocked[i]) {
            threshold = threshold * IR_DEBOUNCE_PERCENT / 100;
        }

        ir_blocked[i] = offset >= threshold;
    }
}

static void ir_diagnostic()
{
    if (!chu_runtime.ir_diagnostics) {
        return;
    }

    static uint64_t last_print = 0;
    uint64_t now = time_us_64();
    if (now - last_print > 500000) {
        printf("IR: ");
        for (int i = 0; i < count_of(ir_raw); i++) {
            printf(" %4d", ir_raw[i]);
        }
        printf("\n");
        last_print = now;
    }
}

static void air_update_ir()
{
    ir_read();
    ir_judge();
    ir_diagnostic();
}

void air_update()
{
    if (chu_cfg->ir.enabled) {
        air_update_ir();
    } else {
        air_update_tof();
    }
}
