#include "sega_transport.h"
#include <stdio.h>
#include <string.h>
#include "pico/stdlib.h"
#include "pico/critical_section.h"
#include "tusb.h"
#include "usb_descriptors.h"
#include "slider.h"
#include "rgb.h"

enum { TOWER_LEDS = 16, CDC_BUDGET = 64 };
enum { FIRST_HALF = 1, SECOND_HALF = 2, COMPLETE = FIRST_HALF | SECOND_HALF };

static sega_session session;
static slider_mode mode;
static bool connected;
static critical_section_t lock;

// Core 0 publishes snapshots. Core 1 alone writes the RGB driver buffer.
static struct {
    slider_mode mode;
    slider_lamps serial, hid;
    uint8_t tower[TOWER_LEDS * 3];
    unsigned tower_count;
} lights;
static slider_lamps staging;
static unsigned parts;

void native_init(void)
{
    critical_section_init(&lock);
}

static void publish(void)
{
    critical_section_enter_blocking(&lock);
    lights.mode = mode;
    lights.serial = session.lamps;
    critical_section_exit(&lock);
}

static void disconnect(void)
{
    connected = false;
    sega_disconnect(&session);
    if (tud_mounted()) {
        tud_cdc_n_write_clear(SLIDER_CDC);
        tud_cdc_n_read_flush(SLIDER_CDC);
    }
    publish();
}

void tud_cdc_line_state_cb(uint8_t itf, bool dtr, bool rts)
{
    (void)rts;
    if (itf == SLIDER_CDC && !dtr) disconnect();
}

void tud_umount_cb(void)
{
    disconnect();
    parts = 0;
    critical_section_enter_blocking(&lock);
    lights.hid.until = 0;
    lights.tower_count = 0;
    critical_section_exit(&lock);
}

bool native_hid_ground(void)
{
    return sega_ground_hid(mode);
}

void native_command(int argc, char **argv)
{
    static const char *names[] = {"redboard", "native", "hybrid"};
    if (argc == 2 && !strcmp(argv[0], "mode")) {
        for (unsigned i = 0; i < sizeof names / sizeof names[0]; i++) {
            if (!strcmp(names[i], argv[1])) {
                mode = (slider_mode)i;
                parts = 0;
                disconnect();
                printf("slider mode %s\n", names[i]);
                return;
            }
        }
    }
    if (argc && !(argc == 1 && !strcmp(argv[0], "status"))) {
        puts("slider mode redboard|native|hybrid or slider status");
        return;
    }
    printf("slider %s DTR=%d stream=%d queue=%u checksum=%lu escape=%lu "
           "timeout=%lu length=%lu unknown=%lu pressure=%lu merged=%lu dropped=%lu\n",
           names[mode], tud_cdc_n_connected(SLIDER_CDC), session.next != 0, session.count,
           session.rx.bad_sum, session.rx.bad_escape, session.rx.timeouts, session.bad_length,
           session.unknown, session.pressure, session.merged, session.dropped);
}

void native_task(void)
{
    if (!tud_cdc_n_connected(SLIDER_CDC)) {
        if (connected) disconnect();
        return;
    }
    if (mode == REDBOARD) {
        if (tud_cdc_n_available(SLIDER_CDC)) tud_cdc_n_read_flush(SLIDER_CDC);
        return;
    }
    connected = true;
    uint64_t now = time_us_64();
    uint8_t keys[SLIDER_KEYS];
    for (unsigned i = 0; i < SLIDER_KEYS; i++) keys[i] = slider_touched(i);

    uint64_t until = session.lamps.until;
    // Do not pull another byte from TinyUSB when the response queue is full.
    for (unsigned i = 0; i < CDC_BUDGET && tud_cdc_n_available(SLIDER_CDC); i++) {
        if (session.count == RESPONSE_LIMIT) {
            session.pressure++;
            break;
        }
        uint8_t b;
        if (!tud_cdc_n_read(SLIDER_CDC, &b, 1)) break;
        sega_receive(&session, b, now, keys);
    }
    if (until != session.lamps.until) publish();
    sega_tick(&session, now, keys);
    const uint8_t *data;
    size_t n = sega_peek(&session, &data);
    if (!n) return;
    uint32_t space = tud_cdc_n_write_available(SLIDER_CDC);
    if (!space) {
        session.pressure++;
        return;
    }
    if (n > space) n = space;
    if (n > CDC_BUDGET) n = CDC_BUDGET;
    sega_sent(&session, tud_cdc_n_write(SLIDER_CDC, data, n));
    tud_cdc_n_write_flush(SLIDER_CDC);
}

void native_hid_lights(unsigned first, const uint8_t *brg, size_t count)
{
    uint64_t now = time_us_64();
    if (first == SLIDER_LEDS || (first == 0 && count > SLIDER_LEDS)) {
        unsigned skip = SLIDER_LEDS - first;
        unsigned n = count - skip;
        if (n > TOWER_LEDS) n = TOWER_LEDS;
        critical_section_enter_blocking(&lock);
        memcpy(lights.tower, brg + 3 * skip, 3 * n);
        lights.tower_count = n;
        critical_section_exit(&lock);
        if (first == SLIDER_LEDS) return;
        count = SLIDER_LEDS;
    }
    if (parts && now >= staging.until) parts = 0;
    if (first == 0 && count == SLIDER_LEDS) parts = COMPLETE;
    else if (first == 0 && count == 16) parts |= FIRST_HALF;
    else if (first == 16 && count == 15) parts |= SECOND_HALF;
    else return;
    memcpy(staging.brg + 3 * first, brg, count * 3);
    staging.until = now + LIGHT_HOLD_US;
    if (parts == COMPLETE) {
        critical_section_enter_blocking(&lock);
        lights.hid = staging;
        critical_section_exit(&lock);
        parts = 0;
    }
}

bool native_render(uint64_t now)
{
    uint8_t brg[SLIDER_LEDS * 3], tower[TOWER_LEDS * 3];
    critical_section_enter_blocking(&lock);
    light_source src = sega_source(lights.mode, lights.serial.until, lights.hid.until, now);
    if (src != LOCAL_LED)
        memcpy(brg, src == SERIAL_LED ? lights.serial.brg : lights.hid.brg, sizeof brg);
    unsigned n = lights.tower_count;
    if (n) memcpy(tower, lights.tower, 3 * n);
    critical_section_exit(&lock);
    if (n) rgb_set_brg(SLIDER_LEDS, tower, n);
    if (src == LOCAL_LED) return false;
    rgb_set_brg(0, brg, SLIDER_LEDS);
    return true;
}
