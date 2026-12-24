# SPDX-License-Identifier: Apache-2.0
"""Replace just the direct program change with filtered SPI and replay the actual port RTL."""
from argparse import ArgumentParser
from gzip import compress
import json
from pathlib import Path
from struct import pack, pack_into
import subprocess

from audit_bridge import bus_word, digest, inspect, read
from fast_spi import Streams
from mimic import regs
from mimic.spi import SpiBus
from turnaround import TimedUDP


class Trace:
    """Encode mode-0 clocks. Attach the expected read bits and register events separately.

    Each byte has SCK, CSn and MOSI in bits 0 to 2. Bit 3 requests
    a MISO comparison, bit 4 is the expected answer. Only the first
    three bits go to pins. The hardware generates its own register bus.
    """
    def __init__(self, expected):
        self.expected = expected
        self.pins = bytearray()
        self.events = {}
        self.bus = SpiBus(self.slow, xfer_write=self.fast)

    def fast(self, tx):
        assert tx[0] & 128
        addr = tx[0] & 127
        width = 2 if addr == regs.IMEM_DATA else 4
        assert len(tx) > 1 and (len(tx)-1) % width == 0
        # Last data bit, then three filtered samples. The core takes
        # the registered write strobe on the next edge.
        for i in range(1, len(tx), width):
            word = int.from_bytes(tx[i:i+width], "little")
            if width == 2:
                word *= 0x10001
            clock = len(self.pins) + (i+width)*48 - 3 + 4
            self.events[clock] = (2, addr, word)
        self.send(tx, 6)

    def slow(self, tx):
        addr = tx[0]
        assert tx == bytes([addr]) + bytes(4) and addr < 128
        word = self.expected[addr]
        # The read strobe follows the first data bit. These answers
        # are test expectations. The RTL captures the real word earlier
        # and must send every bit of it correctly over MISO as well.
        self.events[len(self.pins)+64+4+4] = (12, addr, word)
        reply = bytes(1) + word.to_bytes(4, "little")
        self.send(tx, 8, reply)
        return reply

    def send(self, tx, ticks, reply=None):
        half = ticks//2
        for i, byte in enumerate(tx):
            for bit in reversed(range(8)):
                value = (byte >> bit & 1) << 2
                self.pins.extend([value]*half + [value+1]*half)
                if reply is not None and i:
                    self.pins[-half] |= 8 | ((reply[i] >> bit & 1) << 4)
        self.pins.extend([2]*(2*ticks))

    def render(self, pad, lead=0, guard=0):
        self.pins = bytearray([2])*lead + self.pins + bytearray([2])*guard
        blank = pack("<HHBBIHBxxx", 8, 0, 0, 0, 0, pad, 0)
        records = bytearray(blank)*len(self.pins)
        for clock, event in self.events.items():
            pack_into("<BBI", records, (clock+lead)*16+4, *event)
        return records


class Resident(Streams):
    """Use the preloaded pages only if the actual stored image agrees."""
    def __init__(self, bus):
        super().__init__(bus)
        self.images = {}

    def store_page(self, page, program):
        assert 0 <= page < 32 and page not in self.images
        words = program.instructions
        self.images[page] = pack("<32H", *words, *([0]*(32-len(words))))

    def page_hash(self):
        return digest(b"".join(self.images[i] for i in range(32)))


def program(pages_hash, lead_phase):
    addr = regs.sm_reg(2, regs.SM_ADDR)
    plan = Trace({regs.FSTAT: 0x0f000f00, addr: 22, regs.CTRL: 0, regs.MRX_CLOCK: 2})
    host = Resident(plan.bus)
    # Same EP0 completion checks as the direct handoff. All queues
    # are empty and SM2 is awaiting the next token on the idle pair.
    assert host.bus.read(regs.FSTAT) == 0x0f000f00 and host.bus.read(addr) == 22
    host.set_enabled(15, False)
    assert host.bus.read(regs.CTRL) == 0
    host.bus.write(regs.IRQ, 255)
    TimedUDP(host, address=11)
    assert host.page_hash() == pages_hash
    last = max(plan.events)
    assert plan.events[last] == (2, regs.CTRL, 15)
    # Preserve the phase of the six-cycle empty-queue test on SM1.
    lead = (lead_phase-last) % 6
    records = plan.render(8, lead, 24)
    return plan, records


