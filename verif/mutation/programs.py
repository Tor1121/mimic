#!/usr/bin/env python3
"""Plant small faults in the example programs, one at a time, and see
whether the tests of that protocol notice.

`mutate.py`, beside this file, does it to the chip's Verilog. This does it
to the programs the chip runs (sw/examples/*.pio), which are as much a part
of "the chip speaks this protocol" as the Verilog is, and which nothing but
their own tests checks.

A *mutant* is a program file with one instruction changed:

  delay+ delay-   one tick more or less after the instruction
  side            the side-set value's lowest bit flipped; or no side-set
  number          a number in the instruction one more or one less (a bit
                  count, a `set` value, a pin or flag number), and the level
                  of a `wait` or the first value of a `set pins` inverted
  jump            a conditional jump made unconditional; any jump never taken
  x/y             X where Y stands and Y where X stands
  pins            `pins` for `pindirs` and the other way
  nop             the instruction replaced by one that does nothing (and
                  keeps its delay and side-set, so the timing stays)

A mutant that does not assemble, or assembles to the same words, is not
run. Each of the others is put in the place of the file in a scratch copy
of sw/, and the protocol's test files run there, stopping at the first
failure. A mutant every test passes is a *survivor*: a hole in the tests,
or a change that makes no difference on the wire. The report lists them so
that each can be looked at.

    python3 verif/mutation/programs.py list can
    python3 verif/mutation/programs.py run can [--jobs 2] [--only tx] --out can.json
    python3 verif/mutation/programs.py report can.json
"""
import argparse
import json
import multiprocessing
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
SW = ROOT / "sw"
sys.path.insert(0, str(SW))

# A program file, and the test files that are about it.
TESTS = {
    "can": ["test_can.py"],
    "usb_device": ["test_usb_device.py"],
    "dmx_tx": ["test_dmx.py"],
    "dmx_rx": ["test_dmx.py"],
    "ethernet_tx": ["test_ethernet.py"],
    "ethernet_rx": ["test_ethernet_rx.py"],
    "modbus": ["test_modbus.py"],
    "modbus_rx": ["test_modbus.py"],
    "hdlc": ["test_hdlc.py"],
    "onewire_device": ["test_onewire_device.py"],
    "dali_rx": ["test_dali_rx.py"],
    "dht11": ["test_dht11.py"],
    "hx711": ["test_hx711.py"],
    "st7920": ["test_st7920.py"],
    "mdio": ["test_mdio.py"],
    "am2302": ["test_am2302.py"],
    "em4100": ["test_em4100.py"],
    "ethernet_store_rx": ["test_ethernet_store_rx.py"],
    "onewire_search": ["test_onewire_search.py"],
    "can_extended": ["test_can_extended.py"],
    "can_errors": ["test_can_errors.py"],
    "jtag_target": ["test_jtag_target.py"],
}

NOP = "mov y, y"


def _split(line):
    """An instruction line as (indent, body, side, delay, comment)."""
    code, sep, comment = line.partition(";")
    indent = code[:len(code) - len(code.lstrip())]
    code = code.strip()
    delay = re.search(r"\[\s*(\d+)\s*\]", code)
    code = re.sub(r"\s*\[\s*\d+\s*\]", "", code)
    side = re.search(r"\bside\s+(\S+)", code)
    body = re.sub(r"\s*\bside\s+\S+", "", code).strip()
    return indent, body, side.group(1) if side else None, int(delay.group(1)) if delay else None, (sep + comment) if sep else ""


def _join(indent, body, side, delay, comment):
    text = indent + body
    if side is not None:
        text += " side " + side
    if delay:
        text += " [%d]" % delay
    return text + ("    " + comment if comment else "")


def variants(line):
    """(kind, new line) for every fault this tool plants in one instruction line."""
    indent, body, side, delay, comment = _split(line)
    out = []

    def add(kind, body=body, side=side, delay=delay):
        out.append((kind, _join(indent, body, side, delay, comment)))

    add("delay+", delay=(delay or 0) + 1)
    if delay:
        add("delay-", delay=delay - 1)
    if side is not None:
        if side.isdigit():
            add("side", side=str(int(side) ^ 1))
        add("side", side=None)
    op = body.split()[0].lower() if body else ""
    # numbers, each one more and one less; the first of a wait or of a set to pins also inverted
    for m in re.finditer(r"(?<![\w.])(\d+)(?![\w.])", body):
        n = int(m.group(1))
        for v in (n + 1, n - 1):
            if v >= 0:
                add("number", body=body[:m.start()] + str(v) + body[m.end():])
    if op == "wait" or re.match(r"set\s+(pins|pindirs)\b", body, re.I):
        m = re.search(r"(?<![\w.])([01])(?![\w.])", body)
        if m:
            add("number", body=body[:m.start()] + str(int(m.group(1)) ^ 1) + body[m.end():])
    if op == "jmp":
        parts = body.split()
        if len(parts) > 2:                                   # conditional: always
            add("jump", body="jmp " + parts[-1])
        add("jump", body=NOP)                                # never
    elif op and body.lower() != NOP:
        add("nop", body=NOP)
    swapped = re.sub(r"\b([xy])\b", lambda m: {"x": "y", "y": "x", "X": "Y", "Y": "X"}[m.group(1)], body, flags=re.I)
    if swapped != body:
        add("x/y", body=swapped)
    swapped = re.sub(r"\b(pins|pindirs)\b", lambda m: "pindirs" if m.group(1) == "pins" else "pins", body)
    if swapped != body:
        add("pins", body=swapped)
    seen, uniq = set(), []
    for kind, text in out:
        key = " ".join(text.split(";")[0].split())
        if key not in seen and key != " ".join(line.split(";")[0].split()):
            seen.add(key)
            uniq.append((kind, text))
    return uniq


