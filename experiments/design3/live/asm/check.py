# SPDX-License-Identifier: Apache-2.0
"""Compare offline output with both reference assemblers. No intermediate files."""
from hashlib import sha256
from itertools import product
import json
import os
from pathlib import Path
import random
import resource
import subprocess

from mimic.asm import assemble_one

HERE = Path(__file__).resolve().parent
NODE = ["node", "--disallow-code-generation-from-strings", "--disable-proto=throw"]


def programs():
    """Enumerate operand fields independently of the implementation."""
    cases = [(HERE / "README.md").read_text().split("```pio\n")[1].split("```")[0]]

    def add(lines, header=""):
        cases.append(f".program trial_{len(cases)}\n" + header + "\n".join(lines) + "\n")

    def pages(lines, header=""):
        lines = list(lines)
        for a in range(0, len(lines), 32):
            add(lines[a:a + 32], header)

    for cond in ["", "!x, ", "x-- ", "!y ", "y--, ", "x != y, ", "pin ", "!osre, "]:
        add(f"jmp {cond}{n}" for n in range(32))

    src = "pins x y null status isr osr".split()
    for op, args, low in [
        ("in", src, 1), ("out", "pins x y null pindirs pc isr exec".split(), 1),
        ("set", "pins x y pindirs".split(), 0)
    ]:
        pages(f"{op} {arg}, {n}" for arg, n in product(args, range(low, 32 + low)))
    dest = "pins x y exec pc isr osr".split()
    pages(f"mov {d}, {t}{s}" for d, t, s in product(dest, ["", "!", "~", "::"], src))

    for high in ["", "1 ", "0 "]:
        pages(f"wait {high}{pin} {n}" for pin, n in product(["gpio", "pin"], range(32)))
        add(f"wait {high}irq, {n}{rel}" for n, rel in product(range(8), ["", " rel"]))
    pages(f"irq {mode}{n}{rel}" for mode, n, rel in
          product(["", "set ", "wait ", "clear ", "nowait "], range(8), ["", " rel"]))
    add(f"{op}{test}{kind}" for op in ("push", "pull")
        for test in ("", " iffull" if op == "push" else " ifempty")
        for kind in ("", " block", " noblock"))

    # Every possible five-bit suffix, omitted vs explicit optional side and both orders.
    for opt, dirs in product((False, True), repeat=2):
        for bits in range(1, 6 - opt):
            header = (f".side_set {bits}" + (" opt" if opt else "") +
                      (" pindirs" if dirs else "") + "\n")
            lines = []
            for delay in range(1 << (5 - bits - opt)):
                for side in range(1 << bits):
                    lines += [f"nop [{delay}] side {side}", f"nop side {side} [{delay}]"]
                if opt:
                    lines.append(f"nop [{delay}]")
            pages(lines, header)
    add(f"nop [{n}]" for n in range(32))
    add([".word 0", ".word 0xffff", ".word 0B101", ".word (1 + 0xA000)"])
    add([".word 0x1234", "nop"], ".side_set 2 opt\n")
    add([".define public K 11", ".define * M 0b011", ".define N Later - 1",
         ".define Later 4", "public Init: SET X K", "*Check: set y, N // uppercase",
         "jmp !x, Finish", "jmp x!=y Check+1", "Finish:", "IN PINS M [K-2]",
         "wait one pin zero", "jmp Init /* inline */ [3]"])
    add([".define width 1", ".side_set width OPTIONAL pindirs", "nop side_set 1",
         "nop SIDESET 0", "nop /* gap */ side (width - 1)", "nop [1+2]"])
    add(["/* several", "lines */", ".define Amount (-1+2)", "SET x, Amount",
         ".wrap_target", "loop: MOV X, ::Y", "jmp x--, loop", ".wrap", "nop"])
    add(["__proto__: nop", "constructor: jmp __proto__", "jmp constructor"])
    add(["set x, 010", "jmp 0", ".wrap", ".wrap_target", "jmp 1"])
    add(["set x, 1", ".wrap_target", "wait 1 pin 1", "in pins, 1",
         "wait 0 pin 1", "push iffull noblock"])
    add(["xor1: nop", "Xor1: jmp xor1", "jmp Xor1", "trailing:"])
    # Mix all suffix boundaries with opcodes carrying nonzero bit fields.
    rng = random.Random(4887)
    for _ in range(96):
        opt = rng.choice([False, True])
        bits = rng.randrange(1, 6 - opt)
        size = rng.randint(2, 32)
        a, b = sorted([rng.randrange(size), rng.randrange(size)])
        lines = [f".side_set {bits}" + (" opt" if opt else "")]
        for i in range(size):
            if i == a:
                lines.append(".wrap_target")
            op = rng.choice(["irq clear 6 rel", "out isr, 27", "set pindirs, 31", "mov osr, !isr",
                             "push iffull noblock", "pull ifempty", "wait 1 irq 7 rel",
                             "in pins, 32", "jmp x!=y, Start", "nop"])
            side = "" if opt and rng.randrange(2) else f" side {rng.randrange(1 << bits)}"
            delay = f" [{rng.randrange(1 << (5 - bits - opt))}]"
            tail = side + delay if rng.randrange(2) else delay + side
            lines.append(("Start: " if i == 0 else "\t") + op + tail + " ; test")
            if i == b:
                lines.append(".wrap")
        add(lines)
    return cases


