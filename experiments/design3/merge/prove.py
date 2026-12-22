# SPDX-License-Identifier: Apache-2.0
"""Check a staged chip's four writer ports through both storage models."""
import argparse
import json
from pathlib import Path
import re
import resource

from extract import HERE, cut, elaborate, file_hashes, identify, require, yosys
from faults import FAULTS, edit, reset_edit
from replay import predict, rows, verify

CHECK_FILES = ["contract.sv", "extract.py", "faults.py", "prove.py", "replay.py", "replay.sv"]
SHOW = "rst_n,meta,core_n,raw_out,raw_oe,inv_out,inv_oe,core_out,core_oe,irq_pin,irq,uo_out,uio_out,uio_oe"
WITNESSES = ("reset", "handoff", "overrides")


def witness_commands():
    """Require actual transitions. The last frame must exist in each query."""
    tape = list(rows())
    expected = list(predict(tape))
    # A pair of overlays with simultaneous level and OE withdrawal,
    # followed by empty masks with deliberately nonzero stale data.
    handoff = ["-set rst_n 1 -set core_n 1 -set inv_out 0 -set inv_oe 0"]
    for index, t in enumerate(range(3, 7), 1):
        for p, value in zip(["pins_mask", "pins_val", "dirs_mask", "dirs_val"], tape[t][1][4:8]):
            handoff.append(f"-set-at {index} {p} 128'h{value:x}")
        for p, value in zip(["raw_out", "raw_oe"], expected[t][2:4]):
            handoff.append(f"-set-at {index+1} {p} {value}")
        for p, value in zip(["uio_out", "uio_oe"], expected[t][-3:-1]):
            handoff.append(f"-set-at {index+1} {p} {value}")
    wanted = [
        (4, "-set-at 1 rst_n 0 -set-at 2 rst_n 1 -set-at 2 meta 0 -set-at 2 core_n 0 "
            "-set-at 3 rst_n 1 -set-at 3 meta 1 -set-at 3 core_n 0 "
            "-set-at 4 rst_n 1 -set-at 4 meta 1 -set-at 4 core_n 1 "
            "-set-at 4 raw_out 0 -set-at 4 raw_oe 0 -set-at 4 uio_out 0 -set-at 4 uio_oe 0"),
        (5, " ".join(handoff)),
        (2, "-set rst_n 1 -set core_n 1 -set irq 1 -set irq_pin 1 -set core_out 0 "
            "-set-at 1 dq_out_en 0 -set-at 1 miso 1 -set-at 1 uo_out 12 "
            "-set-at 2 dq_out_en 1 -set-at 2 dq_out 3 -set-at 2 miso 0 -set-at 2 uo_out 3"),
    ]
    for label, (n, conditions) in zip(WITNESSES, wanted, strict=True):
        yield (f"sat -seq {n} {conditions} -prove sampled 0 -prove-skip {n-1} "
               f"-falsify -show {SHOW} -dump_vcd {label}.vcd")


def job(other, latch, kind):
    args = f"-DOTHER={other}" + (" -DLATCH" if latch else "")
    if kind == "edited":
        args += " -DEDITED"
    assertions = 19 if latch else 17
    start = f"""read_json pad.json
check -assert
write_verilog -noattr dut.v
read_verilog -formal -sv {args} "{HERE}/contract.sv"
hierarchy -check -top merge_proof
proc
flatten
check -assert
async2sync
chformal -lower
opt -full
check -assert
select -assert-none t:$assume
select -assert-count {assertions} t:$assert
"""
    if kind == "reset":
        tests = ["sat -seq 2 -set-at 1 rst_n 0 -prove-asserts -falsify "
                 f"-show {SHOW} -dump_vcd reset_high.vcd"]
    else:
        guard = "-set damage 0 " if kind == "edited" else ""
        tests = [f"sat -seq 2 {guard}-prove-asserts -verify -show-ports -dump_vcd failure.vcd"]
        if kind == "clean":
            tests.extend(witness_commands())
        else:
            for i, (name, *_) in enumerate(FAULTS, 1):
                tests.append(f"sat -seq 2 -set damage {i} -prove-asserts -falsify "
                             f"-show damage,{SHOW} -dump_vcd {name}.vcd")
    return start + "\n".join(tests) + "\n"


