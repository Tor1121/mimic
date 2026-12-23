"""Independent checks of particular events discussed in the guide."""

from pathlib import Path
import sys
import numpy as np
from play import read


def capture(n):
    return read(Path(sys.argv[1]) / "work" / f"{n}.npz")


def msb(bits):
    return int("".join(map(str, bits)), 2)


for n in (117, 118):
    config, t, v = capture(n)
    samples = t[1] + np.arange(150) * 2 + 1
    levels = v[np.searchsorted(t, samples, side="right") - 1]
    bits = []
    last = None
    count = 0
    for x in levels:
        if count == 5:
            assert x != last
        else:
            bits.append(int(x))
        count = count + 1 if x == last else 1
        last = x
        if len(bits) == 118:
            break
    crc = 0
    for b in bits[:103]:
        high = crc >> 14
        crc = (crc << 1) & 32767
        if high ^ b:
            crc ^= 0x4599
    assert msb(bits[1:12] + bits[14:32]) == 0x9F80100
    assert msb(bits[39:103]) == 0xAAB0C513A02D44C6
    assert (msb(bits[103:]), crc) == (0x01AE, 0x226B)
    print(n, "CRC mismatch on first frame")

_, t, v = capture(124)
i = np.searchsorted(t, 3347774)
assert msb((np.diff(t)[i : i + 18 : 2] < 1000).astype(int)) == 21
print(124, "0a plus end bit")

for n, byte, start in [(678, 3, 47826), (680, 1, 79498)]:
    config, t, v = capture(n)
    i = np.searchsorted(t, start)
    bits = []
    while len(bits) < 8:
        bit = int((t[i + 1] - t[i]) < 0.000375 * config[0])
        bits.append(bit)
        i += 1 + bit
    assert msb(bits[::-1]) == byte
    print(n, "first byte", byte)

_, t, v = capture(1033)
rising = np.flatnonzero((v & 2 != 0) & (np.roll(v, 1) & 2 == 0))
i = np.flatnonzero(v[rising] & 4)[0]
assert t[rising[i]] == 334
assert msb(v[rising[i + 1 : i + 17]] & 1) == 0x1212
print(1033, "1212 after frame sync")

_, t, v = capture(1133)
sample = 32859 + np.rint((np.arange(11) + 0.5) * 1e6 / 19200).astype(int)
assert (
    "".join(map(str, v[np.searchsorted(t, sample, side="right") - 1])) == "01100000001"
)
print(1133, "03 with even parity")

_, t, v = capture(1324)
samples = 3938256 + np.arange(99) * 10 / 1.5 + 3
levels = v[np.searchsorted(t, samples, side="right") - 1]
bits = []
last = 1
ones = 0
for x in levels:
    if x == 0:
        break
    b = int(last == x)
    if ones == 6:
        assert b == 0
    else:
        bits.append(b)
    ones = ones + 1 if b else 0
    last = x
packet = np.packbits(bits, bitorder="little").tobytes()
assert packet.hex() == "80c38006000100004000dd94"
crc = 65535
for b in bits[16:]:
    low = crc & 1
    crc >>= 1
    if low ^ b:
        crc ^= 0xA001
assert crc == 0xB001
print(1324, packet[2:-2].hex(), "CRC good")
