# SPDX-License-Identifier: Apache-2.0
"""Reproduce the E1 delay after a watchdog redirect, without modifying either RTL."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

from extract import identify, require
from release import RECORD
from transfer import stage

# Addresses are the chip's register numbers. SET PINDIRS 1 marks the
# recovery tick by enabling the driver of bit 0. Levels stay zero.
CTRL, DEBUG, IRQ, IMEM_PTR, IMEM_DATA = 0, 2, 4, 15, 16
DIV, PC, EXEC, PINS, EXT, STATE, LIMIT = 0x20, 0x23, 0x24, 0x25, 0x28, 0x2d, 0x2e
MARK, MEASURED = 0xe081, 64


def build(mode, first, ticks=1, peer=False, paused=False, boundary=False):
    # Start from reset. Divider one and wrap 31 unless paused.
    writes = [(0x6a,mode), (PINS,1 << 26)]
    if not peer or boundary:
        writes += [(LIMIT,ticks-1), (EXT,0x40050000)]  # Exact watchdog vector 2
    if peer:
        # On tick 4 SM1 clears the flag. Both machines use the same
        # instruction addresses and words, starting at 0 and 4.
        words = [first, MARK, 2, 3, 0xa342, 0xc044, 6]
    else:
        # Address 1 traps normal completion.
        words = [first, 1, MARK, 3]
    writes += [(IMEM_PTR, 0x300 if peer else 0x100)]
    writes += [(IMEM_DATA,w) for w in words]
    if peer:
        writes += [(EXEC+16, 4)]
    if paused:
        # Enter NOP[31], disable before the second tick, force WAIT 1 IRQ 4.
        # When the watchdog fires, the machine is still disabled.
        writes += [(DIV,62500 << 16), (CTRL,0x101), (CTRL,0), (EXEC,0x20c4), (DIV,1 << 16)]
    rows = bytearray()
    for address, value in writes:
        rows += RECORD.pack(0,0,2,address,value,0,0) + bytes(2*RECORD.size)
    rows += RECORD.pack(0,0,2,CTRL,0x303 if peer else 0x101,0,0)
    return bytes(rows)


def finish(setup, marker, reads=None):
    data = bytearray(setup)
    for t in range(42):
        addr, value = (reads or {}).get(t, (0,0))
        data += RECORD.pack(0,0,12 if addr else 0,addr,value,0,int(t >= marker))
    return bytes(data)


def check(sim, data, first_failure):
    answer = subprocess.run([sim], input=data, stdout=subprocess.PIPE)
    if first_failure is None:
        text = f"{len(data)//RECORD.size} clocks identical\n"
    else:
        text = (f"clock {first_failure}: the Verilog drives 0x0000 (enables 0x00), "
                "the model drove 0x0000 (0x01)\n")
    require(answer.returncode == int(first_failure is not None) and answer.stdout == text.encode(),
            f"Unexpected result {answer.stdout!r}")


def model(data):
    from mimic.store import MimicStore
    b = MimicStore()
    for i, (pins, _, f, a, word, level, oe) in enumerate(RECORD.iter_unpack(data)):
        bus = ("w", a, word) if f == 2 else ("r",a) if f else None
        result = b.step(pins, bus)
        if f == 12:
            require(result == word, f"Different model answer at {i}")
        if (b.pads_out, b.pads_oe) != (level, oe):
            return i
    return None


def run(c2, e1, save):
    variant, source = identify(c2 / "src")
    require(variant == "c2", "Expected C2 baseline")
    target = stage(e1)
    sys.path.insert(0, str(e1 / "sw"))
    if save:
        save.mkdir()
    digest = sha256()
    accepted, caught = {}, {}
    sim = Path("verif/replay/obj_dir/Vreplay_top")

    def trial(name, chip, setup, marker, reads=None, earlier=None):
        data = finish(setup, marker, reads)
        if save:
            (save / (name + ".bus")).write_bytes(data)
        check(chip / sim, data, None)
        if chip == e1:
            require(model(data) is None, f"Model disagreement on {name}")
        accepted[name] = marker
        digest.update(data)
        if earlier is not None:
            sample = finish(setup, earlier, reads)
            fault = len(setup)//RECORD.size + earlier
            check(chip / sim, sample, fault)
            require(model(sample) == fault, f"Missed early forecast on {name}")
            caught[name] = earlier

    trial("c2", c2, build(0,0xdf24), 1)
    trial("e1-off", e1, build(0,0xdf24), 1)
    trial("e1-wait-1-irq", e1, build(MEASURED,0x3fc4), 1)
    trial("e1-delay0", e1, build(MEASURED,0xc024), 2)
    trial("e1-delay1", e1, build(MEASURED,0xc124), 3)
    trial("e1-delay31", e1, build(MEASURED,0xdf24), 33, earlier=2)
    trial("e1-five-polls", e1, build(MEASURED,0xdf24,5), 37, earlier=6)
    # Reads are before rising edges. The delay is 29 two ticks after
    # seeing the vector in ADDR. This companion uses the identical writes.
    trial("e1-diagnostic", e1, build(MEASURED,0xdf24), 33, {
        1:(STATE,0x041f2000), 2:(PC,2), 3:(DEBUG,0x10000000), 4:(STATE,0x001d2000),
        32:(STATE,0x00012000), 33:(PC,2), 34:(PC,3)})
    for delay in (0, 31):
        word = 0xc024 | delay << 8
        trial(f"c2-release{delay}", c2, build(0,word,peer=True), 6 + delay)
        trial(f"e1-release{delay}", e1, build(MEASURED,word,peer=True), 6 + delay,
              earlier=5 + delay)
    trial("e1-release-diagnostic", e1, build(MEASURED,0xdf24,peer=True), 37, {
        1:(PC,1), 4:(IRQ,16), 5:(IRQ,0), 6:(STATE,0x001f2000), 7:(STATE,0x001e2000)})
    # Exact timeout due on t5, but the flag is already clear. Normal
    # completion must keep the delay. A timeout would park in JMP 2.
    for name, chip, mode, ticks in (("c2",c2,0,6), ("e1",e1,MEASURED,5)):
        trial(name + "-last-tick", chip, build(mode,0xdf24,ticks,peer=True,boundary=True), 37,
              {4:(IRQ,16), 5:(IRQ,0), 6:(DEBUG,0), 7:(PC,1), 37:(PC,1)})
    trial("c2-force", c2, build(0,0xbf42,paused=True), 0)
    trial("e1-force", e1, build(MEASURED,0xbf42,paused=True), 31,
          {0:(PC,2), 1:(DEBUG,0x10000000), 2:(STATE,0x001d2000)}, earlier=0)
    return dict(c2=source, e1=target, first_driven_tick=accepted,
                rejected_early_tick=caught, accepted_tapes_sha256=digest.hexdigest())


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("c2", type=Path)
    p.add_argument("e1", type=Path)
    p.add_argument("--save", type=Path, help="save the checked tapes to a fresh directory")
    args = p.parse_args()
    print(json.dumps(run(args.c2.resolve(), args.e1.resolve(), args.save), indent=2))
