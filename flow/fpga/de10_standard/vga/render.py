"""Draw the first and last complete frames in a checked board.sv capture."""
import argparse
from pathlib import Path
import struct
import zlib

WIDTH, HEIGHT = 640, 480
VS, HS, BLANK_N = 64, 32, 16


def falling(pins, mask):
    previous = mask
    for i, sample in enumerate(pins):
        if previous & mask and not (sample & mask):
            yield i
        previous = sample


def rgb(sample):
    if not (sample & BLANK_N):
        return bytes(3)
    intensity = 85 if sample & 8 else 0
    return bytes(intensity + (170 if sample & bit else 0) for bit in (1, 2, 4))


def raster(frame):
    """One falling VS to the next, exclusive. Return packed RGB scan lines."""
    edges = list(falling(frame, HS)) + [len(frame)]
    if len(edges) != 525 + 1 or edges[0] != 0:
        raise ValueError("expected 525 lines starting at falling HS")
    colours = [rgb(i) for i in range(32)]
    rows = []
    # VS occupies two lines, followed by 33 lines of back porch.
    for y in range(2 + 33, 2 + 33 + HEIGHT):
        start = edges[y]
        period = edges[y + 1] - start
        # Measure from HS in units of 800 dots. Round the two window edges
        # to DAC ticks (half up, so 274.5 becomes 275 on this board).
        # Then sample the centre of each displayed dot.
        left = (period * (96 + 48) + 400) // 800
        right = (period * (96 + 48 + WIDTH) + 400) // 800
        active = frame[start + left:start + right]
        centres = ((2 * x + 1) * len(active) // (2 * WIDTH) for x in range(WIDTH))
        rows.append(b''.join(colours[active[i] & 31] for i in centres))
    return rows


def png(rows):
    """8-bit RGB, one unfiltered scan line per row."""
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))

    header = struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0)
    data = b''.join(b'\0' + row for row in rows)
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', header)
            + chunk(b'IDAT', zlib.compress(data, 9)) + chunk(b'IEND', b''))


def write_images(pins, directory):
    edges = list(falling(pins, VS))
    if len(edges) < 3:
        raise ValueError("need two complete frames bounded by falling VS")
    for name, i in (("bars.png", 0), ("text.png", -2)):
        frame = pins[edges[i]:edges[i + 1]]
        (directory / name).write_bytes(png(raster(frame)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("--output", type=Path, default=Path("."))
    args = parser.parse_args()
    write_images(args.trace.read_bytes(), args.output)
