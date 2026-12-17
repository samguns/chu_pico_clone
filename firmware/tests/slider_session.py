from native_host import run
from slider_vectors import INFO, REQUESTS

vectors = "\n".join("send_wire((uint8_t[]){%s}, %d);" %
                    (",".join(map(str, bytes.fromhex(REQUESTS[c]))), len(REQUESTS[c])//2)
                    for c in (16, 240, 1, 3, 3))
run(r"""
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "sega_slider.h"
static sega_session s;
static uint64_t now;
static uint8_t touch[32];
static void send_wire(const uint8_t *b, size_t n) {
    for(size_t i=0;i<n;i++) assert(sega_receive(&s,b[i],now,touch));
}
static void send(uint8_t cmd) {
    uint8_t buf[10];
    send_wire(buf,sega_encode(cmd,NULL,0,buf,10));
}
static sega_decoder pop(int cmd,int len) {
    sega_decoder d={0};
    const uint8_t *p;
    size_t n=sega_peek(&s,&p);
    assert(n);
    for(size_t i=0;i<n;i++) assert(sega_feed(&d,p[i],now)==(i+1==n));
    assert(d.cmd==cmd && d.len==len);
    sega_sent(&s,n);
    return d;
}
int main(void) {
    const uint8_t *p;
""" + vectors + r"""
    pop(16,0);
    sega_decoder info=pop(240,18);
    assert(!memcmp(info.data,(uint8_t[]){INFO_DATA},18));
    pop(1,32);
    for(int i=1;i<=60000;i++) {
        now=i*1000ULL;
        sega_tick(&s,now,touch);
        if(i%12==0) pop(1,32);
        else assert(!sega_peek(&s,&p));
    }
    for(int k=0;k<32;k++) {
        memset(touch,0,32);
        touch[k]=1;
        send(1);
        sega_decoder v=pop(1,32);
        for(int j=0;j<32;j++) assert(v.data[j]==(j==(k^30)?128:0));
    }
    now+=60000;
    sega_tick(&s,now,touch);
    pop(1,32);
    assert(!sega_peek(&s,&p));
    for(int j=0;j<2000;j++) sega_tick(&s,now+=1000,touch);
    assert(s.merged>100);
    assert(sega_peek(&s,&p)==36);
    sega_sent(&s,5);
    send(4);
    assert(sega_peek(&s,&p)==31);
    sega_sent(&s,31);
    pop(4,0);
    send(4); pop(4,0);
    sega_tick(&s,now+=12000,touch);
    assert(!sega_peek(&s,&p));
    for(int i=0;i<4;i++) send(1);
    assert(!sega_receive(&s,255,now,touch));
    for(int i=0;i<4;i++) pop(1,32);
    send(3); send(1); sega_receive(&s,255,now,touch);
    sega_disconnect(&s);
    sega_tick(&s,now+=12000,touch);
    assert(!sega_peek(&s,&p) && !s.rx.pos && !s.next);
    puts("PASS: 5000 reports, 32 keys, queue pressure, partial writes, stop, disconnect");
}
""".replace("INFO_DATA", ",".join(map(str, INFO))), "sega_codec", "sega_slider")
