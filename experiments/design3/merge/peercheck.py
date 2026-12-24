# SPDX-License-Identifier: Apache-2.0
"""Read D3K raw counters or rehearse the exact optional MicroPython script."""
import argparse
from contextlib import redirect_stdout
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import re
import subprocess
import sys

import peer
from recovery import CTRL, DATA, EXEC, IRQ, PC, PTR, RECORD, Tape, identity, replay
from extract import HERE, require

sys.path.insert(0, str(HERE.parent / "interruption"))
from rehearse import Port, clean, reject
from rule import Bus, Rule

MASK = 0xffffffff
CASES = {"n4": 0xa442, "n5": 0xa542, "w0": 0xc024, "w1": 0xc124, "w31": 0xdf24}


def prediction(poll):
    return {f"s{sm}-{case}": (int(case[1:]) + int(poll) if case.startswith("w")
                             else int(case == "n5"))
            for sm in range(2) for case in CASES}


def read(text):
    lines = text.splitlines()
    require(len(lines) == 22 and lines[0] == "D3K RP2040 1" and lines[-1] == "D3K END 020",
            "Incomplete D3K")
    delta = {}
    for j, label in enumerate(prediction(False)):
        pair = []
        for k, role in enumerate(("wait", "peer")):
            i = 2*j + k + 1
            match = re.fullmatch(f"D3K {i:03d} {label}-{role} ([0-9a-f]{{8}})", lines[i])
            require(match, f"Wrong D3K row {i}")
            value = int(match[1], 16)
            require(MASK - value >= 64, "Too few decrements")
            pair.append(value)
        diff = pair[0] - pair[1]
        if "-n" in label:
            require(diff == prediction(False)[label], "Counter control failed")
        delta[label] = diff
    timing = ("poll" if delta == prediction(True) else
              "immediate" if delta == prediction(False) else "other")
    return dict(release=timing, difference=delta)


class PeerBus(Bus):
    def _execute(self, s, word, via_slot, forced):
        if word == 0xc044:  # IRQ CLEAR 4, ordinary one-cycle retirement
            self.clear |= 16
            word = 0xa042
        super()._execute(s, word, via_slot, forced)


