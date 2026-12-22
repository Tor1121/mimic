"""Check the measured candidate with the register-boundary checks added after the freeze."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "faults"))
import inventory
from options_off import separate
from release import chip, require


# These tests were added on main after the candidate source and suite were pinned.
REVISION = "21c88f7e7f1ed4f8cab09aa5172944507686d4cf"


def replace(source, old, new):
    require(source.count(old) == 1, "Unexpected source " + old)
    return source.replace(old, new)


def prepare(root):
    """Make a temporary RTL view. Leave all the tests, including the pin check, alone."""
    mrx = root / "src/mimic_mrx.v"
    # A waveform includes even static function locals in an untaken branch.
    source = replace(mrx.read_text(), "early, late;\n\n", "early, late;\n")
    start = "            {s_prev, s_st, s_q,"
    mrx.write_text(replace(source, start, "            {advance, acquire, outside, early, late} = 10'd0;\n" + start))

    # Name both maps. The old assertion checks the original one. The check
    # below follows the extended map all the way to each consumer on both DUTs.
    core = root / "src/mimic_core.v"
    old = "    wire [31:0] pins = {1'b0, match_b_q, 2'd0, line_on, match_q, crc_send_bit, crc_ok, irq, phys};"
    new = """    wire [31:0] pins = {4'd0, line_on, match_q, crc_send_bit, crc_ok, irq, phys};
    wire [31:0] extended_pins = {pins[31], match_b_q, pins[29:0]};"""
    source = replace(core.read_text(), old, new)
    source = replace(source, ".pins(pins)", ".pins(extended_pins)")
    source = replace(source, "bus_rdata = pins;", "bus_rdata = extended_pins;")
    core.write_text(source)


def circuit(mod):
    """Retain every bit number, port, connection, parameter, cell type and multiplicity."""
    objects = []
    for c in mod["cells"].values():
        if c["type"] == "$scopeinfo":
            require(not c["connections"], "Scope with electrical connections")
            continue
        # Only instance names, labels on wires and synthesis metadata can differ.
        require(set(c) <= {"type", "parameters", "port_directions", "connections", "attributes",
                           "hide_name", "model"}, "Unknown cell field")
        structural = {k: v for k, v in c.items() if k not in ("attributes", "hide_name")}
        structural["attributes"] = {k: v for k, v in c.get("attributes", {}).items()
                                    if k not in ("src", "hdlname")}
        objects.append(json.dumps(structural, sort_keys=True))
    require(not mod.get("memories"), "Unexpanded memory")
    initial = sorted((net["bits"], net["attributes"]["init"]) for net in mod.get("netnames", {}).values()
                     if "init" in net.get("attributes", {}))
    return mod["ports"], Counter(objects), initial


def same(left, right):
    a, b = circuit(left), circuit(right)
    require(a == b, "Different circuit")
    values = json.dumps(a, sort_keys=True).encode()
    return dict(instances=sum(a[1].values()), circuit_sha256=sha256(values).hexdigest())


def check_bus(mod, extended):
    """Check exact bit identities before making the cut for the host-read proof."""
    def wire(name):
        return mod["netnames"]["u_core." + name]["bits"]

    old = sum((wire(k) for k in ("phys", "irq", "crc_ok", "crc_send_bit", "match_q", "line_on")), [])
    require(len(old) == 28, "Different base pin map")
    actual = old + ["0", "0"] + wire("match_b_q") + ["0"]
    require(len(actual) == 32 and isinstance(actual[30], int), "Second match is not a signal")
    if extended:
        require(wire("pins") == old + ["0"]*4, "Original named bus")
    require(wire("extended_pins" if extended else "pins") == actual, "Wrong virtual inputs")
    for i in range(4):
        require(wire(f"g_sm[{i}].u_sm.pins") == actual, f"Machine {i} reads a different vector")
    return actual


def prove_bus(mod, work):
    """Exercise both values of the extra bit and prove the complete read on the routed source RTL."""
    pins = check_bus(mod, False)
    states, _ = separate(mod)
    q = pins[30]
    kind, d = states[q]
    require(kind == ("$adff", "0", 1) and d[1:] == [
        mod["netnames"][key]["bits"][0] for key in ("clk", "rst_ni")], "Match reset or clock")
    ports = mod["ports"]
    ports["state"] = dict(direction="input", bits=list(states))
    ports["observed"] = dict(direction="output", bits=pins)
    ports["next_b"] = dict(direction="output", bits=[d[0]])
    for label, net in (("phys", "phys"), ("config_b", "pin_match_b"),
                       ("address", "h_addr"), ("reply", "bus_rdata")):
        ports[label] = dict(direction="output", bits=mod["netnames"]["u_core." + net]["bits"])
    mod["netnames"] = {k: dict(bits=p["bits"], hide_name=0, attributes={}) for k, p in ports.items()}
    mod["attributes"] = {}
    (work / "cut.json").write_text(json.dumps(dict(modules=dict(measured=mod))))
    inputs = [f"input [{len(p['bits'])-1}:0] {k}" for k, p in ports.items() if p["direction"] == "input"]
    attach = [f".{k}({k})" for k, p in ports.items() if p["direction"] == "input"]
    (work / "proof.v").write_text("module check(" + ", ".join(inputs) + """,
            output ok, reading, selected, hit, legacy_only);
        wire [6:0] address;
        wire [31:0] observed, reply, config_b;
        wire [15:0] phys;
        wire next_b;
        measured instance_0(""" + ", ".join(attach) + """,
            .address(address), .reply(reply), .observed(observed),
            .config_b(config_b), .phys(phys), .next_b(next_b));
        wire [15:0] mask = config_b[31:16];
        wire wanted = (mask != 0) && ((mask & phys) == (mask & config_b[15:0]));
        assign reading = address == 7'h0d;
        assign selected = observed[30];
        assign hit = next_b;
        assign ok = (!reading || reply == observed)
                 && (address != 7'h67 || reply == config_b) && next_b == wanted;
        assign legacy_only = !reading || !reply[30];
    endmodule
""")
    # Unrestricted present state. Check that an unconditional reserved-zero
    # claim really fails, then check all 32 bits of the actual interface.
    result = []
    for fill in ("zero", "one"):
        commands = f"""
read_json cut.json
read_verilog proof.v
hierarchy -check -top check
proc
flatten
opt -full
check -assert
setundef -{fill}
opt -full
sat -prove legacy_only 1 -falsify
sat -set reading 1 -prove selected 1 -falsify
sat -prove hit 0 -falsify
sat -prove hit 1 -falsify
sat -prove ok 1 -verify
"""
        output = subprocess.check_output(["yosys", "-Q", "-p", commands], cwd=work, text=True)
        require(output.count("SAT proof finished - model found: FAIL!") == 4, "Missing sensitivity controls")
        require(output.count("SAT proof finished - no model found: SUCCESS!") == 1, "Read or match proof")
        result.append(fill)
    return result


def core_report(text):
    require("Identical state at clocks 0 and 198, period 198" in text, "Missing store period")
    require("Private register bits [1162, 1162, 1162, 1162]" in text, "Register count")
    require(all(text.count(f"Comparing both cores for machine {i}") == 1 for i in range(4)), "Machine coverage")
    proofs = text.count("SAT proof finished - no model found: SUCCESS!")
    controls = text.count("SAT proof finished - model found: FAIL!")
    require((proofs, controls) == (8, 32), "Missing proof or control")
    return dict(period=198, machines=4, proofs=proofs, controls=controls)


def samples(path):
    """Read each falling edge in the waveform, including static function variables."""
    scope, names, values = [], {}, {}
    clock = None
    for line in path.read_text().splitlines():
        if line.startswith("$scope "):
            scope.append(line.split()[2])
        elif line.startswith("$upscope "):
            scope.pop()
        elif line.startswith("$var "):
            _, kind, width, symbol, label, *_ = line.split()
            if label == "clk" and clock is None:
                clock = symbol
            if kind == "reg":
                require(symbol not in names, "Duplicate variable")
                names[symbol] = ".".join(scope + [label])
                values[symbol] = None
        elif line.startswith("#"):
            if clock and values.get(clock) == "0":
                yield {name: values[k] for k, name in names.items()}
        elif line.startswith("b"):
            bits, key = line[1:].split()
            if key in values:
                values[key] = bits
        elif line.startswith(("0", "1", "x", "z")):
            key = line[1:]
            if key == clock or key in values:
                values[key] = line[0]


def waveforms(before, after):
    names = {"advance", "acquire", "outside", "early", "late"}
    scratch = {"starvation.chip.u_mrx.sample." + n for n in names}
    count = 0
    for original, traced in zip(samples(before), samples(after), strict=True):
        require(original.keys() == traced.keys() and len(original) > 2000, "Different registers")
        unknown = {k for k, v in original.items() if not v or set(v) - set("01")}
        require(unknown == scratch, "Unexpected unknowns")
        require(all(traced[k] == "0" for k in scratch), "Nonzero default")
        require({k for k in traced if traced[k] != original[k]} == scratch, "Other state changed")
        count += 1
    require(count == 640, f"Incomplete trace of {count} edges")
    return dict(falling_edges=count, variables=len(original), unused=sorted(names))


def dump_registers(root, work, bench):
    src = root / "src"
    files = [src / f"mimic_{name}.v" for name in "core sm fifo cfg seq crc mrx store".split()]
    work.mkdir()
    subprocess.run(["iverilog", "-g2012", "-I", src, "-s", "starvation", "-o", "sim", bench, *files],
                   cwd=work, check=True)
    subprocess.run(["vvp", "sim"], cwd=work, stdout=subprocess.PIPE, check=True)
    return work / "store.vcd"


def run(root, mutate, work):
    program = "verif/formal/program"
    with subprocess.Popen(["git", "archive", REVISION, program], cwd=inventory.REPO, stdout=subprocess.PIPE) as proc:
        subprocess.run(["tar", "-x", "-C", work], stdin=proc.stdout, check=True)
        require(proc.wait() == 0, "Missing later proof sources")
    src = work / "src"
    shutil.copytree(root / "src", src)
    prepare(work)
    receipt = dict(tests=REVISION, src=inventory.SPEC["source"],
                   proof_files=inventory.git("rev-parse", REVISION + ":" + program).strip(),
                   view={k: sha256((src / k).read_bytes()).hexdigest() for k in ("mimic_core.v", "mimic_mrx.v")})
    bench = work / program / "starvation.sv"
    receipt["trace"] = waveforms(dump_registers(root, work / "original", bench),
                                 dump_registers(work, work / "named", bench))
    for latch in (False, True):
        original = chip(root / "src", mutate, latch)
        trace = chip(src, mutate, latch)
        record = same(original, trace)
        check_bus(trace, True)
        record["pin_proofs"] = prove_bus(original, work)
        receipt["latch" if latch else "flop"] = record
    with (work / "run.log").open("w") as out:
        task = subprocess.run(["sh", "verif/formal/program/run.sh", "core"], cwd=work,
                              stdout=out, stderr=subprocess.STDOUT)
    text = (work / "run.log").read_text()
    if task.returncode:
        raise RuntimeError(text[-1800:])
    receipt["core"] = core_report(text)
    return receipt


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    with inventory.candidate() as (reference, operators), TemporaryDirectory() as folder:
        print(json.dumps(run(reference, operators, Path(folder)), indent=2, sort_keys=True))
