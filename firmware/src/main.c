/*
 * Controller Main
 * WHowe <github.com/whowechina>
 */

#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

#include "pico/stdio.h"
#include "pico/stdlib.h"
#include "bsp/board.h"
#include "pico/multicore.h"
#include "pico/bootrom.h"

#include "hardware/gpio.h"
#include "hardware/sync.h"
#include "hardware/structs/ioqspi.h"
#include "hardware/structs/sio.h"
#include "hardware/clocks.h"

#include "tusb.h"
#include "usb_descriptors.h"

#include "aime.h"
#include "nfc.h"

#include "board_defs.h"
#include "diagnostics.h"

loop_stats_t loop_stats;
loop_histogram_t loop_histogram;
device_stats_t devices[DEVICE_COUNT];
#include "save.h"
#include "config.h"
#include "cli.h"
#include "commands.h"

#include "i2c_hub.h"
#ifdef CHU_NATIVE
#include "protocol/sega_transport.h"
#endif
#include "slider.h"
#include "air.h"
#include "rgb.h"
#include "lzfx.h"

struct __attribute__((packed)) {
    uint16_t buttons; // 16 buttons; see JoystickButtons_t for bit mapping
    uint8_t  HAT;    // HAT switch; one nibble w/ unused nibble
    uint32_t axis;  // slider touch data
    uint8_t  VendorSpec;
} hid_joy, sent_hid_joy;

struct __attribute__((packed)) {
    uint8_t modifier;
    uint8_t keymap[15];
} hid_nkro, sent_hid_nkro;

void report_usb_hid()
{
    // Refresh unchanged state after 2.5 ms; failed submissions remain due.
    static uint64_t next_joy_time = 0;
    static uint64_t next_nkro_time = 0;
    const uint64_t refresh_us = 2500;
    uint64_t now = time_us_64();

    hid_joy.HAT = 0;
    hid_joy.VendorSpec = 0;
    if (chu_cfg->hid.joy && tud_hid_n_ready(0x00) &&
        ((memcmp(&hid_joy, &sent_hid_joy, sizeof(hid_joy)) != 0) ||
         (now >= next_joy_time))) {
        if (tud_hid_n_report(0x00, REPORT_ID_JOYSTICK, &hid_joy, sizeof(hid_joy))) {
            sent_hid_joy = hid_joy;
            next_joy_time = time_us_64() + refresh_us;
        }
    }
    if (chu_cfg->hid.nkro && tud_hid_n_ready(0x02) &&
        ((memcmp(&hid_nkro, &sent_hid_nkro, sizeof(hid_nkro)) != 0) ||
         (now >= next_nkro_time))) {
        if (tud_hid_n_report(0x02, 0, &hid_nkro, sizeof(hid_nkro))) {
            sent_hid_nkro = hid_nkro;
            next_nkro_time = time_us_64() + refresh_us;
        }
    }
}

static inline bool ground_key(unsigned key)
{
#ifdef CHU_NATIVE
    if (!native_hid_ground()) return false;
#endif
    return slider_touched(key);
}

static void gen_joy_report()
{
#if defined(CHU_NATIVE) && defined(BOARD_TOUCH_PAD)
    hid_joy.axis = native_hid_ground() ? slider_keys() : 0;
#else
    hid_joy.axis = 0;
    for (unsigned key = 0; key < 32; key++) {
        // RedBoard maps bit n directly to cell n+1. On touch_pad this
        // matches the PCB key order. Legacy boards reverse column pairs.
#ifdef BOARD_TOUCH_PAD
        unsigned bit = key;
#else
        unsigned bit = key ^ 30u;
#endif
        if (ground_key(key)) hid_joy.axis |= 1u << bit;
    }
#endif
    hid_joy.axis ^= 0x80808080; // some magic number from CrazyRedMachine
    uint16_t airmap = air_bitmap();

    /* to cope with Redboard mapping which I don't really understand why */
    hid_joy.buttons = ((airmap >> 1) & 0x07) | ((airmap & 0x01) << 3) | (airmap & 0x30);
}

