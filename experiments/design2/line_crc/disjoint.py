"""Check a reflected CRC-16 step built from shifts, slices and inversion."""


def slices(old, pin):
    # OUT takes the low bit into X. JMP PIN and JMP !X pick a path.
    shifted = old >> 1
    if old & 1 == pin:
        return shifted
    # Invert groups starting at the three taps of the reflected polynomial.
    groups = [(1, True), (12, False), (1, True), (1, False), (1, True)]
    value = 0
    for width, invert in groups:
        tail = ~shifted if invert else shifted
        value = (value >> width) | ((tail & ((1 << width) - 1)) << (16 - width))
        shifted >>= width
    return value


def step(old, pin):
    return (old >> 1) ^ (0xA001 if old & 1 != pin else 0)


def compare():
    for old in range(65536):
        for pin in (0, 1):
            assert step(old, pin) == slices(old, pin)
    value = 0xFFFF
    for byte in b"123456789":
        for bit in range(8):
            value = slices(value, (byte >> bit) & 1)
    assert value == 0x4B37
    print("131072 steps, check value", hex(value))


if __name__ == "__main__":
    compare()