class Harness(Port):
    def __init__(self, fault=None, poll=True):
        super().__init__(fault)
        bus = PeerBus(Rule(release_poll=poll), pause=160)
        bus.sm, bus.debug = self.bus.sm, self.bus.debug
        self.bus = bus

    def __setitem__(self, address, data):
        offset = address - peer.BASE - peer.MEM
        if 0 <= offset < 32 and offset % 4 == 0:
            # No GPIO instruction can enter the program. PIO0 uses
            # one shared memory for both machines.
            valid = (set(CASES.values()), {0x0041}, {2}, {3}, {0xa342},
                     {0xc044}, {0x0046}, {7})
            require(data == 0 or data in valid[offset//4], "Wrong instruction")
            self.writes += 1
            self.bus.write(peer.MEM + offset, data)
        else:
            super().__setitem__(address, data)

    def sleep_us(self, us):
        if self.bus.mem[0] == 0xc024:
            if self.fault == "irq-interrupt":
                require(self.bus.irq == 16, "Did not interrupt a live IRQ")
                raise KeyboardInterrupt
            if self.fault == "lost-clear":
                self.bus.mem[5] = 5
        super().sleep_us(us)


def capture(port):
    out = StringIO()
    with redirect_stdout(out):
        peer.board(port, port, "RP2040")
    return out.getvalue()


def audit():
    raw = Path(peer.__file__).read_bytes()
    require(raw.isascii() and b"\x00" not in raw, "Unsafe script text")
    examples = {}
    for poll in (False, True):
        port = Harness(poll=poll)
        text = capture(port)
        clean(port)
        decoded = read(text.replace("\n", "\r\n"))
        require(decoded["difference"] == prediction(poll), "Wrong synthetic result")
        examples[decoded["release"]] = decoded["difference"]
    reject(lambda: read(text.rsplit("D3K", 1)[0]), ValueError, "Incomplete")
    reject(lambda: read(text.replace("s0-w0-wait", "s1-w0-wait")), ValueError, "Wrong D3K")
    reject(lambda: read(text.replace(text.splitlines()[1][-8:], "ffffffff", 1)),
           ValueError, "Too few")
    reject(lambda: read(text.replace(text.splitlines()[1][-8:], "00000000", 1)),
           ValueError, "Counter control")
    damaged = text.splitlines()
    damaged[5] = damaged[5][:-8] + "00000001"
    require(read("\n".join(damaged))["release"] == "other", "Coerced unpredicted timing")

    for fault, error, message in [
        ("irq-interrupt", KeyboardInterrupt, ""), ("lost-clear", RuntimeError, "loop"),
        ("counter", RuntimeError, "counter advances"), ("short", RuntimeError, "issue window"),
        ("wrap", RuntimeError, "wrap")]:
        port = Harness(fault)
        reject(lambda: capture(port), error, message)
        clean(port)
    for name in ("part", "mux", "irq", "active", "sticky"):
        port = Harness()
        if name == "part":
            port.values[0x40000000] = 0
        elif name == "mux":
            port.values[0x40014004 + 8*29] = 6
        elif name == "irq":
            port.bus.irq = 16
        elif name == "active":
            port.bus.enable = 1
        else:
            port.bus.sm[0].execctrl |= 1 << 17
        reject(lambda: capture(port), RuntimeError)
        require(port.writes == 0, "Touched a busy or unsupported board")
    return dict(script_sha256=sha256(raw).hexdigest(), synthetic=examples,
                malformed_or_unpredicted=5, cleanup_after_failure=5, refused_before_writes=5)


def native(chip, version):
    # On the uncut core we can check X directly after both machines
    # stop. Derive the two absolute counts from a fixed run length.
    tree = identity(chip, version)
    tape = Tape(version != "c2", False)
    n = 160
    fault = None
    for sm in (0, 1):
        for case, word in CASES.items():
            tape.write(CTRL, 0x30)
            tape.write(IRQ, 0xff)
            tape.write(PTR, 0x300)
            for w in (word, 0x0041, 2, 3, 0xa342, 0xc044, 0x0046, 7):
                tape.write(DATA, w)
            for k in (0, 1):
                for cmd in (0xa02b, 0 if k == sm else 4):
                    tape.write(EXEC + k*16, cmd)
                    tape.clock()
            tape.write(CTRL, 0x303)
            for _ in range(n-1):
                tape.clock()
            tape.write(CTRL, 0)
            tape.read(PC + sm*16, 1)
            tape.read(PC + (1-sm)*16, 6)
            tape.read(IRQ, 0)
            peer_x = MASK - (n - 5)
            extra = prediction(True)[f"s{sm}-{case}"]
            if sm == 0 and case == "w0":
                fault = len(tape.data) // RECORD.size
            tape.read(0x29 + sm*16, peer_x + extra)
            tape.read(0x29 + (1-sm)*16, peer_x)
    replay(chip, tape)
    # Forecast one extra decrement on release. No drive or program changes.
    bad = bytearray(tape.data)
    i = fault*RECORD.size
    bad[i:i+RECORD.size] = RECORD.pack(0, 0, 12, 0x29, peer_x, 0, 0)
    response = subprocess.run([chip / "verif/replay/obj_dir/Vreplay_top"], input=bad,
                              stdout=subprocess.PIPE)
    expected = (f"clock {fault}: read of 0x29: the Verilog answers 0x{peer_x + 1:08x}, "
                f"the model answered 0x{peer_x:08x}\n")
    require(response.returncode == 1 and response.stdout == expected.encode(), "Timing control")
    return dict(src=tree, clocks=len(tape.data)//RECORD.size, sha256=sha256(tape.data).hexdigest(),
                rejected_immediate_release=fault)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group()
    group.add_argument("--capture", type=Path, help="only the D3K section including both markers")
    group.add_argument("--rtl", type=Path, help="staged c2/e1/e2 folders with compiled replay")
    args = p.parse_args()
    if args.capture:
        result = read(args.capture.read_text(encoding="ascii"))
    else:
        result = audit()
        if args.rtl:
            result["rtl"] = {v: native(args.rtl / v, v) for v in ("c2", "e1", "e2")}
    print(json.dumps(result, indent=2))
