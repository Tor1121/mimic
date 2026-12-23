"""Map channel labels to chip pads before calling either reader."""

import re
import zipfile
import numpy as np


def extract(path, kind):
    if path.suffix != ".sr":
        return export(path)
    with zipfile.ZipFile(path) as z:
        meta = dict(
            re.findall(
                r"(?m)^([^=\n]+?)\s*=\s*(.*)$", z.read("metadata").decode("latin1")
            )
        )
        number, unit = re.fullmatch(
            r"([0-9.]+) *([a-zA-Z]+)",
            meta.get(
                "samplerate", "200 kHz" if "200khz_no_samplerate" in str(path) else ""
            ),
        ).groups()
        hz = round(
            float(number)
            * {"Hz": 1, "kHz": 1e3, "mHz": 1e6, "MHz": 1e6, "GHz": 1e9}[unit]
        )
        if "ltc2607" in str(path):
            hz = 500000
        if "ad5626" in str(path):
            hz = 5000000  # note gives the original command
        width = int(meta["unitsize"])
        labels = [meta.get("probe" + str(i + 1), "").lower() for i in range(width * 8)]
        files = sorted(
            (x for x in z.namelist() if x.startswith("logic")),
            key=lambda x: int(x.split("-")[-1]),
        )
        raw = bytearray()
        for name in files:
            raw.extend(z.read(name))
    a = (
        np.frombuffer(raw, dtype="u1")[::width]
        if width == 5
        else np.frombuffer(raw, dtype="<u" + str(width))
    )

    def find(pattern, default=None):
        return next((i for i, x in enumerate(labels) if re.search(pattern, x)), default)

    def active(pins):
        return max(pins, key=lambda i: np.count_nonzero(np.diff(a >> i & 1)))

    p = str(path)
    if kind == "spi":
        pins = [find("mosi|sdio|^sdi$|io0|_sd0"), find("clk|sck"), find("cs|rst|_cmd")]
        for k, group in [
            ("spi-count-msb", [2, 0, 1]),
            ("nrf905", [1, 0, 3]),
            ("rfm12", [1, 0, 3]),
            ("atmega32", [1, 2, 0]),
            ("adxl345", [1, 0, 3]),
            ("nrf24l01-communication-", [2, 1, 0]),
            ("ws2801", [0, 1, None]),
            ("ad5626", [1, 0, 2]),
        ]:
            if k in p:
                pins = group
    elif kind == "i2c":
        pins = [find("sda|data"), find("scl|^clk$")]
        if "melexis_mlx90614" in p:
            pins = [7, 5]  # one-based probes 8 and 6 in the note
        if "gigabyte" in p:
            pins = [3, 0]
        if pins[0] is None:
            clk = active([0, 1])
            pins = [1 - clk, clk]
    elif kind in ("uart", "midi", "lin", "modbus"):
        candidates = [
            i
            for i, x in enumerate(labels)
            if re.search(r"\b[rt]x$|rxtx|sdo|[rt]d_232|[rt]xd1", x)
        ]
        if "unitsize" in p:
            candidates = [12 if "b4_" in p else 0]
        if "max3232" in p:
            candidates = [2]
        if "v_and_a" in p:
            candidates = [1, 2]
        pins = [
            active(
                candidates or ([0, 1] if "amulet" in p or "brainchild" in p else [0])
            )
        ]
    elif kind in ("caliper", "ps2"):
        pins = [find("data"), find("clock|clk")]
    elif kind in ("cec", "dcf77"):
        pins = [find("cec|data")]
    elif kind == "wiegand":
        pins = [0, 1]
    elif kind == "mdio":
        pins = [find("mdio"), find("mdc")]
    elif kind == "usb":
        dm, dp = find("dm|d-", 0), find(r"dp|d\+", 1)
        if "rx250" in p:
            dm, dp = 0, 1  # two enabled probes, D+ high between full-speed packets
        pins = [dm, dp]
    elif kind == "gpib":
        pins = list(range(8)) + [
            find(x) for x in ("eoi", "atn", "ifc", "ren", "dav", "nrfd", "ndac", "srq")
        ]
        if None in pins:
            raise ValueError("serial variant")
    elif kind == "tdm_audio":
        pins = [1, 3, 2]
    elif kind == "xy2-100":
        pins = [1, 0, 2]
    elif kind == "maple_bus":
        pins = [1, 5]
    elif kind == "usb_power_delivery":
        pins = [active([find("cc1"), find("cc2")])]
    elif kind == "can":
        pins = [find("can_rx", 0)]
    elif kind in ("rc5", "nec", "rc6", "sirc"):
        pins = [find("irrx|^ir$", 0)]
    elif kind == "am230x":
        pins = [find("sda|rht", 0)]
    elif kind == "em4100":
        pins = [find("rfid", 0)]
    else:
        pins = [0]
    if None in pins[:2]:
        raise ValueError("unlabelled pins")
    dtype = np.uint16 if len(pins) > 8 else np.uint8
    packed = np.zeros(len(a), dtype)
    for i, pin in enumerate(pins):
        if pin is not None:
            packed |= ((a >> pin & 1) << i).astype(dtype)
    edges = np.r_[0, np.flatnonzero(packed[1:] != packed[:-1]) + 1, len(a)]
    levels = packed[edges[:-1]]
    lens = np.diff(edges)
    baud = 0
    if kind in ("uart", "midi", "lin", "modbus"):
        fixed = {
            "glitch_": 115200,
            "uni-t_ut-d04": 2400,
            "midi/": 31250,
            "lin/": 19200,
            "panasonic": 115200,
            "amulet": 115200,
            "trekstor": 115200,
            "kern_": 1200,
        }
        m = re.search(
            r"_(1200|2400|4800|9600|19200|38400|57600|106000|115200|230400|460800|921600)[_.]",
            path.name,
        )
        baud = int(m[1]) if m else next((v for k, v in fixed.items() if k in p), 0)
        if not baud and len(lens) > 2:
            width = np.percentile(lens[1:-1], 10)
            baud = min(
                [
                    1200,
                    2400,
                    4800,
                    9600,
                    19200,
                    38400,
                    57600,
                    115200,
                    230400,
                    460800,
                    921600,
                ],
                key=lambda b: abs(b * width / hz - 1),
            )
        if not baud:
            raise ValueError("unknown baud")
    if kind == "can":
        baud = 125000 if "125k" in p else 250000
    invert = (
        len(pins) == 1
        and kind
        in ("uart", "midi", "lin", "modbus", "dali", "rc5", "nec", "rc6", "sirc", "can")
        and lens[levels == 0].sum() > len(a) * 0.85
    )
    if kind in ("rc6", "sirc"):
        invert = lens[levels == 1].sum() > len(a) / 2  # active high receivers
    if kind == "modbus" and "brainchild" in p:
        invert = True  # RS232
    if kind == "usb":
        # J is the line state held between packets.
        baud = (
            1500000 if lens[levels == 1].sum() > lens[levels == 2].sum() else 12000000
        )
    if kind == "tdm_audio":
        baud = int(path.name.split("-")[1][0])  # channel count
    if invert:
        levels ^= 1
    return (hz, pins, baud, bool(invert)), edges, levels


