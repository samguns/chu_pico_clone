/*
 * MPR121 Capacitive Touch Sensor
 * WHowe <github.com/whowechina>
 * 
 */

#ifndef MPR121_H
#define MPR121_H

#include <stdbool.h>
#include <stdint.h>

#define MPR121_ADDR 0x5A

bool mpr121_init(uint8_t addr);

uint16_t mpr121_touched(uint8_t addr);
#ifdef CHU_NATIVE
uint8_t mpr121_touch_low(uint8_t addr);
uint8_t mpr121_baseline_one(uint8_t addr, unsigned index);
uint16_t mpr121_filtered_one(uint8_t addr, unsigned index);
#endif
void mpr121_baseline_group(uint8_t addr, unsigned first, uint8_t *out);
void mpr121_group(uint8_t addr, unsigned first, uint16_t *raw);
void mpr121_raw(uint8_t addr, uint16_t *raw, int num);
void mpr121_filter(uint8_t addr, uint8_t ffi, uint8_t sfi, uint8_t esi);
void mpr121_sense(uint8_t addr, int8_t sense, int8_t *sense_keys, int num);
void mpr121_debounce(uint8_t addr, uint8_t touch, uint8_t release);

#endif
