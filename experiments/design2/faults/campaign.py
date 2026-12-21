"""Plant one edit per clean copy. Stop at the first positive witness."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
from xml.etree import ElementTree as ET

import inventory


class Undecided(ValueError):
    """A real check finished, but neither proved nor refuted the property."""


def formal_result(code, log, trace):
    if code == 0 and "DONE (PASS, rc=0)" in log:
        return None
    # An induction trace can start in an unreachable state. A FAIL
    # may mention it before the base case, even at a different line.
    base = "\n".join(line for line in log.splitlines() if ".induction:" not in line)
    match = re.search(r"Assert failed in [^\n]*?: (\w+_props\.v:\d+(?:\.\d+)?)", base)
    if code == 2 and trace and match and "DONE (FAIL, rc=2)" in log:
        return match[1]
    if code == 4 and "DONE (UNKNOWN, rc=4)" in log:
        raise Undecided("Induction did not close")
    raise ValueError("Missing formal verdict or counterexample")


def simulation_result(code, xml, name):
    cases = [case for case in ET.fromstring(xml).iter("testcase") if case.get("name") == name]
    if len(cases) != 1:
        raise ValueError("Missing or duplicate test")
    case, = cases
    if code == 0 and not len(case):
        return None
    failure = case.find("failure")
    if code == 2 and len(case) == 1 and failure is not None:
        kind, what = failure.get("error_type"), failure.get("error_msg", "")
        if kind == "AssertionError" and what.strip():
            return what.strip().splitlines()[0][:160]
    raise ValueError("Missing assertion failure")


def invoke(command, cwd, log, note):
    result = subprocess.run(command, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    with log.open("a") as f:
        print("\n===", note, "exit", result.returncode, "===", file=f)
        f.write(result.stdout)
    return result.returncode, result.stdout


def build(src, mutate, log):
    top = Path(mutate.SHELL[-1]).stem
    names = mutate.CORE + mutate.SHELL
    code, _ = invoke(["iverilog", "-g2005", "-I.", "-o", os.devnull, "-s", top, *names],
                     src, log, "compile")
    if code:
        raise ValueError("Review compile diagnostic")
    # For example, a reset inverted in the body can still simulate. Can
    # the front end actually build the asynchronous reset on this flop?
    script = (f"read_verilog -defer {' '.join(names)}; hierarchy -check -top {top}; "
              "proc; check -assert")
    code, text = invoke(["yosys", "-q", "-p", script], src, log, "build")
    if code:
        error = re.search(r"ERROR: (Async reset [^\n]+)", text)
        if not error:
            raise ValueError("Review synthesis diagnostic")
        return error[1]
    return None


def formal(src, root, task, log):
    work = src.parent / "verif/formal"
    work.mkdir(parents=True, exist_ok=True)
    for suffix in (".sby", "_props.v"):
        file = root / "verif/formal" / (task + suffix)
        shutil.copyfile(file, work / file.name)
    code, text = invoke(["sby", "-f", task + ".sby", "prove"], work, log, task)
    proof = work / (task + "_prove")
    if ((proof / "src/mimic_mrx.v").read_bytes() != (src / "mimic_mrx.v").read_bytes()):
        raise ValueError("The proof did not use the planted receiver")
    traces = [f for f in proof.glob("engine_*/trace*.vcd") if "induct" not in f.name and f.stat().st_size]
    return formal_result(code, text, bool(traces))


def lockstep(src, root, task, log):
    module, test, storage = task.split(".")
    work = src.parent / task
    work.mkdir()
    xml = work / "result.xml"
    command = ["make", "-s", f"SRC={src}", f"SIM_BUILD={work}", f"COCOTB_RESULTS_FILE={xml}",
               f"MODULE={module}", f"COCOTB_TEST_MODULES={module}", f"STORAGE={storage}",
               f"COCOTB_TEST_FILTER=\\.{test}$$"]
    code, _ = invoke(command, root / "verif/lockstep", log, task)
    return simulation_result(code, xml.read_text(), test)


def tests(m):
    name, _, _, _, label = m
    line = int(label.split(":")[1])
    if name == "mimic_mrx.v":
        order = ["mrx_track", "mrx48", "mrx"]
        if 83 <= line <= 87 or line == 141:
            order = ["mrx48", "mrx", "mrx_track"]
        if 89 <= line <= 96:
            order = ["mrx", "mrx48", "mrx_track"]
        return order + ["mrx_track.clock_tracking.flop", "mrx48.both_clocks.flop"]
    if line == 473:
        return ["test_collisions.flags.flop", "test_lockstep.crc_start_words.flop"]
    if line >= 433 or (name.endswith(".vh") and line == 46):
        return ["mrx_track.clock_tracking.flop", "mrx48.both_clocks.flop",
                "test_collisions.receiver.flop"]
    storage = ["flop", "latch"]
    if line in (405, 414, 417, 420, 423, 426) and int(label.split(":")[2].split()[0]) > 70:
        storage.reverse()
    return [f"{task}.{mode}" for mode in storage for task in
            ("test_collisions.pins", "two_matches.two_matches", "test_collisions.config_sampling")]


def check(root, mutate, output, index, m, tasks):
    log = output / f"{index:03d}.log"
    log.write_text(m[4] + "\n")
    with tempfile.TemporaryDirectory() as tmp:
        src = mutate.planted(m, tmp)
        sha = hashlib.sha256((src / m[0]).read_bytes()).hexdigest()
        row = dict(index=index, edit=m[4], mutant_sha256=sha, passed=[])
        failure = build(src, mutate, log)
        if failure:
            return dict(row, verdict="invalid", check="build", detail=failure)
        for task in tasks:
            test = lockstep if "." in task else formal
            try:
                failure = test(src, root, task, log)
            except Undecided:
                row.setdefault("undecided", []).append(task)
                continue
            if failure:
                return dict(row, verdict="caught", check=task, detail=failure)
            row["passed"].append(task)
        return dict(row, verdict="review")


def run(output, ids, extra=None):
    output.mkdir(parents=True, exist_ok=True)
    with inventory.candidate() as (root, mutate):
        new = list(inventory.changed(mutate))
        plan = {i: extra or tests(m) for i, m in enumerate(new, 1) if not ids or i in ids}
        if not plan or set(ids) - plan.keys():
            raise ValueError("No such fault in this diff")
        controls = sorted(set(task for series in plan.values() for task in series))
        for index in [0, *plan]:
            m = mutate.NONE if not index else new[index-1]
            tasks = controls if not index else plan[index]
            print(index, m[4], flush=True)
            row = check(root, mutate, output, index, m, tasks)
            if not index:
                if row["verdict"] != "review" or row["passed"] != controls:
                    raise ValueError("Unmodified candidate failed")
                row["verdict"] = "clean"
            print(index, row["verdict"], row.get("check", ""), row.get("detail", ""), flush=True)
            (output / f"{index:03d}.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("ids", type=int, nargs="*")
    parser.add_argument("--task", action="append", help="run just this check (repeatable)")
    args = parser.parse_args()
    run(args.output.resolve(), args.ids, args.task)
