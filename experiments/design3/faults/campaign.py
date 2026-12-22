#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Build one real edit at a time. Require a clean control before fault runs."""
import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import resource
import shutil
import signal
import subprocess
import tempfile
import time

from inventory import A, D2, GENERATOR, HERE, TREE, require, sha, snapshot
from vectors import generate


def limits():
    # Protect against a runaway mutant. A resource failure earns no credit.
    resource.setrlimit(resource.RLIMIT_AS, (1400 << 20,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (240, 241))
    resource.setrlimit(resource.RLIMIT_FSIZE, (64 << 20,) * 2)


def invoke(command, cwd, log, task):
    started = time.monotonic()
    with tempfile.TemporaryFile(dir=cwd) as tmp:
        proc = subprocess.Popen(command, cwd=cwd, stdout=tmp, stderr=subprocess.STDOUT,
                                preexec_fn=limits, start_new_session=True)
        try:
            code = proc.wait(timeout=1800)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
            code = None
        tmp.seek(0)
        text = tmp.read().decode(errors="replace")
    with log.open("a") as f:
        print(f"\n=== {task} exit={code} wall={time.monotonic() - started:.3f} s", file=f)
        print(" ".join(map(str, command)), file=f)
        print(text if len(text) <= 12288 else text[:6144] + "\n...\n" + text[-6144:], file=f)
    return code, text


def diagnostics(stage, text):
    # An arbitrary nonzero status is never a build verdict.
    lines = text.splitlines()
    if stage == "loops":
        for line in lines:
            if "error:" in line.lower() and re.search(
                    r"unroll limit|generate.*(?:limit|step|exceed)|loop.*unroll", line, re.I):
                return line.strip()
    if stage.startswith("process"):
        for line in lines:
            if re.search(r"ERROR: Async reset |ERROR: Multiple edge sensitive events", line):
                return line.strip()
            if ("has no driver" in line and "output_modes" in line
                    and re.search(r"ERROR: Found \d+ problems", text)):
                return line.strip()
    return None


def simulation(code, text, rows):
    if code == 0 and re.findall(r"^D3PASS (\d+)$", text, re.M) == [str(len(rows))]:
        require("FATAL:" not in text and "ERROR:" not in text, "ambiguous simulation output")
        return {"verdict": "open", "reason": "no difference"}
    hits = re.findall(r"^FATAL: [^\n]*compare\.sv:\d+: D3MISS (\d+) "
                      r"(read|levels|directions|irq|fifo) ([a-f0-9]{8}) ([a-f0-9]{8})\s*$",
                      text, re.M | re.I)
    if code == 1 and len(hits) == 1 and "D3PASS" not in text and "ERROR:" not in text:
        cycle, channel, want, got = hits[0]
        cycle = int(cycle)
        require(cycle < len(rows) and got != want, "bad assertion")
        vector = rows[cycle].packed
        shift, width = {"read": (33, 32), "levels": (17, 16), "directions": (9, 8),
                        "irq": (0, 1), "fifo": (1, 8)}[channel]
        require(channel != "read" or (vector >> 120) & 1, "read when re is low")
        require((vector >> 122) & 1 and (vector >> shift) & ((1 << width)-1) == int(want, 16),
                "assertion unrelated to the vector")
        return {"verdict": "caught", "cycle": cycle, "channel": channel,
                "want": want, "got": got, **rows[cycle].context()}
    if "D3UNKNOWN" in text:
        return {"verdict": "open", "reason": "unknown output"}
    return {"verdict": "open", "reason": f"simulation error {code}"}


def build_commands(generator, edit):
    names = " ".join(generator.CORE + generator.SHELL)
    top = Path(generator.SHELL[-1]).stem
    if not edit.index or generator.loop_edit(edit.token):
        # A decreasing index under i<N would let the compiler run away.
        yield "loops", ["yosys", "-q", "-m", "slang", "-p",
                        f"read_slang --max-generate-steps 512 --unroll-limit 1024 --top {top} {names}"]
    # The exact four-machine top is required for core or register edits.
    # For isolated process edits check the containing module. The bench
    # always compiles the complete core including all four SM instances.
    if not edit.index or edit.name in ("mimic_core.v", "mimic_regs.vh"):
        yield "process-top", ["yosys", "-q", "-p", f"read_verilog -defer {names}; "
                              f"hierarchy -check -top {top}; proc; check -assert"]
    if not edit.index or edit.name == "mimic_sm.v":
        yield "process-sm", ["yosys", "-q", "-p", "read_verilog -defer mimic_sm.v; "
                             "hierarchy -check -top mimic_sm -chparam SUPPORT_COMPAT 1 "
                             "-chparam MRX 1 -chparam SM_ID 0; proc; check -assert"]
    if not edit.index or edit.name == "mimic_store.v":
        yield "process-store", ["yosys", "-q", "-p", "read_verilog -defer mimic_store.v; "
                                "hierarchy -check -top mimic_store; proc; check -assert"]


def run_one(out, root, generator, edit, rows):
    base = out / f"{edit.index:03d}"
    log = base.with_suffix(".log")
    log.write_text(edit.label + "\n" + edit.digest + "\n")
    record = {"index": edit.index, "edit": edit.label, "mutant_sha256": edit.digest, "passed": []}
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        src = edit.plant(generator, tmp)
        commands = list(build_commands(generator, edit))
        commands.append(("compile", ["iverilog", "-g2012", "-I.", f"-DCYCLES={len(rows)}",
                                     "-s", "compare", "-o", "run.vvp", HERE / "compare.sv",
                                     *generator.CORE]))
        for task, cmd in commands:
            code, text = invoke(cmd, src, log, task)
            if code != 0:
                detail = diagnostics(task, text) if code and code > 0 else None
                return {**record, "verdict": "build" if detail else "open",
                        "stage": task, "reason": detail or f"tool exit {code}"}
            if task == "loops" and edit.index in (29, 213):
                return {**record, "verdict": "open", "stage": task,
                        "reason": "backwards loop unexpectedly passed bounded elaboration"}
            record["passed"].append(task)
        shutil.copyfile(out / "stimulus.hex", src / "stimulus.hex")
        code, text = invoke(["vvp", "-n", "run.vvp"], src, log, "simulate")
        return {**record, **simulation(code, text, rows)}


def recipe(root, digest, cycles):
    paths = ["inventory.py", "vectors.py", "compare.sv", "campaign.py"]
    return {"source": D2, "base": A, "tree": TREE, "generator": sha((root / GENERATOR).read_bytes()),
            "vectors": digest, "cycles": cycles,
            "harness": {f: sha((HERE / f).read_bytes()) for f in paths}}


def save(path, record):
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(record, indent=2) + "\n")
    tmp.replace(path)


