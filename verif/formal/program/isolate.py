"""Self-compose the flattened four-machine core at its register boundary."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
MACHINES = range(4)
SHARED = {"u_store", "u_crc", "u_aux_crc", "u_mrx"}
PER_MACHINE = "sm_enable dbg_rxstall dbg_rxunder dbg_txover dbg_txstall dbg_wdt".split()
OUTPUTS = "pv pm dv dm sm_push sm_push_data sm_pop rd".split()


def yosys(work, commands, name):
    script = work / (name + ".ys")
    script.write_text(commands)
    subprocess.run(["yosys", "-Q", "-T", "-s", script], cwd=HERE.parent, check=True)


class Core:
    def __init__(self, mod):
        self.nets = {name: net["bits"] for name, net in mod["netnames"].items()}
        self.state = {i: [] for i in [*MACHINES, None]}
        self.next = {}
        self.cells = {}
        self.inputs = [b for port in mod["ports"].values() if port["direction"] == "input"
                       for b in port["bits"]]
        indexed = {b: i for name in PER_MACHINE for i, b in enumerate(self.nets[name])}
        indexed.update({b: i // 7 for i, b in enumerate(self.nets["output_modes"])})
        shared = set()
        for name, cell in mod["cells"].items():
            con = cell["connections"]
            if name in SHARED:
                shared.add(name)
                for key, direction in cell["port_directions"].items():
                    if direction == "output":
                        self.inputs.extend(con[key])
            elif cell["type"] == "$adff":
                # All registers have the same clock and constant async reset.
                p = cell["parameters"]
                assert con["CLK"] == self.nets["clk"] and int(p["CLK_POLARITY"], 2)
                assert con["ARST"] == self.nets["rst_n"] and not int(p["ARST_POLARITY"], 2)
                assert set(p["ARST_VALUE"]) <= set("01")
                group = re.match(r"^\$flatten\\g_sm\[(\d)\]\.", name)
                for q, d in zip(con["Q"], con["D"], strict=True):
                    owner = int(group[1]) if group else indexed.get(q)
                    self.state[owner].append(q)
                    self.next[q] = d
            elif cell["type"] != "$scopeinfo":
                assert "ff" not in cell["type"] and "latch" not in cell["type"]
                self.cells[name] = cell
        assert shared == SHARED
        self.inputs += self.state[None]
        for i in MACHINES:
            assert len(self.state[i]) > 1100
            for key in ("mem", "d_x", "d_y", "d_isr", "d_osr", "pc"):
                assert set(self.local(i, key)) <= set(self.state[i])
        print("Private register bits", [len(self.state[i]) for i in MACHINES], flush=True)

    def local(self, i, key):
        return self.nets[f"g_sm[{i}].{key}"]

    def write(self, file, inputs, outputs, zero=()):
        # Give every bit a single driver. An incident link is idle. Substitute
        # that fact only at consumers of the move signal, keeping all other
        # links and the FIFO data paths intact.
        ports = {}
        for direction, mapping in (("input", inputs), ("output", outputs)):
            for key, bits in mapping.items():
                ports[key] = {"bits": bits, "direction": direction}
        cells = {}
        roots = {b for bits in inputs.values() for b in bits}
        drivers = {}
        for name, cell in self.cells.items():
            for port, direction in cell["port_directions"].items():
                if direction == "output":
                    for b in cell["connections"][port]:
                        drivers[b] = name

        def visit(bit):
            if isinstance(bit, str) or bit in roots:
                return
            name = drivers[bit]
            if name in cells:
                return
            cell = self.cells[name]
            con = cell["connections"].copy()
            cells[name] = dict(cell, connections=con)
            for port, direction in cell["port_directions"].items():
                if direction == "input":
                    con[port] = ["0" if b in zero else b for b in con[port]]
                    for b in con[port]:
                        visit(b)
                else:
                    assert roots.isdisjoint(con[port]), name

        for bits in outputs.values():
            for b in bits:
                visit(b)
        netnames = {k: {"bits": v["bits"], "hide_name": 0} for k, v in ports.items()}
        file.write_text(json.dumps({"modules": {"edge_core": {
            "ports": ports, "netnames": netnames, "cells": cells}}}))

    def merge(self, work):
        names = """f_pins_mask f_pins_val f_dirs_mask f_dirs_val f_irq_set f_irq_clr
                   out_inv oe_inv sm_txstall sm_rxstall sm_wdt_fire tx_full rx_empty
                   bus_addr bus_we bus_re bus_wdata h_addr h_we h_wdata
                   phys pin_match pin_match_b""".split()
        old = ["pad_out", "pad_oe", "irq", "match_irq", "match_q", "match_b_q", *PER_MACHINE[1:]]
        inputs = {key: self.nets[key] for key in names + old}
        outputs = {"next_" + key: [self.next[b] for b in self.nets[key]] for key in old}
        outputs.update({key: self.nets[key] for key in ("pads_out", "pads_oe")})
        file = work / "merge.json"
        self.write(file, inputs, outputs)
        run_pair(work, file, HERE / "merge.sv", [
            "sat -verify -prove-asserts -show-inputs -dump_vcd merge_failure.vcd"])

    def debug(self, work):
        observations = self.inputs + [b for i in MACHINES for b in self.state[i]]
        names = ["h_addr", "bus_rdata", "irq", *PER_MACHINE[1:]]
        outputs = {key: self.nets[key] for key in names}
        storage = dict(xs="x", ys="y", isrs="isr", osrs="osr", pcs="pc", delays="delay",
                       ins="isr_cnt", outs="osr_cnt", forced="forced", phase="phase",
                       pending="exec_valid", blocked="child_blocked")
        for port, name in storage.items():
            outputs[port] = [b for i in MACHINES for b in self.local(i, "u_sm." + name)]
        outputs["compat"] = self.nets["pio_compat"]
        outputs["configs"] = [b for i in MACHINES for b in self.local(i, "r_execctrl")]
        file = work / "debug.json"
        self.write(file, {"observations": observations}, outputs)
        wrapper = work / "debug.sv"
        wrapper.write_text(f"`define OBSERVATIONS {len(observations)}\n" +
                           (HERE / "debug.sv").read_text())
        run_pair(work, file, wrapper, ["sat -verify -prove-asserts -dump_vcd debug_failure.vcd"])

    def boundary(self, work):
        def bank(key):
            return [b for i in MACHINES for b in self.local(i, key)]

        def after(bits):
            return [self.next[b] if isinstance(b, int) else b for b in bits]

        names = """bus_addr bus_we sw_addr sw_setup sw_data iw_mask iw_addr phys
                   irq line_on match_q match_b_q crc_send_bit crc_ok aux_send_bit aux_ok pio_compat h_addr h_we h_wdata""".split()
        inputs = {key: self.nets[key] for key in names}
        inputs.update(mem=bank("mem"), pc=bank("pc"))
        outputs = dict(pins=self.nets["pins"], hostw=self.nets["hostw"],
                       mem_instr=bank("mem_instr"), force_v=bank("force_v"),
                       next_mem=after(bank("mem")))
        for label, key, mask in (("exec", "r_execctrl", 0x7fffff9f),
                                 ("ext", "r_extctrl", 0xdfffff00)):
            bits = bank(key)
            for i, b in enumerate(bits):
                assert (b in self.next if mask >> (i%32) & 1 else b == "0")
            inputs[label + "_bits"] = [b for b in bits if isinstance(b, int)]
            outputs["next_" + label] = after(bits)
        file = work / "boundary.json"
        self.write(file, inputs, outputs)
        run_pair(work, file, HERE / "boundary.sv", [
            "techmap; opt -full; check -assert; select -assert-any t:$assert",
            "sat -verify -prove-asserts -dump_vcd boundary_failure.vcd"])

    def isolate(self, work, victim, faults):
        others = [b for j in MACHINES if j != victim for b in self.state[j]]
        private = self.state[victim]
        common = self.inputs + private
        result = [self.next[q] for q in private]
        for name in OUTPUTS:
            result.extend(self.local(victim, name))
        zero = {self.nets["link_move"][i] for i in (victim, (victim+1) % 4)}
        file = work / "edge.json"
        self.write(file, {"common": common, "others": others}, {"result": result}, zero)
        wrapper = work / "pair.sv"
        checks = ["sat -set fault 0 -verify -prove-asserts -dump_vcd isolation_failure.vcd"]
        changes = []
        # A bridge from another machine's scratch bit to a selected D input
        # in BOTH copies. No faults in the comparator or in the assumptions.
        if faults:
            for j in MACHINES:
                if j == victim:
                    continue
                for field in "x y isr osr isr_cnt osr_cnt pc delay exec_instr div_cnt".split():
                    pos = private.index(self.local(victim, "u_sm." + field)[0])
                    source = others.index(self.local(j, "d_x")[0])
                    code = len(changes) + 1
                    changes.append(f"if (fault == {code}) changed[{pos}] = raw[{pos}] ^ others[{source}];")
                    checks.append(f"log Bridge {code} SM{j}.X[0] into SM{victim}.{field}[0]\n"
                                  f"sat -set fault {code} -falsify -prove-asserts -show fault")
        wrapper.write_text(f"""
