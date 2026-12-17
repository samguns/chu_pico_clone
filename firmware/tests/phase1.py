"""Compile production drivers with a simulated Pico SDK. No USB device required."""
from pathlib import Path
import subprocess
import tempfile

src = Path(__file__).resolve().parents[1] / "src"
sdk = r'''
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <string.h>
#include <stdio.h>
typedef int i2c_inst_t;
typedef unsigned uint;
#define i2c0 ((i2c_inst_t*)0)
#define PICO_ERROR_TIMEOUT -2
#define GPIO_FUNC_I2C 1
#define GPIO_OUT 1
#define static_assert _Static_assert
#define count_of(x) (sizeof(x)/sizeof((x)[0]))
#define gpio_init(x) ((void)0)
#define gpio_set_function(x,y) ((void)0)
#define gpio_set_dir(x,y) ((void)0)
#define gpio_put(x,y) ((void)0)
#define gpio_pull_up(x) ((void)0)
#define adc_init() ((void)0)
#define adc_gpio_init(x) ((void)0)
#define adc_select_input(x) ((void)0)
#define adc_read() 0
#define i2c_init(p,hz) (hz)
extern uint64_t ticks;
#define time_us_64() ticks
#define sleep_us(n) (ticks+=(n))
#define sleep_ms(n) (ticks+=(n)*1000)
int i2c_write_blocking_until(i2c_inst_t*,uint8_t,const uint8_t*,int,bool,uint64_t);
int i2c_read_blocking_until(i2c_inst_t*,uint8_t,uint8_t*,int,bool,uint64_t);
'''
test = r'''
#include "mock.h"
#include "diagnostics.h"
#include "config.h"
#include "slider.h"
#include "air.h"
#include "i2c_hub.h"
#include "vl53l0x.h"
uint64_t ticks;
device_stats_t devices[DEVICE_COUNT];
loop_stats_t loop_stats;
loop_histogram_t loop_histogram;
static chu_cfg_t cfg;
chu_cfg_t *chu_cfg = &cfg;
chu_runtime_t chu_runtime;
static int fault, writes, reads, selected;
static uint8_t reg[128];
int i2c_write_blocking_until(i2c_inst_t *p,uint8_t a,const uint8_t *b,int n,bool hold,uint64_t end) {
    assert(end>ticks);
    if(a==0x70) {
        if(fault==4) return -1;
        selected=b[0];
    }
    if(a==0x29 && fault!=6) return -1;
    if(a==0x40 && selected!=1 && fault!=8) return -1;
    if(a==0x5a) {
        writes++;
        if(fault==1) return -1;
        if(fault==2) return 0;
    }
    reg[a]=b[0];
    return n;
}
int i2c_read_blocking_until(i2c_inst_t *p,uint8_t a,uint8_t *b,int n,bool hold,uint64_t end) {
    assert(end>ticks);
    memset(b,0,n);
    b[0]=reg[a]==0x5e ? 0x8c : 1;
    if(a==0x40) {
        reads++;
        b[0]=32;
        if(fault==7) return n-1;
    }
    if(a==0x29) {
        if(reg[a]==RESULT_INTERRUPT_STATUS) b[0]=0;
        else b[0]=0xee;
    }
    if(a==0x5a && fault==3) return n-1;
    if(a==0x5a && fault==5) return PICO_ERROR_TIMEOUT;
    return n;
}
int main(void) {
    cfg.tof.offset=80; cfg.tof.pitch=20;
    slider_init(); air_init();
    assert(loop_stats.bus_hz==(MAIN_CHAIN_ONLY ? 400000 : 620000));
    slider_update(); air_update();
    assert(slider_touched(10) && air_bitmap());
    for(int f=1;f<=5;f++) for(int i=0;i<10;i++) {
        fault=f;
        int before=reads;
        slider_update(); air_update();
        assert(slider_touched(22));
        if(f==4) {
            assert(!air_bitmap() && reads==before);
        } else {
            assert(!slider_touched(10));
            int w=writes;
            for(int j=0;j<20;j++) slider_update();
            assert(writes==w);
        }
        fault=0; ticks+=251000;
        for(int j=0;j<100;j++) {slider_update(); air_update(); ticks+=1000;}
        assert(slider_touched(10) && air_bitmap());
    }
    device_stats_t d=devices[0];
    assert(d.errors==40 && d.recoveries==40);
    assert(d.nack==10 && d.short_io==20 && d.timeouts==10);
    assert(devices[AIR_BASE].recoveries==10);
    fault=7;
    for(int j=0;j<3;j++) air_update();
    assert(!air_bitmap() && devices[AIR_BASE].short_io==1);
    fault=0;
    ticks+=251000;
    for(int j=0;j<5;j++) air_update();
    assert(air_bitmap());
    fault=8;
    ticks+=251000;
    for(int j=0;j<10;j++) air_update();
    memset(loop_stats.air_reads,0,sizeof loop_stats.air_reads);
    int last_frame[5]={0};
    for(int j=1;j<=1000;j++) {
        int before=reads;
        uint32_t prior[5];
        memcpy(prior,loop_stats.air_reads,sizeof prior);
        air_update();
        assert(reads-before==TOF_READS_PER_FRAME);
        for(int k=0;k<5;k++) {
            unsigned total=loop_stats.air_reads[k];
            assert(total>=j*TOF_READS_PER_FRAME/5);
            assert(total<=(j*TOF_READS_PER_FRAME+4)/5);
            if(total!=prior[k]) {
                int gap=j-last_frame[k];
                if(last_frame[k]) assert(MAIN_CHAIN_ONLY ? (gap==2 || gap==3) : gap==1);
                last_frame[k]=j;
            }
        }
        ticks+=1000;
    }
    fault=4; air_update();
    assert(!air_bitmap());
    fault=6;
    device_begin(&devices[AIR_BASE]);
    vl53l0x_start_continuous(0);
    ticks+=201000;
    assert(readRangeContinuousMillimeters(0)==0 && devices[AIR_BASE].failed);
    assert(!vl53l0x_is_present(-1));
    loop_record(0,100,1000);
    loop_record(1000,4500,2000);
    handle_health(0,NULL);
    char *args[]={"reset"};
    handle_health(1,args);
    assert(loop_stats.frames==0 && loop_stats.bus_hz==(MAIN_CHAIN_ONLY ? 400000 : 620000));
    assert(devices[0].errors==40 && loop_histogram.work[1]==0);
    puts("PASS: MPR failures, partial transfers, mux isolation, AIR release and recovery");
}
'''
with tempfile.TemporaryDirectory() as temp:
    root = Path(temp)
    (root / "hardware").mkdir()
    (root / "mock.h").write_text(sdk)
    for header in ("gpio", "adc", "i2c", "timer", "pio"):
        (root / "hardware" / (header + ".h")).write_text('#include "mock.h"\n')
    def run(code, sources, pad=True):
        (root / "test.c").write_text(code)
        exe = root / "test.exe"
        subprocess.run(["gcc", "-std=c11", "-DBOARD_CHU_PICO",
                        *(["-DBOARD_TOUCH_PAD"] if pad else []),
                        "-I", str(root), "-I", str(src), str(root / "test.c"),
                        *[str(src / name) for name in sources], "-o", str(exe)], check=True)
        result = subprocess.run([str(exe)], check=True, timeout=10, stdout=subprocess.PIPE, text=True)
        if sources[0] == "slider.c":
            expected = 400000 if pad else 620000
            assert f"I2C={expected}Hz frames=2 overruns=1" in result.stdout
            assert "MPR5A online errors=40 recoveries=40" in result.stdout
            assert "1/35/35" in result.stdout
        print("touch_pad" if pad else "legacy", result.stdout.splitlines()[-1])
    commands = (src / "commands.c").read_text()
    health = commands[commands.index("static void show_distribution"):commands.index("void commands_init")]
    test = test.replace("int main(void)", health + "int main(void)")
    for pad in (False, True):
        run(test, ["slider.c", "mpr121.c", "air.c", "vl53l0x.c"], pad)
    (root / "ws2812.pio.h").write_text("""
#define pio0 0
#define pio_add_program(p,x) 0
#define ws2812_program_init(...) ((void)0)
void pio_sm_put_blocking(int,int,uint32_t);
""")
    main = (src / "main.c").read_text()
    ids = (src / "usb_descriptors.h").read_text()
    lights = r"""
#include "mock.h"
#include "rgb.h"
#include "lzfx.h"
#include "board_defs.h"
typedef int hid_report_type_t;
#define HID_REPORT_TYPE_OUTPUT 2
#define HID_REPORT_TYPE_FEATURE 3
uint64_t ticks=5000;
static chu_cfg_t cfg;
chu_cfg_t *chu_cfg=&cfg;
void config_changed(void) {}
int air_tof_num(void) {return 0;}
int air_tof_value(int i) {return 0;}
bool slider_touched(int i) {return i==0;}
int aime_led_color(void) {return 0;}
static uint32_t pixels[2][64];
static int counts[2];
void pio_sm_put_blocking(int p,int sm,uint32_t word) {
    assert(sm<2 && counts[sm]<64);
    pixels[sm][counts[sm]++]=word>>8;
}
""" + ids[ids.index("enum {"):ids.index("};")+2] + main[
        main.index("static uint64_t last_hid_time"):main.index("const int aime_intf")
    ] + main[main.index("void tud_hid_set_report_cb"):] + r"""
static void refresh(void) {
    counts[0]=counts[1]=0;
    run_lights();
    rgb_update();
    assert(counts[0]==(MAIN_CHAIN_ONLY ? 31 : 53));
    assert(counts[1]==(MAIN_CHAIN_ONLY ? 0 : 6));
}
int main(void) {
    cfg.style.level=255;
    uint8_t data[111]={0};
    for(int i=0;i<37;i++) data[i*3]=i+1;
    tud_hid_set_report_cb(1,4,2,data,48);
    tud_hid_set_report_cb(1,5,2,data+48,45);
    tud_hid_set_report_cb(1,6,2,data+93,18);
    refresh();
    for(int i=0;i<31;i++) assert(pixels[0][i]==31-i);
    if(!MAIN_CHAIN_ONLY) {
        for(int i=0;i<16;i++) assert(pixels[0][31+i]==(i<6?32+i:0));
        for(int i=0;i<6;i++) assert(pixels[0][47+i]==32+i && pixels[1][i]==32+i);
    }
    for(int i=0;i<3;i++) {
        ticks+=5000;
        uint8_t compressed[]={7,2,0,0,0,224,81,2};
        compressed[2+i]=255;
        tud_hid_set_report_cb(1,11,3,compressed,sizeof compressed);
        refresh();
        for(int j=0;j<31;j++) assert(pixels[0][j]==(255u<<(8*i)));
    }
    ticks+=5000;
    memset(data,0,sizeof data);
    tud_hid_set_report_cb(1,4,2,data,48);
    tud_hid_set_report_cb(1,5,2,data+48,45);
    refresh();
    for(int i=0;i<31;i++) assert(!pixels[0][i]);
    ticks+=1000000;
    refresh();
    assert(pixels[0][0]==(80u<<8) && pixels[0][30]==0);
    puts("PASS: LED sequence, split HID, compressed BRG, black and local fallback");
}
"""
    for pad in (False, True):
        run(lights, ["rgb.c", "lzfx.c"], pad)
