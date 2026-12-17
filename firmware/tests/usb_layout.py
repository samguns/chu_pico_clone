"""Check actual descriptors using the same TinyUSB header macros as firmware."""
import os
from pathlib import Path
import subprocess
import tempfile

fw = Path(__file__).resolve().parents[1]
sdk = Path(os.environ.get("PICO_SDK_PATH", Path.home()/".pico-sdk/sdk/2.1.0"))
if not (sdk/"lib/tinyusb/src/tusb.h").exists():
    cache = fw/"build/phase2/CMakeCache.txt"
    if not cache.exists():
        cache = fw/"build/CMakeCache.txt"
    sdk = Path(next(x.split("=", 1)[1] for x in cache.read_text().splitlines()
                    if x.startswith("PICO_SDK_PATH:PATH=")))

probe = r"""
#include <stdio.h>
#include "usb_descriptors.c"
static void dump(const uint8_t *b, size_t len) {
    for(size_t i=0;i<len;i++) printf("%02x", b[i]);
    puts("");
}
int main(void) {
    dump(desc_configuration_joy,sizeof desc_configuration_joy);
    dump(desc_hid_report_joy,sizeof desc_hid_report_joy);
    dump(desc_hid_report_led,sizeof desc_hid_report_led);
    dump(desc_hid_report_nkro,sizeof desc_hid_report_nkro);
    for(int i=0;i<=120;i++) {
        const uint8_t *s=(const uint8_t*)tud_descriptor_string_cb(i,0x409);
        dump(s,s[0]);
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/"probe.c"
    path.write_text(probe)
    def inspect(native):
        exe = path.with_suffix(".exe")
        subprocess.run(["gcc", "-std=c11", "-DCFG_TUSB_MCU=OPT_MCU_RP2040",
                        *(["-DCHU_NATIVE"] if native else []),
                        "-I", str(fw/"src"), "-I", str(sdk/"lib/tinyusb/src"),
                        str(path), "-o", str(exe)], check=True)
        return [bytes.fromhex(s) for s in subprocess.check_output([str(exe)], text=True).splitlines()]
    old, new = inspect(False), inspect(True)
    assert old[1:124] == new[1:124]
    assert old[0][4] == 7 and new[0][4] == 9
    assert old[0][9:] == new[0][9:len(old[0])]
    assert new[124][2:].decode("utf-16le") == "Chu Pico Slider"
    for desc in (old[0],new[0]):
        assert int.from_bytes(desc[2:4],"little")==len(desc)
        offsets, interfaces, iads, eps = 0, [], [], []
        while offsets<len(desc):
            n,kind = desc[offsets:offsets+2]
            assert n>=2 and offsets+n<=len(desc)
            block=desc[offsets:offsets+n]
            if kind==4: interfaces.append(block[2])
            if kind==11: iads.append(tuple(block[2:4]))
            if kind==5:
                eps.append(block[2])
                assert 0<int.from_bytes(block[4:6],"little")<=64
            offsets+=n
        assert interfaces==list(range(desc[4]))
        assert iads==[(i,2) for i in range(3,desc[4],2)]
        assert len(set(eps))==len(eps)
    assert eps[-3:]==[0x89,0x0a,0x8a]
    print("PASS: USB interfaces, endpoints, IAD, HID reports and string indices")
