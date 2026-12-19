"""Compare complete, ordered Slider frames from two replay JSONL logs."""
import argparse
import hashlib
import json
from itertools import zip_longest
from pathlib import Path

from slider_replay import Decoder


def frames(path):
    streams = {"rx": Decoder(), "tx": Decoder()}
    counts = dict.fromkeys(streams, 0)
    last = -1
    cycle = 0
    with path.open(encoding="utf-8-sig") as log:
        for line, raw in enumerate(log, 1):
            event = json.loads(raw)
            direction = event["direction"]
            stamp = event["time_ns"]
            if stamp < last:
                raise ValueError(f"{path}:{line} non-monotonic timestamp")
            last = stamp
            if direction == "error" or event.get("ok") is False:
                raise ValueError(f"{path}:{line} recorded failure")
            if direction == "open":
                if any(d.buf for d in streams.values()):
                    raise ValueError("partial frame at reconnect")
                cycle += 1
                yield ("open", cycle, "")
            elif direction in streams:
                decoder = streams[direction]
                for byte in bytes.fromhex(event["raw"]):
                    if byte == 255 and decoder.buf:
                        raise ValueError(f"{path}:{line} interrupted frame")
                    for cmd, data in decoder.feed(bytes([byte])):
                        counts[direction] += 1
                        yield (direction, cmd, data.hex())
            elif direction not in ("check", "summary"):
                raise ValueError(f"{path}:{line} unknown event")
    if not all(counts.values()) or any(d.buf for d in streams.values()):
        raise ValueError(f"{path} missing direction or incomplete frame")


def compare(reference, candidate):
    size = 0
    for size, (expected, actual) in enumerate(zip_longest(frames(reference), frames(candidate)), 1):
        if expected != actual:
            raise ValueError(f"event {size}: expected {expected}, got {actual}")
    return size


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    for field in ("board", "game", "host", "source"):
        parser.add_argument("--" + field, required=True)
    args = parser.parse_args()
    if args.reference.samefile(args.candidate):
        parser.error("provide two independent capture files")
    result = vars(args).copy()
    for label in ("reference", "candidate"):
        with result[label].open("rb") as stream:
            result[label + "_sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    try:
        result["matched_events"] = compare(args.reference, args.candidate)
    except (ValueError, KeyError, TypeError) as error:
        result["failure"] = str(error)
    print(json.dumps(result, default=str, ensure_ascii=False))
    return int("failure" in result)


if __name__ == "__main__":
    raise SystemExit(main())