def campaign(out, ids, resume=False):
    out.mkdir(exist_ok=resume, parents=True)
    os.environ["TMPDIR"] = tempfile.tempdir = str(out)
    with snapshot() as (root, gen, edits):
        require(len(ids) == len(set(ids)) and set(ids) <= set(range(1, len(edits))),
                "IDs must be distinct census entries, 1 through 226")
        inputs = out / "stimulus.hex"
        rows, digest = generate(root, out / "new.hex")
        inputs_new = out / "new.hex"
        identity = recipe(root, digest, len(rows))
        path = out / "recipe.json"
        if path.exists():
            require(identity == json.loads(path.read_bytes()), "new inputs require a fresh output")
        else:
            require(not any(out.glob("[0-9]*.json")), "missing recipe")
            save(path, identity)
        inputs_new.replace(inputs)
        print("D2", digest, len(rows), "clocks", flush=True)
        for index in [0, *(ids or range(1, len(edits)))]:
            edit = edits[index]
            record = out / f"{index:03d}.json"
            if resume and record.exists():
                got = json.loads(record.read_bytes())
                require(got["edit"] == edit.label and got["mutant_sha256"] == edit.digest,
                        "cannot reuse a different edit")
                if index:
                    continue
                require(got["verdict"] == "clean", "failed control")
                continue
            print(index, edit.label, flush=True)
            result = run_one(out, root, gen, edit, rows)
            if not index:
                require((result["verdict"], result.get("reason")) == ("open", "no difference"),
                        f"clean control failed: {result} (see {out}/000.log)")
                result["verdict"] = "clean"
            save(record, result)
            print(index, result["verdict"], result.get("case", result.get("reason")),
                  result.get("cycle", ""), flush=True)
        print("totals", dict(Counter(json.loads(p.read_bytes())["verdict"]
                                    for p in out.glob("[0-9][0-9][0-9].json"))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="*")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    campaign(args.output.resolve(), args.ids, args.resume)
