/*
 * I2C Hub Using TCA9548A
 * WHowe <github.com/whowechina>
 */


#ifndef I2C_HUB_H
#define I2C_HUB_H

#include "hardware/i2c.h"
#include "bus.h"

bool reader_select(void);

#define I2C_HUB_ADDR 0x70
static inline void i2c_hub_init()
{
    // pull up gpio I2C_HUB_EN
    gpio_init(I2C_HUB_EN);
    gpio_set_dir(I2C_HUB_EN, GPIO_OUT);
    gpio_put(I2C_HUB_EN, 1);

    // reset at start to avoid failed power-on
    sleep_ms(10);
    gpio_put(I2C_HUB_EN, 0);
    sleep_us(50);
    gpio_put(I2C_HUB_EN, 1);
}

static inline bool i2c_select(uint8_t mask)
{
    device_stats_t *d = &devices[HUB];
    if (time_us_64() < d->retry_at) return false;
    device_begin(d);
    bool ok = bus_write(d, I2C_HUB_ADDR, &mask, 1, false);
    if (!ok) {
        // Disconnect the previous branch even if SDA is held low.
        gpio_put(I2C_HUB_EN, 0);
        sleep_us(50);
        gpio_put(I2C_HUB_EN, 1);
    }
    return device_finish(d, ok, time_us_64());
}

#endif
