# SPDX-License-Identifier: Apache-2.0
"""Build independent pulse controls. Never used to alter a received trace."""
from hashlib import sha256

HIGH = b"\1"
LOW = b"\0"
FLAG = "01111110"
TABLE_SHA256 = "95c0e382fffe9da88d4933b9a087955fc58ec08ce69f193a7ea7166adfdf5ffd"


def reverse(word, bits):
    return int(f"{word:0{bits}b}"[::-1], 2)


def contribution(index):
    """Opposite shift direction from the SRAM image generator."""
    value = reverse(index, 8) << 8
    for _ in range(8):
        value = ((value << 1) & 65535) ^ (0x1021 if value >= 32768 else 0)
    return reverse(value, 16)


def checksum(payload):
    value = 0
    for byte in payload:
        value = ((value & 255) << 8) ^ contribution((value >> 8) ^ byte)
    return value


def controls(model_id, channels=(1024,)*8):
    if not 1 <= model_id <= 63 or len(channels) != 8 or not all(1 <= x <= 2046 for x in channels):
        raise ValueError("Expected a model ID and eight ordinary channels")
    packed = sum(x << (12*i) for i, x in enumerate(channels))
    return bytes([model_id, 0, 0]) + packed.to_bytes(12, "little") + bytes(1)


def stuff(data):
    """Insert a zero after every five ones. Also return the insertion indices."""
    symbols, positions = [], []
    ones = 0
    for octet in data:
        for c in f"{octet:08b}":
            symbols.append(c)
            ones = ones+1 if c == "1" else 0
            if ones == 5:
                positions.append(len(symbols))
                symbols.append("0")
                ones = 0
    return "".join(symbols), positions


def wave(bits, *, lead=128, delta=0, damage=None):
    """A quantum of 384 clocks at 48 MHz is 8 µs."""
    result = [HIGH*lead]
    for i, bit in enumerate(bits):
        low, high = (1+int(bit))*(384+delta), 384+delta
        if damage and i == damage[0]:
            low += damage[1]
            high += damage[2]
        result.extend((LOW*low, HIGH*high))
    result.append(HIGH*1024)
    return b"".join(result)


def table_hash(words):
    return sha256(b"".join(x.to_bytes(2, "big") for x in words)).hexdigest()
