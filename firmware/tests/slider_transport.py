"""Drive the production CDC adapter with simulated TinyUSB and a short-write sink."""
from native_host import fw, run
from slider_vectors import INVALID, LIGHTS

headers = ["pico/stdlib.h", "pico/critical_section.h", "tusb.h", "usb_descriptors.h",
           "slider.h", "rgb.h"]
main = (fw / "src/main.c").read_text()
ground = main[main.index("static inline bool ground_key"):main.index("const uint8_t keycode_table")]
bad = b"".join(bytes.fromhex(raw) for raw in INVALID)
run(r"""
#include <assert.h>
#include <string.h>
#include "sega_transport.h"
typedef int critical_section_t;
#define critical_section_init(p) (*(p)=0)
#define critical_section_enter_blocking(p) assert(!(*(p))++)
#define critical_section_exit(p) assert((*(p))--==1)
enum {SLIDER_CDC=2};
static uint64_t ticks=100;
static bool dtr=true;
static uint8_t rx[1024],tx[1024],led[93];
static unsigned pos,end,used,space=64;
static uint64_t time_us_64(void) {return ticks;}
static bool tud_mounted(void) {return true;}
static bool tud_cdc_n_connected(int i) {assert(i==2);return dtr;}
static void tud_cdc_n_read_flush(int i) {assert(i==2);pos=end=0;}
static void tud_cdc_n_write_clear(int i) {assert(i==2);used=0;}
static void tud_cdc_n_write_flush(int i) {assert(i==2);}
static unsigned tud_cdc_n_write_available(int i) {assert(i==2);return space;}
static unsigned tud_cdc_n_available(int i) {assert(i==2);return end-pos;}
static unsigned tud_cdc_n_read(int i,uint8_t *p,unsigned n) {
    assert(i==2 && n==1 && pos<end); *p=rx[pos++];return 1;
}
static unsigned tud_cdc_n_write(int i,const uint8_t *p,unsigned n) {
    assert(i==2 && n<=space && n<=64);
    if(n>7)n=7;
    memcpy(tx+used,p,n);used+=n;return n;
}
static bool slider_touched(unsigned k) {return k==30;}
static void rgb_set_brg(unsigned first,uint8_t *b,unsigned n) {
    assert(first==0 && n==31); memcpy(led,b,93);
}
#include "sega_transport.c"
#define CHU_NATIVE
static struct {uint32_t axis; uint16_t buttons;} hid_joy;
static unsigned air_bitmap(void) {return 0x3f;}
GROUND_CODE
static void request(int cmd,const uint8_t *b,unsigned n) {
    end+=sega_encode(cmd,b,n,rx+end,sizeof rx-end);
}
int main(void) {
    native_init();
    request(1,NULL,0);native_task();assert(!used && !native_render(ticks));
    char *args[]={"mode","hybrid"};
    native_command(2,args);
    uint8_t bad[]={BAD_BYTES};
    memcpy(rx,bad,sizeof bad);end=sizeof bad;
    native_task();
    assert(!used && !session.next && !session.lamps.until);
    assert(session.rx.bad_sum && session.rx.bad_escape && session.bad_length && session.unknown);
    uint8_t pixels[]={LIGHT_BYTES}, hid[93]={17};
    native_hid_lights(0,hid,16);
    assert(!native_render(ticks));
    native_hid_lights(16,hid+48,15);
    assert(native_render(ticks) && led[0]==17);
    request(5,pixels,94);
    unsigned start=pos;
    native_task();assert(pos-start==64 && !used);
    for(int i=0;i<10;i++) native_task();
    assert(used==36 && tx[3]==128);
    assert(native_render(ticks) && !memcmp(led,pixels+1,93));
    ticks+=500000;
    native_hid_lights(0,hid,31);
    ticks+=500000;
    assert(native_render(ticks) && led[0]==17);
    space=0;
    for(int i=0;i<5;i++) request(1,NULL,0);
    native_task();assert(session.count==4 && end-pos==4 && session.pressure);
    space=64;
    for(int i=0;i<40;i++) native_task();
    assert(used==6*36 && session.count==0);
    request(3,NULL,0);native_task();assert(session.next);
    dtr=false;tud_cdc_line_state_cb(2,false,false);
    assert(!session.next && !used && !session.rx.pos);
    args[1]="native";native_command(2,args);
    assert(!native_hid_ground() && !native_render(ticks));
    gen_joy_report();
    assert(hid_joy.axis==0x80808080 && hid_joy.buttons==0x3f);
    args[1]="redboard";native_command(2,args);
    assert(native_hid_ground());
    gen_joy_report();
    assert(hid_joy.axis==0x80808081 && hid_joy.buttons==0x3f);
    puts("PASS: transport, DTR, split HID, 64-byte RX budget, backpressure and short writes");
}
""".replace("GROUND_CODE",ground).replace("BAD_BYTES", ",".join(map(str,bad))).replace("LIGHT_BYTES", ",".join(map(str,LIGHTS))),
    "sega_codec", "sega_slider", headers=headers)