def rejected():
    """(source, expected error line). Includes deliberate dialect restrictions."""
    prefix = ".program test\n"
    cases = [(v, 1) for v in (None, {}, [], 1, False, "", "/*", ".program", "nop",
                              ".define F 1", ".program x\nnop", ".program test\n",
                              ".program 0\nnop", "a" * 16385)]
    for bad in [
        ".program second", ".origin 0", ".clock_div 1", ".fifo tx", ".pio_version 1",
        ".lang_opt", ".set 1", ".out 2", ".in 1", ".mov_status txfifo < 2", "% c-sdk {",
        "public:", "X: nop", "irq: nop", "loop: .word 0", "jmp", "jmp 31", "jmp 32",
        "jmp -1", "jmp ,0", "jmp x 0", "jmp !isr 0", "jmp x==y 0", "jmp y != x 0",
        "jmp missing", "jmp 0,", "jmp x--, ,0", "wait 2 irq 0",
        "wait pin 32", "wait 1 gpio 32", "wait irq 8 rel", "wait 1 pin 0 rel",
        "wait jmppin", "wait 0, gpio, 2", "wait 1 2", "in pins 0", "out null, 33",
        "in pindirs, 2", "out osr, 2", "in x,, 2", "out pins", "in pins, 2 + 3",
        "push ifempty", "pull iffull", "pull peek", "push block noblock", "push, block",
        "mov pindirs, x", "mov null, y", "mov x, pindirs", "mov y, !!y", "mov y, ::",
        "irq 8", "irq wait 7 rel rel", "irq next 1", "irq clear, 3", "irq set wait 0",
        "set y, 32", "set pins, -1", "set x, (-1)", "set x, 1.0", "set x, 1e3",
        "set x, Infinity", "set x, 0b12", "set x, 0x", "set osr, 1", "set x, (1+2",
        "set x, 0100", "set x, 2147483648", "set x, (2147483647+1-2147483647)",
        "nop ()", "nop [32]", "nop [-1]", "nop [2][3]", "nop [2", "nop []",
        "nop side 0", ".word 65536", ".word -1", ".word 0 [2]", ".wrap", ".side_set 0",
        ".side_set 6", ".side_set 5 opt", ".side_set 2 pindirs opt", ".side_set 1 xyz",
        ".define x 2", ".define A", ".define A missing", ".define A A", ".define A 2*2",
        "debugger", "<script>", 'set x, "2"', "nop #", "set x, globalThis.x",
        "set x, constructor()", "nop\x00", ".define A " + "(" * 34 + "1" + ")" * 34,
        ".define A " + "1+" * 64 + "1"
    ]:
        cases.append((prefix + bad + "\nnop\n", 2))
    for bad in [
        ".define A B\n.define B A\nnop", ".define A 1\n.define A 2", "a: nop\na: nop",
        ".define a 1\na: nop", "nop\n.side_set 2", ".side_set 2\n.side_set 2",
        ".side_set 1\nnop", ".side_set 1\n.word 0", ".side_set 1 opt\nnop side 2",
        ".side_set 4 opt\nnop [1]", ".side_set 1 opt\nnop [8] side 1",
        ".side_set 2 opt\nnop side 0 side 1", ".side_set 2 opt\nnop side -1",
        ".wrap_target\n.wrap_target\nnop", "nop\n.wrap_target", "nop\n/* open",
        "Label: nop\njmp label"
    ]:
        cases.append((prefix + bad, 3))
    cases += [(prefix + "jmp End\nEnd:", 2), (prefix + "nop\n.wrap\n.wrap", 4),
              (prefix + "nop\n" * 33, 34), (prefix + "\n" * 512, 513),
              (prefix + "".join(f".define S{i} {i}\n" for i in range(129)) + "nop", 130)]
    return cases


