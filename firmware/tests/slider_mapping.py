"""Host test against the K nets in Pico-chunithm PCB electrode order."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / "src"
slider = (src / "slider.c").read_text(encoding="utf-8")
commands = (src / "commands.c").read_text(encoding="utf-8")


def section(source, start, end):
    return source[source.index(start):source.index(end, source.index(start))]


test = r"""
#include <assert.h>
#include <ctype.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "slider.h"
#include "diagnostics.h"
#include "config.h"
static chu_cfg_t cfg;
chu_cfg_t *chu_cfg = &cfg;
static uint16_t inputs[3];
static uint16_t sample_sensor(int m) { return inputs[m]; }
static int cli_extract_non_neg_int(const char *s, int len) { (void)len; return atoi(s); }
""" + section(
    slider, "static uint16_t touch[", "static void configure_sensor"
) + section(slider, "void slider_update()", "const uint16_t *slider_raw") + section(
    slider, "bool slider_touched", "void slider_update_config"
) + section(commands, "static int8_t *extract_key", "static void sense_do_op") + r"""
int main(void) {
    const unsigned nets[] = {11,12,9,10,7,8,6,5,4,3,2,1,
                             23,24,21,22,19,20,18,17,16,15,14,13,
                             31,32,29,30,27,28,26,25};
    for (unsigned e = 0; e < 32; ++e) {
        unsigned k = nets[e] - 1;
        char label[8];
        sprintf(label, "%u%c", k / 2 + 1, 'A' + k % 2);
        assert(extract_key(label) == &cfg.sense.keys[e]);
        slider_reset_stat();
        inputs[e / 12] = 1u << (e % 12);
        slider_update();
        slider_update();
        for (unsigned i = 0; i < 32; ++i) {
            assert(slider_touched(i) == (i == k));
            assert(slider_count(i) == (i == k));
        }
        inputs[e / 12] = 0;
        slider_update();
        assert(!slider_touched(k) && slider_count(k) == 1);
    }
    assert(!slider_touched(32) && !slider_count(32));
    puts("PASS: 32 PCB nets, sensitivity targets, touch, hold, release and counts");
}
"""

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "mapping.c"
    path.write_text(test, encoding="utf-8")
    exe = path.with_suffix(".exe")
    subprocess.run(["gcc", "-std=c11", "-Wall", "-Werror", "-I", str(src),
                    str(path), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
