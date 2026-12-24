# SPDX-License-Identifier: Apache-2.0
"""Observe default lockstep seed 13 separately from the intentional D3Y probe."""
import argparse
import ast
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from survey import ROOT, require, side, wait
from run import tree, sources
from mimic import regs as r
from mimic.store import MimicStore

HERE = Path(__file__).resolve().parent
LOCKSTEP = ROOT / "verif/lockstep"
sys.path.insert(0, str(LOCKSTEP))
from stimulus import Stimulus

SEED, CYCLES = 13, 4000


def previous():
    # The stock lockstep suite keeps only the macro across resets.
    # Its wide TX test writes three words before random_lockstep.
    model = MimicStore()
    model.mem[1023], model.mem[0], model.mem[1] = 0x5678, 0x1234, 0xbad0
    for seed in range(1, SEED):
        model.reset()
        stim = Stimulus(seed)
        for op in stim.setup():
            model.step(0, op)
        for _ in range(CYCLES):
            pads, bus, peek, mid = stim.cycle()
            model.step(pads, bus, mid)
    return model.mem


def census():
    # The generated board programs are ordinary function definitions. Check
    # their syntax trees without importing modules that access a device.
    board = 0
    for path in sorted((ROOT / "verif/silicon/random").glob("batch_*.py")):
        for node in ast.parse(path.read_bytes()).body:
            if not (isinstance(node, ast.FunctionDef) and node.decorator_list):
                continue
            require(len(node.decorator_list) == 1 and node.decorator_list[0].func.attr == "asm_pio",
                    "Unexpected board decorator")
            for call in (n for n in ast.walk(node) if isinstance(n, ast.Call)):
                target = call.func
                if isinstance(target, ast.Attribute) and target.attr == "asm_pio":
                    require(not any(k.arg.startswith("sideset") for k in call.keywords),
                            "Board side-set")
                else:
                    require(isinstance(target, ast.Name) and target.id in
                            ("in_", "out", "jmp", "mov", "push", "pull", "set", "label",
                             "invert", "reverse", "wait", "nop"), f"Unclassified {path}")
            board += 1
    require(board == 300, "Different archived board count")
    tally = Counter()
    matches = []
    for seed in range(1, 21):
        regs, words = {}, []
        for op in Stimulus(seed).setup():
            if op[0] == "w":
                regs[op[1]] = op[2]
                if op[1] == r.IMEM_DATA:
                    words.append(op[2])
        require(len(words) == 128, "Incomplete setup")
        for index, word in enumerate(words):
            if not wait(word):
                continue
            tally["wait_words"] += 1
            sm, pc = divmod(index, 32)
            pin = regs[r.sm_reg(sm, r.SM_PINCTRL)]
            ex = regs[r.sm_reg(sm, r.SM_EXECCTRL)]
            width = min(pin >> 29, 5)
            optional = ex >> 30 & 1
            value = side(word, width, optional)
            if value is None:
                continue
            tally["active_wait_words"] += 1
            if word & 8 or pin >> 29 > 5:
                tally["outside_standard_fields"] += 1
                continue
            dirs, base = ex >> 29 & 1, pin >> 10 & 31
            for i in range(width - optional):
                bit = (base + i) % 32
                if bit < (8 if dirs else 16):
                    matches.append([seed, sm, pc, f"{word:04x}", dirs, bit, value >> i & 1])
            if seed == SEED and sm == 3 and pc == 3:
                for peer in range(3):
                    p = regs[r.sm_reg(peer, r.SM_PINCTRL)]
                    require((15 - p) % 32 < (p >> 20 & 63), "Other OUT range misses 15")
                require(words[32 + 27] == 0xaf11, "SM1 mapping witness")
    require(matches == [[13, 3, 3, "c035", 0, 15, 0]], "Different setup candidates")
    return dict(board_programs=board, lockstep_setups=20, **tally, physical=matches)


def control():
    # One real conflict at t=5. SM0 requests high, SM3 repeats side 0.
    ops = []
    def write(address, word):
        ops.extend([("w", address, word), None, None])
    write(r.sm_reg(0, r.SM_PINCTRL), (1 << 26) | (15 << 5))
    write(r.sm_reg(3, r.SM_PINCTRL), (1 << 29) | (15 << 10))
    write(r.IMEM_PTR, 0x100)
    for word in (0xa442, 0xe001, 0xc044, 3):
        write(r.IMEM_DATA, word)
    write(r.IMEM_PTR, 0x803)
    write(r.IMEM_DATA, 0xc035)
    write(r.IMEM_DATA, 4)
    write(r.sm_reg(3, r.SM_INSTR), 3)
    ops.append(("w", r.CTRL, 0x909))
    return ops


def program(test):
    state = Stimulus(SEED)
    setup = control() if test else state.setup()
    cycles = 12 if test else CYCLES
    return len(setup), ([(0, op, None, None) for op in setup] +
                        [(0, None, None, None) if test else state.cycle() for _ in range(cycles)])


