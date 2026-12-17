/*
 * Chu Controller Board Definitions
 * WHowe <github.com/whowechina>
 */

#pragma once
#if defined BOARD_CHU_PICO

#define I2C_PORT i2c0
#define I2C_SDA 16
#define I2C_SCL 17
#ifdef BOARD_TOUCH_PAD
#define I2C_FREQ 400000
#define TOF_READS_PER_FRAME 2
#define MAIN_CHAIN_ONLY 1
#else
#define I2C_FREQ 620000
#define TOF_READS_PER_FRAME 5
#define MAIN_CHAIN_ONLY 0
#endif

#define I2C_HUB_EN 19

#define TOF_MUX_LIST { 0, 4, 5, 6, 7 }

#define IR_GROUP_ABC_GPIO { 3, 4, 5 }
#define IR_SIG_ADC_CHANNEL { 0, 1 }

#define RGB_MAIN_PIN 2
#define RGB_TOWER_LEFT_PIN 0
#define RGB_TOWER_RIGHT_PIN 1
// ASCII lookup indices for 32 slider keys followed by six AIR keys.
#define NKRO_KEYMAP "6789ABCDEFGHIJKLMNOPQRSTUVWXYZ\x08\x09" "012345"

#endif
