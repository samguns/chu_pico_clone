#include "sega_codec.h"

size_t sega_encode(uint8_t cmd, const uint8_t *data, size_t len, uint8_t *out, size_t cap)
{
    if (!out || !cap || len > 255 || (len && !data)) return 0;
    size_t n = 0;
    uint8_t sum = 0xff;
    out[n++] = sum;
    for (size_t i = 0; i < len + 3; i++) {
        uint8_t b;
        if (i == 0) b = cmd;
        else if (i == 1) b = (uint8_t)len;
        else if (i < len + 2) b = data[i - 2];
        else b = (uint8_t)-sum;
        sum += b;
        if (b == 0xff || b == 0xfd) {
            if (n == cap) return 0;
            out[n++] = 0xfd;
            b--;
        }
        if (n == cap) return 0;
        out[n++] = b;
    }
    return n;
}

bool sega_feed(sega_decoder *d, uint8_t byte, uint64_t now)
{
    if (d->pos && now - d->last >= 100000) {
        d->timeouts++;
        d->pos = 0;
    }
    d->last = now;
    if (byte == 0xff) {
        d->pos = 1;
        d->sum = byte;
        d->escaped = false;
        return false;
    }
    if (!d->pos) return false;
    if (d->escaped) {
        d->escaped = false;
        if (byte != 0xfe && byte != 0xfc) {
            d->bad_escape++;
            d->pos = 0;
            return false;
        }
        byte++;
    } else if (byte == 0xfd) {
        d->escaped = true;
        return false;
    }
    d->sum += byte;
    unsigned pos = d->pos++;
    if (pos == 1) d->cmd = byte;
    else if (pos == 2) d->len = byte;
    else if (pos - 3 < d->len) d->data[pos - 3] = byte;
    else {
        d->pos = 0;
        if (!d->sum) return true;
        d->bad_sum++;
    }
    return false;
}
