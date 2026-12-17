"""Assemble the shipped sources, extract driver settings and run SBY here."""
import argparse
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
SW = HERE.parents[2] / "sw"
sys.path.insert(0, str(SW))

from mimic.asm import assemble
from mimic.drivers.i2c_target import I2CTarget
from mimic.drivers.onewire_device import OneWireDevice
from mimic.host import Host, ModelBus
from mimic.model import Mimic
from mimic.paths import span

BUILD = HERE / "build"


def load(case, extra=0):
    """Insert exactly one instruction, if requested. Reassemble to relocate jumps."""
    i2c = case == "i2c"
    source = "i2c_target" if i2c else "onewire_device"
    text = (SW / "examples" / (source + ".pio")).read_text()
    if extra:
        before = "    jmp ours " if i2c else "    set pindirs, 1   [29]"
        assert text.count(before) == 1
        text = text.replace(before, f"    nop [{extra - 1}]\n" + before)
    programs = assemble(text)
    model = Mimic()
    host = Host(ModelBus(model, pads=lambda: 3))
    if i2c:
        I2CTarget(host, programs, 0, 0x3a)
        prog, sm = programs[source], model.sm[1]
    else:
        OneWireDevice(host, 0, programs, 0, 1_000_000, bytes(8))
        prog, sm = programs["onewire_cmd"], model.sm[0]
    assert sm.index == int(i2c) and sm.wdt_limit == 0
    assert sm.y == (0x74 if i2c else 0x33000000)
    words = model.imem[sm.index]
    assert words[:len(prog.instructions)] == list(prog.instructions)
    model.sm_enable = 1 << sm.index
    return prog, model, sm


def image(out, model, sm, prefix=""):
    words = model.imem[sm.index]
    print(f"localparam [4:0] {prefix}ENTRY = {sm.pc};", file=out)
    for reg in ("clkdiv", "execctrl", "shiftctrl", "pinctrl", "extctrl"):
        print(f"localparam [31:0] {prefix}{reg.upper()} = 32'h{getattr(sm, reg):08x};", file=out)
    print(f"localparam [511:0] {prefix}ROM = 512'h" +
          "".join(f"{w:04x}" for w in reversed(words)) + ";", file=out)


def response(model, index, limit):
    """Count the first raw sample as clock one. Return the executed path too."""
    sm = model.sm[index]
    path = []
    for age in range(1, limit + 1):
        if not sm.div_cnt and not sm.delay:
            path.append(sm.pc)
        model.step(1)  # master releases data, SCL low
        if model.pads_oe & 1:
            assert not model.pads_out & 1
            return age, tuple(path)
    return None, tuple(path)


def i2c_paths(prog, initial, sm, extra):
    # span follows both sides of !OSRE even with eight bits shifted out.
    # The model resolves this, IRQ and X!=Y from the actual address prefix.
    fall = prog.labels["bit"] + 3
    write = span(prog, fall, prog.labels["bit"], x=0)
    read = span(prog, fall, prog.labels["less"] + 1, x=0)
    paths = {"read": set(), "write": set(), "miss": set()}
    assert sm.clkdiv == 1 << 16
    for byte in range(256):
        # Y is even. For a given byte, every non-match takes both X!=Y
        # branches, so flipping one address bit represents all misses.
        for miss in (False, True):
            m = deepcopy(initial)
            m.sm[sm.index].y = (byte & 0xfe) ^ (2 if miss else 0)
            m.irq = 1 << 4
            for _ in range(16):
                m.step(2)
            previous = 0
            for shift in reversed(range(8)):
                bit = (byte >> shift) & 1
                for tick in range(30):
                    m.step(previous if tick < 5 else bit)
                for _ in range(18):
                    m.step(2 | bit)
                previous = bit
            assert not m.pads_oe & 1
            kind = "miss" if miss else "read" if byte & 1 else "write"
            paths[kind].add(response(m, sm.index, 24))
    assert all(len(group) == 1 for group in paths.values())
    ages = {kind: next(iter(group))[0] for kind, group in paths.items()}
    assert ages == {"read": 12, "write": 15 + extra, "miss": None}
    assert read.most + 3 == ages["read"] and write.most + 3 == ages["write"]
    print(f"  I2C span read/write {sorted(read.times)}/{sorted(write.times)} ticks")
    for kind, group in paths.items():
        age, pcs = next(iter(group))
        if age is None:
            print(f"  {kind}: no drive in 24 clocks")
        else:
            print(f"  {kind}: {age} clocks, PCs {pcs}")


