#pragma once
#include "sega_codec.h"

typedef enum { REDBOARD, NATIVE, HYBRID } slider_mode;
typedef enum { LOCAL_LED, HID_LED, SERIAL_LED } light_source;

enum {
    SLIDER_KEYS = 32,
    SLIDER_LEDS = 31,
    LIGHT_HOLD_US = 1000000,
    RESPONSE_LIMIT = 4,
};

typedef struct {
    uint8_t brg[SLIDER_LEDS * 3];
    uint64_t until;
} slider_lamps;

typedef struct {
    uint8_t bytes[1 + 2 * (2 * SLIDER_KEYS + 3)];
    size_t len, offset;
} slider_packet;

typedef struct {
    sega_decoder rx;
    bool diagnostics, strengths;
    uint16_t raw[SLIDER_KEYS], offset;
    uint8_t shift, stream;
    uint64_t next;
    slider_lamps lamps;
    slider_packet replies[RESPONSE_LIMIT], periodic;
    unsigned head, count;
    uint32_t bad_length, unknown, merged, dropped, pressure;
} sega_session;

static inline bool sega_ground_hid(slider_mode mode) { return mode != NATIVE; }

light_source sega_source(slider_mode mode, uint64_t serial, uint64_t hid, uint64_t now);
void sega_disconnect(sega_session *s);
bool sega_receive(sega_session *s, uint8_t byte, uint64_t now, const uint8_t touch[SLIDER_KEYS]);
void sega_tick(sega_session *s, uint64_t now, const uint8_t touch[SLIDER_KEYS]);
size_t sega_peek(sega_session *s, const uint8_t **data);
void sega_sent(sega_session *s, size_t n);
