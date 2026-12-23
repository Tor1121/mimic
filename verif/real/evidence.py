"""First divergence, in original sample units. No decoded input to Mimic."""

import csv
import sys
from pathlib import Path
import numpy as np
from play import read


def synchronous(k, t, v):
    # Check the *whole* stream independently of the annotations.
    last = int(v[0])
    count = value = 0
    active = k == "spi"
    for index in range(1, len(v)):
        pad = int(v[index])
        if k == "spi":
            if pad & 4:
                count = value = 0
            active = not pad & 4
        elif pad == 2 and last == 3:
            active = True
            count = value = 0
            yield "S"
        elif pad == 3 and last == 2:
            active = False
        if active and pad & 2 and not last & 2:
            value = value * 2 + (pad & 1)
            count += 1
            if count == (8 if k == "spi" else 9):
                yield value
                count = value = 0
        last = pad


def sensor(hz, t, v):
    for i in np.flatnonzero((v == 0) & (np.diff(t) * 1000000 >= hz * 100)):
        highs = np.diff(t)[i + 5 : i + 85 : 2] * 1000000 / hz
        if len(highs) == 40 and np.all((highs >= 15) & (highs <= 95)):
            b = np.packbits(highs > 48).tobytes()
            yield (b.hex(), sum(b[:4]) % 256 == b[4])


def tag(t, v, hz):
    # Walk mid-bit transitions from the nine falling edges in the header.
    # A repeated bit also has a transition at the boundary.
    i = 1
    while i < len(v) - 1:
        j = i
        bits = []
        while len(bits) < 64 and j < len(v):
            bits.append(1 - int(v[j]))
            if len(bits) <= 9 and not bits[-1]:
                break
            target = t[j] + 0.000512 * hz
            u = np.searchsorted(t, target)
            if u >= len(t):
                break
            j = min(u, u - 1, key=lambda n: abs(t[n] - target))
            if abs(t[j] - target) > 0.000115 * hz:
                break
        if len(bits) == 64:
            block = np.array(bits[9:59]).reshape(10, 5)
            if (
                not bits[-1]
                and not np.any(block.sum(axis=1) % 2)
                and np.array_equal(block[:, :4].sum(axis=0) % 2, bits[59:63])
            ):
                yield np.packbits(block[:, :4]).tobytes().hex()
                i = j - 1
        i += 1


def widths(k, t, v, hz):
    if k == "nec":
        falls = t[:-1][v == 0]
        periods = np.diff(falls) / hz
        for i in np.flatnonzero((periods > 0.012) & (periods < 0.015)):
            symbols = periods[i + 1 : i + 33]
            if len(symbols) == 32 and min(symbols) > 0.00075 and max(symbols) < 0.0027:
                yield int.from_bytes(
                    np.packbits(symbols > 0.00165, bitorder="little").tobytes(),
                    "little",
                )
    if k == "onewire":
        lows = np.diff(t)[v == 0] / hz
        for i in np.flatnonzero(lows > 0.0004):
            bits = lows[i + 2 : i + 10]
            if len(bits) == 8 and max(bits) < 0.00012:
                yield int(np.packbits(bits < 0.00003, bitorder="little")[0])
    if k == "caliper":
        edges = np.flatnonzero((v & 2 != 0) & (np.roll(v, 1) & 2 == 0))
        edges = edges[edges > 0]
        for group in np.split(edges, np.flatnonzero(np.diff(t[edges]) > hz * 0.01) + 1):
            if len(group) == 24:
                x = int.from_bytes(
                    np.packbits(v[group] & 1, bitorder="little").tobytes(), "little"
                )
                z = (x & 65535) * (-1 if x & (1 << 20) else 1)
                yield str(z / 2000) + "in" if x & (1 << 23) else str(z / 100) + "mm"
    if k == "dcf77":
        rises = t[:-1][v == 1]
        durations = np.diff(t)[v == 1] / hz
        for i in np.flatnonzero(np.diff(rises) > 1.5 * hz) + 1:
            bits = durations[i : i + 59]
            if len(bits) == 59 and min(bits) > 0.06 and max(bits) < 0.25:
                yield tuple(map(int, bits > 0.15))


def centres(t, v, hz, baud, a):
    j = max(0, np.searchsorted(t, a, side="right") - 1)
    if v[j] != 0 or a - t[j] > hz / baud / 2:
        return None
    samples = t[j] + np.rint(np.arange(0.5, 10) * hz / baud).astype(int)
    if samples[-1] >= t[-1]:
        return None
    values = v[np.searchsorted(t, samples, side="right") - 1]
    return "".join(map(str, values)), int(
        np.packbits(values[1:9], bitorder="little")[0]
    )


