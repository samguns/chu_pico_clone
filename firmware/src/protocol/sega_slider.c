#include "sega_slider.h"
#include <string.h>

enum { PERIOD_US = 12000, MAX_LEVEL = 63 };

enum {
    CMD_POLL = 0x01,
    CMD_LIGHTS = 0x02,
    CMD_START = 0x03,
    CMD_STOP = 0x04,
    CMD_LIGHTS_POLL = 0x05,
    CMD_RAW = 6, CMD_RAW_START = 7, CMD_RAW_LIGHTS = 8,
    CMD_OFFSET = 9, CMD_SHIFT = 10,
    CMD_SHORT = 11, CMD_SHORT_START = 12, CMD_SHORT_LIGHTS = 13,
    CMD_STATUS = 0xe0, CMD_EXCEPTION = 0xee,
    CMD_RESET = 0x10,
    CMD_INFO = 0xf0,
};

light_source sega_source(slider_mode mode, uint64_t serial, uint64_t hid, uint64_t now)
{
    if (mode != REDBOARD && now < serial) return SERIAL_LED;
    if (mode != NATIVE && now < hid) return HID_LED;
    return LOCAL_LED;
}

void sega_disconnect(sega_session *s)
{
    s->rx.pos = 0;
    s->offset = s->shift = s->stream = 0;
    s->next = s->lamps.until = 0;
    s->dropped += s->count + (s->periodic.len != 0);
    s->head = s->count = 0;
    s->periodic = (slider_packet){0};
}

static slider_packet *reply(sega_session *s)
{
    unsigned slot = (s->head + s->count++) % RESPONSE_LIMIT;
    return &s->replies[slot];
}

static void encode(slider_packet *p, uint8_t cmd, const uint8_t *data, unsigned len)
{
    p->offset = 0;
    p->len = sega_encode(cmd, data, len, p->bytes, sizeof p->bytes);
}

static void report(const sega_session *s, slider_packet *p, uint8_t cmd, const uint8_t touch[SLIDER_KEYS])
{
    uint8_t wire[2 * SLIDER_KEYS];
    for (unsigned i = 0; i < SLIDER_KEYS; i++) {
        // Rightmost column first. Preserve upper/lower order within each pair.
        unsigned key = 2 * (SLIDER_KEYS / 2 - 1 - i / 2) + i % 2;
        unsigned raw = s->raw[key];
        if (cmd == CMD_RAW) {
            wire[2*i] = raw;
            wire[2*i+1] = raw >> 8;
        } else if (cmd == CMD_SHORT) {
            unsigned n = raw > s->offset ? (raw - s->offset) >> s->shift : 0;
            wire[i] = n > 255 ? 255 : n;
        } else {
            wire[i] = s->strengths ? touch[key] : (touch[key] ? 128 : 0);
        }
    }
    encode(p, cmd, wire, cmd == CMD_RAW ? 2 * SLIDER_KEYS : SLIDER_KEYS);
}

static void advance(sega_session *s, uint64_t now)
{
    uint64_t periods = (now - s->next) / PERIOD_US + 1;
    s->next += periods * PERIOD_US;
    s->merged += periods - 1;
}

static void discard_pending(sega_session *s)
{
    if (s->periodic.len && !s->periodic.offset) {
        s->periodic.len = 0;
        s->dropped++;
    }
}

