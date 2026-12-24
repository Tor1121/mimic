# SPDX-License-Identifier: Apache-2.0
"""What survives a forced instruction? Generate a Pico test and compare its log."""
import argparse
from inspect import getsource
from pathlib import Path

import on_pico as P
from on_pico import (
    CLK0, CMD0, CTRL, EXEC0, FLEVEL, FORCE, IRQ, NOP, OUT, PC0, PC1, PULL,
    PUSH, RX0, SET, TX0, fresh, mapping, program, run_groups,
)
from check_pico import Model, check_log, compare, run_stopped


def cases(b, record, passive=False):
    w, r = b.write, b.read

    def snapshot(label):
        # Only parked states. High bit is EXEC_STALLED, then PC, IRQ,
        # FIFO levels and the output byte. All GPIO muxes stay unchanged.
        value = (r(EXEC0) & 0x80000000) | (r(PC0) << 24) | ((r(IRQ) & 255) << 16)
        record(label, value | ((r(FLEVEL) & 255) << 8) | (r(OUT) & 255))

    for name in ("nop", "restart", "finish"):
        fresh(b)
        program(b, (SET | 13, 1))
        w(CMD0, 0x20c4)                     # forced WAIT 1 IRQ 4
        snapshot(name + "-blocked")
        record(name + "-read", r(CMD0))
        if name == "nop":
            w(CMD0, NOP)
        elif name == "restart":
            w(CTRL, 0x10)
        w(FORCE, 16)
        b.pause()
        snapshot(name + "-result")

    for name in ("pull", "replace"):
        fresh(b)
        program(b, (SET | 13, 1))
        w(CMD0, PULL)
        snapshot(name + "-empty")
        if name == "replace":
            w(CMD0, SET | 7)
        w(TX0, 0x11)
        b.pause()
        snapshot(name + "-full")
        if name == "pull":
            w(CMD0, 0xa0c7)                 # mov isr, osr
            w(CMD0, PUSH)
            record("pull-value", r(RX0))

    if passive:
        return

    # Give the disabled SM0 a forced WAIT. SM1 gets a separate trigger
    # on the same edge and attempts to consume flag 4 one tick later.
    for name, divider in (("idle", 0), ("fast", 1), ("slow", 62500)):
        fresh(b)
        program(b, (0, 0x20c5, 0x20c4, SET | 3, 4))
        if divider:
            w(CLK0, divider << 16)
            w(CMD0, 0x20c4)
        snapshot(name + "-retry")
        w(CTRL, 0x302)
        w(FORCE, 48)
        b.pause()
        state = (r(EXEC0) & 0x80000000) | (r(PC1) << 16)
        record(name + "-winner", state | ((r(IRQ) & 255) << 8) | (r(OUT) & 255))

    fresh(b)
    w(CMD0, 0xc024)                         # forced IRQ WAIT 4
    snapshot("forced-phase")
    w(CMD0, 0xc005)                         # IRQ 5 must start in its own phase
    snapshot("forced-irq")

    for name, command in (("paused", None), ("paused-nop", NOP), ("paused-irq", 0xc005)):
        fresh(b)
        program(b, (0xc024, SET | 9, 2))   # IRQ WAIT 4 in normal code
        w(CTRL, 0x101)
        b.pause()
        w(CTRL, 0)
        snapshot(name + "-ready")
        if command is not None:
            w(CMD0, command)
        w(IRQ, 16)
        w(CTRL, 0x101)
        b.pause()
        snapshot(name + "-result")

    for op, parent in (("mov", 0xa087), ("out", 0x60f0)):
        for inject in (0, 1):
            tag = "%s%d-" % (op, inject)
            fresh(b)
            program(b, (parent, SET | 9, 2))
            w(TX0, 0x20c4)
            w(CMD0, PULL)
            w(CTRL, 0x101)                   # EXEC child WAIT 1 IRQ 4
            b.pause()
            snapshot(tag + "blocked")
            record(tag + "read", r(CMD0))
            if inject:
                w(CMD0, NOP)                # never stall INSTR atop an EXEC child
            b.pause()
            snapshot(tag + "after")
            w(FORCE, 16)
            b.pause()
            snapshot(tag + "result")

            fresh(b)
            program(b, (0,))
            w(TX0, SET | 9)
            w(CMD0, PULL)
            w(CMD0, parent)                 # force EXEC while disabled
            b.pause()
            snapshot(tag + "stopped")
            record(tag + "child", r(CMD0))
            if inject:
                w(CMD0, NOP)
            w(CTRL, 0x101)
            b.pause()
            snapshot(tag + "enabled")

    for name, command in (("delay", None), ("delay-nop", NOP), ("delay-long", NOP | 0x1f00)):
        fresh(b)
        program(b, (SET | 0x1f01, SET | 2, 2, NOP | 0x800, SET | 3, 5), 0, 3)
        w(CLK0, 62500 << 16)                # stop inside a 31-tick delay
        w(CTRL, 0x101)
        b.pause()
        for _ in range(1000):
            if r(PC0) != 0:
                break
        w(CTRL, 0)
        snapshot(name + "-ready")
        if command is not None:
            w(CMD0, command)
        w(CLK0, 1 << 16)
        w(CTRL, 0x303)
        b.pause()
        # SM0 writes 2 after any remaining delay. SM1 writes 3 after 8.
        record(name + "-result", (r(PC1) << 16) | (r(PC0) << 8) | (r(OUT) & 255))


