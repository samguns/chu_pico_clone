"""Run only on the dedicated touch_pad bench, with the game closed."""
import argparse
from pathlib import Path
import re
import time

import serial
from serial.tools.list_ports import comports

from slider_replay import Replay

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("output", type=Path)
parser.add_argument("cases", nargs="+", choices=["idle", "load", "pressure", "reader"])
parser.add_argument("--serial", required=True, help="board serial from CLI banner")
args = parser.parse_args()
devices = [p for p in comports() if (p.vid, p.pid) == (0x0f0d, 0x0092)
           and ":x." in (p.location or "")]
if len({p.location.split(":x.")[0] for p in devices}) != 1:
    parser.error("connect exactly one Chu Pico")
ports = {p.location.split(":x.")[1]: p.device for p in devices}
args.output.mkdir(parents=True, exist_ok=True)


def command(line):
    cli.write((line + "\r").encode())
    reply = cli.read_until(b"chu_pico>").decode().replace("\r", "")
    if not reply.endswith("chu_pico>"):
        raise TimeoutError(line)
    return reply


def reader_command(reader, code):
    # Fixed address and sequence do not require escaping for these commands.
    data = bytes([5, 1, 1, code, 0])
    reader.write(b"\xe0" + data + bytes([sum(data) & 255]))
    reply = bytearray()
    if reader.read(1) != b"\xe0":
        return False
    while not reply or len(reply) <= reply[0]:
        byte = reader.read(1)
        if byte == b"\xd0":
            byte = reader.read(1)
            if byte:
                byte = bytes([(byte[0] + 1) & 255])
        if not byte:
            return False
        reply.extend(byte)
    # Never persist card identifiers.
    return (len(reply) >= 7 and reply[1:5] == bytes([1, 1, code, 0])
            and sum(reply[:-1]) % 256 == reply[-1])


def check_reader(report):
    with serial.Serial(ports["5"], 38400, timeout=.5, write_timeout=1) as reader:
        try:
            for code in (0x32, 0x40, 0x42):
                start = time.perf_counter()
                ok = reader_command(reader, code)
                print(hex(code), ok, time.perf_counter() - start, file=report)
                if not ok:
                    raise RuntimeError(hex(code))
        finally:
            if not reader_command(reader, 0x41):
                raise RuntimeError("polling off")
    # Only measure recovery after polling has stopped.
    time.sleep(.5)


def measure(case):
    with (args.output / (case + ".txt")).open("x", encoding="utf-8") as report:
        before = command("health")
        print(before, file=report)
        if before.count(" online errors=") != 9:
            raise RuntimeError("sensors offline at start")
        if case == "reader":
            check_reader(report)
        print(command("health reset"), file=report)
        start = time.perf_counter()
        try:
            if case in ("idle", "reader"):
                time.sleep(60 if case == "idle" else 5)
            else:
                with serial.Serial(ports["7"], 115200, timeout=.002, write_timeout=1) as port, \
                        (args.output / (case + ".jsonl")).open("x") as log:
                    runner = Replay(port, log)
                    if case == "pressure":
                        if hasattr(port, "set_buffer_size"):
                            port.set_buffer_size(rx_size=512)
                        runner.send(3)
                        time.sleep(2)
                        first = runner.read()
                        assert first and first[0] == 1 and len(first[1]) == 32
                        runner.send(4)
                        while True:
                            item = runner.read()
                            if item == (4, b""):
                                break
                            assert item and item[0] == 1 and time.perf_counter()-start < 6
                        runner.quiet()
                        runner.send(1)
                        runner.expect(1, None)
                        time.sleep(max(0, 60 - (time.perf_counter()-start)))
                    else:
                        runner.test(60, True)
        except Exception as exc:
            failures.append(case)
            print("FAIL", repr(exc), file=report)
            print("FAIL", repr(exc))
        finally:
            elapsed = time.perf_counter() - start
            health = command("health")
            print("elapsed", elapsed, file=report)
            print(health, file=report)
            devices = lambda text: [line for line in text.splitlines() if " errors=" in line]
            if devices(health) != devices(before) or health.count(" online errors=") != 9:
                failures.append(case)
                print("FAIL sensor state or bus counters changed", file=report)
            print(case, elapsed, health[:310], flush=True)
            frames, late = map(int, re.search(r"frames=(\d+) overruns=(\d+)", health).groups())
            reads = list(map(int, re.search(r"reads=([0-9/]+)", health)[1].split("/")))
            if (frames < 990 * elapsed or late > frames * .01 or len(reads) != 5
                    or min(reads) < 390 * elapsed):
                failures.append(case)
                print("FAIL scan budget", file=report)
            if case in ("pressure", "load"):
                print(command("slider status"), file=report)



failures = []
with serial.Serial(ports["3"], 115200, timeout=1) as cli:
    banner = cli.read_until(b"chu_pico>")
    assert ("SN: " + args.serial).encode() in banner
    if any(case in ("load", "pressure") for case in args.cases):
        if "slider redboard" not in command("slider status"):
            parser.error("start in RedBoard mode")
    for case in args.cases:
        if case in ("pressure", "load"):
            try:
                command("slider mode native")
                if "slider native" not in command("slider status"):
                    raise RuntimeError("native mode unavailable")
                measure(case)
            finally:
                command("slider mode redboard")
                if "slider redboard" not in command("slider status"):
                    raise RuntimeError("restore failed")
        else:
            measure(case)
if failures:
    raise SystemExit("Failed cases: " + ", ".join(failures))
