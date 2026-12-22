# SPDX-License-Identifier: Apache-2.0
"""Collect the actual write ports on every edge of the two-machine demo."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from compare import EXPECTED, HERE, observations, require
from run import COMPAT, HOST_IDLE, REC, Tape, after, compile_programs, snapshot, sources, tree

PLANES = ("levels", "dirs")
OPS = ("irqwait", "wait", "set")
CASES = {"main": "hold", "c2": "hold", "e1": "hold", "enabled": "retire"}
COLUMNS = "sm0 sm1 pc0 pc1 irq level enable".split()


def start(images, plane, command, mode):
    tape = Tape(mode)
    edge = tape.launch(images, plane, command)
    init = []
    for pads, mid, flags, addr, value, *_ in map(REC.unpack, tape.rows[:edge]):
        require(pads == mid == 0 and flags in (0, 2), "Unexpected bus stimulus")
        require(addr != COMPAT or mode == "retire" and value == 64, "Unexpected option")
        init.append(f"{flags // 2:x} {addr:x} {value:x}\n")
    require(edge == 55 and len(tape.rows) == edge+HOST_IDLE and
            not any(REC.unpack(x)[2] for x in tape.rows[edge:]), "Launch or bus activity")
    return "".join(init)


def decode(output, plane):
    samples = []
    for line in output.splitlines():
        pm, pv, dm, dv, *state = [int(v, 16) for v in line.split()]
        mask, value = (pm, pv) if plane == "levels" else (dm, dv)
        require((dm if plane == "levels" else pm) == 0, "Write to the wrong latch")
        require(mask <= 3 and not value & ~mask, "Unexpected writers")
        writes = [(value >> k & 1) if (mask >> k & 1) else None for k in range(2)]
        samples.append(writes + state)
    return samples


def check(samples, plane, command, mode, reference):
    require(len(samples) == HOST_IDLE == 32, "Incomplete capture")
    idx = 5 if plane == "levels" else 6
    prev = 0
    for tick, row in enumerate(samples):
        require(tuple(row[2:]) == after(tick, mode, plane, command), f"State at {tick} {row}")
        for value in row[:2]:
            require(value in (0, 1, None), "Invalid bit")
            if value is not None:
                prev = value
        require(row[idx] == prev, "Output differs from competing writes")
        require(row[0] == (0 if tick == 5 else None), "Unexpected SM0 write")
        repeat = command == "wait" or (command == "irqwait" and mode == "hold")
        require(row[1] == (1 if tick < (8 if repeat else 1) else None),
                "Unexpected SM1 side-set write")
    tag = f"{plane}-{command}-auto"
    require(f"{snapshot(samples[-1][2:]):08x}" == reference[mode]["snapshots"][tag],
            "Endpoint differs from separate replay")
    return dict(zip(COLUMNS, map(list, zip(*samples, strict=True)), strict=True))


def collect(top):
    raw = observations()
    images = compile_programs()
    demo = json.loads((HERE/"demo.json").read_bytes())
    require(sources() == demo["src"], "Changed replay sources")
    data = {}
    for plane in PLANES:
        for op in OPS:
            name = f"{plane}-{op}-auto"
            data[name] = dict(words=[f"{x:04x}" for x in images[plane == "dirs", op]],
                              sample=list(raw).index(name)+1, pico=f"{raw[name]:08x}")
    for variant in ("main", "c2", "e1"):
        chip = top / variant
        src = chip/"src"
        require(tree(src) == demo["src"][variant], "Different " + variant)
        for latch in (0, 1):
            with TemporaryDirectory() as tmp:
                build = Path(tmp)
                subprocess.run(["iverilog", "-g2005", f"-DLS_LATCH={latch}", "-s", "scope",
                                "-o", "sample", "-I", src, HERE / "scope.v",
                                chip / "verif/lockstep/tb_core.v",
                                *(src / f"mimic_{m}.v" for m in
                                  ("core", "sm", "fifo", "cfg", "seq", "crc", "mrx", "store"))],
                               check=True, cwd=build)
                for case in ([variant] if variant != "e1" else [variant, "enabled"]):
                    mode = CASES[case]
                    for tag, result in data.items():
                        plane, op, _ = tag.split("-")
                        (build / "start.hex").write_text(start(images, plane, op, mode))
                        out = subprocess.check_output(["vvp", "sample"], cwd=build, text=True)
                        samples = decode(out, plane)
                        trace = check(samples, plane, op, mode, demo["result"])
                        require(not latch or result[case] == trace, "Register versions disagree")
                        result[case] = trace
    for name, result in data.items():
        require(result["main"] == result["c2"] == result["e1"], name+" legacy difference")
        require(("irqwait" in name) == (result["c2"] != result["enabled"]),
                name+" unexpected option effect")
    return dict(capture_sha256=EXPECTED, ticks=HOST_IDLE,
                src={k: demo["src"][k] for k in ("main", "c2", "e1")}, cases=data)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("top", type=Path, help="directory of staged main, c2, e1")
    args = p.parse_args()
    print(json.dumps(collect(args.top.resolve()), separators=(",", ":")))
