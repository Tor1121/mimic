# SPDX-License-Identifier: Apache-2.0
"""Run the original pin and lockstep checks on a staged chip.

Compare the test names in the simulator XML to the functions declared
in the requested modules. A skipped, renamed, missing or duplicate case
is a failure. Save logs in a fresh directory, including on a failed run.
"""
import argparse
import ast
from collections import Counter
import gzip
from hashlib import sha256
from importlib.machinery import PathFinder
import json
import os
from pathlib import Path
import subprocess
import tempfile
import xml.etree.ElementTree as ET

LAB = Path(__file__).resolve().parents[1]
OLD = LAB.parent / "design2"
ROOT = LAB.parents[1]

SUITES = {
    "lockstep": ("test_lockstep,test_isa_encodings,test_watchdog_pin", 15),
    "edges": ("pin_contract,test_collisions,wait_edges,long_run_finds,window_bus", 36),
    "two": ("two_matches,mrx48,mrx_track,address_and_frame", 4),
    "issue": ("issue_lockstep", 1),
    "measured": ("measured_lockstep", 1),
    "outputs": ("output_lockstep", 1),
    "order": ("order_lockstep", 1),
    "pages": ("page_pins", 2),
    "chip": ("test,test_store_chip,filter_frames,test_experiment", 58),
    "additional": ("window_pins,wait_bursts,test_ethernet_store_chip", 7),
    "features": ("combined_pins,match_pins,mrx48_pins,mrx_track_pins,exchange_pins,burst_pins", 6),
    "overlap": ("overlap_pins,reverse_pins", 2),
    "reports": ("report_pins,repeat_pins", 2),
    "retry": ("retry_pins", 1),
    "timer": ("timer_pins", 1),
    "recover": ("sof_retry_pins", 1),
    "return": ("filtered_pins,udp_pins", 2),
    "image": ("board_image_pins", 1),
}
CORE = ("lockstep", "edges", "two", "outputs", "order", "issue", "measured")
EXTRA = [LAB / part for part in ("pio", "fair", "report", "overlap", "link", "immediate", "pico", "measured")] + [
    OLD / "ethernet48", OLD / "burst", ROOT]


def sources(chip, key):
    base = chip / ("verif/lockstep" if key in CORE else "test")
    return {name: next(d / f"{name}.py" for d in [base, *EXTRA] if (d / f"{name}.py").is_file())
            for name in SUITES[key][0].split(",")}


def dependencies(chip, key):
    """Put the selected suite before helpers that may have the same filename."""
    modules = sources(chip, key)
    dirs = [chip / "sw", *(path.parent for path in modules.values()), chip / "sw/tests", *EXTRA]
    paths = list(dict.fromkeys(map(str, dirs)))
    for name, path in modules.items():
        found = PathFinder.find_spec(name, paths)
        if not found or not found.origin or Path(found.origin).resolve() != path.resolve():
            raise ValueError(f"Wrong import for {name}, expected {path}, got {found}")
    return paths


def discovered(chip, key):
    _, count = SUITES[key]
    result = []
    for module, src in sources(chip, key).items():
        for node in ast.parse(src.read_text()).body:
            if isinstance(node, ast.AsyncFunctionDef):
                if any(ast.unparse(d).startswith("cocotb.test(") for d in node.decorator_list):
                    result.append(f"{module}.{node.name}")
    if len(result) != count or len(set(result)) != count:
        raise ValueError(f"Expected {count} unique cases in {key}. Saw {result}")
    return sorted(result)


def receipt(xml, required):
    cases = ET.parse(xml).findall(".//testcase")
    names = [e.attrib["classname"]+"."+e.attrib["name"] for e in cases]
    if any(e.findall("failure") or e.findall("error") or e.findall("skipped") for e in cases):
        raise ValueError(f"Failed or skipped case in {xml}")
    if sorted(names) != required:
        raise ValueError(f"Unexpected {Counter(names)-Counter(required)}, missing {Counter(required)-Counter(names)}")
    return {"passed": len(cases), "cases": required,
            "duration_ns": sum(float(e.attrib["sim_time_ns"]) for e in cases)}


def run(chip, out, key, storage, netlist):
    core = key in CORE
    wd = chip / ("verif/lockstep" if core else "test")
    if core and netlist:
        raise ValueError("Internal state lockstep applies to RTL")
    if not core and storage == "latch":
        raise ValueError("Use --storage latch for lockstep or --gates for routed pins")
    required = discovered(chip, key)
    modules = SUITES[key][0]
    dep = dependencies(chip, key)
    env = dict(os.environ, PWD=str(wd), PYTHONPATH=os.pathsep.join(map(str, dep)),
               PYTHONDONTWRITEBYTECODE="1", BURST_MHZ="48", OVERLAP_FAST="1")
    for name in ("COCOTB_TESTCASE", "COCOTB_TEST_FILTER", "COCOTB_TEST_MODULES",
                 "TESTCASE", "VERILOG_SOURCES", "COMPILE_ARGS", "GATES", "MODULE", "DUMP"):
        env.pop(name, None)
    xml = out / (key+".xml")
    log = out / (key+".log")
    cmd = ["make", "SIM=icarus", "WAVES=0", "SIM_BUILD="+str(out/("core" if core else "package")),
           "COCOTB_RESULTS_FILE="+str(xml), "MODULE="+modules, "COCOTB_TEST_MODULES="+modules]
    if core:
        cmd.extend(["SEEDS=20", "CYCLES=5000", "STORAGE="+storage])
    if netlist:
        cmd.append("GATES=yes")
    with log.open("xb") as stream:
        status = subprocess.call(cmd, cwd=wd, env=env, stdout=stream, stderr=subprocess.STDOUT)
    if status:
        print(log.read_text(errors="replace")[-5000:])
        raise RuntimeError(f"{key} failed with status {status}")
    entry = receipt(xml, required)
    entry["log_sha256"] = sha256(log.read_bytes()).hexdigest()
    print(key, entry["passed"], "passed", flush=True)
    return entry


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("chip", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("suites", nargs="+", choices=SUITES)
    p.add_argument("--storage", choices=["ff", "latch"], default="ff")
    p.add_argument("--gates", type=Path)
    p.add_argument("--list", action="store_true")
    a = p.parse_args()
    chip = a.chip.resolve()
    if a.list:
        for key in a.suites:
            dependencies(chip, key)
            print(key, len(discovered(chip, key)))
        return
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    if len(set(a.suites)) != len(a.suites):
        p.error("Do not count a suite twice")
    meta = {"storage": a.storage, "checks": {}}
    if (chip / ".git").exists():
        meta["tree"] = subprocess.check_output(["git", "write-tree"], cwd=chip, text=True).strip()
        subprocess.run(["git", "diff", "--quiet"], cwd=chip, check=True)
    # Use the unchanged Makefile's fixed netlist name. Refuse to replace one.
    nl = chip / "test/gate_level_netlist.v"
    with tempfile.TemporaryDirectory(dir=out) as td:
        target = Path(td) / "gates.v"
        if a.gates:
            content = a.gates.read_bytes()
            if a.gates.suffix == ".gz":
                content = gzip.decompress(content)
            meta.update(storage="gates", nl_sha256=sha256(content).hexdigest())
            target.write_bytes(content)
            nl.symlink_to(target)
        try:
            for key in a.suites:
                meta["checks"][key] = run(chip, out, key, a.storage, a.gates)
                (out / "receipt.json").write_text(json.dumps(meta, indent=2) + "\n")
        finally:
            if a.gates and nl.is_symlink() and nl.readlink() == target:
                nl.unlink()


if __name__ == "__main__":
    main()