def mutants(name, only=None):
    """Every mutant of sw/examples/<name>.pio that assembles to other words:
    dicts with program, line, kind, old, new and the whole new text."""
    from mimic.asm import AsmError, assemble
    path = SW / "examples" / (name + ".pio")
    source = path.read_text()
    lines = source.split("\n")
    progs = assemble(source)
    words = {k: list(p.instructions) for k, p in progs.items()}
    out, skipped = [], {"does not assemble": 0, "the same words": 0}
    for pname, prog in progs.items():
        if only and only not in pname:
            continue
        for number, _ in prog.lines:
            old = lines[number - 1]
            for kind, new in variants(old):
                text = "\n".join(lines[:number - 1] + [new] + lines[number:])
                try:
                    got = assemble(text)
                except (AsmError, Exception):
                    skipped["does not assemble"] += 1
                    continue
                if {k: list(p.instructions) for k, p in got.items()} == words:
                    skipped["the same words"] += 1
                    continue
                out.append({"file": name, "program": pname, "line": number, "kind": kind,
                            "old": " ".join(old.split(";")[0].split()), "new": " ".join(new.split(";")[0].split()), "text": text})
    return out, skipped


def _scratch():
    d = pathlib.Path(tempfile.mkdtemp(prefix="progfaults-"))
    shutil.copytree(SW, d / "sw", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache", "*.vcd"))
    return d


_dir = None


def _run(args):
    """One mutant against its tests, in this worker's scratch copy."""
    global _dir
    m, tests, limit = args
    if _dir is None:
        _dir = _scratch()
    path = _dir / "sw" / "examples" / (m["file"] + ".pio")
    keep = path.read_text()
    path.write_text(m["text"])
    began = time.time()
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", "--no-header"] + ["tests/" + t for t in tests],
                           cwd=_dir / "sw", capture_output=True, text=True, timeout=limit)
        failed = re.search(r"^FAILED (\S+)", r.stdout, re.M) or re.search(r"^ERROR (\S+)", r.stdout, re.M)
        if r.returncode == 0:
            verdict, by = "survived", ""
        else:
            verdict, by = "caught", failed.group(1).split("::")[-1] if failed else "an error before any test"
    except subprocess.TimeoutExpired:
        verdict, by = "caught", "the tests did not end in %d s" % limit
    finally:
        path.write_text(keep)
    return {k: v for k, v in m.items() if k != "text"} | {"verdict": verdict, "by": by, "seconds": round(time.time() - began, 1)}


def run(name, jobs, only, out, limit):
    todo, skipped = mutants(name, only)
    tests = TESTS[name]
    print("%s: %d mutants to run against %s (%d did not assemble, %d assembled to the same words)"
          % (name, len(todo), ", ".join(tests), skipped["does not assemble"], skipped["the same words"]), flush=True)
    done = []
    with multiprocessing.Pool(jobs) as pool:
        for k, r in enumerate(pool.imap_unordered(_run, [(m, tests, limit) for m in todo]), 1):
            done.append(r)
            if r["verdict"] == "survived" or k % 20 == 0:
                print("%4d/%d  %-8s %s:%d  %s  ->  %s  %s" % (k, len(todo), r["verdict"], r["program"], r["line"], r["old"], r["new"], r["by"]), flush=True)
            if out:
                pathlib.Path(out).write_text(json.dumps({"file": name, "tests": tests, "skipped": skipped, "mutants": done}, indent=1))
    return done


def report(paths):
    for p in paths:
        d = json.loads(pathlib.Path(p).read_text())
        ms = d["mutants"]
        alive = [m for m in ms if m["verdict"] == "survived"]
        print("%s against %s: %d mutants, %d caught, %d survived" % (d["file"], ", ".join(d["tests"]), len(ms), len(ms) - len(alive), len(alive)))
        kinds = {}
        for m in ms:
            k = kinds.setdefault(m["kind"], [0, 0])
            k[m["verdict"] == "survived"] += 1
        print("  by kind: " + ", ".join("%s %d/%d" % (k, c, c + s) for k, (c, s) in sorted(kinds.items())))
        for m in sorted(alive, key=lambda m: (m["program"], m["line"])):
            print("  survived  %s:%d  %-8s %s  ->  %s" % (m["program"], m["line"], m["kind"], m["old"], m["new"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("list"); a.add_argument("name"); a.add_argument("--only")
    a = sub.add_parser("run"); a.add_argument("name"); a.add_argument("--jobs", type=int, default=2)
    a.add_argument("--only"); a.add_argument("--out"); a.add_argument("--limit", type=int, default=600)
    a = sub.add_parser("report"); a.add_argument("files", nargs="+")
    args = ap.parse_args()
    if args.cmd == "list":
        todo, skipped = mutants(args.name, args.only)
        for m in todo:
            print("%s:%d  %-8s %s  ->  %s" % (m["program"], m["line"], m["kind"], m["old"], m["new"]))
        print(len(todo), "mutants;", skipped)
    elif args.cmd == "run":
        done = run(args.name, args.jobs, args.only, args.out, args.limit)
        alive = sum(1 for m in done if m["verdict"] == "survived")
        print("%d mutants, %d caught, %d survived" % (len(done), len(done) - alive, alive))
    else:
        report(args.files)


if __name__ == "__main__":
    main()
