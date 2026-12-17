#include "sega_slider.h"
#include <string.h>

enum { PERIOD_US = 12000, MAX_LEVEL = 63 };

enum {
    CMD_POLL = 0x01,
    CMD_LIGHTS = 0x02,
    CMD_START = 0x03,
    CMD_STOP = 0x04,
    CMD_LIGHTS_POLL = 0x05,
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

static void report(slider_packet *p, const uint8_t touch[SLIDER_KEYS])
{
    uint8_t wire[SLIDER_KEYS];
    for (unsigned i = 0; i < SLIDER_KEYS; i++) {
        // Rightmost column first. Preserve upper/lower order within each pair.
        unsigned key = 2 * (SLIDER_KEYS / 2 - 1 - i / 2) + i % 2;
        wire[i] = touch[key] ? 0x80 : 0;
    }
    encode(p, CMD_POLL, wire, sizeof wire);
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
    bool has_lights = r->cmd == CMD_LIGHTS || r->cmd == CMD_LIGHTS_POLL;
    size_t expected = has_lights ? 1 + sizeof s->lamps.brg : 0;
    if (r->len != expected) {
        s->bad_length++;
        return true;
    }
    switch (r->cmd) {
    case CMD_RESET:
    case CMD_STOP:
        s->next = 0;
        discard_pending(s);
        if (r->cmd == CMD_RESET) {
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
    case CMD_START:
        if (!s->next) s->next = now + PERIOD_US;
        break;
    case CMD_POLL:
    case CMD_LIGHTS:
    case CMD_LIGHTS_POLL:
        if (has_lights) {
            unsigned level = r->data[0] < MAX_LEVEL ? r->data[0] : MAX_LEVEL;
            for (unsigned i = 0; i < sizeof s->lamps.brg; i++)
                s->lamps.brg[i] = r->data[1 + i] * level / MAX_LEVEL;
            s->lamps.until = now + LIGHT_HOLD_US;
        }
        if (r->cmd != CMD_LIGHTS) {
            discard_pending(s);
            if (s->next && now >= s->next) {
                advance(s, now);
                s->merged++;
            }
            report(reply(s), touch);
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
    if (!s->periodic.offset) report(&s->periodic, touch);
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