def export(path):
    """Other exports of the 16-byte SPI read. Preserve the original time scale."""
    import csv

    name = str(path)
    pins = [0, 1, 2]
    if path.suffix in (".vcd", ".kd1", ".kdt"):
        wide = "la16" in name
        pins = [1, 0, 3] if wide else [1, 3, 7]
        hz = 200000000 if wide else 100000000
        if path.suffix == ".vcd":
            events = {}
            time = value = 0
            for line in path.read_text().splitlines():
                if line.startswith("#"):
                    time = int(line[1:]) // (5 if wide else 1)
                elif re.fullmatch("[01][0-9A-F]", line):
                    i = int(line[1], 16)
                    value = (value & ~(1 << i)) | (int(line[0]) << i)
                    events[time] = value
            t = np.array([*events, time + 1])
            a = np.array(list(events.values()))
        else:
            a = np.fromfile(path, "u1", count=8388608)
            if wide:
                a = a[1::2]
    elif path.suffix == ".bin":
        if "usbee" not in name:
            raise ValueError("missing time scale")
        pins = [3, 5, 6]
        hz = 4000000
        a = np.fromfile(path, "u1")[::4]
    elif path.suffix == ".csv":
        rows = path.read_text().splitlines()
        if ";" in rows[0]:
            hz = 100000000 if "scanaplus" in name else 5000000
            events = {}
            for line in rows[1:]:
                timestamp, *bits = line.split(";")
                number, unit = timestamp.rsplit(" ", 1)
                time = round(
                    float(number.replace(" ", ""))
                    * hz
                    * {"ns": 1e-9, "us": 1e-6, "ms": 1e-3, "s": 1}[unit]
                )
                events[time] = sum(int(b) << i for i, b in enumerate(bits[:3]))
            t = np.array([*events, time + 1])
            a = np.array(list(events.values()))
        else:
            if "usbee" in name:
                pins = [3, 5, 6]
            hz = 4000000 if "usbee" in name else 5000000
            a = np.array(
                [
                    sum(int(b) << i for i, b in enumerate(row[1:]))
                    for row in csv.reader(rows[1:])
                ]
            )
    else:
        raise ValueError("no reader")
    v = sum((a >> pin & 1) << i for i, pin in enumerate(pins)).astype("u1")
    changes = np.r_[0, np.flatnonzero(v[1:] != v[:-1]) + 1, len(v)]
    return (
        (hz, pins, 0, False),
        t[changes] if "t" in locals() else changes,
        v[changes[:-1]],
    )
