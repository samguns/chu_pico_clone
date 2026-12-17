from native_host import run
from slider_vectors import REQUESTS, TIMEOUT_US

vectors = "\n".join("check(%d, (uint8_t[]){%s}, %d);" %
                    (cmd, ",".join(map(str,bytes.fromhex(h))), len(h)//2)
                    for cmd,h in REQUESTS.items())
run(r"""
#include <assert.h>
#include <string.h>
#include <stdio.h>
#include "sega_codec.h"
static void check(uint8_t cmd, uint8_t *expected, unsigned size) {
    uint8_t out[517];
    assert(sega_encode(cmd,NULL,0,out,size-1)==0);
    assert(sega_encode(cmd,NULL,0,out,sizeof out)==size);
    assert(!memcmp(out,expected,size));
}
int main(void) {
""" + vectors + r"""
    uint8_t out[517], data[255];
    for(int value=253;value<=255;value++) {
        memset(data,value,sizeof data);
        size_t n=sega_encode(255,data,255,out,sizeof out);
        assert(n>0 && n<=517);
        assert(!sega_encode(255,data,255,out,n-1));
        for(size_t cut=0;cut<=n;cut++) {
            sega_decoder d={0};
            for(size_t i=0;i<n;i++) {
                assert(sega_feed(&d,out[i],i<cut?0:99000)==(i+1==n));
            }
            assert(d.cmd==255 && d.len==255 && !memcmp(data,d.data,255));
        }
    }
    assert(sega_encode(2,NULL,0,out,sizeof out)==5 && out[4]==0xfe);
    sega_decoder d={0};
    sega_feed(&d,255,0);
    sega_feed(&d,1,TIMEOUT);
    assert(d.timeouts==1);
    uint8_t stream[]={255,253,1,255,16,0,0,255,1,0,0,255,3,0,254};
    int ok=0;
    for(size_t i=0;i<sizeof stream;i++) ok+=sega_feed(&d,stream[i],TIMEOUT);
    assert(ok==2 && d.bad_escape==1 && d.bad_sum==1);
    puts("PASS: codec golden frames, every split, capacity, escape, checksum, timeout");
}
""".replace("TIMEOUT", str(TIMEOUT_US)), "sega_codec")
