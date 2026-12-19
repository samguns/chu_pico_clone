"""Exercise native calibration boundaries and experimental diagnostics."""
from native_host import run

run(r"""
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "../tuning.h"
#include "sega_slider.h"

static sega_session s;
static uint8_t touch[32];
static void send(unsigned cmd, const uint8_t *data, unsigned len) {
    uint8_t wire[200];
    size_t n=sega_encode(cmd,data,len,wire,sizeof wire);
    assert(n);
    for(unsigned i=0;i<n;i++) assert(sega_receive(&s,wire[i],100,touch));
}
static sega_decoder pop(unsigned cmd, unsigned len) {
    const uint8_t *data;
    size_t n=sega_peek(&s,&data);
    sega_decoder d={0};
    assert(n);
    for(unsigned i=0;i<n;i++) assert(sega_feed(&d,data[i],100)==(i==n-1));
    assert(d.cmd==cmd && d.len==len);
    sega_sent(&s,n);
    return d;
}
int main(void) {
    noise_window w={0};
    assert(noise_add(&w,600) && noise_add(&w,601) && !noise_add(&w,300));
    assert(!noise_add(&w,0) && !noise_add(&w,1024));
    assert(!intensity(600,598,2,8) && !intensity(600,0,2,8));
    assert(intensity(600,597,2,8)==8 && intensity(600,400,2,8)==255);
    for(int i=0;i<6;i++) {
        assert(air_layer(800+200*i,0,800,200)==(1<<i));
        assert(air_layer(999+200*i,0,800,200)==(1<<i));
    }
    assert(!air_layer(799,0,800,200) && !air_layer(2000,0,800,200));
    assert(!air_layer(0,100,800,200) && !air_layer(40950,0,800,200));
    assert((air_layer(790,1,800,200)|air_layer(1810,-1,800,200))==33);
    send(6,NULL,0); assert(s.unknown==1 && !s.count);
    s.diagnostics=s.strengths=true;
    for(unsigned i=0;i<32;i++) {s.raw[i]=510+i;touch[i]=i*8;}
    send(1,NULL,0); sega_decoder v=pop(1,32);
    for(unsigned i=0;i<32;i++) assert(v.data[i]==touch[i^30]);
    send(6,NULL,0); v=pop(6,64);
    for(unsigned i=0;i<32;i++) assert((v.data[2*i]+256*v.data[2*i+1])==s.raw[i^30]);
    send(9,(uint8_t[]){254,1},2); send(10,(uint8_t[]){1},1);
    send(11,NULL,0); assert(pop(11,32).data[0]==15);
    uint8_t lights[94]={63,88};
    send(8,lights,94); pop(6,64); assert(s.lamps.brg[0]==88);
    send(13,lights,94); pop(11,32);
    send(7,NULL,0); sega_tick(&s,12100,touch); pop(6,64);
    send(12,NULL,0); sega_tick(&s,24100,touch); pop(11,32);
    send(224,NULL,0); assert(pop(224,1).data[0]==1);
    send(10,(uint8_t[]){16},1); assert(s.shift==1);
    send(238,NULL,0); assert(pop(238,1).data[0]==1);
    send(16,NULL,0); pop(16,0); assert(!s.next && !s.shift && !s.offset);
    puts("PASS: intensity, six AIR layers, diagnostic commands and resets");
}
""", "sega_codec", "sega_slider")
