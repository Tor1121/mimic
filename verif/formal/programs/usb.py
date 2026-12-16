"""USB reply checks. Run in this directory with OSS CAD Suite on PATH."""
from copy import deepcopy
from itertools import product
import subprocess
import sys
import time

from run import BUILD, HERE, SW, Host, ModelBus, Mimic, assemble, span
from mimic.drivers import usb_device as usb


def images(fs, ack, mutant=False):
    src = (SW / "examples/usb_device.pio").read_text()
    if mutant:
        assert src.count("\ngo:\n") == 1
        src = src.replace("\ngo:\n", "\ngo:\n    nop [15]\n")
    progs = assemble(src)
    model = Mimic()
    dev = usb.UsbDevice(Host(ModelBus(model, pads=lambda: 2)), progs, int(fs),
                        48_000_000 if fs else 24_000_000, full_speed=fs)
    dev.queue("DATA0")
    loaded = (usb._full_speed_programs if fs else usb._low_speed_programs)(progs)
    rx = loaded["usb_data" if ack else "usb_in"]
    hs = loaded["usb_hs"]
    for p, index in ((rx, 1 if ack else 2), (hs, 3)):
        assert model.imem[index][:len(p.instructions)] == p.instructions
    return model, rx, hs


def generate(task):
    fs = task.startswith("fs")
    ack = not task.endswith("_in")
    mutant = task.endswith("_late")
    shortest, limit = 16, 104
    if fs:
        shortest, limit = 3, 26
        if task in ("fs_ack", "fs_late"):
            shortest = 8
        elif task == "fs_in":
            shortest = 4
        elif task in ("fs_short", "fs_seven"):
            limit = 30
    m, _, _ = images(fs, ack, mutant)
    BUILD.mkdir(exist_ok=True)
    with (BUILD / f"{task}.vh").open("w") as out:
        print(f"localparam FS = 1'b{int(fs)}, ACK = 1'b{int(ack)};", file=out)
        print(f"localparam SHORTEST = {shortest}, LONGEST = {9 if fs else 36};", file=out)
        print(f"localparam MINIMUM = {8 if fs else 32}, LIMIT = {limit};", file=out)
        for name, index in (("RX", 1 if ack else 2), ("HS", 3)):
            sm = m.sm[index]
            for reg in ("clkdiv", "execctrl", "shiftctrl", "pinctrl", "extctrl", "wdt_limit", "y", "isr"):
                size = 24 if reg == "wdt_limit" else 32
                print(f"localparam [{size-1}:0] {name}_{reg.upper()} = {size}'h{getattr(sm,reg):x};", file=out)
            print(f"localparam [511:0] {name}_ROM = 512'h" +
                  "".join(f"{w:04x}" for w in reversed(m.imem[index])) + ";", file=out)


def simulate(initial, kind, width, pc, delay, prev, phase, handoff):
    """Start two samples into SE0. Count through the registered pad change."""
    m = deepcopy(initial)
    ack = kind == "ACK"
    i = 1 if ack else 2
    m.sm_enable = (1 << i) | (1 << 3)
    s = m.sm[i]
    s.pc, s.delay, s.div_cnt, s.sync_prev = pc, delay, phase, prev
    m.sm[3].div_cnt = handoff
    m.sync0 = m.sync1 = s.wdt_cnt = 0
    m.match_q = prev
    m.irq = (kind == "STALL") << 6
    if ack:
        s.x = s.y = 0xffffffff
        m.crc_owner = 1
        m.vpin_out = 5
        m.crc_was_en = 1
        m.crc_reg = m.crc_res[1]
        assert m.crc_ok
    else:
        s.isr = s.y
        if kind != "DATA":
            m.fifo[i].tx.clear()

    for t in range(2, width + 180):
        assert m.pads_oe & 3 in (0, 3)
        if m.pads_oe & 3 and m.pads_out & 3 == 1:
            return t - width
        m.step(0 if t < width else 2)
    return None


