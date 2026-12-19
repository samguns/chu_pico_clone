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
#define GPIO_IN 0
#define gpio_get(x) 1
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
#ifndef BOARD_TOUCH_PAD
#include "vl53l0x.h"
#endif
uint64_t ticks;
device_stats_t devices[DEVICE_COUNT];
loop_stats_t loop_stats;
loop_histogram_t loop_histogram;
static chu_cfg_t cfg;
chu_cfg_t *chu_cfg = &cfg;
chu_runtime_t chu_runtime;
static int fault, writes, reads, selected;
#ifdef CHU_NATIVE
static int sample, saves;
static uint32_t electrodes;
static unsigned filtered_reads;
void config_changed(void) { saves++; }
bool native_diagnostics(void) { return false; }
bool native_rx_pending(void) { return true; }
#endif
static uint8_t reg[128];
int i2c_write_blocking_until(i2c_inst_t *p,uint8_t a,const uint8_t *b,int n,bool hold,uint64_t end) {
    assert(end>ticks);
    if(a==0x70) {
        if(fault==4) return -1;
        selected=b[0];
    }
#ifdef BOARD_TOUCH_PAD
    assert(a!=0x29);
#else
    if(a==0x29 && fault!=6) return -1;
#endif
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
#ifdef CHU_NATIVE
    if(sample && a>=0x5a && a<=0x5c) {
        if(reg[a]==0) b[0]=(a==0x5a && sample==590);
        if(reg[a]==0 && sample==599) {
            uint32_t bits=electrodes >> (12*(a-0x5a));
            b[0]=bits;
            if(n==2) b[1]=(bits>>8)&15;
        }
        if(reg[a]==0 && sample==550) {
            b[0]=255;
            if(n==2 && a!=0x5c) b[1]=15;
        }
        if(n==1 && reg[a]>=0x1e && reg[a]<0x2a) b[0]=150;
        if(n==2 && reg[a]>=4 && reg[a]<0x1c) {
            filtered_reads++;
            unsigned value=sample+(a-0x5a)*12+(reg[a]-4)/2;
            b[0]=value; b[1]=value>>8;
        }
        if(n==4) {
            assert(reg[a]>=0x1e && reg[a]<=0x26);
            memset(b,150,n);
        }
        if(n==8) for(int i=0;i<4;i++) {
            unsigned value=sample+(a-0x5a)*12+(reg[a]-4)/2+i;
            b[2*i]=value; b[2*i+1]=value>>8;
        }
    }
#endif
    if(a==0x40) {
        reads++;
        b[0]=32;
        if(fault==7) return n-1;
    }
#ifdef BOARD_TOUCH_PAD
    assert(a!=0x29);
#else
    if(a==0x29) b[0]=reg[a]==RESULT_INTERRUPT_STATUS ? 0 : 0xee;
#endif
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
#ifdef CHU_NATIVE
    char *cal[]={"calibrate"}, *analog[]={"analog"}, *binary[]={"binary"};
    char *gain[]={"gain","10","9"}, *trim[]={"air","0","-15"};
    sample=599;
    for(unsigned i=0;i<32;i++) {
        electrodes=1u<<slider_electrode(i);
        slider_update();
        assert(slider_keys()==(1u<<i));
        slider_update();
        assert(slider_keys()==(1u<<i));
    }
    sample=600;
    tuning_command(1,cal);
    for(int i=0;i<256;i++) slider_update();
    assert(saves==1 && cfg.tuning.calibrated);
    for(unsigned i=0;i<32;i++) assert(slider_filtered(i)==600+slider_electrode(i));
    tuning_command(3,gain);
    tuning_command(3,trim);
    assert(cfg.tuning.trim_mm[0]==-15 && !cfg.tuning.trim_mm[1]);
    cfg.tuning.trim_mm[0]=0;
    tuning_command(1,analog);
    sample=590;
    slider_update();
    assert(slider_strength(10)==0); // Baseline first, no stale strength.
    slider_update();
    assert(slider_strength(10)==81);
    unsigned before_refresh=filtered_reads;
    for(int i=0;i<9;i++) slider_update();
    assert(filtered_reads==before_refresh);
    slider_update();
    assert(filtered_reads==before_refresh+1);
    assert(slider_strength(10)==81);
    assert(slider_strength(11)==0); // Same group, below baseline but not touched.
    sample=589;
    slider_update();
    assert(slider_strength(10)==0);
    memset(cfg.tuning.gain,8,sizeof cfg.tuning.gain);
    sample=550;
    for(int i=0;i<64;i++) slider_update();
    for(int i=0;i<32;i++) assert(slider_strength(i)>0);
    sample=589;
    slider_update();
    for(int i=0;i<32;i++) assert(slider_strength(i)==0);
    sample=0;
    tuning_command(1,cal);
    slider_update();
    assert(saves==3 && cfg.tuning.base[0]==600);
    tuning_command(1,binary);
    assert(slider_strength(10)==128);
#endif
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
#ifndef BOARD_TOUCH_PAD
    fault=6;
    device_begin(&devices[AIR_BASE]);
    vl53l0x_start_continuous(0);
    ticks+=201000;
    assert(readRangeContinuousMillimeters(0)==0 && devices[AIR_BASE].failed);
    assert(!vl53l0x_is_present(-1));
#endif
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
    def run(code, sources, pad=True, native=False):
        (root / "test.c").write_text(code)
        exe = root / "test.exe"
        subprocess.run(["gcc", "-std=c11", "-DBOARD_CHU_PICO",
                        *(["-DCHU_NATIVE"] if native else []),
                        *(["-DBOARD_TOUCH_PAD"] if pad else []),
                        "-I", str(root), "-I", str(src), str(root / "test.c"),
                        *[str(src / name) for name in sources], "-o", str(exe)], check=True)
        result = subprocess.run([str(exe)], check=True, timeout=10, stdout=subprocess.PIPE, text=True)
        if sources and sources[0] == "slider.c":
            expected = 400000 if pad else 620000
            assert f"I2C={expected}Hz frames=2 overruns=1" in result.stdout
            assert "MPR5A online errors=40 recoveries=40" in result.stdout
            assert "1/35/35" in result.stdout
        print("native" if native else "standard", "touch_pad" if pad else "legacy", result.stdout.splitlines()[-1])
    run(r"""
#include "mock.h"
#undef gpio_get
#undef gpio_set_dir
static int pulses, released_after, held, stops;
static bool scl_low, sda_low;
#define gpio_get(pin) ((pin)==I2C_SCL ? !held && !scl_low : !sda_low && pulses>=released_after)
#define gpio_set_dir(pin,out) do { \
    if ((pin)==I2C_SCL) { \
        if(scl_low && !(out) && !sda_low) pulses++; \
        scl_low=(out); \
    } else { \
        if(sda_low && !(out) && !scl_low) stops++; \
        sda_low=(out); \
    } \
} while(0)
#include "bus.h"
uint64_t ticks;
int main(void) {
    bus_release_at_boot();
    assert(!pulses && !stops);
    released_after=4; held=1;
    bus_release_at_boot();
    assert(!pulses && !stops);
    held=0;
    bus_release_at_boot();
    assert(pulses==4 && stops==1 && !sda_low && !scl_low);
    pulses=stops=0; released_after=12;
    bus_release_at_boot();
    assert(pulses==9 && stops==1 && !sda_low && !scl_low);
    puts("PASS: idle, clock stretch, SDA release and bounded bus clear");
}
""", [])
    commands = (src / "commands.c").read_text()
    health = commands[commands.index("static void show_distribution"):commands.index("void commands_init")]
    test = test.replace("int main(void)", health + "int main(void)")
    for pad in (False, True):
        for native in (False, True):
            sources = ["slider.c", "mpr121.c", "air.c"]
            if not pad:
                sources.append("vl53l0x.c")
            run(test, sources, pad, native)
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

    (root / "hardware/dma.h").write_text(r"""
#undef pio0
static struct { uint32_t txf[4]; } fake_pio;
#define pio0 (&fake_pio)
#define pio_sm_put_blocking(p,s,w) assert(0)
typedef int dma_channel_config;
#define dma_claim_unused_channel(x) 0
#define dma_channel_get_default_config(x) 0
#define channel_config_set_transfer_data_size(...) ((void)0)
#define channel_config_set_read_increment(...) ((void)0)
#define channel_config_set_write_increment(...) ((void)0)
#define channel_config_set_dreq(...) ((void)0)
#define dma_channel_configure(...) ((void)0)
extern bool busy;
#define dma_channel_is_busy(x) busy
void dma_channel_transfer_from_buffer_now(int, const uint32_t*, unsigned);
""")
    run(r"""
#include "mock.h"
#include "rgb.h"
uint64_t ticks=5000;
bool busy;
unsigned transfers;
void pio_sm_put_blocking(int p,int sm,uint32_t word) {assert(0);}
void dma_channel_transfer_from_buffer_now(int ch,const uint32_t *data,unsigned n) {
    assert(n==31 && !busy);
    for(unsigned i=0;i<n;i++) assert(data[i]==(31-i)*256);
    transfers++;
}
int main(void) {
    rgb_init();
    uint32_t pixels[31];
    for(unsigned i=0;i<31;i++) pixels[i]=i+1;
    rgb_set_colors(pixels,0,31);
    rgb_update(); assert(transfers==1);
    busy=true; ticks+=5000; rgb_update(); assert(transfers==1);
    busy=false; ticks+=5000; rgb_update(); assert(transfers==2);
    puts("PASS: DMA order, busy skip and resume");
}
""", ["rgb.c"], native=True)
