"""Execute production save and reload against a one-sector flash model."""
from native_host import run

run(r"""
#include <stdint.h>
#include <stddef.h>
#include <assert.h>
#include <string.h>
#define CHU_NATIVE
#define FLASH_PAGE_SIZE 256
#define FLASH_SECTOR_SIZE 4096
#define PICO_FLASH_SIZE_BYTES 4096
static uint8_t sector[4096];
#define XIP_BASE sector
typedef int mutex_t;
typedef struct { uint8_t id[8]; } pico_unique_board_id_t;
static int locked, allow;
static uint64_t ticks;
#define time_us_64() ticks
#define sleep_ms(ms) (ticks+=1000*(ms))
#define mutex_enter_timeout_us(m,t) allow
#define mutex_exit(m) ((void)0)
#define multicore_lockout_start_blocking() assert(!locked++)
#define multicore_lockout_end_blocking() assert(locked--==1)
#define save_and_disable_interrupts() 0
#define restore_interrupts(n) ((void)(n))
#define pico_get_unique_board_id(p) ((void)0)
#define flash_range_erase(o,n) memset(sector+(o),255,n)
static void flash_range_program(unsigned o, uint8_t *p, unsigned n) {
    assert(locked && o+n<=sizeof sector && n==256);
    memcpy(sector+o,p,n);
}
#include "../save.c"
#include "../config.c"
int main(void) {
    mutex_t m=0;
    config_init();
    page_t old={.magic=0xca34cafe};
    memcpy(old.data,&default_cfg,offsetof(chu_cfg_t,tuning));
    ((chu_cfg_t*)old.data)->sense.keys[10]=7;
    memset(sector,255,sizeof sector);
    memcpy(sector,&old,sizeof old);
    save_init(old.magic,&m);
    assert(chu_cfg->sense.keys[10]==7 && chu_cfg->tuning.gain[31]==8);
    for(int i=0;i<32;i++) {
        chu_cfg->tuning.gain[i]=i+1;
        chu_cfg->tuning.base[i]=600+i;
        chu_cfg->tuning.noise[i]=3;
    }
    chu_cfg->tuning.calibrated=1;
    chu_cfg->tuning.trim_mm[4]=-7;
    config_changed();
    ticks+=5000001; save_loop();
    assert(data_page==0 && requesting_save);
    allow=1;
    ticks+=5000001; save_loop();
    assert(data_page==1 && !locked);
    memset(&new_data,0,sizeof new_data);
    data_page=-1;
    save_init(old.magic,&m);
    assert(chu_cfg->tuning.calibrated && chu_cfg->tuning.trim_mm[4]==-7);
    for(int i=0;i<32;i++) assert(chu_cfg->tuning.gain[i]==i+1 && chu_cfg->tuning.base[i]==600+i);
    chu_cfg->tuning.gain[31]=0;
    config_loaded();
    assert(!chu_cfg->tuning.calibrated && chu_cfg->sense.keys[10]==7);
    puts("PASS: legacy migration, save retry, flash reload and invalid tuning fallback");
}
""", headers=("pico/bootrom.h", "pico/stdio.h", "pico/multicore.h",
              "pico/unique_id.h", "hardware/flash.h"))
