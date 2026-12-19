#pragma once
#include <string.h>
#include "hardware/i2c.h"
#include "hardware/gpio.h"
#include "diagnostics.h"
#include "board_defs.h"

#ifdef BOARD_TOUCH_PAD
// A warm reset can leave a target holding SDA. Only pull low or release
// the lines, and never clock a target while it is stretching SCL.
static inline void bus_release_at_boot(void)
{
    gpio_init(I2C_SDA);
    gpio_init(I2C_SCL);
    gpio_pull_up(I2C_SDA);
    gpio_pull_up(I2C_SCL);
    sleep_us(10);
    if (gpio_get(I2C_SDA) || !gpio_get(I2C_SCL)) return;
    for (unsigned i = 0; i < 9 && !gpio_get(I2C_SDA); i++) {
        gpio_set_dir(I2C_SCL, GPIO_OUT);
        sleep_us(5);
        gpio_set_dir(I2C_SCL, GPIO_IN);
        sleep_us(5);
        if (!gpio_get(I2C_SCL)) return;
    }
    // STOP: release SDA while SCL is high.
    gpio_set_dir(I2C_SCL, GPIO_OUT);
    gpio_set_dir(I2C_SDA, GPIO_OUT);
    sleep_us(5);
    gpio_set_dir(I2C_SCL, GPIO_IN);
    sleep_us(5);
    gpio_set_dir(I2C_SDA, GPIO_IN);
    sleep_us(5);
}
#endif

static inline void bus_init(void)
{
#ifdef BOARD_TOUCH_PAD
    bus_release_at_boot();
#endif
    loop_stats.bus_hz = i2c_init(I2C_PORT, I2C_FREQ);
    gpio_set_function(I2C_SDA, GPIO_FUNC_I2C);
    gpio_set_function(I2C_SCL, GPIO_FUNC_I2C);
    gpio_pull_up(I2C_SDA);
    gpio_pull_up(I2C_SCL);
}

// Latch the first failure until the next logical operation. This also
// suppresses dependent writes after a failed read-modify-write.
static inline bool bus_result(device_stats_t *d, int result, int expected)
{
    if (result == expected) return true;
    if (result == PICO_ERROR_TIMEOUT) d->timeouts++;
    else if (result < 0) d->nack++;
    else d->short_io++;
    d->failed = true;
    return false;
}

static inline bool bus_write(device_stats_t *d, uint8_t addr, const uint8_t *buf,
                             int len, bool hold)
{
    return !d->failed && bus_result(d, i2c_write_blocking_until(
        I2C_PORT, addr, buf, len, hold, time_us_64() + 1000), len);
}

static inline bool bus_read(device_stats_t *d, uint8_t addr, uint8_t reg,
                            uint8_t *buf, int len)
{
    if (bus_write(d, addr, &reg, 1, true) &&
        bus_result(d, i2c_read_blocking_until(I2C_PORT, addr, buf, len, false,
                   time_us_64() + 1000 + 30 * len), len)) return true;
    memset(buf, 0, len);
    return false;
}
