"""Compare RC12 Hybrid crossing captures. Times are host arrival times."""
import re
import sys
from pathlib import Path


def analyze(path):
    text = path.read_text()
    streams = {"H": [], "S": []}
    for source, t, data in re.findall(r"^([HS]) ([\d.]+) (\S+)", text, re.M):
        if source == "H":
            bits = int(data, 16)
            keys = [bool(bits & (1 << (i ^ 30))) for i in range(32)]
        else:
            keys = list(bytes.fromhex(data))
        assert len(keys) == 32
        streams[source].append((float(t), keys))

    counts = re.findall(r"^stat\n(.*?)chu_pico>", text, re.M | re.S)
    assert len(counts) == 2

    def counter(block, i):
        key = i ^ 30
        line = block.splitlines()[2 * (key // 8) + key % 2]
        return int(line.split("|")[1 + key // 2 % 4])

    print(path.name)
    print("key stat HID_edges HID_rounds CDC_rounds split_holds interior_zero_samples")
    for i in range(32):
        delta = counter(counts[1], i) - counter(counts[0], i)
        hid = [(t, v[i]) for t, v in streams["H"] if t < 30]
        cdc = [(t, v[i]) for t, v in streams["S"] if t < 30]
        assert hid and cdc
        spans = []
        held = False
        for t, value in hid:
            if value and not held:
                spans.append([t, t])
            if value:
                spans[-1][1] = t
            held = value
        split = zeros = 0
        for start, end in spans:
            # Count only zeros bracketed by positive samples within a
            # continuous HID hold. Exclude first-sample and release latency.
            values = [v for t, v in cdc if start + .005 <= t <= end - .005]
            positive = [j for j, v in enumerate(values) if v]
            if positive:
                n = values[positive[0]:positive[-1]].count(0)
                zeros += n
                split += n > 0

        def coverage(samples):
            return len({int(t / 5) for t, v in samples if v})

        print(f"{i//2+1}{'AB'[i%2]}", delta, len(spans), coverage(hid),
              coverage(cdc), split, zeros)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        analyze(Path(name))
