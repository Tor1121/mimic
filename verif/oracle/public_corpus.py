"""Reproduce public_corpus.csv from the repository root (Python 3.11+, Node).

npm ci --prefix verif/oracle
python verif/oracle/public_corpus.py /tmp/pio-check > /tmp/results.csv

Missing repositories are cloned into the external directory. Read pinned Git
blobs, never working tree files. Paths include the declaration line. SHA-256
covers the entire original file, including any shared definitions.

Each result groups all seeds by outcome. For differences, @ is the first
observable model clock for that seed (1 = first enabled cycle), including
stalls, delays and EXEC cycles. For unequal lengths use the first unmatched
completion or the start of the model's terminal stall. A match gives the
stop reason and number of completed instructions. The reference has no
cycle-accurate clock. Keep the wrapper's OUT32 and EXEC16 corrections and
autopull normalization. Include known differences in the results.
"""
import csv
import hashlib
from pathlib import Path
import random
import re
import subprocess
import sys

import differential as oracle
from mimic import asm, isa, regs as R

REVISIONS = {
    "raspberrypi/pico-examples": "0d62f75bafc2c8120d3276c3343d1a9195e909e9",
    "raspberrypi/debugprobe": "262f9625d75a2bad8d76cc228ee5e21ca3a64d3a",
    "raspberrypi/pico-extras": "52fd7a786ce47c989afeaee67e0c6aebee56ed2d",
    "raspberrypi/pico-sdk": "079c6f39023649b154152db30f1d781e884879bc",
    "pimoroni/pimoroni-pico": "536ba404f6f576cd177ffbda295e01af839d9e7a",
    "raspberrypi/pico-playground": "6bc667facd6ef3bc948cebaf5e70f96d6691c430",
}
SEEDS = range(16)
LIMIT = 200


def sources(root):
    for repo, rev in REVISIONS.items():
        folder = root / repo.split("/")[1]
        if not folder.exists():
            subprocess.run(["git", "clone", "--no-checkout", "--depth=1",
                            f"https://github.com/{repo}.git", folder], check=True)
        git = ["git", "-C", folder]
        if subprocess.call(git + ["cat-file", "-e", rev]):
            subprocess.run(git + ["fetch", "--depth=1", "origin", rev], check=True)
        paths = subprocess.check_output(git + ["ls-tree", "-rz", "--name-only", rev])
        for path in paths.decode().split("\0"):
            if path.endswith(".pio"):
                data = subprocess.check_output(git + ["show", f"{rev}:{path}"])
                yield repo, rev, path, data


def programs(source):
    lines = asm._strip_blocks(source).splitlines(keepends=True)
    starts = [i for i, line in enumerate(lines) if re.match(r"\s*\.program\b", line, re.I)]
    try:
        compiled = asm.assemble(source)
    except asm.AsmError:
        # Recover siblings independently, preserving globals and line numbers.
        header = "".join(lines[:starts[0]])
        for start, stop in zip(starts, starts[1:] + [len(lines)]):
            fragment = header + "\n" * (start - starts[0]) + "".join(lines[start:stop])
            try:
                yield start + 1, asm.assemble_one(fragment)
            except asm.AsmError as error:
                # Never emit diagnostic text that might quote source.
                reason = "unsupported syntax"
                if "unknown directive" in str(error):
                    reason = "unknown directive"
                elif "more than one PIO block" in str(error):
                    reason = "multiple PIO blocks required"
                elif "pin number" in str(error):
                    reason = "pin out of range"
                yield start + 1, f"assembly error L{error.line} ({reason})"
    else:
        for start, program in zip(starts, compiled.values(), strict=True):
            yield start + 1, program


def satisfy_wait(sm, instruction, pads):
    arg = instruction & 255
    source, index = (arg >> 5) & 3, arg & 31
    if instruction >> 13 == isa.OP_IRQ:
        return pads, ("w", R.IRQ, 1 << isa.irq_index(index, sm.index))
    high = arg >> 7
    if source == isa.WAIT_IRQ:
        index = 16 + isa.irq_index(index, sm.index)
    elif source == isa.WAIT_PIN:
        index = (sm.in_base + index) & 31
    elif source != isa.WAIT_GPIO:
        # Match the reference's environment: no external action for v1 WAIT.
        return pads, None
    if index < 16:
        return (pads | (1 << index) if high else pads & ~(1 << index)), None
    if index < 24:
        return pads, ("w", R.IRQ_FORCE if high else R.IRQ, 1 << (index - 16))
    return pads, None