bool sega_receive(sega_session *s, uint8_t byte, uint64_t now, const uint8_t touch[SLIDER_KEYS])
{
    if (s->count == RESPONSE_LIMIT) return false;
    if (!sega_feed(&s->rx, byte, now)) return true;
    const sega_decoder *r = &s->rx;
    // Experimental diagnostic layout. Never enable it implicitly on USB open.
    bool diagnostic = (r->cmd >= CMD_RAW && r->cmd <= CMD_SHORT_LIGHTS)
                      || r->cmd == CMD_STATUS || r->cmd == CMD_EXCEPTION;
    if (diagnostic && !s->diagnostics) {
        s->unknown++;
        return true;
    }
    bool has_lights = r->cmd == CMD_LIGHTS || r->cmd == CMD_LIGHTS_POLL ||
                      r->cmd == CMD_RAW_LIGHTS || r->cmd == CMD_SHORT_LIGHTS;
    size_t expected = has_lights ? 1 + sizeof s->lamps.brg : 0;
    if (r->cmd == CMD_OFFSET) expected = 2;
    if (r->cmd == CMD_SHIFT) expected = 1;
    if (r->len != expected || (r->cmd == CMD_SHIFT && r->data[0] > 15)) {
        s->bad_length++;
        return true;
    }
    switch (r->cmd) {
    case CMD_RESET:
    case CMD_STOP:
        s->next = 0;
        discard_pending(s);
        if (r->cmd == CMD_RESET) {
            s->offset = s->shift = s->stream = 0;
            s->lamps.until = 0;
            // Finish an already started frame before the reset response.
            unsigned keep = s->count && s->replies[s->head].offset;
            s->dropped += s->count - keep;
            s->count = keep;
        }
        encode(reply(s), r->cmd, NULL, 0);
        break;
    case CMD_INFO: {
        static const uint8_t info[18] = "CHU-PICO-P2";
        encode(reply(s), CMD_INFO, info, sizeof info);
        break;
    }
    case CMD_OFFSET:
        s->offset = r->data[0] | (r->data[1] << 8);
        break;
    case CMD_SHIFT:
        s->shift = r->data[0];
        break;
    case CMD_STATUS:
    case CMD_EXCEPTION: {
        uint8_t value = r->cmd == CMD_STATUS ? (s->next != 0) :
            (s->rx.bad_sum || s->rx.bad_escape || s->bad_length || s->rx.timeouts);
        encode(reply(s), r->cmd, &value, 1);
        break;
    }
    case CMD_RAW_START:
    case CMD_SHORT_START:
    case CMD_START: {
        uint8_t type = r->cmd == CMD_RAW_START ? CMD_RAW :
                       r->cmd == CMD_SHORT_START ? CMD_SHORT : CMD_POLL;
        if (s->stream != type) discard_pending(s);
        s->stream = type;
        if (!s->next) s->next = now + PERIOD_US;
        break;
    }
    case CMD_RAW:
    case CMD_RAW_LIGHTS:
    case CMD_SHORT:
    case CMD_SHORT_LIGHTS:
    case CMD_POLL:
    case CMD_LIGHTS:
    case CMD_LIGHTS_POLL:
        if (has_lights) {
            unsigned level = r->data[0] < MAX_LEVEL ? r->data[0] : MAX_LEVEL;
            // Exact floor(product / 63) over 0..255*63. The reciprocal
            // rounds up by 59/(63*2^20), too little to cross an integer.
            for (unsigned i = 0; i < sizeof s->lamps.brg; i++)
                s->lamps.brg[i] = (r->data[1 + i] * level * 16645u) >> 20;
            s->lamps.until = now + LIGHT_HOLD_US;
        }
        if (r->cmd != CMD_LIGHTS) {
            discard_pending(s);
            if (s->next && now >= s->next) {
                advance(s, now);
                s->merged++;
            }
            uint8_t type = r->cmd == CMD_RAW || r->cmd == CMD_RAW_LIGHTS ? CMD_RAW :
                           r->cmd == CMD_SHORT || r->cmd == CMD_SHORT_LIGHTS ? CMD_SHORT : CMD_POLL;
            report(s, reply(s), type, touch);
        }
        break;
    default:
        s->unknown++;
    }
    return true;
}

void sega_tick(sega_session *s, uint64_t now, const uint8_t touch[SLIDER_KEYS])
{
    if (!s->next || now < s->next) return;
    advance(s, now);
    if (s->periodic.len) s->merged++;
    if (!s->periodic.offset) report(s, &s->periodic, s->stream, touch);
}

static slider_packet *front(sega_session *s)
{
    if (s->periodic.offset || !s->count) return &s->periodic;
    return &s->replies[s->head];
}

size_t sega_peek(sega_session *s, const uint8_t **data)
{
    slider_packet *p = front(s);
    *data = p->bytes + p->offset;
    return p->len - p->offset;
}

void sega_sent(sega_session *s, size_t n)
{
    slider_packet *p = front(s);
    if (!n || n > p->len - p->offset) return;
    p->offset += n;
    if (p->offset != p->len) return;
    p->len = p->offset = 0;
    if (p != &s->periodic) {
        s->head = (s->head + 1) % RESPONSE_LIMIT;
        s->count--;
    }
}
