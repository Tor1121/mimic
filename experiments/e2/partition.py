# SPDX-License-Identifier: Apache-2.0
"""Compare E2's active partition with two independent, lane-filtered E1 units."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from prove import cut, extract, extract_crc, port, run

HERE = Path(__file__).resolve().parent


def cone(mod, inputs, outputs):
    """Take all combinational drivers up to the named interface. No inferred inputs."""
    drivers = {}
    for key, cell in mod["cells"].items():
        for name, bits in cell["connections"].items():
            if cell["port_directions"][name] == "output":
                for bit in bits:
                    assert bit not in drivers
                    drivers[bit] = key
    sources = [b for bits in inputs.values() for b in bits]
    assert len(set(sources)) == len(sources) and all(isinstance(b, int) for b in sources)
    boundary = set(sources)
    region = dict(ports={}, cells={}, netnames={}, attributes={})
    pending = [b for bits in outputs.values() for b in bits]
    while pending:
        b = pending.pop()
        if b in boundary or not isinstance(b, int):
            continue
        key = drivers[b]
        if key in region["cells"]:
            continue
        cell = region["cells"][key] = mod["cells"][key]
        for name, bits in cell["connections"].items():
            if cell["port_directions"][name] == "input":
                pending.extend(bits)
            else:
                assert cell["port_directions"][name] == "output"
                assert not set(bits) & boundary
    for direction, group in [("input", inputs), ("output", outputs)]:
        for name, bits in group.items():
            port(region, name, direction, bits)
    return region


def compare(work, parent, trial):
    """Map both state banks by RTL names and check every asynchronous reset."""
    core, state, aliases = trial
    gold, memory, old = parent
    assert len(memory) == 236
    lookup = {name: q for q in state for name in aliases[q]}
    def bits(name):
        return core["netnames"][name]["bits"]
    def selectors(name):
        return [memory_index[q] for q in gold["netnames"][name]["bits"]]
    inputs = {key: bits(name) for key, name in {
        "wr": "h_we", "addr": "h_addr", "word": "h_wdata", "route": "crc_route",
        "setup": "sw_glob_setup", "bank": "sw_addr", "value": "sw_data",
        "control": "f_vpin_val", "mask": "f_vpin_mask", "steps": "crc_step",
        "data": "crc_step_bit", "taken": "crc_sent"}.items()}
    assert len(inputs["route"]) == 4 and all(state[b][1:] == ("0", 1) for b in inputs["route"])
    outputs = {"route_after": [state[b][0] for b in bits("crc_route")],
               "send": [bits(f"g_sm[{i}].u_sm.crc_send")[0] for i in range(4)],
               "tx": [bits(f"g_sm[{i}].u_sm.crc_send_bit")[0] for i in range(4)],
               "pins": [bits("virtual_pins")[i] for i in (8, 9, 12, 13)]}
    memory_index = {q: i for i, q in enumerate(memory)}
    for k, name, stem in [("a", "u_crc.", "crc"), ("b", "u_aux_crc.", "aux")]:
        mapped = []
        for q in memory:
            match, = {lookup[(name+n, i)] for n, i in old[q] if (name+n, i) in lookup}
            assert state[match][1:] == memory[q][1:] == ("0", 1)
            mapped.append(match)
        inputs[k] = mapped
        outputs[k+"_after"] = [state[b][0] for b in mapped]
        outputs[k+"_read"] = bits(stem+"_value")
        outputs[k+"_ctrl"] = bits(stem+"_ctrl_rd")
    dut = cone(core, inputs, outputs)
    owners = selectors("owner")
    enable, sending, _ = selectors("vpin")
    config = sorted(set(range(len(memory))) - set(
        selectors("vpin")+owners+selectors("crc")+selectors("was_en")))
    assert len(config) == 198
    port(gold, "past", "input", list(memory))
    port(gold, "future", "output", [v[0] for v in memory.values()])
    (work/"parts.json").write_text(json.dumps({"modules": {"e1": gold, "e2": dut}}))
    print("Compared 236 + 236 state bits and 4 route bits,", len(dut["cells"]), "driver cells", flush=True)

    def select(name, indexes):
        return "{"+", ".join(f"{name}[{i}]" for i in reversed(indexes))+"}"
    def valid(suffix):
        def owner(side):
            bank = side+suffix
            mask = "route"+suffix
            return f"(!{bank}[{enable}] || {mask}[{select(bank, owners)}] == 1'b{int(side == 'b')})"
        return owner("a")+" && "+owner("b")
    def equal(suffix):
        return select("a"+suffix, config)+" == "+select("b"+suffix, config)
    lines = [f"input [{len(bits)-1}:0] {name}" for name, bits in inputs.items()]
    lines.extend("output "+name for name in ("legal", "safe", "same", "pair", "paired", "active", "conflict"))
    top = ["module check("+",\n".join(lines)+");"]
    top.extend(f"wire [{len(bits)-1}:0] {name};" for name, bits in outputs.items())
    top.append("e2 dut("+", ".join(f".{n}({n})" for n in [*inputs, *outputs])+");")
    top.extend([
        f"assign legal = {valid('')};", f"assign safe = {valid('_after')};",
        f"assign pair = {equal('')};", f"assign paired = {equal('_after')};",
        f"wire busy = a[{enable}] || b[{enable}];",
        "wire collision = busy || mask[0] || mask[3] || mask[6] || mask[9];",
        "wire request = wr && addr == 7'h63;",
        "assign conflict = legal && collision && request && word[3:0] != route;",
        f"assign active = legal && a[{enable}] && b[{enable}] && a[{sending}] && b[{sending}] && &taken;",
    ])
    comparisons = ["route_after == ((request && !collision) ? word[3:0] : route)"]
    for side, lanes in (("a", "~route"), ("b", "route")):
        top.extend([
            f"wire [3:0] {side}_lanes = {lanes};",
            f"wire [11:0] {side}_bits;",
            f"wire [235:0] {side}_next;",
            f"wire [31:0] {side}_result, {side}_status;",
            f"wire [3:0] {side}_send;",
            f"wire {side}_bit, {side}_ok;",
        ])
        for i in range(12):
            top.append(f"assign {side}_bits[{i}] = {side}_lanes[{i//3}];")
        # The reference does not see any other lane's data, steps or control.
        # sw_go has no consumers in the FF implementation, which uses setup.
        top.append(f"""e1 ref_{side}(.clk(1'b0), .rst_n(1'b1), .past({side}), .future({side}_next),
     .sw_setup(setup), .sw_go(1'b0), .sw_addr(bank), .sw_data(value),
     .vpin_val(control & {side}_bits), .vpin_mask(mask & {side}_bits),
     .step(steps & {side}_lanes), .step_bit(data & {side}_lanes), .sent(taken & {side}_lanes),
     .send({side}_send), .send_bit({side}_bit), .ok({side}_ok),
     .value({side}_result), .ctrl_rd({side}_status));""")
        comparisons.extend([f"{side}_next == {side}_after", f"{side}_result == {side}_read",
                            f"{side}_status == {side}_ctrl", f"({side}_send & ~{side}_lanes) == 0"])
    comparisons.extend(["pins == {b_bit, b_ok, a_bit, a_ok}", "send == (a_send | b_send)",
                        "(a_send & b_send) == 0"])
    comparisons.extend(f"tx[{i}] == (route[{i}] ? b_bit : a_bit)" for i in range(4))
    top.append("assign same = "+" &&\n".join(comparisons)+";\nendmodule")
    (work/"compare.v").write_text("\n".join(top)+"\n")


def prove(work):
    spec = json.loads((HERE/"identity.json").read_text())
    print("E1", spec["parent"], "E2", spec["src"], flush=True)
    extract(work, "core", spec["src"])
    compare(work, extract_crc(work, "unit", spec["parent"]), cut(work/"core.json"))
    def check(name, fill, tests):
        run(work, f"""
            read_json parts.json
            read_verilog {name}.v
            hierarchy -check -top check
            proc
            flatten
            check -assert
            setundef -{fill}
            opt -full
            {tests}
        """)

    for fill in ("zero", "one"):
        check("compare", fill, """
            sat -prove active 0 -falsify
            sat -prove conflict 0 -falsify
            sat -set pair 1 -prove paired 1 -verify
            sat -set legal 1 -prove safe 1 -prove same 1 -verify
        """)
        print(fill, "dual SEND and route conflict witnesses, owner and profile induction, independent units passed",
              flush=True)
    # Require a counterexample when the harness swaps two lane inputs
    # on the DUT alone, even with equal profiles and the actual USB route.
    test = (work/"compare.v").read_text()
    for name, changed in [("data", "{data[2], data[3], data[1:0]}"),
                          ("mask", "{mask[8:6], mask[11:9], mask[5:0]}")]:
        needle = f".{name}({name})"
        assert test.count(needle) == 1
        (work/"changed.v").write_text(test.replace(needle, f".{name}({changed})"))
        check("changed", "zero", "sat -set route 4 -set legal 1 -set pair 1 -prove same 1 -falsify")
        print("caught swapped SM2/SM3", name, flush=True)


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Run with assertions enabled")
    with TemporaryDirectory() as temp:
        prove(Path(temp))
