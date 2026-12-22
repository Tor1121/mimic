# SPDX-License-Identifier: Apache-2.0
"""Match actual clock domains before reducing the comparison to combinational logic."""
from collections import Counter
from hashlib import sha256
import json

from fabrication import GATE, LATCH, RAM
from prove_off import cut, match, port


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scalar(pin):
    require(len(pin) == 1 and isinstance(pin[0], int), "Expected a single net")
    return pin[0]


def detach(module):
    cell = module["cells"]
    clock = scalar(module["ports"]["clk"]["bits"])
    reset = scalar(module["ports"]["rst_n"]["bits"])
    require(cell["u_store.u_sram"]["type"] == RAM, "Wrong memory")
    gates, latches, domains = {}, {}, {}
    origin = {clock: "clk"}
    for path, node in sorted(list(cell.items())):
        kind, pins = node["type"], node["connections"]
        if kind == LATCH:
            require(set(pins) == {"D", "GATE", "RESET_B", "Q"} and
                    pins["RESET_B"] == [reset], "Latch reset or interface")
            require(len(pins["D"]) == len(pins["GATE"]) == 1, "Latch width")
            latches[path] = (scalar(pins["Q"]), pins["D"][0], pins["GATE"][0])
            del cell[path]
        elif kind == GATE:
            require(set(pins) == {"CLK", "GATE", "GCLK"} and
                    pins["CLK"] == [clock], "Gate input clock")
            out = scalar(pins["GCLK"])
            require(out not in origin and len(pins["GATE"]) == 1, "Shorted clock")
            origin[out] = path
            gates[path] = pins["GATE"][0]
            del cell[path]
    require(len({q for q, d, g in latches.values()}) == len(latches) == 2963,
            "Missing or shorted configuration state")
    require(len(gates) == 40, "Clock gate count")
    gated = set(origin) - {clock}
    require(not any(gated.intersection(p["bits"]) for p in module["ports"].values()),
            "Unexpected clock port")
    require(not any(q in gated for _, d, g in latches.values() for q in (d, g))
            and not gated.intersection(gates.values()), "Gated clock used as control or data")
    for node in cell.values():
        pins = node["connections"]
        if node["type"] in ("$dff", "$adff"):
            driver = origin[scalar(pins["CLK"])]
            for q in pins["Q"]:
                require(q not in domains, "Repeated state bit")
                domains[q] = driver
            # The shared combinational cut removes these clock ports.
            # Retain the actual driver separately for each individual bit.
            pins["CLK"] = [clock]
        require(not any(gated.intersection(p) for p in pins.values()),
                "Gated clock used outside a flip-flop clock input")
    distribution = Counter(domains.values())
    require(all(distribution[k] == 32 for k in gates), "Clock fanout")
    port(module, "latch_state", "input", [q for q, d, g in latches.values()])
    port(module, "latch_data", "output", [d for q, d, g in latches.values()])
    port(module, "latch_write", "output", [g for q, d, g in latches.values()])
    port(module, "clock_enable", "output", list(gates.values()))
    return list(latches), list(gates), domains


def check_domains(shared, left, right):
    require(len(shared) == len(left) and set(shared) == set(left), "Missing shared state")
    for q, partner in shared.items():
        require(left[q] == right[partner], "Register moved to a different clock")
    require(all(right[q] == "clk" for q in right.keys() - set(shared.values())),
            "New state on a gated clock")


def perturb(mod, latches, gates, trial):
    """Select one wrong connection at a time at the detached cells' inputs."""
    all_bits = [bit for net in mod["netnames"].values() for bit in net["bits"]]
    all_bits.extend(bit for cell in mod["cells"].values()
                    for group in cell["connections"].values() for bit in group)
    first = max(x for x in all_bits if type(x) is int) + 1
    control = list(range(first, first+3))
    port(mod, "miswire", "input", control)
    if not trial:
        return
    # The clean proof holds all controls at zero, directly connecting A to Y.
    for i, (signal, paths) in enumerate((("latch_data", latches), ("latch_write", latches),
                                        ("clock_enable", gates))):
        original = mod["ports"][signal]["bits"]
        start = next(j for j, x in enumerate(original) if isinstance(x, int))
        alt = next(j for j, x in enumerate(original)
                   if isinstance(x, int) and x != original[start])
        print("reconnect", signal, paths[start], "to", paths[alt], flush=True)
        cell = "fault_"+signal
        require(cell not in mod["cells"], "Existing fault mux")
        new = first + 3 + i
        pins = {"A":[original[start]], "B":[original[alt]], "S":[control[i]], "Y":[new]}
        mod["cells"][cell] = {"hide_name": 0, "type": "$mux",
                              "parameters":{"WIDTH":f"{1:032b}"}, "attributes":{},
                              "port_directions":{k:"output" if k=="Y" else "input" for k in pins},
                              "connections": pins}
        original[start] = new
        mod["netnames"][signal]["bits"] = original


def pair(work, sources, common=5418):
    items = {}
    for name in ("parent", "trial"):
        raw = (work/f"{name}.raw.json").read_bytes()
        require(sha256(raw).hexdigest() == sources[name]["sha256"], "Different extraction")
        source = json.loads(raw)
        mod = source["modules"]["mimic_core"]
        items[name] = detach(mod)
        perturb(mod, *items[name][:2], trial=name == "trial")
        (work/f"{name}.json").write_text(json.dumps(source))
    require(items["parent"][:2] == items["trial"][:2], "Cell names differ")
    latch, gate, left = items["parent"]
    right = items["trial"][2]
    shared = match(cut(work/"parent.json"), cut(work/"trial.json"))
    check_domains(shared, left, right)
    require(len(shared) + len(latch) == common, "Shared state count")
    # Swap two complete words, leaving both fanouts correct.
    altered = {q: (gate[1] if net == gate[0] else gate[0] if net == gate[1] else net)
               for q, net in right.items()}
    try:
        check_domains(shared, left, altered)
    except ValueError as error:
        require(str(error) == "Register moved to a different clock", "Wrong domain control")
    else:
        raise ValueError("Clock swap escaped")
    return dict(shared_registers=len(left), extra_registers=len(right)-len(left),
                latches=len(latch), clock_gates=len(gate), gated_bits=32*len(gate),
                clock_swap_rejected=True,
                cells_sha256=sha256(("\n".join(latch+gate)+"\n").encode()).hexdigest())