def walk(fs, ack, mutant=False):
    """Count static paths. Resolve pin branches, stalls and phases in Mimic."""
    m, rx, hs = images(fs, ack, mutant)
    s = m.sm[1 if ack else 2]
    scale = 2 if fs else 1
    if ack:
        start, irq = (24, 29) if fs else (21, 23)
        path = span(rx, start, irq, x=1, y=1, stop_at_waits=False)
        assert path.ways == 1 and path.times == {5 if fs else 2}
        kinds = ["ACK"]
        pcs = range(19, 24 if fs else 21)
    else:
        assert span(rx, 27, 3).times == {8 * scale}
        assert span(rx, 27, 31, autopull=True).times == {4 * scale}
        kinds = ["DATA", "NAK", "STALL"]
        pcs = (25, 26)
    hand = span(hs, 0, hs.labels["bits"])
    extra = 16 if mutant else 0
    assert hand.ways == 3 and hand.times == {12 + extra, 13 + extra}

    for kind in kinds:
        widths = range(3, 10) if fs else range(16, 37)
        if mutant:
            widths = [8 if fs else 32]
            pcs = [19]
        # Walk all widths even for the failed full-speed case. Report
        # finite bounds separately for the subsets checked by fs_ack/fs_in.
        minimum = (8 if ack else 4) if fs else 16
        ages, missed = set(), set()
        for args in product(widths, pcs, range(2 if fs and not ack else 1),
                            (0, 1), range(s.div_int), range(m.sm[3].div_int)):
            age = simulate(m, kind, *args)
            if age is None:
                missed.add(args[0])
            elif args[0] >= minimum:
                ages.add(age)
        speed = "FS" if fs else "LS"
        bounds = min(ages), max(ages)
        print(f"{speed} {kind} +{extra} ticks, SE0 {max(min(widths), minimum)}..{max(widths)}:"
              f" {bounds[0]}..{bounds[1]} clocks,"
              f" missed at widths {sorted(missed)}", flush=True)
        if mutant:
            assert bounds == ((33, 36) if fs else (112, 126)) and not missed
        else:
            expected = {"ACK": ((36, 78), (15, 21)), "DATA": ((35, 74), (12, 20)),
                        "NAK": ((52, 94), (17, 25)), "STALL": ((56, 98), (18, 26))}
            assert bounds == expected[kind][fs]
            assert missed == (set(range(3, minimum)) if fs else set())
            if fs and ack:
                assert simulate(m, kind, 3, 19, 0, 1, 0, 0) is None
                assert simulate(m, kind, 7, 21, 0, 1, 0, 0) is None


def check(task):
    if not task.endswith("_cover"):
        generate(task)
    start = time.monotonic()
    result = subprocess.run(["sby", "-f", "-d", f"build/{task}", "usb.sby", task],
                            cwd=HERE, stdout=subprocess.PIPE, text=True)
    if result.returncode:
        print(result.stdout)
        result.check_returncode()
    status = (BUILD / task / "status").read_text().split()[0]
    # First sampled SE0 is t=0, the cut is t=2. BTOR reports one step
    # after the monitor, so a deadline failure is at width + limit - 1.
    failures = {"ls_late": 135, "fs_late": 33, "fs_all": 28,
                "fs_short": 32, "fs_seven": 36}
    if task in failures:
        assert status == "FAIL" and f"reachable at bound k = {failures[task]} " in result.stdout
    else:
        assert status == "PASS"
    print(f"{task} {status} in {time.monotonic() - start:.2f} s", flush=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run without -O so that model checks are enabled")
    for fs, speed in ((False, "ls"), (True, "fs")):
        if fs:
            for name in ("fs_all", "fs_short", "fs_seven"):
                check(name)
            print("Full-speed checks below are conditional on longer SE0 pulses.")
        for ack, kind in ((True, "ack"), (False, "in")):
            walk(fs, ack)
            check(f"{speed}_{kind}")
            check(f"{speed}_{kind}_cover")
        walk(fs, True, mutant=True)
        check(f"{speed}_late")