def check_log(log, work, kind, latch):
    targets = {"clean": WITNESSES, "edited": [t[0] for t in FAULTS], "reset": ["reset_high"]}[kind]
    results = re.findall(r"(?m)^SAT proof finished .*: (SUCCESS|FAIL)!$", log)
    require(results == ["SUCCESS"] * int(kind != "reset") + ["FAIL"] * len(targets),
            f"Unexpected verdicts in {work}")
    # Count each assertion in each of the two proof frames, including
    # those simplified to true by structural equality.
    nproofs = 1 + (len(FAULTS) if kind == "edited" else 0)
    n = 19 if latch else 17
    require(log.count("Import proof for assert: ") == 2*n*nproofs, "Missing assertions")
    initial = re.findall(r"(?m)^Final init constraint equation: (.+)$", log)
    require(initial == [r"\sampled = 1'0"] * len(results), "Unexpected initial state constraint")
    require({p.stem for p in work.glob("*.vcd")} == set(targets), "Missing counterexample or witness")
    for i, target in enumerate(targets, 1):
        trace = (work / f"{target}.vcd").read_text()
        require("#2\n" in trace and ("#5\n" in trace if target == "handoff" else True),
                f"Truncated {target}")
        if kind == "edited":
            key, = re.findall(r"(?m)^\$var wire 4 (\S+) \\damage \$end$", trace)
            bits = re.findall(r"(?m)^b([01]{4}) " + key + "$", trace)
            require(bits and set(bits) == {f"{i:04b}"}, f"Incorrect selector in {target}")


def solve(work, other, kind, latch):
    source = job(other, latch, kind)
    checked = yosys(work, "proof", source)
    check_log(checked, work, kind, latch)
    tape, failed = verify(work, other, kind)
    print(work.name, "SAT and replay passed", len(failed), "edits caught", flush=True)
    return tape, failed


def run(src, out, latch):
    out.mkdir()
    package, = src.glob("tt_um_*.v")
    core = src / "mimic_core.v"
    full_set = {}
    tapes = set()
    for kind in ("clean", "edited", "reset"):
        work = out / kind
        work.mkdir()
        if kind == "reset":
            reset_edit(out / "clean/pad.json", work / "pad.json")
            other = clean_width
        else:
            paths = edit(work, core, package) if kind == "edited" else (core, package)
            elaborate(src, work, *paths, latch)
            other = cut(work / "raw.json", work / "pad.json", package.stem, latch, kind == "edited")
            if kind == "clean":
                clean_width = other
            else:
                require(other == clean_width, "Edit changed unrelated external inputs")
        digest, detected = solve(work, other, kind, latch)
        tapes.add(digest)
        full_set.update(detected)
    require(len(tapes) == 1 and len(full_set) == len(FAULTS)+1, "Partial detection or different input")
    return tapes.pop(), full_set


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("chip", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    src = (args.chip / "src").resolve(strict=True)
    variant, identity = identify(src)
    checks = [HERE / p for p in CHECK_FILES]
    initial = file_hashes(checks)
    out = args.out.resolve()
    out.mkdir()
    for latch in (False, True):
        print(variant, "latch" if latch else "FF", identity, flush=True)
        record = run(src, out / ("latch" if latch else "ff"), latch)
        if not latch:
            first = record
        else:
            require(first == record, "Different samples across storage models")
    require(identify(src) == (variant, identity) and initial == file_hashes(checks),
            "Source changed during verification")
    tape, detected = record
    receipt = dict(variant=variant, source=identity, check_files=initial,
                   assertions={"ff": 17, "latch": 19}, witnesses=WITNESSES,
                   replay_clocks=len(list(rows())), stimulus_sha256=tape,
                   first_mismatch=["sample", "event", "field", "expected", "observed"],
                   faults_detected=detected)
    (out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    usage = (resource.getrusage(i) for i in (resource.RUSAGE_SELF, resource.RUSAGE_CHILDREN))
    print(f"Total CPU seconds including children {sum(x.ru_utime + x.ru_stime for x in usage):.2f}")


if __name__ == "__main__":
    main()
