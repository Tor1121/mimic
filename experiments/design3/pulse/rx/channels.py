# SPDX-License-Identifier: Apache-2.0
"""Recover all 504 channels from the archived SPI replies alone."""
from argparse import ArgumentParser
import gzip
import json
from pathlib import Path


def requested(model):
    """The series is fixed before capture. Model 63 ends with check 0xE79F."""
    if model == 1:
        return [1, 2, 511, 512, 1023, 1024, 2045, 2046]
    if model == 2:
        return [2046] * 8
    values = [1 + (model * (133 + 29*k*k) + 71*k) % 2046 for k in range(8)]
    if model == 63:
        values[-1] = 22
    return values


def unpack(body):
    # Each pair shares the middle byte. The first byte stays intact.
    values = []
    for offset in range(3, 15, 3):
        low, shared, high = body[offset:offset+3]
        upper, lower = divmod(shared, 16)
        values.extend((low + 256*lower, upper + 16*high))
    return values


def check_spi(trace):
    # Address 0x37 is SM1's RX FIFO. Ignore the SPI status byte and undo
    # SPI word endianness. No host interpretations or decoder rows are read.
    words = [bytes.fromhex(miso)[1:][::-1]
             for _, _, mosi, miso in trace["spi"] if mosi == "3700000000"]
    if len(words) != 63*5 or any(len(w) != 4 for w in words):
        raise ValueError("Expected 63 sets of five FIFO reads")
    different = []
    for i in range(63):
        body = b"".join(words[5*i:5*i+4])
        if body[:3] != bytes([i+1, 0, 0]) or body[-1] != 0:
            raise ValueError(f"Model or flags at slot {i+1}")
        values = unpack(body)
        if values != requested(i+1):
            raise ValueError(f"Channels at slot {i+1} are {values}")
        # Only these odd-numbered channels would change under an exchange
        # of the two nibbles of their low bytes.
        different.append(sum(v % 16 != (v // 16) % 16 for v in values[::2]))
    print("63 models and 504 channels match the requested series")
    print(f"Exchanging the low byte's nibbles would change {sum(different)} values"
          f" in {sum(bool(n) for n in different)} frames")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    args = parser.parse_args()
    reader = gzip.open if args.trace.suffix == ".gz" else open
    with reader(args.trace, "rt") as f:
        check_spi(json.load(f))