def probe(mem32, board, sleep_us):
    run_groups(mem32, board, sleep_us, (cases,), "D3X", 6)


def emit():
    source = ["# Idle RP2040 only. Overwrites PIO0 SM0, SM1 and slots 0 through 5."]
    source += [f"{k} = {v}" for k, v in vars(P).items() if k.isupper()]
    source += [getsource(fn) for fn in (mapping, fresh, program, cases, run_groups, probe)]
    source += ['if __name__ == "__main__":', "    import machine, os, time",
               "    probe(machine.mem32, os.uname().machine, time.sleep_us)"]
    return "\n".join(source) + "\n"


def predictions(immediate=False):
    """Compare next-clock issue with direct issue. Both ignore forced delay."""
    want = {}
    for name in ("nop", "restart", "finish"):
        want[name + "-blocked"] = 0x80000000
        want[name + "-read"] = 0xe00d if immediate else 0x20c4
        want[name + "-result"] = 0 if name == "finish" else 0x00100000
    want.update({"pull-empty": 0x80000000, "pull-full": 0, "pull-value": 17,
                 "replace-empty": 0x80000000, "replace-full": 0x107})
    for name in ("idle", "fast", "slow"):
        want[name + "-retry"] = 0 if name == "idle" else 0x80000000
        want[name + "-winner"] = 0x40003 if name == "idle" else 0x20000
    want.update({"forced-phase": 0x80100000, "forced-irq": 0x00300000})
    for name, result in (("paused", 0x02000009),
                         ("paused-nop", 0x02000009 if immediate else 0x00100000),
                         ("paused-irq", 0x02200009 if immediate else 0x00300000)):
        want[name + "-ready"] = 0x00100000
        want[name + "-result"] = result
    for op in ("mov", "out"):
        for inject in (0, 1):
            tag = f"{op}{inject}-"
            want[tag + "blocked"] = 0x01000000
            lost = inject and not immediate
            want[tag + "read"] = 0xe009 if immediate else 0x20c4
            want[tag + "after"] = 0x02000009 if lost else 0x01000000
            want[tag + "result"] = 0x02100009 if lost else 0x02000009
            want[tag + "stopped"] = 0
            want[tag + "child"] = 0 if immediate else 0xe009
            want[tag + "enabled"] = 0 if lost else 9
    for name in ("delay", "delay-nop", "delay-long"):
        want[name + "-ready"] = 0x01000001
        want[name + "-result"] = 0x050202 if immediate or name == "delay" else 0x050203
    return want