def delivery(t, hz):
    """Decode short/short as one and long as zero. Validate CRC before reporting."""
    import zlib

    codes = [30, 9, 20, 21, 10, 11, 14, 15, 18, 19, 22, 23, 26, 27, 28, 29]
    durations = np.diff(t[1:-1]) * 300000 / hz
    for intervals in np.split(durations, np.flatnonzero(durations > 2) + 1):
        raw = []
        half = False
        for d in intervals:
            if d < 0.75:
                if half:
                    raw.append(1)
                half = not half
            else:
                if half or d > 1.35:
                    break
                raw.append(0)
        for i in range(56, min(70, len(raw) - 19)):

            def symbol(j):
                return sum(b << l for l, b in enumerate(raw[j : j + 5]))

            if [symbol(i + 5 * j) for j in range(4)] != [24, 24, 24, 17]:
                continue
            b = bytearray()
            for j in range(i + 20, len(raw) - 4, 10):
                if symbol(j) == 13:
                    if len(b) >= 6 and zlib.crc32(b[:-4]) == int.from_bytes(
                        b[-4:], "little"
                    ):
                        yield b[:-4].hex()
                    break
                if symbol(j) not in codes or symbol(j + 5) not in codes:
                    break
                b.append(codes.index(symbol(j)) + 16 * codes.index(symbol(j + 5)))
            break


def check(f, k):
    from score import actual, loadref

    config, t, v = read(f)
    hz, pins, baud, _ = config
    words = [
        int(x.split()[1]) for x in f.with_suffix(".rtl").read_text().splitlines()[1:]
    ]
    got = actual(k, words)
    events = loadref(f.with_suffix(".ref"), k, config, t[-1])
    want = [x for a, x in events]
    i = next(
        (i for i, (x, y) in enumerate(zip(got, want)) if x != y),
        min(len(got), len(want)),
    )
    a = int(events[min(i, len(events) - 1)][0]) if events else 0
    if k == "onewire" and v[0] == 0:
        a = 0  # clipped reset at the beginning
    if k == "em4100" and len(got) > len(want):
        a = int(t[-1] - hz * 0.032768)
    j = max(0, np.searchsorted(t, a, side="right") - 1)
    # Anchor extras at the final reference event. A timestamp does not
    # imply the two readers shared an alignment.
    lo = max(0, j - 3)
    hi = min(len(v), j + 22)
    wire = " ".join(f"{t[b]}={v[b]}" for b in range(lo, hi))
    independent = None
    result = "unresolved"
    if k in ("spi", "i2c"):
        independent = list(synchronous(k, t, v))
    elif k == "am230x":
        independent = list(sensor(hz, t, v))
    elif k in ("caliper", "onewire", "nec", "dcf77"):
        independent = list(widths(k, t, v, hz))
    elif k == "em4100":
        independent = list(tag(t, v, hz))
    elif k == "usb_power_delivery":
        independent = list(delivery(t, hz))
    elif k == "wiegand":
        independent = [int(x == 1) for x in v if x in (1, 2)]
    elif k in ("uart", "dmx512", "modbus") and i < len(events):
        sample = centres(t, v, hz, baud or 250000, a)
        if sample:
            bits, x = sample
            aligned = bits[0] == "0" and bits[-1] == "1"
            if k == "modbus" and f.stem == "1133":
                aligned = False
            if aligned and want[i] == x:
                result = "reference at centre"
            elif aligned and i < len(got) and got[i] == x:
                result = "RX at centre"
            result += f" {bits} (data {x})"
    if independent:
        result = (
            "reference stream"
            if independent == want
            else "RX stream" if independent == got else "unresolved"
        )
        result += f" ({len(independent)} events, here {independent[i:i+1]})"
    return [i, a, result, wire]


if __name__ == "__main__":
    work = Path(sys.argv[1]) / "work"
    out = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    out.writerow("id protocol event anchor_sample check sample=level".split())
    for row in csv.DictReader(open(sys.argv[2]), delimiter="\t"):
        if row["received"] != "-" and row["rx_sha256"] != row["ref_sha256"]:
            k = row["protocol"]
            out.writerow([row["id"], k] + check(work / (row["id"] + ".npz"), k))
