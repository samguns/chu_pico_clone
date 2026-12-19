/*
 * MPR121 Capacitive Touch Sensor
 * WHowe <github.com/whowechina>
 *
 */

#include <stdint.h>
#include <string.h>
#include "hardware/i2c.h"

#include "mpr121.h"
#include "bus.h"

#define TOUCH_THRESHOLD_BASE 22
#define RELEASE_THRESHOLD_BASE 15

#define MPR121_TOUCH_STATUS_REG 0x00
#define MPR121_ELECTRODE_FILTERED_DATA_REG 0x04

#define MPR121_MAX_HALF_DELTA_RISING_REG 0x2B
#define MPR121_NOISE_HALF_DELTA_RISING_REG 0x2C
#define MPR121_NOISE_COUNT_LIMIT_RISING_REG 0x2D
#define MPR121_FILTER_DELAY_COUNT_RISING_REG 0x2E
#define MPR121_MAX_HALF_DELTA_FALLING_REG 0x2F
#define MPR121_NOISE_HALF_DELTA_FALLING_REG 0x30
#define MPR121_NOISE_COUNT_LIMIT_FALLING_REG 0x31
#define MPR121_FILTER_DELAY_COUNT_FALLING_REG 0x32
#define MPR121_NOISE_HALF_DELTA_TOUCHED_REG 0x33
#define MPR121_NOISE_COUNT_LIMIT_TOUCHED_REG 0x34
#define MPR121_FILTER_DELAY_COUNT_TOUCHED_REG 0x35

#define MPR121_TOUCH_THRESHOLD_REG 0x41
#define MPR121_RELEASE_THRESHOLD_REG 0x42

#define MPR121_DEBOUNCE_REG 0x5B
#define MPR121_AFE_CONFIG_REG 0x5C
#define MPR121_FILTER_CONFIG_REG 0x5D
#define MPR121_ELECTRODE_CONFIG_REG 0x5E
#define MPR121_AUTOCONFIG_CONTROL_0_REG 0x7B
#define MPR121_AUTOCONFIG_USL_REG 0x7D
#define MPR121_AUTOCONFIG_LSL_REG 0x7E
#define MPR121_AUTOCONFIG_TARGET_REG 0x7F
#define MPR121_SOFT_RESET_REG 0x80

static void write_reg(uint8_t addr, uint8_t reg, uint8_t val)
{
    uint8_t buf[] = {reg, val};
    bus_write(&devices[addr - MPR121_ADDR], addr, buf, 2, false);
}

static uint8_t read_reg(uint8_t addr, uint8_t reg)
{
    uint8_t value;
    bus_read(&devices[addr - MPR121_ADDR], addr, reg, &value, 1);
    return value;
}

bool mpr121_init(uint8_t i2c_addr)
{
    write_reg(i2c_addr, MPR121_SOFT_RESET_REG, 0x63); // Soft reset MPR121 if not reset correctly

    //touch pad baseline filter 
    //rising: baseline quick rising 
    write_reg(i2c_addr, MPR121_MAX_HALF_DELTA_RISING_REG, 1); // Max half delta Rising
    write_reg(i2c_addr, MPR121_NOISE_HALF_DELTA_RISING_REG, 1); // Noise half delta Rising
    write_reg(i2c_addr, MPR121_NOISE_COUNT_LIMIT_RISING_REG, 1); // Noise count limit Rising
    write_reg(i2c_addr, MPR121_FILTER_DELAY_COUNT_RISING_REG, 1); // Delay limit Rising

    //falling: baseline slow falling 
    write_reg(i2c_addr, MPR121_MAX_HALF_DELTA_FALLING_REG, 1); // Max half delta Falling
    write_reg(i2c_addr, MPR121_NOISE_HALF_DELTA_FALLING_REG, 1); // Noise half delta Falling
    write_reg(i2c_addr, MPR121_NOISE_COUNT_LIMIT_FALLING_REG, 6); // Noise count limit Falling
    write_reg(i2c_addr, MPR121_FILTER_DELAY_COUNT_FALLING_REG, 12); // Delay limit Falling

    //touched: baseline very slow falling
    write_reg(i2c_addr, MPR121_NOISE_HALF_DELTA_TOUCHED_REG, 1); // Noise half delta Touched
    write_reg(i2c_addr, MPR121_NOISE_COUNT_LIMIT_TOUCHED_REG, 8); // Noise count Touched
    write_reg(i2c_addr, MPR121_FILTER_DELAY_COUNT_TOUCHED_REG, 30); // Delay limit Touched

    //Touch pad threshold 
    for (int i = 0; i < 12; i++) {
        write_reg(i2c_addr, MPR121_TOUCH_THRESHOLD_REG + i * 2, TOUCH_THRESHOLD_BASE);
        write_reg(i2c_addr, MPR121_RELEASE_THRESHOLD_REG + i * 2, RELEASE_THRESHOLD_BASE);
    }

    //touch and release debounce 
    write_reg(i2c_addr, MPR121_DEBOUNCE_REG, 0x00);

    //AFE and filter configuration 
    write_reg(i2c_addr, MPR121_AFE_CONFIG_REG, 0b00010000); // AFES=6 samples, same as AFES in 0x7B, Global CDC=16uA
    write_reg(i2c_addr, MPR121_FILTER_CONFIG_REG, 0b00101000); // CT=0.5us, TDS=4samples, TDI=16ms
    write_reg(i2c_addr, MPR121_ELECTRODE_CONFIG_REG, 0x80); // Set baseline calibration enabled, baseline loading 5MSB

    // Auto-configure at 3.3 V and reload baseline after calibration.
    write_reg(i2c_addr, MPR121_AUTOCONFIG_CONTROL_0_REG, 0b00001011);
    const uint8_t usl = (3.3 - 0.1) / 3.3 * 256;
    write_reg(i2c_addr, MPR121_AUTOCONFIG_USL_REG, usl);
    write_reg(i2c_addr, MPR121_AUTOCONFIG_LSL_REG, usl * 0.65);
    write_reg(i2c_addr, MPR121_AUTOCONFIG_TARGET_REG, usl * 0.9);

    write_reg(i2c_addr, MPR121_ELECTRODE_CONFIG_REG, 0x8C); // Run 12 touch, load 5MSB to baseline

    uint8_t check = read_reg(i2c_addr, MPR121_ELECTRODE_CONFIG_REG);
    return (check == 0x8C);
}