def model(case):
    """Follow run_pio.js without stopping before predicted differences."""
    m = oracle.Mimic()
    k = case["sm"]
    sm, fifo = m.sm[k], m.fifo[k]
    m.write(R.IMEM_PTR, 1 << (R.IMEM_PTR_MASK_LSB + k))
    for word in case["prog"]:
        m.write(R.IMEM_DATA, word)
    m.write(R.sm_reg(k, R.SM_CLKDIV), 1 << 16)
    for reg, key in [(R.SM_EXECCTRL, "execctrl"), (R.SM_SHIFTCTRL, "shiftctrl"),
                     (R.SM_PINCTRL, "pinctrl")]:
        m.write(R.sm_reg(k, reg), case[key])
    m.write(R.INPUT_SYNC_BYPASS, 0xffff)
    tx = R.sm_reg(k, R.SM_TXF)
    stream, sent = case["stream"], case["preload"]
    for word in stream[:sent]:
        m.write(tx, word)
    if case["start"]:
        m.write(R.sm_reg(k, R.SM_INSTR), isa.encode(isa.OP_JMP, case["start"]))
        m.step(0)
    pads, schedule = case["pads0"], dict(case["pad_sched"])
    m.step(pads, ("w", R.CTRL, 0x111 << k))
    bus = None
    trace, clocks, rx = [], [], []
    stall = None
    end = "timeout"
    for clock in range(1, 200 * case["max_instr"] + 1001):
        need_data = fifo.tx_empty and bus is None
        m.step(pads, bus)
        bus = None
        effect = m.last[k]
        rx.extend(fifo.rx)
        fifo.rx.clear()
        if not effect.evaluated:
            continue
        if effect.stalled:
            op = effect.instr >> 13
            if op in (isa.OP_OUT, isa.OP_PUSHPULL):
                if need_data:
                    if sent == len(stream):
                        end = "starved"
                        break
                    bus = ("w", tx, stream[sent])
                    sent += 1
            elif op in (isa.OP_IRQ, isa.OP_WAIT):
                if stall is None:
                    stall = clock
                    pads, bus = satisfy_wait(sm, effect.instr, pads)
                elif clock - stall > 8:
                    end = "deadlock"
                    break
            else:
                raise AssertionError("unexpected stall")
            continue
        if sm.exec_valid:
            continue
        clocks.append(clock)
        trace.append([sm.pc, sm.x, sm.y, sm.isr, sm.isr_cnt, sm.osr, sm.osr_cnt,
                      sent, len(fifo.tx), fifo.tx[0] if fifo.tx else 0, m.irq,
                      m.pad_out & 0xffff, m.pad_oe & 255, rx])
        rx, stall = [], None
        pads = schedule.get(len(trace) - 1, pads)
        if len(trace) == case["max_instr"]:
            end = "limit"
            break
    return {"trace": trace, "end": end, "stop": stall or clock}, clocks


def outcome(case, reference):
    run, clocks = model(case)
    # Compare common snapshots before considering different trace lengths.
    auto = bool(case["shiftctrl"] & (1 << 17))
    threshold = (case["shiftctrl"] >> 25 & 31) or 32
    for clock, a, b in zip(clocks, run["trace"], reference["trace"]):
        left = oracle.normalise(a, auto, threshold)
        right = oracle.normalise(b, auto, threshold)
        fields = [f for f, x, y in zip(oracle.FIELDS, left, right) if x != y]
        if fields:
            return f"diff@{clock} {'+'.join(fields)}"
    n = len(reference["trace"])
    if n < len(clocks):
        return f"diff@{clocks[n]} reference ended ({reference['end']})"
    if n > len(clocks) or run["end"] != reference["end"]:
        return (f"diff@{run['stop']} model stopped after {len(clocks)} "
                f"({run['end']}/{reference['end']})")
    return f"match {run['end']} {len(clocks)}"


def report(program):
    if isinstance(program, str):
        return program
    if not program.instructions:
        return "empty"
    cases = [oracle.gen_example_case(random.Random(seed), seed, program, LIMIT)
             for seed in SEEDS]
    refs = oracle.run_oracle(cases)
    groups = {}
    for case in cases:
        seed = case["id"]
        result = outcome(case, refs[seed])
        groups.setdefault(result, []).append(str(seed))
    return " | ".join(f"{result} seeds {','.join(seeds)}" for result, seeds in groups.items())


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: public_corpus.py EXTERNAL_DIRECTORY")
    directory = Path(sys.argv[1]).resolve()
    if directory.is_relative_to(Path(__file__).resolve().parents[2]):
        raise SystemExit("Choose a directory outside the repository")
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(["repository", "path", "commit", "sha256", "result"])
    for repo, rev, path, data in sources(directory):
        for line, program in programs(data.decode()):
            writer.writerow([repo, f"{path}#L{line}", rev, hashlib.sha256(data).hexdigest(),
                             report(program)])