def rehearse(immediate=False):
    port, rows = Model(compatibility=not immediate), []
    if immediate:
        port.sim.host.pio_compat(outputs=False, immediate=True)
    cases(port, lambda k, v: rows.append((k, v)))
    return compare(rows, predictions(immediate)), port.sim.model.cycle


def emulator(immediate=False):
    def capture(bus):
        rows = []
        # Disabled machines only. Register effects are immediate in the
        # pinned emulator. Its instruction writes do not need a clock step.
        bus.pause = lambda: None
        cases(bus, lambda k, v: rows.append((k, v)), passive=True)
        for op, parent in (("mov", 0xa087), ("out", 0x60f0)):
            fresh(bus)
            program(bus, (0,))
            bus.write(TX0, SET | 9)
            bus.write(CMD0, PULL)
            bus.write(CMD0, parent)
            state = (bus.read(EXEC0) & 0x80000000) | (bus.read(PC0) << 24)
            state |= ((bus.read(IRQ) & 255) << 16) | ((bus.read(FLEVEL) & 255) << 8)
            rows.append((op + "0-stopped", state | (bus.read(OUT) & 255)))
            rows.append((op + "0-child", bus.read(CMD0)))
        return rows

    rows = run_stopped(capture)
    expected = predictions(immediate)
    return compare(rows, {k: expected[k] for k, _ in rows}), len(rows)


def test_generated():
    from contextlib import redirect_stdout
    from io import StringIO
    from check_rehearsal import Memory

    ns = {"__name__": "board"}
    exec(emit(), ns)
    mem = Memory(Model())
    output = StringIO()
    with redirect_stdout(output):
        ns["probe"](mem, "RP2040", mem.pause)
    text = output.getvalue()
    assert check_log(text, predictions(), "D3X") == {}
    changed = text.replace("mov1-read 000020c4", "mov1-read 0000e009")
    assert check_log(changed, predictions(), "D3X") == {"mov1-read": (0x20c4, 0xe009)}


def test_emulator():
    # The emulator advances PC on several forced completions and executes
    # both EXEC children while disabled. Readback uses the PC-addressed word.
    observed = {"nop-result": 0x01000000, "restart-result": 0x80100000,
                "finish-result": 0x01000000, "pull-full": 0x01000000,
                "replace-full": 0x01000007, "mov0-stopped": 9, "out0-stopped": 9}
    for direct in (True, False):
        if not direct:
            observed.update({"nop-read": 0xe00d, "restart-read": 0xe00d,
                             "finish-read": 0xe00d, "mov0-child": 0, "out0-child": 0})
        want = predictions(direct)
        differences, n = emulator(direct)
        assert n == 18
        assert differences == {k: (want[k], v) for k, v in observed.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--emit", action="store_true")
    mode.add_argument("--model", action="store_true")
    mode.add_argument("--emulator", action="store_true")
    mode.add_argument("--read", type=Path)
    parser.add_argument("--immediate", action="store_true", help="compare against bit 5 direct issue")
    args = parser.parse_args()
    if args.emit:
        print(emit(), end="")
        raise SystemExit
    if args.read:
        delta = check_log(args.read.read_text(), predictions(args.immediate), "D3X")
        print(f"{len(predictions())} Pico observations")
    elif args.emulator:
        delta, n = emulator(args.immediate)
        print(f"{n} stopped-machine observations on the unmodified emulator")
    else:
        delta, clocks = rehearse(args.immediate)
        print(f"{len(predictions())} predictions, {clocks} model clocks, no Pico")
    for key, (expected, got) in delta.items():
        print(f"{key:20s} predicted {expected:08x} observed {got:08x}")
    timing = "direct" if args.immediate else "next-clock"
    print(f"{len(delta)} differences from {timing} issue")
    if delta and not args.emulator:
        raise SystemExit(1)
