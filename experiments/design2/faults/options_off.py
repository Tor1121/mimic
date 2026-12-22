"""Check both top-level circuits for every state with both options off."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import inventory
from release import COMB, bit, chip, require

FF = "$adff"
LATCH = "sg13cmos5l_dlhrq_1"
CLOCK = "sg13cmos5l_lgcp_1"


def separate(mod):
    """Cut only at state elements. Retain every control pin for comparison."""
    states, aliases = {}, defaultdict(set)
    for name, net in mod["netnames"].items():
        if not name.startswith("$"):
            for i, signal in enumerate(net["bits"]):
                aliases[signal].add((name, i))
    for name, obj in list(mod["cells"].items()):
        t, ports = obj["type"], obj["connections"]
        if t in COMB:
            continue
        del mod["cells"][name]
        output, = (k for k, v in obj["port_directions"].items() if v == "output")
        args = sorted(k for k, v in obj["port_directions"].items() if v == "input")
        require(set(args + [output]) == set(ports), name)
        for i, signal in enumerate(ports[output]):
            require(signal not in states and aliases[signal], name)
            if t == FF:
                p = obj["parameters"]
                require(args == ["ARST", "CLK", "D"] and output == "Q", name)
                require(int(p["ARST_POLARITY"], 2) == 0, name)
                reset = p["ARST_VALUE"][::-1][i]
                require(reset in "01", name)
                kind = (t, reset, int(p["CLK_POLARITY"], 2))
                pins = [ports["D"][i], *ports["CLK"], *ports["ARST"]]
            elif t == LATCH:
                require(args == ["D", "GATE", "RESET_B"] and output == "Q", name)
                kind = (t, "0")
                pins = [*ports["D"], *ports["GATE"], *ports["RESET_B"]]
            else:
                if t == CLOCK:
                    require(args == ["CLK", "GATE"] and output == "GCLK", name)
                else:
                    require(t.startswith("RM_IHP") and output == "A_DOUT" and len(ports[output]) == 16, t)
                # Match SRAM bit positions and compare every input once.
                kind = (t, None, i, tuple((k, len(ports[k])) for k in args))
                pins = [] if i else [b for k in args for b in ports[k]]
            states[signal] = (kind, pins)
    require(not mod.get("memories"), "uncut state")
    return states, aliases


def match(before, after, latch):
    (old, aliases), (new, other) = before, after
    reverse = {a: q for q in new for a in other[q]}
    pairs = {}
    for q in old:
        peer, = {reverse[n] for n in aliases[q] if n in reverse}
        require(old[q][0] == new[peer][0], "different state element or reset")
        pairs[q] = peer
    count = Counter(kind[0] for (kind, _) in old.values())
    require(len(set(pairs.values())) == len(old) == 5498 + 16 + 40*latch, count)
    require(count[FF] == 5498 - 2931*latch and count[LATCH] == 2931*latch, count)
    require(count[CLOCK] == 40*latch and sum(n for k, n in count.items() if k.startswith("RM_IHP")) == 16, count)
    return pairs


def expose(mod, states, shared, added):
    ports = mod["ports"]
    require(sum(len(p["bits"]) for p in ports.values() if p["direction"] == "output") == 24,
            "missing outputs")

    def add(name, bits, direction="output"):
        require(name not in ports, name)
        ports[name] = dict(bits=bits, direction=direction)

    def wires(name):
        return mod["netnames"][name]["bits"]

    add("shared", shared, "input")
    add("observe", [b for q in shared for b in states[q][1]])
    for name, net in (("write", "u_core.bus_we"), ("address", "u_core.bus_addr"),
                      ("saved", "u_core.sw_addr"), ("answer", "bus_rdata")):
        add(name, wires(net))
    saved = wires("u_core.sw_addr")
    require(all(states[q][0][:2] == (FF, "0") for q in saved), "sequencer reset")
    add("following", [states[q][1][0] for q in saved])
    if added:
        features = [b for name in ("pin_match_b", "match_b_q", "mrx_clock", "u_mrx.phase_hi")
                    for b in wires("u_core." + name)]
        require(len(features) == len(added) == 38 and set(features) == added, "unexpected feature storage")
        # Reset keeps a new flop at zero. A new data latch must be
        # closed for the entire step. Its D pin is allowed to change.
        tests = []
        for q in features:
            kind, pins = states[q]
            require(kind[1] == "0" and pins[-1] == bit(mod, "rst_ni"), "extra reset")
            if kind[0] == LATCH:
                tests.append(pins[1])
            else:
                require(kind[0] == FF and pins[1] == bit(mod, "clk"), "extra clock")
                tests.append(pins[0])
        add("idle", features, "input")
        add("keep", tests)
    mod["netnames"] = {k: dict(bits=p["bits"], hide_name=0, attributes={}) for k, p in ports.items()}
    mod["attributes"] = {}


def wrapper(old, new, reset):
    """Relate current state and check the next transition and every output."""
    require(new.keys() - old.keys() == {"idle", "keep"} and old.keys() <= new.keys(), "interface")
    args, wires, equal = [], [], []
    links = {tag: [] for tag in ("a", "b")}
    for name, attr in old.items():
        length = len(attr["bits"])
        require(len(new[name]["bits"]) == length and new[name]["direction"] == attr["direction"], name)
        bus = f"[{length-1}:0]"
        if attr["direction"] == "input":
            args.append(f"input {bus} {name}")
            for tag in links:
                links[tag].append(f".{name}({name})")
        else:
            for tag in links:
                wires.append(f"wire {bus} {tag}_{name};")
                links[tag].append(f".{name}({tag}_{name})")
            equal.append(f"(a_{name} == b_{name})")
    args += ["output legal", "output same", "output first", "output second"]
    links["b"] += [".idle(38'd0)", ".keep(keep)"]
    wires += ["wire [37:0] keep;",
              "frozen a(" + ", ".join(links["a"]) + ");",
              "candidate b(" + ", ".join(links["b"]) + ");"]
    # Include writes retried by the store. No restriction on reads.
    wires += ["assign first = a_write && a_address == 7'h67;",
              "assign second = a_write && a_address == 7'h69;",
              "assign legal = !first && !second && a_saved != 7'h67;",
              "assign same = !keep && a_following != 7'h67 && " + " && ".join(equal) + ";"]
    for output, start in zip(("first", "second"), reset):
        pattern = "".join(reversed(start))
        args.append("output challenge_" + output)
        wires.append(f"assign challenge_{output} = rst_n && {output} && shared == {len(start)}'b{pattern};")
    return "module check(" + ",\n".join(args) + ");\n" + "\n".join(wires) + "\nendmodule\n"


def challenge(mod, states, shared, address):
    # A single accepted write from otherwise reset storage. The reset
    # synchronizer has already released the internal circuits.
    values = {q: states[q][0][1] or "0" for q in shared}
    seen = set()
    for signal, value in (("rst_meta", 1), ("rst_ni", 1), ("bus_we", 1),
                          ("bus_addr", address), ("bus_wdata", 1)):
        for i, q in enumerate(mod["netnames"][signal]["bits"]):
            require(q in values and q not in seen, signal)
            values[q] = str(value >> i & 1)
            seen.add(q)
    return [values[q] for q in shared]


def prepare(root, mutate, latch, work):
    src = work / "reference"
    src.mkdir()
    with subprocess.Popen(["git", "archive", inventory.CONTROL, "src"], cwd=inventory.REPO,
                          stdout=subprocess.PIPE) as proc:
        subprocess.run(["tar", "-x", "-C", src], stdin=proc.stdout, check=True)
        require(proc.wait() == 0, "no reference")
    a = chip(src / "src", mutate, latch)
    b = chip(root / "src", mutate, latch)
    old, new = separate(a), separate(b)
    pairs = match(old, new, latch)
    added = new[0].keys() - set(pairs.values())
    reset = [challenge(a, old[0], pairs, addr) for addr in (0x67, 0x69)]
    expose(a, old[0], list(pairs), set())
    expose(b, new[0], list(pairs.values()), added)
    (work / "cores.json").write_text(json.dumps(dict(modules=dict(frozen=a, candidate=b))))
    (work / "check.v").write_text(wrapper(a["ports"], b["ports"], reset))
    print("latch", latch, "paired", len(pairs), "extra", len(added),
          "input pins of state", len(a["ports"]["observe"]["bits"]), flush=True)


def prove(work, fill, log):
    program = f"""
