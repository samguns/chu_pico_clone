"""Synthetic captures only. No serial port or reference hardware."""
import io
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
from slider_compare import compare
from slider_replay import Decoder, Replay, frame


def log(path, events):
    path.write_text("".join(json.dumps(dict(time_ns=i, direction=d, raw=r.hex())) + "\n"
                            for i, (d, r) in enumerate(events)), encoding="utf-8")


with tempfile.TemporaryDirectory() as folder:
    a, b = Path(folder)/"a.jsonl", Path(folder)/"b.jsonl"
    tx = ("tx", frame(1))
    rx = frame(1, bytes(range(32)))
    log(a, [tx, ("rx", rx)])
    log(b, [tx, ("rx", rx[:3]), ("rx", rx[3:])])
    assert compare(a, b) == 2
    for events in ([], [tx], [tx, ("rx", rx[:-1])], [tx, ("rx", frame(1, bytes(32)))],
                   [tx, ("rx", rx + rx)], [tx, ("rx", rx[:2] + rx)]):
        log(b, events)
        try:
            compare(a, b)
        except ValueError:
            continue
        raise AssertionError("invalid capture passed")
print("PASS: capture splitting, mismatch, truncation, resync and missing traffic")


class DiagnosticPort:
    """Model the local profile with deliberately fragmented reads."""

    def __init__(self):
        self.pending = bytearray()

    def write(self, raw):
        (cmd, data), = Decoder().feed(raw)
        if cmd in (4, 16):
            self.pending.extend(frame(cmd))
        elif cmd in (6, 7, 8):
            self.pending.extend(frame(6, bytes(64)))
        elif cmd in (11, 12, 13):
            self.pending.extend(frame(11, bytes(32)))
        elif cmd in (224, 238):
            self.pending.extend(frame(cmd, bytes([int(cmd == 238)])))
        return len(raw)

    @property
    def in_waiting(self):
        return min(len(self.pending), 5)

    def read(self, count):
        raw = self.pending[:count]
        del self.pending[:count]
        return bytes(raw)


Replay(DiagnosticPort(), io.StringIO()).diagnostics()
print("PASS: experimental diagnostic replay with fragmented reads")
