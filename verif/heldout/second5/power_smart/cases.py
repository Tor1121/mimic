import test_power_smart as t


def run(check, pairs, listen):
    frame = t.encode(123456, 1)
    bad = frame[:-1] + bytes([frame[-1] ^ 1])
    def wire(data):
        return t.samples(t.levels(data) * 8) + bytes(8000)
    check(wire(frame), wire(bad), [t.reading(123456, 1)], wire(frame)[-10000:])