static void mpr121_read_many16(uint8_t addr, uint8_t reg, uint16_t *buf, int num)
{
    uint8_t vals[num * 2];
    memset(vals, 0, sizeof(vals));
    bus_read(&devices[addr - MPR121_ADDR], addr, reg, vals, num * 2);
    for (int i = 0; i < num; i++) {
        buf[i] = (vals[i * 2 + 1] << 8) | vals[i * 2];
    }
}

uint16_t mpr121_touched(uint8_t addr)
{
    uint16_t touched = 0;
    mpr121_read_many16(addr, MPR121_TOUCH_STATUS_REG, &touched, 1);
    return touched;
}

#ifdef CHU_NATIVE
uint8_t mpr121_touch_low(uint8_t addr)
{
    return read_reg(addr, MPR121_TOUCH_STATUS_REG);
}

uint8_t mpr121_baseline_one(uint8_t addr, unsigned index)
{
    return read_reg(addr, 0x1e + index);
}

uint16_t mpr121_filtered_one(uint8_t addr, unsigned index)
{
    uint16_t value;
    mpr121_read_many16(addr, MPR121_ELECTRODE_FILTERED_DATA_REG + index * 2, &value, 1);
    return value;
}
#endif

void mpr121_baseline_group(uint8_t addr, unsigned first, uint8_t *out)
{
    bus_read(&devices[addr - MPR121_ADDR], addr, 0x1e + first, out, 4);
}

void mpr121_group(uint8_t addr, unsigned first, uint16_t *raw)
{
    mpr121_read_many16(addr, MPR121_ELECTRODE_FILTERED_DATA_REG + first * 2, raw, 4);
}

void mpr121_raw(uint8_t addr, uint16_t *raw, int num)
{
    mpr121_read_many16(addr, MPR121_ELECTRODE_FILTERED_DATA_REG, raw, num);
}

static uint8_t mpr121_stop(uint8_t addr)
{
    uint8_t ecr = read_reg(addr, MPR121_ELECTRODE_CONFIG_REG);
    write_reg(addr, MPR121_ELECTRODE_CONFIG_REG, ecr & 0xC0);
    return ecr;
}

static void mpr121_resume(uint8_t addr, uint8_t ecr)
{
    write_reg(addr, MPR121_ELECTRODE_CONFIG_REG, ecr);
}

void mpr121_filter(uint8_t addr, uint8_t ffi, uint8_t sfi, uint8_t esi)
{
    uint8_t ecr = mpr121_stop(addr);

    uint8_t afe = read_reg(addr, MPR121_AFE_CONFIG_REG);
    write_reg(addr, MPR121_AFE_CONFIG_REG, (afe & 0x3f) | ffi << 6);
    uint8_t acc = read_reg(addr, MPR121_AUTOCONFIG_CONTROL_0_REG);
    write_reg(addr, MPR121_AUTOCONFIG_CONTROL_0_REG, (acc & 0x3f) | ffi << 6);
    uint8_t fcr = read_reg(addr, MPR121_FILTER_CONFIG_REG);
    write_reg(addr, MPR121_FILTER_CONFIG_REG,
              (fcr & 0xe0) | ((sfi & 3) << 3) | esi);

    mpr121_resume(addr, ecr);
}

void mpr121_sense(uint8_t addr, int8_t sense, int8_t *sense_keys, int num)
{
    uint8_t ecr = mpr121_stop(addr);
    for (int i = 0; (i < num) && (i < 12); i++) {
        int8_t delta = sense + sense_keys[i];
        write_reg(addr, MPR121_TOUCH_THRESHOLD_REG + i * 2,
                        TOUCH_THRESHOLD_BASE - delta);
        write_reg(addr, MPR121_RELEASE_THRESHOLD_REG + i * 2,
                        RELEASE_THRESHOLD_BASE - delta / 2);
    }
    mpr121_resume(addr, ecr);
}

void mpr121_debounce(uint8_t addr, uint8_t touch, uint8_t release)
{
    uint8_t ecr = mpr121_stop(addr);
    write_reg(addr, MPR121_DEBOUNCE_REG, (release & 0x07) << 4 | (touch & 0x07));
    mpr121_resume(addr, ecr);
}
