# SPDX-License-Identifier: Apache-2.0
"""Read a saved, fully routed provisional database. No placement or routing."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sys

from openroad import Design, Tech


def need(ok, message):
    if not ok:
        raise ValueError(message)


def load(p):
    return json.loads(p.read_bytes())


def sha(p):
    with p.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def electrical(folder, metrics, pins):
    from verif.layout.electrical import failures
    priority = dict(fanout=0, slew=1, cap=2)
    affected, corners, hashes = {}, {}, {}
    paths = sorted(folder.glob("nom_*/checks.rpt"))
    need(len(paths) == 3, "Missing corner")
    for path in paths:
        c = path.parent.name
        count = Counter()
        fanout = {}
        for kind, pin, limit, value in failures(path.read_text()):
            count[kind] += 1
            net = pins.get(pin.removeprefix("\\"), pin)
            affected[net] = min(priority[kind], affected.get(net, 3))
            if kind == "fanout":
                need(net not in fanout and limit == 8 and int(value) == value > limit, pin)
                fanout[net] = (pin, int(value))
        for key in priority:
            need(metrics[f"design__max_{key}_violation__count__corner:{c}"] == count[key], c + "/" + key)
        corners[c] = fanout
        hashes[c] = sha(path)
    return sorted(affected, key=lambda n: (affected[n], n)), corners, hashes


def read_db(path, names, script):
    tech = Tech()
    design = Design(tech)
    design.readDb(str(path))
    requested = set(names)
    found, clocks = set(), {}
    for net in design.getBlock().getNets():
        name = net.getName().replace("\\", "")
        if name not in requested:
            continue
        need(name not in found and net.getWire() is not None and not net.isSpecial()
             and len(net.getBTerms()) == 0, "Duplicate or non-internal net " + name)
        found.add(name)
        if net.getSigType() == "SIGNAL":
            continue
        match = re.fullmatch(r"clknet_leaf_(\d+)_clk_regs", name)
        need(net.getSigType() == "CLOCK" and match, "Unrecognized clock " + name)
        terms = list(net.getITerms())
        driver, = [t for t in terms if t.getIoType() == "OUTPUT"]
        inst = driver.getInst()
        pin = inst.getName() + "/" + driver.getMTerm().getName()
        n = sum(t.getIoType() == "INPUT" for t in terms)
        need(n == len(terms) - 1 and 8 < n <= 64 and inst.getMaster().getName() == "sg13cmos5l_buf_8"
             and pin == f"clkbuf_leaf_{match[1]}_clk_regs/X", "Unexpected leaf " + name)
        clocks[name] = (pin, n)
    need(found == requested and clocks, "Missing selected net or clock")
    # Execute the original signal procedure on each selected clock in a
    # read-only replay. The first guard must reject every one of them.
    design.evalTclString(script)
    for name in clocks:
        result = design.evalTclString("catch {split_signal [[ord::get_db_block] findNet " + name +
                                     "]} reply; set reply")
        need(result == "expected a routed internal signal on " + name, "Signal guard failed on " + name)
    return clocks


def signal_proc(path):
    text = path.read_text()
    head = "proc split_signal {net} {"
    need(text.count(head) == 1, "Missing signal procedure")
    return head + text.split(head)[1].split("\n}\n")[0] + "\n}"


def main(folder, out):
    from verif.layout import electrical as rules, repair
    chip = Path.cwd()
    run = chip / "runs/wokwi"
    step, = run.glob("*-project-repairrouting")
    failed = chip / "before-leaves"
    saved = load(folder / "manifest.json")
    incoming = step / "apply/state_in.json"
    need(incoming.read_bytes() == (failed / "apply/state_in.json").read_bytes(), "Different route")
    state = load(incoming)
    for name, key in (("input.odb", "odb"), ("input.nl.v", "nl")):
        need(sha(folder / name) == saved["files"][str(Path(state[key]).relative_to(chip))], name)
    metrics = load(step / "trial-metrics.json")
    need(metrics["route__drc_errors"] == state["metrics"]["route__drc_errors"] == 0, "Unfinished route")
    iterations = [int(k.split(":")[-1]) for k in metrics if k.startswith("route__drc_errors__iter:")]
    need(metrics[f"route__drc_errors__iter:{max(iterations)}"] == 0, "Missing last clean round")
    old, new = (load(p / "repairs.json") for p in (failed, step))
    for p, values in ((failed, old), (step, new)):
        config = load(p / "apply/config.json")
        need(values == {k: config[k] for k in values}, "Plan differs from actual invocation")
    before = (folder / "input.nl.v").read_text()
    pins, _ = rules.connections(before)
    names, fanouts, hashes = electrical(folder, metrics, pins)
    hold = old["MIMIC_HOLD_PINS"]
    delays = {}
    for pin in hold:
        delays.setdefault(pins[pin], []).append(pin)
    need(not set(delays).intersection(names), "Shared repair")
    need(names + list(delays) == old["MIMIC_REPAIR_NETS"], "Different selection")
    proc = signal_proc(failed / "mimic_repair.tcl")
    need(proc == signal_proc(chip / "src/mimic_repair.tcl"), "Changed signal procedure")
    clocks = read_db(folder / "input.odb", old["MIMIC_REPAIR_NETS"], proc)
    need(all(found == clocks for found in fanouts.values()), "Reported and routed clock loads disagree")
    first = old["MIMIC_REPAIR_NETS"][0]
    log = failed / "apply/mimic-splitlongnets.log"
    error = "expected a routed internal signal on " + first
    need(first in clocks and log.read_text().rstrip().endswith(error), "Original rejection")
    plan = repair.clock_plan(before, old["MIMIC_REPAIR_NETS"])
    need(old | {"MIMIC_REPAIR_NETS": plan} == new, "Unrelated plan change")
    flat = iter(old["MIMIC_REPAIR_SIZES"])
    sizes = {key: (a, b) for key, a, b in zip(flat, flat, flat, strict=True)}
    after = Path(load(step / "state_out.json")["nl"])
    cells, inserted = repair.verify_buffers(before, after.read_text(), plan, sizes, delays)
    branches = [line.split() for line in (step / "apply/mimic-splitlongnets.log").read_text().splitlines()
                if line.startswith("Clock branch ")]
    need(Counter(b[2] for b in branches) == Counter(n for n in plan if n in clocks), "Clock insertions")
    need(all(len(b[7:]) == int(b[4]) <= 8 for b in branches), "Clock load")
    settings = load(run / "resolved.json")
    need(saved["density"] == settings["PL_TARGET_DENSITY_PCT"] and
         all(settings[k] == v for k, v in saved["settings"].items()), "Different policy")
    receipt = dict(scope="Provisional route and step 47 repair only", density=saved["density"],
                   settings=saved["settings"], last_clean_iteration=max(iterations),
                   clocks_by_corner={k: len(v) for k, v in fanouts.items()}, electrical_nets=len(names),
                   clock_nets=len(clocks), fanout_histogram=dict(sorted(Counter(n for _, n in clocks.values()).items())),
                   signal_nets=len(set(plan) - set(clocks)), hold_nets=len(delays), drive_changes=len(sizes),
                   rejected_by_unchanged_signal_proc=len(clocks), first_error=error,
                   first_driver=clocks[first][0], first_fanout=clocks[first][1], limit=8,
                   first_branches=[int(b[4]) for b in branches if b[2] == first],
                   verified_original_instances=cells, clock_buffers=len(branches), total_added_buffers=inserted,
                   sha256=dict(odb=sha(folder / "input.odb"), before=sha(folder / "input.nl.v"), after=sha(after),
                               original=sha(failed / "repairs.json"), revised=sha(step / "repairs.json"),
                               command_input=sha(incoming), error_log=sha(log), trial=sha(step / "trial-metrics.json"),
                               signal_proc=hashlib.sha256(proc.encode()).hexdigest(), checks_in_logs=hashes))
    with out.open("x") as f:
        print(json.dumps(receipt, indent=2), file=f)


if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    main(Path(sys.argv[1]), Path(sys.argv[2]))
