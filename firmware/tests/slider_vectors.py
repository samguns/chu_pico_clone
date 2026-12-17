"""Golden requests independent of the device codec."""
REQUESTS = {16: "ff1000f1", 240: "fff00011", 1: "ff010000", 3: "ff0300fe", 4: "ff0400fdfc"}
INFO = b"CHU-PICO-P2" + bytes(7)
INVALID = ["ff100000", "ff01fd00", "ff030101fc", "ff990068"]
LIGHTS = bytes([63]) + bytes([255, 253, 0]) * 31
REPLIES = {16: b"", 240: INFO, 1: bytes(32), 3: None, 4: b"", 2: None, 5: bytes(32)}
PERIOD_US = 12000
TIMEOUT_US = 100000

