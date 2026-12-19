#pragma once
#include <stdbool.h>
#include <stdint.h>

enum { TOUCH_COUNT = 3, AIR_COUNT = 5, AIR_BASE = TOUCH_COUNT,
       HUB = AIR_BASE + AIR_COUNT, DEVICE_COUNT };

// Owned by core 0, including CLI reads. Counters wrap modulo 2^32.
typedef struct {
    uint64_t previous, touch_us, air_us;
    uint32_t air_reads[AIR_COUNT];
    uint32_t frames, overruns, period, max_period, work, max_work, bus_hz;
} loop_stats_t;

extern loop_stats_t loop_stats;

// Bucket 0..99 holds 100 us intervals, bucket 100 is >= 10 ms.
typedef struct {
    uint32_t work[101], period[101], jitter[101];
} loop_histogram_t;
extern loop_histogram_t loop_histogram;

static inline unsigned time_bucket(uint32_t us)
{
    return us >= 10000 ? 100 : us / 100;
}

static inline unsigned percentile_bucket(const uint32_t *bins, unsigned pct)
{
    uint64_t total = 0;
    for (unsigned i = 0; i <= 100; i++) total += bins[i];
    if (!total) return 0;
    uint64_t rank = (total * pct + 99) / 100;
    for (unsigned i = 0; i < 100; i++) {
        if (rank <= bins[i]) return i;
        rank -= bins[i];
    }
    return 100;
}

static inline void loop_record(uint64_t start, uint64_t end, uint64_t deadline)
{
    loop_stats_t *s = &loop_stats;
    if (s->frames) {
        s->period = start - s->previous;
        loop_histogram.period[time_bucket(s->period)]++;
        uint32_t jitter = s->period > 1000 ? s->period - 1000 : 1000 - s->period;
        loop_histogram.jitter[time_bucket(jitter)]++;
        if (s->period > s->max_period) s->max_period = s->period;
    }
    s->previous = start;
    s->work = end - start;
    loop_histogram.work[time_bucket(s->work)]++;
    if (s->work > s->max_work) s->max_work = s->work;
    s->frames++;
    if (end > deadline) s->overruns++;
}

typedef struct {
    uint64_t retry_at;
    uint32_t errors, recoveries, missing, timeouts, short_io, nack;
    bool online, seen, failed;
} device_stats_t;
extern device_stats_t devices[DEVICE_COUNT];

static inline void device_begin(device_stats_t *d)
{
    d->failed = false;
}

static inline bool device_finish(device_stats_t *d, bool success, uint64_t now)
{
    if (success && !d->failed) {
        if (!d->online && d->seen) d->recoveries++;
        d->online = d->seen = true;
        d->retry_at = 0;
        return true;
    }
    if (d->seen) d->errors++;
    else d->missing++;
    d->online = false;
    d->retry_at = now + 250000;
    return false;
}