def run(sim, plan, records, start, stop, *, host=b"", common=0, mask=None, fault=None):
    n, m = len(records)//16, len(host)//16
    header = pack("<4s8I", b"BR02", n, start, stop, len(plan.pins), m, common, *(mask or (0, 0)))
    result = subprocess.run([sim], input=header+plan.pins+records+host, capture_output=True)
    if fault is not None:
        assert result.returncode == 1 and (": "+fault+" got ").encode() in result.stderr, result.stderr
        return result.stderr.decode().strip()
    writes = sum(op == 2 for op, _, _ in plan.events.values())
    reads = len(plan.events)-writes
    want = (f"{m} host, {n} device, {common} coupled clocks, "
            f"{writes} writes, {reads} reads, {32*reads} MISO bits identical\n")
    if result.returncode or result.stdout != want.encode():
        raise RuntimeError((result.returncode, result.stdout, result.stderr))
    return want.strip()


def controls(sim):
    """Small independent filtered-port checks on an idle core from reset."""
    plan = Trace({regs.CTRL: 0})
    plan.bus.write(regs.CTRL, 0)
    assert plan.bus.read(regs.CTRL) == 0
    plan.bus.write(regs.IMEM_PTR, 256)
    plan.bus.write_stream(regs.IMEM_DATA, [0x8080, 0x1917, 0x2345])
    records = plan.render(0, 8, 24)
    stop = len(plan.pins)
    checks = {"clean": run(sim, plan, records, 0, stop)}
    bit = 8 + 15*6
    sample = next(i for i, level in enumerate(plan.pins) if level & 8)
    for name, changes, mask, fault in (
            ("filtered CSn spike", [bit], 2, None),
            ("changed MOSI bit", range(bit, bit+6), 4, "MOSI word"),
            ("missing clock pulse", range(bit+3, bit+6), 1, "strobes"),
            ("wrong MISO expectation", [sample], 16, "MISO bit")):
        for pos in changes:
            plan.pins[pos] ^= mask
        checks[name] = run(sim, plan, records, 0, stop, fault=fault)
        for pos in changes:
            plan.pins[pos] ^= mask
    return checks


def replace(host, device, lose):
    original = inspect(host, device, lose=lose)
    d = original["boot"]["device"]["setup"]
    begin = d + original["switch"]
    old_arm = d + original["armed"]
    assert bus_word(device, begin) == (12, 1, 0x0f000f00)
    assert bus_word(device, begin+1) == (12, 0x43, 22)
    last = device[begin*16+4:old_arm*16:16].rindex(2)
    plan, middle = program(original["pages_sha256"], last)
    end = begin + len(plan.pins)
    assert old_arm < end <= d+original["inputs"][0]["window"][0]
    revised = device[:16*begin] + middle + device[16*end:]
    assert len(revised) == len(device)
    return plan, revised, begin


def main():
    from audit_switch import compare
    p = ArgumentParser(description=__doc__)
    p.add_argument("--sim", action="append", type=Path, required=True, help="Vswitch_top, repeatable")
    p.add_argument("--no-loss", action="store_true")
    p.add_argument("--controls-only", action="store_true")
    p.add_argument("--case", type=Path, help="direct full-interval capture directory")
    p.add_argument("--out", type=Path, help="new serial run directory")
    args = p.parse_args()
    for sim in args.sim:
        print(sim, json.dumps(controls(sim), sort_keys=True), flush=True)
    if args.controls_only:
        return
    if args.case is None or args.out is None:
        p.error("supply --case and --out or use --controls-only")
    args.out.mkdir()
    host, device = (read(args.case / (name+".bin.gz")) for name in ("host", "device"))
    plan, records, start = replace(host, device, not args.no_loss)
    (args.out/"switch.bin").write_bytes(plan.pins)
    (args.out/"device.bin.gz").write_bytes(compress(records, compresslevel=2, mtime=0))
    receipt = compare(host, device, records, plan.pins, not args.no_loss)
    for sim in args.sim:
        result = run(sim, plan, records, start, len(records)//16 - 3, host=host,
                     common=receipt["coupled_clocks"], mask=receipt["masked"])
        print(sim, result, flush=True)
    text = json.dumps(receipt, indent=2)
    (args.out/"switch.json").write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
