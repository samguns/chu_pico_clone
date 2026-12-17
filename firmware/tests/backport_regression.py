"""Run firmware logic with mocked USB, I2C, clock, and flash storage using host GCC."""
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def source(name):
    return (ROOT / "src" / name).read_text(encoding="utf-8")


def without_includes(text):
    return "\n".join(line for line in text.splitlines() if not line.startswith("#include"))


main = source("main.c")
hid = main[main.index("struct __attribute__((packed))"):main.index("static inline bool ground_key")]
mpr = without_includes(source("mpr121.c"))
config = without_includes(source("config.c"))
loop = main[main.index("static void core0_loop()"):main.index("void init()")]

harness = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <setjmp.h>
#include "config.h"
#include "diagnostics.h"
#include "mpr121.h"
loop_stats_t loop_stats;
loop_histogram_t loop_histogram;
device_stats_t devices[DEVICE_COUNT];
#define PICO_ERROR_TIMEOUT -2
#define I2C_PORT 0
#define REPORT_ID_JOYSTICK 1
static uint64_t clock_us;
static bool ready[3] = {true, true, true}, accept[3] = {true, true, true};
static unsigned attempts[3];
static uint8_t payload[3][16];
uint64_t time_us_64(void) { return clock_us; }
bool tud_hid_n_ready(unsigned n) { return ready[n]; }
bool tud_hid_n_report(unsigned n, unsigned id, const void *p, unsigned size) {
    assert(id == (n == 0 ? REPORT_ID_JOYSTICK : 0));
    attempts[n]++;
    memcpy(payload[n], p, size);
    return accept[n];
}
static unsigned saves;
void save_request(bool immediate) { (void)immediate; saves++; }
void *save_alloc(size_t size, void *defaults, void (*loaded)(void)) {
    (void)size; (void)loaded; return defaults;
}
// A failed I2C read leaves its destination untouched.
int i2c_write_blocking_until(int port, uint8_t addr, const uint8_t *buf,
                           int num, bool nostop, uint64_t deadline) {
    (void)port; (void)addr; (void)buf; (void)num; (void)nostop; (void)deadline;
    return -1;
}
int i2c_read_blocking_until(int port, uint8_t addr, uint8_t *buf,
                          int num, bool nostop, uint64_t deadline) {
    (void)port; (void)addr; (void)buf; (void)num; (void)nostop; (void)deadline;
    return -1;
}
'''
bus = source("bus.h")
harness += bus[bus.index("static inline bool bus_result"):] + "\n"
harness += config + "\n" + hid + "\n" + mpr
harness += r'''
static jmp_buf finished;
static unsigned frames;
static uint64_t wakeups[3];
void tud_task(void) { clock_us += frames == 1 ? 3500 : 100; }
void cli_run(void) {}
void aime_run(void) {}
void save_loop(void) {}
void cli_fps_count(int core) { (void)core; }
void slider_update(void) {}
void air_update(void) {}
void gen_joy_report(void) {}
void gen_nkro_report(void) {}
uint64_t from_us_since_boot(uint64_t us) { return us; }
void sleep_until(uint64_t deadline) {
    assert(deadline >= clock_us);
    wakeups[frames++] = deadline;
    clock_us = deadline;
    if (frames == 3) longjmp(finished, 1);
}
'''
harness += loop
harness += r'''
int main(void) {
    chu_cfg_t cfg = default_cfg;
    chu_cfg = &cfg;
    cfg.hid.joy = cfg.hid.nkro = 1;
    report_usb_hid(); // initial all-zero state is still submitted
    assert(attempts[0] == 1 && attempts[2] == 1);
    clock_us = 1000;
    report_usb_hid();
    assert(attempts[0] == 1 && attempts[2] == 1);
    hid_joy.buttons = 1;
    hid_nkro.keymap[0] = 2;
    accept[0] = accept[2] = false;
    report_usb_hid();
    assert(sent_hid_joy.buttons == 0 && sent_hid_nkro.keymap[0] == 0);
    assert(payload[0][0] == 1 && payload[2][1] == 2);
    accept[0] = accept[2] = true;
    ready[0] = false;
    report_usb_hid(); // NKRO must progress even while joystick is busy
    assert(attempts[0] == 2 && attempts[2] == 3);
    assert(sent_hid_nkro.keymap[0] == 2);
    ready[0] = true;
    report_usb_hid();
    assert(sent_hid_joy.buttons == 1 && attempts[0] == 3);
    clock_us = 3499;
    report_usb_hid();
    assert(attempts[0] == 3 && attempts[2] == 3);
    clock_us = 3500;
    accept[2] = false;
    report_usb_hid(); // refresh deadline, including failure and immediate retry
    assert(attempts[0] == 4 && attempts[2] == 4);
    accept[2] = true;
    report_usb_hid();
    assert(attempts[0] == 4 && attempts[2] == 5);
    hid_nkro.keymap[0] = 0; // release sends current state immediately
    clock_us++;
    report_usb_hid();
    assert(payload[2][1] == 0 && sent_hid_nkro.keymap[0] == 0);
    cfg.hid.joy = cfg.hid.nkro = 0;
    clock_us = 10000;
    report_usb_hid();
    assert(attempts[0] == 4 && attempts[2] == 6);

    assert(read_reg(0x5a, 0) == 0);
    assert(mpr121_touched(0x5a) == 0);
    uint16_t raw[12];
    memset(raw, 0xff, sizeof(raw));
    mpr121_raw(0x5a, raw, 12);
    for (unsigned i = 0; i < 12; i++) assert(raw[i] == 0);

    for (unsigned ffi = 0; ffi < 4; ffi++)
        for (unsigned sfi = 0; sfi < 4; sfi++)
            for (unsigned esi = 0; esi < 8; esi++) {
                uint8_t packed = (ffi << 6) | (sfi << 4) | esi;
                cfg.sense.filter = packed;
                unsigned before = saves;
                config_loaded();
                assert(cfg.sense.filter == packed && saves == before);
                assert((cfg.sense.filter >> 6) == ffi);
                cfg.sense.filter |= 0x08;
                config_loaded();
                assert(cfg.sense.filter == default_cfg.sense.filter);
                assert(saves == before + 1);
            }
    clock_us = 0;
    if (setjmp(finished) == 0) core0_loop();
    assert(wakeups[0] == 1000 && wakeups[1] == 4500 && wakeups[2] == 5500);
    assert(loop_stats.frames == 3 && loop_stats.overruns == 1);
    assert(loop_stats.max_work == 3500 && loop_stats.max_period == 3500);
    assert(percentile_bucket(loop_histogram.work, 50) == 1);
    assert(percentile_bucket(loop_histogram.work, 95) == 35);
    assert(percentile_bucket(loop_histogram.period, 99) == 35);
    assert(time_bucket(10001) == 100);
    assert(loop_stats.period == 3500 && loop_stats.work == 100);
    puts("PASS: HID retries/payloads/refresh, failed MPR121 reads, 128 filter settings, loop overruns");
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="chu-backport-") as directory:
    test_c = Path(directory) / "regression.c"
    executable = Path(directory) / "regression.exe"
    test_c.write_text(harness, encoding="utf-8")
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "src"), str(test_c), "-o", str(executable)], check=True)
    subprocess.run([str(executable)], check=True)
