"""Exercise the experimental Slider CDC. Use only on the Slider port, never the CLI."""
import argparse
import json
import statistics
import sys
import time
from pathlib import Path


def frame(cmd, payload=b""):
    body = bytes([cmd, len(payload)]) + payload
    body += bytes([(1 - sum(body)) & 255])
    return b"\xff" + body.replace(b"\xfd", b"\xfd\xfc").replace(b"\xff", b"\xfd\xfe")


class Decoder:
    def __init__(self):
        self.buf = bytearray()
        self.escaped = False

    def feed(self, chunk):
        for b in chunk:
            if b == 255:
                self.buf = bytearray([255])
                self.escaped = False
                continue
            if not self.buf:
                raise ValueError("unexpected byte outside a frame")
            if self.escaped:
                if b not in (252, 254):
                    raise ValueError("bad escape")
                b += 1
                self.escaped = False
            elif b == 253:
                self.escaped = True
                continue
            self.buf.append(b)
            if len(self.buf) >= 4 and len(self.buf) == self.buf[2] + 4:
                if sum(self.buf) & 255:
                    raise ValueError("bad checksum")
                result = self.buf[1], bytes(self.buf[3:-1])
                self.buf.clear()
                yield result


def self_test():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"firmware/tests"))
    from slider_vectors import REQUESTS, LIGHTS
    for cmd, golden in REQUESTS.items():
        if frame(cmd).hex() != golden:
            raise ValueError(f"vector mismatch {cmd:02x}")
    packets = [(cmd, b"") for cmd in REQUESTS] + [(2, LIGHTS), (5, LIGHTS), (255, bytes([253])*255)]
    blob = b"".join(frame(*pair) for pair in packets)
    for cut in range(len(blob)+1):
        decoder = Decoder()
        if list(decoder.feed(blob[:cut])) + list(decoder.feed(blob[cut:])) != packets:
            raise ValueError(f"split failed at {cut}")
    for bad in (b"\xff\x10\x00\x00", b"\xff\xfd\x00"):
        try:
            list(Decoder().feed(bad))
        except ValueError:
            continue
        raise ValueError("bad input accepted")
    print("PASS: independent replay codec, golden requests, split/concatenated frames")