const uint8_t keycode_table[128][2] = { HID_ASCII_TO_KEYCODE };
const uint8_t keymap[38 + 1] = NKRO_KEYMAP; // 32 keys, 6 air keys, 1 terminator
static void gen_nkro_report()
{
    for (int i = 0; i < 32; i++) {
        uint8_t code = keycode_table[keymap[i]][1];
        uint8_t byte = code / 8;
        uint8_t bit = code % 8;
        if (ground_key(i)) {
            hid_nkro.keymap[byte] |= (1 << bit);
        } else {
            hid_nkro.keymap[byte] &= ~(1 << bit);
        }
    }

    uint16_t airmap = air_bitmap();
    for (int i = 0; i < 6; i++) {
        uint8_t code = keycode_table[keymap[32 + i]][1];
        uint8_t byte = code / 8;
        uint8_t bit = code % 8;
        if (airmap & (1 << i)) {
            hid_nkro.keymap[byte] |= (1 << bit);
        } else {
            hid_nkro.keymap[byte] &= ~(1 << bit);
        }
    }
}

static uint64_t last_hid_time = 0;

static void hid_lights(unsigned first, const uint8_t *data, unsigned count)
{
#ifdef CHU_NATIVE
    native_hid_lights(first, data, count);
#else
    rgb_set_brg(first, data, count);
#endif
}

#ifdef CHU_NATIVE
typedef struct {
    uint32_t keys, aime;
    uint8_t air[AIR_COUNT], level;
} render_input;
static critical_section_t render_lock;
static render_input published;

static void publish_inputs(void)
{
    render_input next = { .aime = aime_led_color(), .level = chu_cfg->style.level };
    next.keys = slider_keys();
    for (unsigned i = 0; i < AIR_COUNT; i++) next.air[i] = air_tof_value(i);
    critical_section_enter_blocking(&render_lock);
    published = next;
    critical_section_exit(&render_lock);
}
#endif