read_json cores.json
read_verilog check.v
hierarchy -check -top check
proc
flatten
check -assert
setundef -{fill}
opt -full
check -assert
sat -set challenge_first 1 -prove same 1 -falsify
sat -set challenge_second 1 -prove same 1 -falsify
sat -prove legal 0 -falsify
sat -set legal 1 -prove same 1 -verify
"""
    with log.open("w") as out:
        result = subprocess.run(["yosys", "-Q", "-p", program], cwd=work,
                                stdout=out, stderr=subprocess.STDOUT)
    text = log.read_text()
    if result.returncode:
        raise RuntimeError(text[-1400:])
    require(text.count("SAT proof finished - model found: FAIL!") == 3, "missing control or legal state")
    require(text.count("SAT proof finished - no model found: SUCCESS!") == 1, "missing proof")
    print(fill, "both writes detected, legal state exists, proof passed", flush=True)


def run(output, modes):
    output.mkdir(parents=True)
    with inventory.candidate() as (root, mutate):
        for mode in modes:
            with TemporaryDirectory() as scratch:
                work = Path(scratch)
                prepare(root, mutate, mode == "latch", work)
                for fill in ("zero", "one"):
                    prove(work, fill, output / f"{mode}-{fill}.log")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--storage", choices=("latch", "flop"))
    args = parser.parse_args()
    run(args.output.resolve(), [args.storage] if args.storage else ["latch", "flop"])