module copy(input [{len(common)-1}:0] common, input [{len(others)-1}:0] others,
            input [5:0] fault, output reg [{len(result)-1}:0] changed);
    wire [{len(result)-1}:0] raw;
    edge_core core(.common(common), .others(others), .result(raw));
    always @* begin
        changed = raw;
        {chr(10).join(changes)}
    end
endmodule
module pair(input [{len(common)-1}:0] common, input [{len(others)-1}:0] a,b, input [5:0] fault);
    wire [{len(result)-1}:0] left, right;
    copy first(common, a, fault, left);
    copy second(common, b, fault, right);
    always @* assert (left == right);
endmodule
""")
        run_pair(work, file, wrapper, checks)


def run_pair(work, file, wrapper, checks):
    yosys(work, f"""read_json {file}
read_verilog -formal -sv {wrapper}
hierarchy -check -top pair
proc
flatten
chformal -lower
opt -full
check -assert
select -assert-none t:$*ff* t:$*latch*
select -assert-any t:$assert
""" + "\n".join(checks), "pair")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--faults", action="store_true")
    parser.add_argument("--machines", default="0123")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        design = work / "design.json"
        yosys(work, (HERE / "core.ys").read_text() + f"write_json {design}\n", "core")
        core = Core(json.loads(design.read_text())["modules"]["mimic_core"])
        core.debug(work)
        core.merge(work)
        core.boundary(work)
        for index in map(int, args.machines):
            print("Comparing both cores for machine", index, flush=True)
            core.isolate(work, index, args.faults and index == 0)
