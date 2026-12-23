"""Translate annotations and FIFO words to comparable ordered events."""

from collections import Counter, deque
import csv
from hashlib import sha256
from pathlib import Path
import re
import sys
from types import SimpleNamespace
from play import archive, plan, read, can_mixed, dali, ps2, rc5, lin, modbus

ERROR = "ERR"


class Queue:
    """Supply actual bus reads to driver unpackers, in order."""

    def __init__(self, words):
        self.words = deque(words)

    def rx_empty(self, sm):
        return not self.words

    def rx_level(self, sm):
        return len(self.words)

    def get(self, sm):
        return self.words.popleft()


def checksum(data):
    crc = 65535
    for x in data:
        crc ^= x
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA001 if crc & 1 else 0)
    return crc == 0


def actual(k, w):
    q = Queue(w)
    receiver = SimpleNamespace(host=q, sm=0)
    if k in ("uart", "midi", "dmx512"):
        return [x >> 24 if x >= 0 else ERROR for x in w]
    if k == "wiegand":
        return [int(b) for x in w for b in format(x, "018b")]
    if k == "qi":
        d, _ = archive(k)
        packet = d.received(w)
        return list(d.packet(*packet)) if packet else [ERROR] if w else []
    if k == "lin":
        out = []
        for x in w:
            if x == lin.BREAK:
                out[-1:] = ["BREAK"]
            elif x != lin.QUIET:
                out.append(x >> 24)
        return out
    if k == "modbus":
        return [
            x >> 24 if not x & 0xFFFFFF else "CRC" if x == modbus.GOOD else ERROR
            for x in w
        ]
    if k == "ps2":
        return [ERROR if x is None else x for x in ps2.Ps2Host.read(receiver)]
    if k == "i2c":
        return ["S" if x & 65535 == 65535 else x & 511 for x in w]
    if k == "spi":
        return [x & 255 for x in w]
    if k == "dali":
        return [dali.frame(x) for x in w]
    if k in ("dsi", "nec", "xy2-100", "tdm_audio"):
        return w
    if k == "rc5":
        return [x or ERROR for x in rc5.Rc5Rx.poll(receiver)]
    if k == "can":
        rx = SimpleNamespace(_words=[], bad=0, own=0)
        out = []
        for word in w:
            rx._words.append(word)
            for ident, data, rtr, ext in can_mixed.receive(rx):
                out.append((ident, data.hex(), rtr, ext))
            if rx.bad:
                out.append(ERROR)
                rx.bad = 0
        return out
    if k == "cec":
        return [x & 511 for x in w]
    if k == "onewire":
        return [x >> 24 for x in w]
    if k == "gpib":
        return [x & 255 for x in w]
    if k == "mdio":
        return w
    if k == "usb":
        from mimic.drivers.usb_device import token_word

        buf = []
        out = []
        for x in w:
            if x != -1:
                buf.append(x)
                continue
            if len(buf) >= 3 and buf[-1] == token_word("SETUP", 0):
                out.append(b"".join(x.to_bytes(4, "little") for x in buf[-3:-1]).hex())
            elif buf and buf[-1] == token_word("OUT", 0):
                out.append("OUT")
            else:
                out.append(ERROR)
            buf = []
        return out
    if k == "flexray":
        out = []
        cur = []
        while q.words:
            x = q.get(0)
            if x == 65535 and q.words:
                out.append(
                    (
                        bytes(cur[5:-3]).hex(),
                        bytes(cur[-3:]).hex(),
                        bool(q.get(0) & 32768),
                    )
                )
                cur = []
            else:
                cur.append(x & 255)
        return out
    if k == "am230x":
        d, _ = archive(k)
        out = []
        while q.rx_level(0) >= 2:
            data = d.Am230xHost.raw(receiver)
            out.append((data.hex(), d.checksum(data[:4]) == data[4]))
        return out
    if k == "em4100":
        d, _ = archive(k)
        return [
            "".join("%x" % v for v in card) if card else ERROR
            for card in d.Em4100Reader.cards(receiver)
        ]
    if k == "caliper":
        d, _ = archive(k)
        return [d.Readout.read(receiver) for _ in range(len(w) // 2)]
    if k == "dcf77":
        receiver.words = []
        return [tuple(bits) for bits in archive(k)[0].Dcf77Rx.poll(receiver)]
    if k in ("sirc", "rc6"):
        d, _ = archive("ir_" + k)
        cls = d.SircRx if k == "sirc" else d.Rc6Rx
        rx = cls.__new__(cls)
        rx.host, rx.sm, rx.length = q, 0, 16
        return [x or ERROR for x in rx.poll()]
    if k == "maple_bus":
        return [
            b for pkt in archive(k)[0].rx_packets([x & 65535 for x in w]) for b in pkt
        ]
    if k == "usb_power_delivery":
        d, _ = archive(k)
        out = []
        bits = []
        for x in w:
            bits.extend(int(b) for b in bin(x)[3:])
            if x < 2**31:
                try:
                    out.append(d.packet(bits)[1].hex())
                except ValueError:
                    out.append(ERROR)
                bits = []
        return out
    raise ValueError(k)


def serial(k, anns, hz, baud, end):
    data = None
    packet = []
    last = None
    for a, b, x in anns:
        if x == "Start bit":
            start = a
            data = None
        if re.fullmatch("[0-9a-fA-F]{2}", x):
            data = int(x, 16)
        if x == "Frame error" and data is None and k in ("uart", "midi"):
            yield a, ERROR
        if x == "Frame error" and data is not None:
            data = "BREAK" if k == "lin" else ERROR
        if x == "Stop bit" and data is not None:
            if k == "modbus":
                if last and (start - last) * baud > 32 * hz:
                    yield last, "CRC" if checksum(packet) else ERROR
                    packet = []
                packet.append(data if isinstance(data, int) else 0)
                last = b
            yield start, data
            data = None
    if k == "modbus" and last and (end - last) * baud > 32 * hz:
        yield last, "CRC" if checksum(packet) else ERROR


def bitframes(k, anns, hz):
    bits = ""
    last = None
    for a, b, x in anns + [(10**14, 10**14, "end")]:
        if last is not None and (a - last > hz * 0.003 or x not in ("0", "1")):
            if k == "rc5" and len(bits) == 14:
                yield start, (int(bits[2]), int(bits[3:8], 2), int(bits[8:], 2))
            if k == "rc6" and len(bits) >= 22:
                yield start, (int(bits[5]), int(bits[6:14], 2), int(bits[14:], 2))
            if k == "sirc" and len(bits) in (12, 15, 20):
                n = len(bits)
                y = int(bits[::-1], 2)
                yield start, (
                    n,
                    y & 127,
                    (y >> 7) & (255 if n == 15 else 31),
                    y >> 12 if n == 20 else None,
                )
            bits = ""
        if x in ("0", "1"):
            if not bits:
                start = a
            bits += x
            last = b
            if k == "nec" and len(bits) == 32:
                yield start, int(bits[::-1], 2)
                bits = ""
            if k == "xy2-100" and len(bits) == 20:
                yield start, int(bits, 2)
                bits = ""


def expected(k, anns, config, end):
    hz, pins, baud, _ = config
    if k in ("uart", "midi", "lin", "modbus"):
        yield from serial(k, anns, hz, baud, end)
        return
    if k in ("rc5", "rc6", "sirc", "nec", "xy2-100"):
        yield from bitframes(k, anns, hz)
        return
    pending = None
    group = []
    enabled = False
    for a, b, x in anns:
        y = x.split()[-1]
        if k == "wiegand":
            yield a, int(x)
        elif k == "qi":
            yield a, int(x, 16) if re.fullmatch("[a-fA-F0-9]{2}", x) else ERROR
        elif k == "onewire":
            if x == "Reset":
                group = []
                enabled = True
            elif enabled and x.startswith("Bit:"):
                group.append(y)
                if len(group) == 8:
                    yield a, int("".join(group[::-1]), 2)
                    enabled = False
        elif k == "gpib":
            yield a, int(x.lstrip("/"), 16)
        elif k == "flexray":
            if x.startswith("Data byte"):
                group.append(int(y, 16))
            elif x.startswith("Frame CRC"):
                yield a, (
                    bytes(group).hex(),
                    x.split()[2][2:].lower().zfill(6),
                    y == "(OK)",
                )
                group = []
        elif k == "mdio":
            if x.startswith("ST "):
                clause = 22 if "22" in x else 45
            elif x.startswith("OP:"):
                op = {
                    "READ": 2 if clause == 22 else 3,
                    "READINC": 2,
                    "WRITE": 1,
                    "ADDRESS": 0,
                    "ADDR": 0,
                }[y]
            elif x.startswith(("PRTAD:", "PHYAD:")):
                port = int(y)
            elif x.startswith(("REGAD:", "DEVAD:")):
                yield a, ((clause == 22) << 12) + (op << 10) + (port << 5) + int(y)
            elif x.startswith("DATA:"):
                yield a, int(y, 16)
        elif k == "usb":
            if x.startswith(("SETUP", "OUT")):
                pending = x
            elif x.startswith("DATA"):
                data = "".join(x.split("[")[1].split("]")[0].split()).lower()
                if pending == "SETUP ADDR 0 EP 0" and len(data) == 16:
                    yield a, data
                elif pending == "OUT ADDR 0 EP 0" and not data:
                    yield a, "OUT"
                pending = None
            else:
                pending = None
        elif k == "i2c":
            if x.startswith("Start"):
                pending = None
                yield a, "S"
            elif x.startswith(("Data ", "Address ")):
                pending = a, int(y, 16)
            elif x in ("ACK", "NACK") and pending:
                yield pending[0], 2 * pending[1] + int(x == "NACK")
                pending = None
        elif k == "spi":
            yield a, int(x, 16)
        elif k == "ps2":
            if x.startswith("Data:"):
                if pending:
                    yield pending
                pending = a, int(y, 16)
            elif "parity" in x.lower() and pending:
                pending = a, ERROR
        elif k == "dmx512":
            if x.startswith("STARTCODE"):
                enabled = y == "0"
            if x.startswith("DATABYTE") and enabled:
                yield a, int(y)
        elif k == "dali":
            if x.startswith("Startbit"):
                group = []
            elif x.startswith("Reply") and not group:
                yield a, (int(y, 16), 8)
                group.append(0)
            elif x.startswith("Raw data"):
                group.append(int(y, 16))
                if len(group) == 2:
                    yield a, (256 * group[0] + group[1], 16)
        elif k == "dsi" and x.startswith("Data:"):
            yield a, int(y, 16)
        elif k == "caliper" and not x.startswith("timeout"):
            yield a, x
        elif k == "em4100" and x.startswith("Tag:"):
            yield a, y.lower()
        elif k == "am230x":
            if x.startswith("Byte:"):
                group.append(int(y, 16))
            if x.startswith("Checksum:"):
                yield a, (bytes(group[-5:]).hex(), y == "OK")
                group = []
        elif k == "can":
            if x.startswith("Identifier:"):
                ident, ext, rtr, group = int(x.split()[1]), False, False, []
                start = a
            elif x.startswith("Full Identifier"):
                ident, ext = int(x.split()[2]), True
            elif x.startswith("Remote transmission"):
                rtr = "data frame" not in x
            elif x.startswith("Data byte"):
                group.append(int(y, 16))
            elif x.startswith("End of frame"):
                yield start, (ident, bytes(group).hex(), rtr, ext)
            elif "error" in x.lower() or "invalid" in x.lower():
                yield a, ERROR
        elif k == "dcf77" and x.startswith("Bit "):
            i = int(x.split()[1][:-1])
            if i == 0:
                group = []
            if i == len(group):
                group.append(int(y))
                if i == 58:
                    yield a, tuple(group)
        elif k == "cec":
            if x.startswith("0x"):
                pending = int(x, 16)
            if x.startswith("EOM=") and pending is not None:
                yield a, 2 * pending + int(x.endswith("Y"))
                pending = None
        elif k == "maple_bus":
            if "error" in x.lower():
                yield a, ERROR
            elif re.fullmatch("[a-fA-F0-9]{2}", y):
                yield a, int(y, 16)
        elif k == "tdm_audio" and x.startswith("Channel"):
            yield a, int(y, 16)
        elif k == "usb_power_delivery":
            if x.startswith("H:"):
                group = bytearray(int(x[2:], 16).to_bytes(2, "little"))
            elif x.startswith("["):
                group.extend(int(x.split("]")[1], 16).to_bytes(4, "little"))
            elif x == "EOP":
                yield a, group.hex()
                group = []
            elif "wrong" in x.lower() or "error" in x.lower():
                yield a, ERROR

    if k == "ps2" and pending:
        yield pending


def loadref(file, kind, config, end):
    lines = []
    for line in file.read_text().splitlines():
        span, x = line.split(": ", 1)
        a, b = map(int, span.split()[0].split("-"))
        lines.append((a, b, x))
    return list(expected(kind, lines, config, end))


def grade(got, want):
    if not want or not got:
        return "not read"
    if got == want:
        return "full"
    iterator = iter(want)
    return "part" if all(x in iterator for x in got) else "wrong"


def fingerprint(events):
    return sha256(repr(events).encode()).hexdigest()


def trial(f, k):
    config, t, v = read(f)
    lines = f.with_suffix(".rtl").read_text().splitlines()
    clock, cycles = map(int, lines[0].split())
    words = [int(x.split()[1]) for x in lines[1:]]
    got = actual(k, words)
    events = loadref(f.with_suffix(".ref"), k, config, t[-1])
    want = [x for a, x in events]
    result = grade(got, want)
    reason = ""
    if not want:
        reason = "no complete reference output"
    elif not got:
        reason = "no complete RX output"
    elif got != want:
        i = next(
            (i for i, (x, y) in enumerate(zip(got, want)) if x != y),
            min(len(got), len(want)),
        )
        reason = f"event {i}, got {got[i:i+1]}, expected {want[i:i+1]}"
    # Preserve the reference counts and hashes even on a wire override.
    # Each of these has a specific framing explanation in the report.
    if k in ("em4100", "onewire", "i2c") and got and want and got != want:
        from evidence import tag, widths, synchronous

        if k == "em4100":
            wire = list(tag(t, v, config[0]))
        elif k == "onewire":
            wire = list(widths(k, t, v, config[0])) if v[0] == 0 else []
        else:
            wire = list(synchronous(k, t, v))
        if got == wire:
            reason = f"wire full, reference {result}, " + reason
            result = "full"
    if clock > 40000000:
        reason = f"supplement only ({result}) " + reason
        result = "not read"
    return [
        result,
        reason.strip(),
        config,
        clock,
        cycles,
        len(words),
        len(got),
        len(want),
        fingerprint(got),
        fingerprint(want),
    ]


if __name__ == "__main__":
    work = Path(sys.argv[1]) / "work"
    count = Counter()
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(
        "id protocol origin path outcome detail settings clock cycles words received expected rx_sha256 ref_sha256".split()
    )
    for n, r in enumerate(plan):
        if r["decision"] != "select":
            continue
        k = r["protocol"]
        f = work / f"{n}.npz"
        result = ["not read", "untested, no adapter"]
        if f.with_suffix(".rtl").exists() and f.with_suffix(".ref").exists():
            result = trial(f, k)
        elif f.with_suffix(".rtl").exists():
            lines = f.with_suffix(".rtl").read_text().splitlines()
            clock, cycles = lines[0].split()
            result = [
                "not read",
                "decoder exception" if k == "vpw" else "no pinned decoder",
                read(f)[0],
                clock,
                cycles,
                len(lines) - 1,
            ]
        elif not r["path"].endswith(".sr"):
            result = ["not read", "untested file format"]
        count[k, result[0]] += 1
        writer.writerow(
            [n, k, r["origin"], r["path"]] + result + ["-"] * (10 - len(result))
        )
    for k in sorted(set(k for k, r in count)):
        print(
            k,
            *[count[k, x] for x in ["full", "part", "wrong", "not read"]],
            file=sys.stderr,
        )