# Windows Python 3.12 monotonic() can have a 15.625 ms tick, longer than a report.
class Replay:
    def __init__(self, port, log, analog=False):
        self.analog = analog
        self.port, self.log = port, log
        self.decoder = Decoder()
        self.pending = []

    def record(self, direction, raw=b"", **fields):
        print(json.dumps(dict(time_ns=time.perf_counter_ns(), direction=direction,
                              raw=raw.hex(), **fields)), file=self.log, flush=True)

    def send(self, cmd, data=b""):
        raw = frame(cmd, data)
        self.record("tx", raw)
        if self.port.write(raw) != len(raw):
            raise IOError("short write")

    def read(self, timeout=1.0):
        end = time.perf_counter()+timeout
        while not self.pending and time.perf_counter()<end:
            raw = self.port.read(self.port.in_waiting or 1)
            if raw:
                self.record("rx", raw)
                self.pending.extend(self.decoder.feed(raw))
        return self.pending.pop(0) if self.pending else None

    def expect(self, cmd, payload=b"", timeout=1.0):
        got = self.read(timeout)
        match = (got is not None and got[0] == cmd and
                 (got[1] == payload if payload is not None else
                  len(got[1]) == 32 and (self.analog or set(got[1]) <= {0, 128})))
        self.record("check", expected=cmd, expected_data=None if payload is None else payload.hex(),
                    actual=None if got is None else [got[0], got[1].hex()], ok=match)
        if not match:
            raise ValueError(f"expected {cmd:02x}, got {got}")

    def quiet(self):
        if self.read(.05) is not None or self.decoder.buf:
            raise ValueError("unexpected output while stopped")

    def diagnostics(self):
        """Run after slider diag on. The test profile is local to this firmware."""
        self.send(16)
        self.expect(16)
        self.send(224)
        self.expect(224, bytes(1))
        self.send(9, bytes(2))
        self.send(10, bytes([2]))
        for cmd, length in ((6, 64), (11, 32)):
            for request, payload in ((cmd, b""), (cmd + 2, bytes(94)), (cmd + 1, b"")):
                self.send(request, payload)
                item = self.read()
                if not item or item[0] != cmd or len(item[1]) != length:
                    raise ValueError(f"invalid diagnostic report {item}")
            self.send(4)
            for _ in range(16):
                item = self.read()
                if item == (4, b""):
                    break
                if not item or item[0] != cmd or len(item[1]) != length:
                    raise ValueError("unexpected diagnostic stop response")
            else:
                raise ValueError("missing diagnostic stop")
        self.send(10, bytes([16]))
        self.send(238)
        self.expect(238, bytes([1]))
        self.send(16)
        self.expect(16)
        self.quiet()

    def test(self, seconds, lights):
        self.quiet()
        for cmd, payload in [(16, b""), (240, b"CHU-PICO-P2"+bytes(7)), (1, None)]:
            self.send(cmd)
            self.expect(cmd, payload)
        black = bytes(94)
        self.send(2, black)
        self.quiet()
        self.send(5, black)
        self.expect(1, None)
        self.send(3)
        self.send(3)
        start = next_light = time.perf_counter()
        stamps = []
        while time.perf_counter()-start < seconds:
            if lights and time.perf_counter() >= next_light:
                self.send(2, bytes([4])+bytes([0, 16, 0])*31)
                next_light += 1/60
            self.expect(1, None, .25)
            stamps.append(time.perf_counter())
        self.send(4)
        for _ in range(16):
            item = self.read()
            if item == (4, b""):
                break
            if not item or item[0] != 1 or len(item[1]) != 32:
                raise ValueError("bad stop acknowledgement")
        else:
            raise ValueError("missing stop acknowledgement")
        self.quiet()
        self.send(4)
        self.expect(4)
        self.send(1)
        self.expect(1, None)
        intervals = [(b-a)*1000 for a,b in zip(stamps,stamps[1:])]
        if len(intervals)<2:
            raise ValueError("insufficient reports")
        bins = statistics.quantiles(intervals, n=100, method="inclusive")
        p99 = bins[98]
        summary = dict(frames=len(stamps), seconds=seconds, p50_ms=round(bins[49], 3),
                       p95_ms=round(bins[94], 3), p99_ms=round(p99, 3),
                       max_jitter_ms=round(max(abs(ms - 12) for ms in intervals), 3))
        print(summary)
        self.record("summary", **summary)
        if abs(len(stamps)-seconds/.012)>5 or p99>15:
            raise ValueError("host timing outside proposed acceptance window")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--self-test", action="store_true")
    group.add_argument("--port", help="Slider CDC with DTR, after slider mode native")
    parser.add_argument("--log", type=Path, default=Path("capture.jsonl"))
    parser.add_argument("--scenario", choices=["p0","load","diag"], default="p0")
    parser.add_argument("--analog", action="store_true", help="accept all 8-bit strengths")
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--cycles", type=int, default=1, help="close and reopen the CDC port")
    args = parser.parse_args()
    if args.self_test:
        return self_test()
    if args.seconds<1 or args.cycles<1:
        parser.error("seconds and cycles must be positive")
    import serial
    with args.log.open("x", encoding="utf-8") as log:
        for cycle in range(args.cycles):
            with serial.Serial(args.port,115200,timeout=.002,write_timeout=1) as port:
                port.dtr = True
                runner = Replay(port, log, args.analog)
                runner.record("open", cycle=cycle+1, port=args.port)
                try:
                    if args.scenario == "diag":
                        runner.diagnostics()
                    else:
                        runner.test(args.seconds, args.scenario == "load")
                except Exception as exc:
                    runner.record("error", error=str(exc))
                    raise
                finally:
                    port.dtr = False
            time.sleep(.15)


if __name__ == "__main__":
    main()
