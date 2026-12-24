# SPDX-License-Identifier: Apache-2.0
"""Check the bus tapes in the emulator. Send the release through the real SPI RTL."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
from string import hexdigits
import sys

from extract import HERE, identify, require
from release import CASES, RECORD, tape


def model_trials(folder):
    from mimic.store import MimicStore

    def first(records):
        model = MimicStore()
        for i, (pins, mid, flags, addr, data, level, oe) in enumerate(RECORD.iter_unpack(records)):
            require(not mid and flags in (0, 2, 12), "Unexpected bus fields")
            bus = ("w", addr, data) if flags == 2 else ("r", addr) if flags else None
            answer = model.step(pins, bus)
            if flags == 12:
                require(answer == data, f"Wrong emulator read at {i} from {addr}")
            if (level, oe) != (model.pads_out, model.pads_oe):
                return (i, model.pads_out, model.pads_oe)

    for name in CASES:
        packet = (folder / f"{name}.bus").read_bytes()
        got = first(packet)
        require(packet == tape(name)[0] and got is None, f"Emulator error on {name} at {got}")
    for sm, pair in enumerate([(0x0e, 0x33), (0x0f, 0x32), (0x96, 0x33), (0x0f, 0xc9)]):
        packet = (folder / f"fail-sm{sm}.bus").read_bytes()
        got = first(packet)
        require(packet == tape("together", sm)[0] and got == (235, *pair),
                f"Expected emulator mismatch on SM{sm} at 235, found {got}")
    print("Emulator matches 7 tapes and detects 4 faults at clock 235", flush=True)


class Session:
    """One pin per wire per chip clock, SCK = chip clock / 8, SPI mode 0."""

    def __init__(self, packet):
        from mimic import regs as r, isa

        # The input nibble contains reset_n, MOSI, SCK and CSn in that order.
        self.drive = [1]*8 + [9]*8
        self.check = {}  # pre-SCK read sample -> (mask, value, kind)
        self.events = {0: (0, 0, 0)}
        bus = list(RECORD.iter_unpack(packet))
        writes = [(a, d) for _, _, f, a, d, *_ in bus if f == 2]
        reads = [(a, d) for _, _, f, a, d, *_ in bus if f == 12]
        require(len(writes) == 78 and writes[-1][0] == r.CTRL and len(reads) == 6,
                "Missing machine setup or debug reads")
        # During a FIFO clear, the transient RX join disables that TX FIFO.
        self.status = 0xf0
        shifts = [r.sm_reg(i, r.SM_SHIFTCTRL) for i in range(4)]
        for addr, data in writes:
            t = self.send(addr, data, width=2 if addr == r.IMEM_DATA else 4)
            if addr in shifts:
                flag = 1 << (4 + shifts.index(addr))
                joined = data & (1 << r.SHIFTCTRL_FJOIN_RX_LSB)
                self.status = self.status & ~flag if joined else self.status | flag
        require(self.status == 0xf0, "A TX FIFO remains disabled")
        # t indexes the final rising SCK. Three filter clocks to capture
        # the byte, one more for the bus write, then the first active SM.
        self.start = t + 5
        for i, (level, oe) in enumerate([(0, 0), (0x5a, 0xac), (0x5a, 0xac),
                                         (0x0f, 0x33), (0x69, 0x3c)]):
            self.events[self.start+i] = (0, level, oe)
        require(self.drive[t+8:t+16] == [9]*8, "Host not idle at handoff")
        for addr, data in reads:
            self.send(addr, expect=data)

        # With no writers, check each inversion separately. Bit 11 is
        # deliberately high so a leaked level interferes with MISO.
        pos = self.send(r.PAD_OUT_INV, 0xfb8a) + 5
        self.events[pos] = (0xf3, 0xe3, 0x3c)
        pos = self.send(r.PAD_OE_INV, 0x9c) + 5
        self.events[pos] = (0xf3, 0xe3, 0xa0)
        for addr, x in [(r.DBG_PADOUT, 0x69), (r.DBG_PADOE, 0x3c),
                        (r.PAD_OUT_INV, 0xfb8a), (r.PAD_OE_INV, 0x9c)]:
            self.send(addr, expect=x)

        # TX0 not full raises the interrupt. IRQ replaces GPIO10, then
        # yields to a quad FIFO read, then resumes until switched off.
        self.send(r.INTE, 0x10)
        self.irq = self.send(r.SYSCFG, 0xa) + 5
        self.events[self.irq] = (0xf7, 0xe3, 0xa0)
        word = 0x5ac3960f
        self.send(r.sm_reg(0, r.SM_TXF), word)
        for instruction in (isa.encode_pull(), isa.encode_mov(isa.MOVD_ISR, 0, isa.SRC_OSR),
                            isa.encode_push()):
            self.send(r.sm_reg(0, r.SM_INSTR), instruction)
        self.send(r.sm_reg(0, r.SM_RXF), expect=word, quad=True)
        self.send(r.FLEVEL, expect=0)
        pos = self.send(r.SYSCFG, 0) + 5
        self.events[pos] = (0xf3, 0xe3, 0xa0)

    def send(self, addr, value=None, *, width=4, expect=None, quad=False):
        """Record the wire format independently of the existing host SPI adapter."""
        write = value is not None
        require(write != (expect is not None) and 0 <= addr < 128, "Bad access")
        data = (value if write else expect).to_bytes(width, "little")
        for i, octet in enumerate(bytes([addr | int(write) << 7]) + data):
            step = 4 if quad and i else 1
            for shift in range(8-step, -1, -step):
                bits = (octet >> shift) & ((1 << step)-1)
                base = 8 | (bits << 2 if i == 0 or write else 0)
                rise = len(self.drive) + 4
                self.drive.extend([base]*4 + [base+2]*4)
                if not i:
                    # The quad read is the sole command with a nonempty RX FIFO.
                    bit = ((0xf1 if quad else self.status) >> shift) & 1
                    self.check[rise-1] = (8, bit << 3, "status")
                    header = rise
                elif not write:
                    self.check[rise-1] = (15, bits, "quad") if quad else (8, bits << 3, "data")
        self.drive.extend([8]*4 + [9]*8)
        if quad:
            self.quad = range(header + 3, rise + 8 + 2)
        return rise

    def first(self, observed):
        require(len(observed) == len(self.drive), "Incomplete capture")
        for t, word in enumerate(observed):
            if t in self.events:
                high, level, oe = self.events[t]
            if word >> 8 & 255 != level:
                return t, "level"
            if word & 255 != oe:
                return t, "enable"
            dedicated = word >> 16
            mask = 0xf0 if t in self.quad else 0xf7
            if (high ^ dedicated) & mask:
                return t, "dedicated"
            if t in self.check:
                mask, need, field = self.check[t]
                if dedicated & mask != need:
                    return t, field

    def controls(self, observed):
        # Check the observer itself. Every damage must be diagnosed at
        # the exact modified clock, including a late change of both banks.
        t = self.start + 3
        edits = [(t, 1 << 8, "level"), (t, 1, "enable"),
                 (t, observed[t] ^ observed[t-1], "level"),
                 (self.irq, 4 << 16, "dedicated")]
        for kind, bit in [("status", 8), ("data", 8), ("quad", 2)]:
            index = next(i for i, (_, _, field) in self.check.items() if field == kind)
            edits.append((index, bit << 16, kind))
        for i, delta, field in edits:
            bad = observed.copy()
            bad[i] ^= delta
            require(self.first(bad) == (i, field), f"Missed capture error at {i}")
        return len(edits)


def capture(folder, session):
    drive = "".join(f"{x:x}\n" for x in session.drive)
    (folder / "pins.hex").write_text(drive)
    answer = subprocess.check_output(["vvp", "../sim"], cwd=folder, text=True)
    (folder / "observed.txt").write_text(answer)
    return decode(answer)


def decode(answer):
    words = []
    for row in answer.splitlines():
        if row.startswith("pin "):
            _, index, bits = row.split()
            require(int(index) == len(words) and len(bits) == 6 and all(c in hexdigits for c in bits),
                    f"Wrong pin record {row}")
            words.append(int(bits, 16))  # X and Z fail, including unsampled MISO
    return words


def malformed_controls(session):
    trials = ["pin 0 0x0000", "pin 0 00z000", "pin 1 000000", "pin 0 00000"]
    for row in trials:
        try:
            decode(row)
        except ValueError:
            continue
        raise ValueError(f"Bad record accepted {row}")
    try:
        session.first([0]*(len(session.drive)-1))
    except ValueError as error:
        require(str(error) == "Incomplete capture", "Unexpected failure")
    else:
        raise ValueError("Truncated trace accepted")
    return len(trials)+1


def digest(words):
    return sha256(b"".join(w.to_bytes(3, "big") for w in words)).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("tapes", type=Path, help="output from release.py")
    parser.add_argument("out", type=Path, help="fresh directory for SPI tests")
    args = parser.parse_args()
    chip = args.chip.resolve()
    src = chip / "src"
    print(*identify(src))
    sys.path.insert(0, str(chip / "sw"))
    model_trials(args.tapes)
    ok = Session((args.tapes / "together.bus").read_bytes())
    bad = Session((args.tapes / "fail-sm3.bus").read_bytes())
    changed = [i for i, (a, b) in enumerate(zip(ok.drive, bad.drive, strict=True)) if a != b]
    require(len(changed) == 8 and changed[-1] - changed[0] == 7
            and all((ok.drive[i] ^ bad.drive[i]) == 4 for i in changed)
            and [ok.drive[i] & 3 for i in changed] == [0]*4 + [2]*4, "Expected one MOSI bit")
    print("Malformed captures rejected", malformed_controls(ok))
    print("Changed input control covers clocks", changed[0], "to", changed[-1], flush=True)
    work = args.out.resolve()
    work.mkdir()
    package, = src.glob("tt_um_*.v")
    subprocess.run(["iverilog", "-g2012", f"-DCOUNT={len(ok.drive)}", f"-DTOP={package.stem}",
                    f"-I{src}", "-s", "pins", "-o", "sim", HERE / "pins.sv", package, *sorted(src.glob("mimic_*.v"))],
                   cwd=work, check=True)
    for name, session in [("clean", ok), ("wrong", bad)]:
        folder = work / name
        folder.mkdir()
        observed = capture(folder, session)
        print(folder.name, len(observed), "clocks, output SHA-256", digest(observed), flush=True)
        failure = ok.first(observed)
        if name == "clean":
            require(failure is None, f"Unexpected pin mismatch at {failure}")
            print("Handoff on package clock", ok.start+3, "quad", ok.quad, flush=True)
            print(f"Caught {ok.controls(observed)} edited observations, including one clock late", flush=True)
        else:
            require(failure == (ok.start+3, "enable"), f"Wrong mismatch {failure}")
            require(observed[ok.start+3] & 0xffff == 0x0fc9, "Wrong output on damage")
            print("One flipped MOSI bit on SM3 first corrupts OE on clock", ok.start+3)


if __name__ == "__main__":
    main()