def model_rows(mem, rows):
    m = MimicStore()
    m.mem[:] = mem
    lines, expected = [], []
    for pads, bus, peek, mid in rows:
        addr = bus[1] if bus else (None if m.wait is not None else peek)
        flags = int(mid is not None) | ((2 if bus[0] == "w" else 4) if bus else 0)
        if addr is not None:
            flags |= 8
        data = bus[2] if flags & 2 else 0
        lines.append(f"{pads:x} {mid or 0:x} {flags:x} {addr or 0:x} {data:x}\n")
        read = m.expect_read(addr, m.pin_vector(pads), bus) if addr is not None else 0
        sm = m.sm[3]
        pc, slot, old, ctl, opt, dirs = (sm.pc, sm.exec_valid, sm.phase,
                                          sm.pinctrl, sm.side_en, sm.side_pindir)
        irq = m.host_irq()
        m.step(pads, bus, mid)
        e = m.last[3]
        width = min(ctl >> 29, 5)
        hit = (e.evaluated and side(e.instr, width, opt) is not None and
               (15 - (ctl >> 10)) % 32 < width - opt)
        writers = sum(1 << i for i, f in enumerate(m.last) if f.pins_mask & 0x8000)
        values = sum(1 << i for i, f in enumerate(m.last) if f.pins_mask & f.pins_val & 0x8000)
        expected.append((pc, slot, e.instr, e.evaluated, old, e.stalled, e.irq_set >> 4 & 1,
                         ctl, opt, dirs, hit and not dirs, hit and dirs, writers, values,
                         irq, read, m.pad_out >> 15, m.out_inv >> 15, m.pads_out, m.pads_oe))
    return "".join(lines).encode(), expected


def analyze(rows):
    # Focus on the actual memory word, separately from forced instructions,
    # retries, changed configuration and other contenders on this bit.
    target, enabled, contested, peers, inactive = [], [], [], [], []
    reasons = Counter()
    for t, row in enumerate(rows):
        (pc, slot, word, issue, previous_phase, stalled, raises, ctl, opt, dirs,
         side15, dir15, writers, values, host_irq, read, latch, inverted, out, oe) = row
        require(out >> 15 == latch ^ inverted, f"Wrong inversion on tick {t}")
        if not (issue and pc == 3 and not slot and word == 0xc035):
            continue
        target.append(t)
        if side15:
            enabled.append(t)
            require(writers & 8 and not values & 8 and latch == 0, "SM3 priority")
            if writers & 7:
                contested.append([t, writers, values])
        else:
            reason = ("width_zero" if ctl >> 29 == 0 else "optional_off" if opt
                      else "direction_15" if dir15 else "other_mapping")
            reasons[reason] += 1
            inactive.append(t)
        if writers & 7:
            peers.append([t, writers, values])
    return dict(evaluations=len(target), raises=sum(rows[t][6] for t in target),
                first=target[0], last=target[-1], level15=len(enabled),
                repeated_level15=sum(rows[t][4] for t in enabled),
                other=dict(reasons), peer_writes=peers, contests=contested)


def simulate(folder, mem, test=False):
    launch, rows = program(test)
    text, expected = model_rows(mem, rows)
    store = "".join(f"{w:04x}\n" for w in mem).encode()
    (folder / "store.hex").write_bytes(store)
    (folder / "pins.hex").write_bytes(text)
    output = subprocess.check_output(["vvp", "core"], cwd=folder)
    actual = [tuple(int(v, 16) for v in line.split()) for line in output.splitlines()]
    require(len(actual) == len(expected), "Wrong trace length")
    for t, (a, b) in enumerate(zip(actual, expected, strict=True)):
        require(a == b, f"Different record {t}\nRTL {a}\nmodel {b}")
    summary = analyze(actual[launch:])
    if test:
        require(summary["contests"] == [[5, 9, 1]], "Missing competing-writer control")
    return dict(setup=launch, clocks=len(rows)-launch, store_sha256=sha256(store).hexdigest(),
                pins_sha256=sha256(text).hexdigest(), rows_sha256=sha256(output).hexdigest(),
                **summary)


def audit(main, mem):
    src = main / "src"
    require(tree(src) == sources()["main"], "Wrong main source")
    for name in ("stimulus.py", "test_lockstep.py", "tb_core.v"):
        require((LOCKSTEP / name).read_bytes() == (main / "verif/lockstep" / name).read_bytes(),
                "Different lockstep file " + name)
    top, = src.glob("tt_um_*.v")
    require(re.search(r"assign\s+uo_out\s*=\s*\{pads_out\[15:12\],", top.read_text()),
            "Different output mapping")
    inventory = census()
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        subprocess.run(["iverilog", "-g2005", "-s", "observe", "-o", "core", "-I", src,
                        HERE / "observe.v", LOCKSTEP / "tb_core.v",
                        *(src / f"mimic_{name}.v" for name in
                          ("core", "sm", "fifo", "cfg", "seq", "crc", "mrx", "store"))],
                       cwd=folder, check=True)
        control_result = simulate(folder, [0] * 1024, test=True)
        measured = simulate(folder, mem)
    return dict(main=tree(src), census=inventory, control=control_result, seed13=measured)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("main", type=Path, help="staged original main source folder")
    args = parser.parse_args()
    print(json.dumps(audit(args.main.resolve(), previous()), indent=2))
