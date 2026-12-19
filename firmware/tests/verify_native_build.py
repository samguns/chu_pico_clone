"""Check UF2 and ELF pairs against Phase 1. Pass phase345 for current builds."""
import hashlib
import struct
import sys
import subprocess
from pathlib import Path

root = Path(__file__).resolve().parents[2]
base = root / "firmware/build"
stage = base / (sys.argv[1] if len(sys.argv) > 1 else "phase2")
cache = (stage/"CMakeCache.txt").read_text().splitlines()
nm = next(line.split("=",1)[1] for line in cache if line.startswith("CMAKE_NM:FILEPATH="))


def inspect(path, *, sharp_only=False):
    symbols = {}
    lines = subprocess.check_output([nm, "-S", str(path.with_suffix(".elf"))], text=True)
    for line in lines.splitlines():
        fields = line.split()
        if len(fields)==4:
            symbols[fields[3]] = int(fields[0],16), int(fields[1],16)
    if sharp_only:
        assert not any("vl53l0x" in name.lower() or name == "readRangeContinuousMillimeters"
                       for name in symbols), path
        print(path.name, "PASS: no VL53L0X driver symbols")
    image = path.with_suffix(".uf2").read_bytes()
    assert image and len(image)%512==0
    flash = bytearray()
    for offset in range(0,len(image),512):
        a,b,flags,addr,size,index,total,family = struct.unpack_from("<8I",image,offset)
        assert (a,b,family)==(0x0a324655,0x9e5d5157,0xe48bff56)
        assert flags & 0x2000 and addr==0x10000000+len(flash)
        assert 0<size<=476 and index==offset//512 and total==len(image)//512
        assert struct.unpack_from("<I",image,offset+508)[0]==0x0ab16f30
        flash.extend(image[offset+32:offset+32+size])

    # For copy_to_ram the symbol's run address differs from the physical
    # flash address. Translate through the ELF32 PT_LOAD segment, then read
    # the bytes from the actual UF2 just as for XIP images.
    elf = path.with_suffix(".elf").read_bytes()
    assert elf[:6] == b"\x7fELF\x01\x01"
    phoff, = struct.unpack_from("<I", elf, 28)
    stride, count = struct.unpack_from("<HH", elf, 42)
    segments = []
    for i in range(count):
        kind, offset, vma, lma, length = struct.unpack_from("<5I", elf, phoff + i * stride)
        if kind == 1 and length:
            segments.append((vma, lma, length))

    def data(key):
        addr, size = symbols[key]
        start, = [lma + addr - vma - 0x10000000 for vma, lma, length in segments
                  if vma <= addr and addr + size <= vma + length]
        assert 0<=start<start+size<=len(flash)
        return flash[start:start+size]

    reports = [data("desc_hid_report_"+name) for name in ("joy","led","nkro")]
    config = data("desc_configuration_joy")
    assert ("native_task" in symbols)==path.name.endswith("_native")
    print(path.relative_to(root).as_posix(),len(image),hashlib.sha256(image).hexdigest(),
          "config",len(config),"CDC RAM",symbols["_cdcd_itf"][1])
    return reports,config,symbols["_cdcd_itf"][1]


for board in ("chu_pico", "chu_pico_touch_pad"):
    # Phase 2 predates removal of VL53L0X from the touch_pad targets.
    sharp_only = board == "chu_pico_touch_pad" and stage.name != "phase2"
    old = inspect(base / "src" / board)
    legacy = inspect(stage / "src" / board, sharp_only=sharp_only)
    native = inspect(stage / "src" / (board + "_native"), sharp_only=sharp_only)
    assert old == legacy and old[0] == native[0]
    assert native[1][9:len(old[1])] == old[1][9:]
    assert old[1][4] == 7 and native[1][4] == 9 and native[2] * 2 == old[2] * 3

for entry in (root / "specs/002-native-slider/baseline.sha256").read_text().splitlines():
    expected, name = entry.split("  ")
    if ".uf2" in name:
        assert hashlib.sha256((root / name).read_bytes()).hexdigest() == expected, name
print("PASS: original UF2s, four RP2040 images, USB configuration and HID bytes")
