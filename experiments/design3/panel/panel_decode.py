# SPDX-License-Identifier: Apache-2.0
"""Recover lit pixels and validate timing from pad samples only."""
from hashlib import sha256
from struct import pack

CLK, LAT, BLANK = 256, 512, 1024
PERIOD = 8738
HEIGHT, WIDTH = 32, 64


def require(condition, *where):
    if not condition:
        raise ValueError(where)


def decode(samples):
    """Capture after each edge from the first instruction. One or more scans."""
    require(len(samples) and len(samples) % PERIOD == 0, "partial scan", len(samples))
    frames = []
    previous, words = BLANK, []
    total = len(samples)
    last_rise = last_fall = last_change = last_enable = last_blank = None
    setup, hold = total, total
    count = 0
    output = sha256()
    for t, (pads, oe) in enumerate(samples):
        require(oe == 63, "colour directions", t, oe)
        output.update(pack("<HB", pads, oe))
        rose, fell = pads & ~previous, ~pads & previous
        if (pads ^ previous) & 63:
            last_change = t
            if last_rise is not None:
                hold = min(hold, t-last_rise)
        if (pads ^ previous) & 0xf000:
            require(pads & previous & BLANK and not (pads | previous) & LAT, "row change", t)
        if rose & BLANK:
            require(last_enable is not None and t-last_enable in (533, 535), "exposure", t, last_enable)
            last_blank = t
        if fell & BLANK:
            require(t == last_latch+7 and not pads & LAT, "reenable", t)
            last_enable = t
        if rose & CLK:
            if last_change is not None:
                setup = min(setup, t-last_change)
            require(not pads & LAT, "shift with latch active", t)
            if words:
                require(last_fall is not None and t-last_fall >= 4, "clock low", t)
            words.append(pads & 63)
            last_rise = t
        if fell & CLK:
            require(last_rise is not None and t-last_rise == 4, "clock high", t)
            last_fall = t
        if rose & LAT:
            k = count % 16
            frame = count // 16
            require(t == PERIOD*frame+540+546*k, "latch time", t)
            require(len(words) == WIDTH, "columns", t, len(words))
            require(count == 0 or last_blank == t-6, "blanking", t)
            require(not pads & CLK and last_fall == t-10, "latch after shift", t)
            require(all(pads0 & BLANK and pads0 >> 12 == pads >> 12
                        for pads0,_ in samples[t-3:t+7]), "address setup", t)
            a = pads >> 12
            y = (a >> 2) | ((a & 3) << 2)
            if not k:
                frames.append(dict(latched=[], rows=[None]*HEIGHT))
            image = frames[-1]
            require(image["rows"][y] is None, "duplicate row", t, y)
            # Canonical pixel value 4R+2G+B. Top R,G,B are pins 5,3,4.
            # Bottom R,G,B are pins 2,1,0. Reorder only after sampling.
            image["rows"][y] = bytes((v >> 3 & 4) | (v >> 2 & 2) | (v >> 4 & 1) for v in words)
            image["rows"][y+16] = bytes(v & 7 for v in words)
            image["latched"].append([t,y])
            last_latch = t
            count += 1
            words = []
        if fell & LAT:
            require(t == last_latch+4, "latch width", t)
        previous = pads
    require(not words and count == 16*(total//PERIOD), "incomplete frame")
    require(last_enable == total-1, "end", last_enable, total)
    require(setup >= 3 and hold >= 2, "data setup or hold", setup, hold)
    for image in frames:
        image["pixels"] = b"".join(image.pop("rows"))
        image["sha256"] = sha256(image["pixels"]).hexdigest()
    return dict(scans=frames, columns=count*64, sha256=output.hexdigest(),
                setup=setup if setup != total else None, hold=hold if hold != total else None)


def expected(tile, mode="both"):
    """Compare every LED against an eight-byte reference bitmap."""
    require(len(tile) == 8, "length")
    pixels = bytearray(WIDTH*HEIGHT)
    for y in range(16):
        for x in range(16, 48):
            top = tile[y//4] >> ((x-16)//4) & 1
            low = tile[y//4+4] >> ((x-16)//4) & 1
            if mode == "both":
                v = 2 if top else low
            elif mode in ("inline", "control", "selector"):
                v = low
            elif mode == "sticky":
                v = 2*top
            else:
                raise ValueError(mode)
            pixels[y*WIDTH+x] = v
            pixels[(16+y)*WIDTH+x] = 2*low
    return bytes(pixels)


def read_tile(image):
    """Read only the green channel of the observed image, LSB first."""
    return bytes(sum(((image[y*4*WIDTH+16+x*4] >> 1) & 1) << x for x in range(8)) for y in range(8))
