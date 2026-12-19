from native_host import run

run(r"""
#include <assert.h>
#include <stdio.h>
#include "sega_slider.h"
int main(void) {
    sega_session s={0};
    uint8_t data[94]={0}, wire[517], touch[32]={0};
    const uint8_t *p;
    for(int j=0;j<93;j++) {
        data[1+j]=255;
        int levels[]={0,1,63,64,255};
        for(int k=0;k<5;k++) {
            data[0]=levels[k];
            size_t n=sega_encode(2,data,94,wire,517);
            for(size_t i=0;i<n;i++) sega_receive(&s,wire[i],100,touch);
            assert(!sega_peek(&s,&p));
            for(int a=0;a<93;a++)
                assert(s.lamps.brg[a]==(a==j ? 255*(k>=2?63:levels[k])/63 : 0));
        }
        data[1+j]=0;
    }
    for(int level=0;level<256;level++) {
        data[0]=level;
        for(int base=0;base<256;base+=93) {
            for(int i=0;i<93;i++) data[1+i]=(base+i)&255;
            size_t len=sega_encode(2,data,94,wire,517);
            for(size_t i=0;i<len;i++) sega_receive(&s,wire[i],100,touch);
            for(int i=0;i<93;i++)
                assert(s.lamps.brg[i]==data[1+i]*(level>63?63:level)/63);
        }
    }
    for(int i=0;i<94;i++) data[i]=0;
    s.next=12000;
    size_t n=sega_encode(5,data,94,wire,517);
    for(size_t i=0;i<n;i++) sega_receive(&s,wire[i],12000,touch);
    sega_tick(&s,12000,touch);
    assert(sega_peek(&s,&p)==36 && p[1]==1);
    sega_sent(&s,36);
    assert(!sega_peek(&s,&p));
    for(int i=0;i<93;i++) assert(!s.lamps.brg[i]);
    assert(sega_source(HYBRID,s.lamps.until,2000000,1011999)==SERIAL_LED);
    assert(sega_source(HYBRID,s.lamps.until,2000000,1012000)==HID_LED);
    assert(sega_source(NATIVE,0,2000000,100)==LOCAL_LED);
    assert(sega_source(REDBOARD,2000000,0,100)==LOCAL_LED);
    assert(!sega_ground_hid(NATIVE) && sega_ground_hid(REDBOARD) && sega_ground_hid(HYBRID));
    puts("PASS: 31 BRG pixels, brightness, ping-pong, mode priority and expiration");
}
""", "sega_codec", "sega_slider")
