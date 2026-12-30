#!/usr/bin/env python3
"""Everything the front page shows, computed here: python3 web/front/make.py > web/front/data.json

usb    the chip's reference model as a low-speed USB device. A modelled computer
       sends its first request. Once as it should be, and once for every bit of
       the request and its checksum with the two wires swapped during that bit.
       The page keeps the good run and, for every damaged bit, whether the chip
       answered.
pico   what a real Pico W put on two pins (readings of December 26), beside what
       the chip's model puts there with the same program and settings.
four   four protocols at the same time, one on each machine.
"""
import csv
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "sw"), str(ROOT / "sw/examples"), str(ROOT / "sw/tests")]

import demos  # noqa: E402
from mimic import peers_usb  # noqa: E402
from mimic.drivers.usb_device import Control, UsbDevice  # noqa: E402
from mimic.sim import Sim  # noqa: E402

BIT = 16                    # clocks of the chip in one USB bit, at 24 MHz
REST, END = (0, 1), (0, 0)  # the two wires D+ and D- between and at the end of packets


def runs(samples):
    out, last = [], None
    for i, v in enumerate(samples):
        if v != last:
            out.append([i, v])
            last = v
    return out


class Enough(Exception):
    pass


def usb(damaged=None):
    """The first exchange. `damaged` is a bit of the request packet."""
    seen, state, packet = [], {}, {"n": 0, "at": None, "last": REST, "end": None}
    computer = peers_usb.Host(peers_usb.enumerate_device([], 0x2C), BIT * 1.0025)

    def wires():
        model = state.get("model")
        chip = [None, None]
        if model is not None:
            chip = [(model.pads_out >> p) & 1 if (model.pads_oe >> p) & 1 else None for p in (2, 3)]
        drives = chip != [None, None]
        p, m = (computer.clock((chip[0] or 0, chip[1] or 0) if drives else None)
                if "ready" in state else REST)
        now, value = len(seen), (p, m)
        if state.get("quiet") and not drives:       # after the reset, count the computer's packets
            if packet["at"] is None and value == (1, 0):
                packet.update(n=packet["n"] + 1, at=now)
            elif packet["at"] is not None and value == REST and packet["last"] == END:
                if packet["n"] == 2:
                    packet["end"] = now
                packet["at"] = None
        elif value == REST and packet["last"] == END:
            state["quiet"] = True
        packet["last"] = value
        if packet["n"] == 2 and packet["at"] is not None and value != END:
            if damaged is not None and int((now - packet["at"]) / (BIT * 1.0025)) == damaged:
                p, m = m, p
            packet["bits"] = int((now - packet["at"]) / (BIT * 1.0025)) + 1
        p, m = (p if chip[0] is None else chip[0]), (m if chip[1] is None else chip[1])
        if packet["n"] == 2 and packet["at"] == now:
            state["data"] = now
        if packet["n"] == 1 and "token" not in state and packet["at"] is not None:
            state["token"] = now
        seen.append((p, m, int(drives)))
        if packet["end"] and now > packet["end"] + 26 * BIT:
            raise Enough
        return p << 2 | m << 3

    sim = Sim(pads=wires)
    state["model"] = sim.model
    device = UsbDevice(sim.host, demos.programs("usb_device"), 2, clk_hz=24e6, addr=0)
    control = Control(device, demos.USB_DESCRIPTORS)
    state["ready"] = True
    del seen[:]
    try:
        for _ in range(2000):
            sim.run(640)
            control.poll()
    except Enough:
        pass
    start = state["token"] - 3 * BIT
    cut = seen[start:]
    answer = next((i for i, s in enumerate(cut) if s[2] and s[0]), None)
    end = packet["end"] - start
    return {"dp": runs([s[0] for s in cut]), "dm": runs([s[1] for s in cut]), "chip": runs([s[2] for s in cut]),
            "token": 3 * BIT, "data": state["data"] - start, "end": end, "length": len(cut), "bits": packet["bits"],
            "answer": answer, "after": None if answer is None else round((answer - end) / (BIT * 1.0025), 1)}


PROGRAMS = {            # number in sources.csv: what a visitor may know it as
    24: "SPI", 17: "Manchester coding", 4: "APA102, an LED", 7: "Differential Manchester", 28: "Square wave",
}


def words(path):
    table = {}
    for line in (ROOT / "verif/silicon/public" / path).read_text().splitlines():
        if not line[:1].isdigit():
            continue
        f = line.replace("|", " ").split()
        table.setdefault(int(f[0]), []).append([int(x) for x in f[1:]])
    return table


def pins(eight):
    pairs = [w >> s & 3 for w in eight for s in range(30, -1, -2)]
    return [runs([p >> b & 1 for p in pairs]) for b in (0, 1)]


def pico():
    names = {int(r["id"]): r for r in csv.DictReader((ROOT / "verif/silicon/public/sources.csv").open())}
    real, model, out = words("readings-2026-12-26.txt"), words("expected.txt"), []
    for number, title in PROGRAMS.items():
        source, row = names[number], real[number * 10]
        first, second, ours = row[0][1:9], row[1][1:9], model[number * 10][0][:8]
        out.append({"title": title, "program": source["program"], "same": first == second == ours,
                    "source": f"https://github.com/{source['repository']}/blob/{source['commit']}/{source['path']}",
                    "pico": pins(first), "mimic": pins(ours)})
    return out


def four():
    """The desk of sw/tests/test_together.py, with its checks."""
    import test_together as t
    made = []

    class Kept(Sim):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            made.append(self)

    t.Sim = Kept
    t.test_parallel_outputs("uart+spi+dmx+ps2")
    sim = made[0]
    lines = {"UART": [("data", sim.wave(8))], "SPI": [("clock", sim.wave(10)), ("data", sim.wave(9))],
             "DMX, stage lights": [("data", sim.wave(11))],
             "PS/2, a keyboard": [("clock", sim.line(1)), ("data", sim.line(0))]}
    n = len(sim.out)
    busy = [i for name, rows in lines.items() for _, w in rows for i in range(1, n) if w[i] != w[i - 1]]
    a = max(0, min(b for b in busy if b > 500) - 500)
    b = min(n, max(busy) + 500)
    return {"length": b - a, "clock_mhz": 48,
            "rows": [{"name": k, "wires": [[w, runs(v[a:b])] for w, v in rows]} for k, rows in lines.items()]}


def main():
    good = usb()
    assert good["bits"] == 96 and good["answer"]            # sync, type, eight bytes, CRC-16
    answers = []
    for i in range(16, 96):
        bad = usb(i)
        assert (bad["data"], bad["end"]) == (good["data"], good["end"])
        answers.append(int(bad["answer"] is not None))
    data = {"usb": dict(good, damaged=answers), "pico": pico(), "four": four()}
    data["four"]["length"] = 11600                          # the part in which all four are busy
    for row in data["four"]["rows"]:
        for wire in row["wires"]:
            wire[1] = [r for r in wire[1] if r[0] < 11600]
    json.dump(data, sys.stdout, separators=(",", ":"))


if __name__ == "__main__":
    main()