def presence_paths(prog, initial, sm, extra):
    wait = prog.public["reset"] + 1
    drive = wait + 2 + bool(extra)
    walk = span(prog, wait, drive)
    assert walk.ways == 1 and walk.most == 17 + extra
    assert sm.clkdiv == 2 << 16
    ages = set()
    for idle in (0, 1):  # both phases of the free-running divider
        m = deepcopy(initial)
        for _ in range(idle):
            m.step(1)
        for _ in range(480):
            m.step(0)
        seen = set()
        # Only this SM runs. No FIFO, bus or coder activity during reset.
        # Stop when another clock low would repeat the entire relevant state.
        while True:
            state = (tuple(vars(m.sm[sm.index]).values()), m.sync0, m.sync1,
                     m.irq, m.pads_out, m.pads_oe)
            if state in seen:
                break
            assert len(seen) < 1000 and not m.pads_oe & 1
            seen.add(state)
            age, path = response(deepcopy(m), sm.index, 70)
            assert path[-1] == drive
            ages.add(age)
            m.step(0)
        print(f"  idle {idle}: {len(seen)} distinct release states")
    # Two synchroniser clocks, 0/1 until tick, possibly a two-clock
    # watchdog detour, and one clock to observe the committed pin.
    assert ages == {3 + 2 * walk.most + offset for offset in range(4)}
    print(f"  1-Wire span {walk.most} ticks, response {sorted(ages)} clocks")


def check(task, config="deadline", failure=None, covers=()):
    start = time.monotonic()
    result = subprocess.run(["sby", "-f", "-d", f"build/{task}", f"{config}.sby", task],
                            cwd=HERE, stdout=subprocess.PIPE, text=True)
    if result.returncode:
        print(result.stdout)
        result.check_returncode()
    status = (BUILD / task / "status").read_text().split()[0]
    # Reject an unrelated earlier assertion failure on the witness waveform.
    if failure is not None:
        assert status == "FAIL" and f"reachable at bound k = {failure} " in result.stdout, task
    else:
        assert status == "PASS", task
        if covers:
            for bound in covers:
                assert f"reachable at bound k = {bound} " in result.stdout, task
        else:
            assert "successful proof by k-induction" in result.stdout, task
    print(f"  {task} {status} in {time.monotonic() - start:.2f} s", flush=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so that model checks are enabled")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", choices=["i2c", "ow", "spi", "usb", "can"])
    only = parser.parse_args().case
    BUILD.mkdir(exist_ok=True)
    failures = {"i2c_nop": 421, "i2c_late": 427, "ow_nop": 565, "ow_late": 585}
    for case, enumerate_paths, late in (("i2c", i2c_paths, 8), ("ow", presence_paths, 12)):
        if only and case != only:
            continue
        for suffix, extra in (("", 0), ("_nop", 1), ("_late", late)):
            name = case + suffix
            prog, model, sm = load(case, extra)
            with (BUILD / f"{name}.vh").open("w") as out:
                image(out, model, sm)
            print(f"{name} ({len(prog.instructions)} words)", flush=True)
            enumerate_paths(prog, model, sm, extra)
            check(name, failure=failures.get(name))
            if not extra:
                check(case + "_cover", covers=(418, 421) if case == "i2c" else (565,))

    if only in (None, "spi"):
        import spi_reply

        for name, extra in (("spi", 0), ("spi_nop", 1)):
            with (BUILD / f"{name}.vh").open("w") as out:
                spi_reply.prepare(out, image, extra)
        check("spi", "spi")
        check("spi_cover", "spi", covers=(52, 136))
        check("spi_nop", "spi", failure=45)
        check("spi_fast", "spi", failure=135)
        check("spi_short", "spi", failure=135)

    if only in (None, "usb"):
        import usb_reply

        for name, extra in (("usb", 0), ("usb_nop", 1), ("usb_late", 12)):
            print(name, flush=True)
            with (BUILD / f"{name}.vh").open("w") as out:
                usb_reply.prepare(out, image, extra)
        check("usb", "usb_reply")
        check("usb_cover", "usb_reply", covers=(165, 166))
        check("usb_nop", "usb_reply", failure=165)
        check("usb_late", "usb_reply", failure=177)

    if only in (None, "can"):
        import can_ack

        for name, late in (("can", False), ("can_late", True)):
            with (BUILD / f"{name}.vh").open("w") as out:
                can_ack.prepare(out, image, late)
        check("can", "can_ack")
        can_ack.check_slot()
        check("can_cover", "can_ack", covers=(32,))
        check("can_early", "can_ack", failure=26)
        check("can_late", "can_ack", failure=21)