static void run_lights()
{
    uint64_t now = time_us_64();

#ifdef CHU_NATIVE
    critical_section_enter_blocking(&render_lock);
    render_input input = published;
    critical_section_exit(&render_lock);
    rgb_frame_level(input.level);
    if (!native_render(now)) {
#else
    if (now - last_hid_time >= 1000000) {
#endif
        const uint32_t colors[] = {0x000000, 0x0000ff, 0xff0000, 0xffff00,
                                0x00ff00, 0x00ffff, 0xffffff};
        for (int i = 0; i < air_tof_num(); i++) {
#ifdef CHU_NATIVE
            int d = input.air[i];
#else
            int d = air_tof_value(i);
#endif
            rgb_set_color(31 + i, colors[d]);
        }

        for (int i = 0; i < 15; i++) {
            uint32_t color = rgb32_from_hsv(i * 573 / 15, 255, 16);
            rgb_gap_color(i, color);
        }

        for (int i = 0; i < 16; i++) {
#ifdef CHU_NATIVE
            bool r = input.keys & (1u << (i * 2));
            bool g = input.keys & (2u << (i * 2));
#else
            bool r = slider_touched(i * 2);
            bool g = slider_touched(i * 2 + 1);
#endif
            rgb_set_color(30 - i * 2, rgb32(r ? 80 : 0, g ? 80 : 0, 0, false));
        }
    }

#ifdef CHU_NATIVE
    uint32_t aime_color = input.aime;
#else
    uint32_t aime_color = aime_led_color();
#endif
    if (aime_color > 0) {
        uint8_t r = aime_color >> 16;
        uint8_t g = aime_color >> 8;
        uint8_t b = aime_color;

        uint32_t blink = now / 100000;
        aime_color = (blink & 1) ? rgb32(r, g, b, false) : 0;

        rgb_set_color(34, aime_color);
        rgb_set_color(35, aime_color);
    }
}

const int aime_intf = 1;
static void cdc_aime_putc(uint8_t byte)
{
    tud_cdc_n_write(aime_intf, &byte, 1);
    tud_cdc_n_write_flush(aime_intf);
}

bool reader_select(void)
{
    static bool initialized;
    if (!i2c_select(1)) return false;
    if (!initialized) {
        nfc_init();
        initialized = true;
    }
    return true;
}

static void aime_run()
{
    if (tud_cdc_n_available(aime_intf) && reader_select()) {
#ifdef CHU_NATIVE
        uint8_t buf[8]; // Bound CDC work per scan, leave remaining bytes queued.
#else
        uint8_t buf[32];
#endif
        uint32_t count = tud_cdc_n_read(aime_intf, buf, sizeof(buf));

        for (int i = 0; i < count; i++) {
            aime_feed(buf[i]);
        }
    }
}

static mutex_t core1_io_lock;
static void core1_loop()
{
#ifdef CHU_NATIVE
    multicore_lockout_victim_init();
#endif
    while (1) {
        if (mutex_try_enter(&core1_io_lock, NULL)) {
            run_lights();
            rgb_update();
            mutex_exit(&core1_io_lock);
        }
        cli_fps_count(1);
        sleep_ms(1);
    }
}

static void core0_loop()
{
    uint64_t next_frame = time_us_64();
    while(1) {
        uint64_t start = time_us_64();
        tud_task();

        cli_run();
#ifndef CHU_NATIVE
        aime_run();
#endif

        save_loop();
        cli_fps_count(0);

        uint64_t scan_start = time_us_64();
        slider_update();
        uint64_t touch_end = time_us_64();
        air_update();
        loop_stats.touch_us += touch_end - scan_start;
        loop_stats.air_us += time_us_64() - touch_end;

        if (chu_cfg->hid.joy) gen_joy_report();
        if (chu_cfg->hid.nkro) gen_nkro_report();
        report_usb_hid();
#ifdef CHU_NATIVE
        native_task();
        publish_inputs();
        if (tud_cdc_n_available(aime_intf)) {
            aime_run();
            tud_task();
        }
#endif

        next_frame += 1000;
        uint64_t now = time_us_64();
        loop_record(start, now, next_frame);
        if (now > next_frame) {
            // Skip missed frames instead of running catch-up scans in a burst.
            next_frame = now;
        }
        sleep_until(from_us_since_boot(next_frame));
    }
}

void init()
{
    sleep_ms(50);
    set_sys_clock_khz(150000, true);
    board_init();
#ifdef CHU_NATIVE
    critical_section_init(&render_lock);
    native_init();
#endif
    tusb_init();
    stdio_init_all();

    config_init();
    mutex_init(&core1_io_lock);
    save_init(0xca34cafe, &core1_io_lock);

    slider_init();
    air_init();
    rgb_init();

    nfc_attach_i2c(I2C_PORT);
    reader_select();
    aime_init(cdc_aime_putc);
    aime_virtual_aic(chu_cfg->aime.virtual_aic);
    aime_set_mode(chu_cfg->aime.mode);

    cli_init("chu_pico>", "\n   << Chu Pico Controller >>\n"
                            " https://github.com/whowechina\n\n");
    
    commands_init();
}

int main(void)
{
    init();
    multicore_launch_core1(core1_loop);
    core0_loop();
    return 0;
}

// Invoked when received GET_REPORT control request
// Application must fill buffer report's content and return its length.
// Return zero will cause the stack to STALL request
uint16_t tud_hid_get_report_cb(uint8_t itf, uint8_t report_id,
                               hid_report_type_t report_type, uint8_t *buffer,
                               uint16_t reqlen)
{
    printf("Get from USB %d-%d\n", report_id, report_type);
    return 0;
}

// Invoked when received SET_REPORT control request or
// received data on OUT endpoint ( Report ID = 0, Type = 0 )
void tud_hid_set_report_cb(uint8_t itf, uint8_t report_id,
                           hid_report_type_t report_type, uint8_t const *buffer,
                           uint16_t bufsize)
{
    if (report_type == HID_REPORT_TYPE_OUTPUT) {
        if (report_id == REPORT_ID_LED_SLIDER_16) {
            hid_lights(0, buffer, bufsize / 3);
        } else if (report_id == REPORT_ID_LED_SLIDER_15) {
            hid_lights(16, buffer, bufsize / 3);
        } else if (report_id == REPORT_ID_LED_TOWER_6) {
            hid_lights(31, buffer, bufsize / 3);
        }
        last_hid_time = time_us_64();
        return;
    } 
    
    if (report_type == HID_REPORT_TYPE_FEATURE) {
        if (report_id == REPORT_ID_LED_COMPRESSED) {
            if (!bufsize || !buffer[0] || buffer[0] >= bufsize) return;
            uint8_t buf[(48 + 45 + 6) * 3];
            unsigned int olen = sizeof(buf);
            int rc = lzfx_decompress(buffer + 1, buffer[0], buf, &olen);
#ifdef CHU_NATIVE
            if (rc || olen > sizeof(buf) || olen % 3 != 0) return;
#endif
            if (!rc) hid_lights(0, buf, olen / 3);

            if (!chu_cfg->hid.joy) {
                chu_cfg->hid.joy = 1;
                config_changed();
            }
        }
        last_hid_time = time_us_64();
        return;
    }
}