def candidate(source):
    p = assemble_one(source)
    return dict(name=p.name, words=p.instructions, wrap=p.wrap, wrapTarget=p.wrap_target,
                sideCount=p.sideset_bits, sideOptional=p.sideset_opt, sidePindirs=p.sideset_pindirs)


def sdk(cases):
    # All program names are unique. A single SDK process keeps this test cheap.
    result = subprocess.run([os.environ["PIOASM"], "-v", "0", "-o", "json", "/dev/stdin"],
                            input="\n".join(cases), text=True, stdout=subprocess.PIPE, check=True)
    for p in json.loads(result.stdout)["programs"]:
        side = p["sideset"] or {"size": 0, "optional": False, "pindirs": False}
        yield dict(name=p["name"], words=[int(i["hex"], 16) for i in p["instructions"]],
                   wrap=p["wrap"], wrapTarget=p["wrapTarget"],
                   sideCount=side["size"] - side["optional"], sideOptional=side["optional"],
                   sidePindirs=side["pindirs"])


def main():
    cases = programs()
    negatives = rejected()
    rng = random.Random(123)
    junk = [".program fuzz\n" + rng.choice(["jmp ", "wait ", "nop ", ".define ", "set x, ", ""]) +
            "".join(rng.choices("()[].,;!YXpInz0 +*-:_/9~&", k=rng.randrange(64)))
            for _ in range(4096)]
    # Only fixed source files enter this script. Every test input travels as JSON data.
    smoke = (HERE / "assembler.js").read_bytes() + b"\n" + (HERE / "check.cjs").read_bytes()
    subprocess.run(NODE + ["--input-type=module", "-"], input=smoke, check=True)
    inputs = cases + [s for s, _ in negatives] + junk
    output = subprocess.check_output(NODE + ["check.cjs"], cwd=HERE,
                                     input=json.dumps(inputs).encode())
    observed = json.loads(output)
    assert len(observed) == len(inputs)
    for source, actual in zip(cases, observed):
        assert "line" not in actual, (source, actual)
    reference = list(sdk(cases))
    assert len(reference) == len(cases)
    for source, want, actual in zip(cases, reference, observed):
        py = candidate(source)
        assert want == py == actual, (source, want, py, actual)
    errors = [(str(source)[:150], line, result)
              for (source, line), result in zip(negatives, observed[len(cases):])
              if result.get("line") != line]
    assert not errors, errors[:10]
    print(f"{len(negatives)} rejection lines and {len(junk)} malformed input probes checked")
    fingerprint = json.dumps(reference, sort_keys=True, separators=(",", ":")).encode()
    words = sum(len(p["words"]) for p in reference)
    print(f"{len(cases)} programs, {words} words and all metadata agree across three assemblers")
    print("Canonical output SHA-256", sha256(fingerprint).hexdigest())
    used = [resource.getrusage(who) for who in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN)]
    print(f"CPU seconds including child processes {sum(r.ru_utime + r.ru_stime for r in used):.3f}")


if __name__ == "__main__":
    main()
