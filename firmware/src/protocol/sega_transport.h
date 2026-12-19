#pragma once
#include "sega_slider.h"

bool native_diagnostics(void);
bool native_rx_pending(void);
void native_init(void);
void native_task(void);
void native_command(int argc, char **argv);
bool native_hid_ground(void);
bool native_render(uint64_t now);
void native_hid_lights(unsigned first, const uint8_t *brg, size_t count);
