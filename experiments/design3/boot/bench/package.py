# SPDX-License-Identifier: Apache-2.0
"""Compile E1 including the pad mapping, SPI interface and two reset stages."""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/"live"))
from words import Circuit, LOGIC, PRELUDE, need, number  # noqa: E402

INPUTS = {"ui_in":8, "uio_in":8, "ena":1, "rst_n":1}
OUTPUTS = ("uo_out", "uio_out", "uio_oe")
TOP = "tt_um_tor1121_mimic"


class Package(Circuit):
    """Use the original word compiler for memory, operators and bit slicing."""
    def __init__(self, module):
        self.drivers, self.logic, self.regs, self.mem = {}, {}, [], None
        self.coverage = set()
        ports = module["ports"]
        self.port = {k:v["bits"] for k,v in ports.items()}
        expected = INPUTS | dict.fromkeys(OUTPUTS,8) | {"clk":1}
        need({k:len(bits) for k,bits in self.port.items()}==expected, "Package ports")
        for k,p in ports.items():
            need(p["direction"]==("output" if k in OUTPUTS else "input"), k)
            if k in INPUTS:
                self.drive(p["bits"],k)
        nets = module["netnames"]
        outer, inner = self.port["rst_n"][0], nets["rst_ni"]["bits"][0]
        meta, = nets["rst_meta"]["bits"]
        need(len({outer,inner,meta})==3, "Reset identities")
        order = {}
        for net in sorted(nets.values(), key=lambda n:-len(n["bits"])):
            need("init" not in net["attributes"], "Unexpected initial state")
            for bit in net["bits"]:
                if type(bit) is int:
                    order.setdefault(bit,len(order))
        groups = defaultdict(list)
        synchronizer = {}
        for index, cell in enumerate(module["cells"].values()):
            t, p, kind = cell["connections"], cell["parameters"], cell["type"]
            if kind=="$scopeinfo":
                need(not t, "Scope ports")
            elif kind=="$mem_v2":
                self.memory(p,t)
            elif kind in ("$adff", "$adffe"):
                reset, = t["ARST"]
                edge = number(p["CLK_POLARITY"])
                need(reset in (outer,inner) and t["CLK"]==self.port["clk"]
                     and number(p["ARST_POLARITY"])==0 and edge in (0,1), "Clock or reset")
                en = tuple(t.get("EN", []))
                need(len(en)==(kind=="$adffe") and (not en or number(p["EN_POLARITY"])==1), "Enable")
                need(len(t["Q"])==number(p["WIDTH"]), "Register width")
                for q,d,r in zip(t["Q"],t["D"],p["ARST_VALUE"][::-1],strict=True):
                    if reset==outer:
                        need(edge and not en and r=="0", "Synchronizer edge")
                        synchronizer[q] = d
                    groups[edge,reset,en].append((order[q],q,d,number(r)))
            else:
                need(kind in LOGIC and cell["port_directions"]["Y"]=="output", kind)
                sym = f"v{index}"
                self.drive(t["Y"],sym)
                self.logic[sym] = cell
        need(self.mem is not None and synchronizer=={meta:"1",inner:meta}, "Package reset or memory")
        for (edge,reset,en), group in groups.items():
            group.sort()
            for start in range(0,len(group),32):
                chunk = group[start:start+32]
                name = f"q[{len(self.regs)}]"
                self.drive([q for _,q,_,_ in chunk],name)
                value = sum(r<<i for i,(_,_,_,r) in enumerate(chunk))
                self.regs.append((name,edge,reset,en,[d for _,_,d,_ in chunk],value))
        need(sum(len(r[4]) for r in self.regs if not r[1])==1, "Unexpected falling-edge state")

    def phase(self, which):
        self.lines, self.visiting, self.done = [], set(), set()
        writes = []
        if which=="pins":
            result = " | ".join(f"({self.read(self.port[k])}<<{8*i})" for i,k in enumerate(OUTPUTS))
            writes.append(f"return {result};")
        else:
            if which=="rise":
                for name, key in zip(("addr","rd","wr","data"), ("RD_ADDR","RD_EN","WR_EN","WR_DATA")):
                    bits = self.mem[key][:1] if key=="WR_EN" else self.mem[key]
                    self.lines.append(f"const U {name}={self.read(bits)};")
                writes.append("if(wr) ram[addr]=data; else if(rd) dout=ram[addr];")
            for i,(name,edge,reset,en,bits,value) in enumerate(self.regs):
                if edge!=(which=="rise"):
                    continue
                data = self.read(bits)
                if en:
                    data = f"({self.read(en)} ? {data} : {name})"
                self.lines.append(f"const U n{i}={self.read([reset])} ? {data} : {value}u;")
                writes.append(f"{name}=n{i};")
        self.coverage.update(self.done)
        kind = "U" if which=="pins" else "void"
        return f"static {kind} {which}(void) {{\n"+"\n".join(self.lines+writes)+"\n}\n"

    def emit(self):
        decl = f"static U {','.join(INPUTS)},q[{len(self.regs)}],pre;\n"
        phases = "\n".join(self.phase(k) for k in ("fall","rise","pins"))
        need(self.coverage==self.logic.keys(), "Unused logic")
        init = "\n".join(f"    {r[0]}={r[5]}u;" for r in self.regs)
        return PRELUDE+decl+phases+HARNESS.replace("@RESET@",init)


HARNESS = """
// One fresh instance per package. No state import or bus access.
U boot(void) {
    ui_in=ena=1;
    uio_in=8;
    rst_n=0;
@RESET@
    for(U i=0;i<12;i++) { rise(); fall(); }
    rst_n=1;
    pre=pins();
    return pre;
}
U previous(void) { return pre; }
U pulse(U ui,U mid,U sampled) {
    ui_in=ui&255u;
    uio_in=mid&255u;
    fall();
    uio_in=sampled&255u;
    pre=pins();
    rise();
    return pins();
}
"""


if __name__=="__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("netlist", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    modules = json.loads(args.netlist.read_bytes())["modules"]
    need(list(modules)==[TOP], "Expected the flattened package")
    package = Package(modules[TOP])
    with args.output.open("x") as dest:
        dest.write(package.emit())
    print(sum(len(r[4]) for r in package.regs), "register bits,", len(package.logic), "logic nodes")
