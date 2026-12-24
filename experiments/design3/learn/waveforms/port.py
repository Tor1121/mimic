# SPDX-License-Identifier: Apache-2.0
"""Compile the receiving serial port with the same word rules as replay_top."""
from argparse import ArgumentParser
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"live"))
from words import Circuit, LOGIC, need, number

INPUT={"csn":1,"mosi":1,"sck":1,"dq_in":3,"rst_n":1,"hostw":12,"hostnib":2,"filter":1,
       "fifo_status":8,"bus_rdata":32}
OUTPUT={"bus_we":1,"bus_re":1,"bus_wdata":32,"bus_addr":7,"dq_out_en":1,"miso":1,"dq_out":3}


class Serial(Circuit):
    def __init__(self,module):
        self.drivers={}
        self.logic={}
        self.regs=[]
        ports=module["ports"]
        self.port={name:p["bits"] for name,p in ports.items()}
        need({name:len(bits) for name,bits in self.port.items()}==INPUT|OUTPUT|{"clk":1},"SPI ports")
        for name,bits in self.port.items():
            need(ports[name]["direction"]==("output" if name in OUTPUT else "input"),name)
            if name in INPUT:
                self.drive(bits,name)
        for net in module["netnames"].values():
            need("init" not in net["attributes"],"initial state")
        for i,cell in enumerate(module["cells"].values()):
            t=cell["connections"]
            p=cell["parameters"]
            typ=cell["type"]
            if typ in ("$adff","$adffe"):
                need(t["ARST"]==self.port["rst_n"] and t["CLK"]==self.port["clk"] and
                     number(p["ARST_POLARITY"])==0 and number(p["CLK_POLARITY"])==1,"clock")
                en=t.get("EN",[])
                need(len(en)==(typ=="$adffe") and (not en or number(p["EN_POLARITY"])==1),"enable")
                need(len(t["Q"])==len(t["D"])==number(p["WIDTH"])<=32,"register size")
                self.drive(t["Q"],f"q[{len(self.regs)}]")
                self.regs.append((t["D"],en,number(p["ARST_VALUE"])))
            else:
                need(typ in LOGIC and cell["port_directions"]["Y"]=="output",typ)
                self.drive(t["Y"],f"v{i}")
                self.logic[f"v{i}"]=cell

    def emit(self):
        self.lines=[]
        self.visiting=set()
        self.done=set()
        decl="typedef unsigned U;\ntypedef unsigned long long W;\n"
        decl+=f"static U q[{len(self.regs)}],{','.join(INPUT)};\n"
        init=[]
        writes=[]
        for i,(src,en,reset) in enumerate(self.regs):
            data=self.read(src)
            if en:
                data=f"({self.read(en)} ? {data} : q[{i}])"
            self.lines.append(f"const U n{i}=rst_n ? {data} : {reset}u;")
            writes.append(f"q[{i}]=n{i};")
            init.append(f"q[{i}]={reset}u;")
        for field in OUTPUT:
            self.lines.append(f"const U {field}={self.read(self.port[field])};")
        need(len(self.done)==len(self.logic),"unused serial logic")
        return decl+"static U step(void) {\n"+"\n".join(self.lines)+TRANSFER+"\n".join(writes)+(
               FOOTER.replace("@RESET@","\n".join(init)))


# The core sees the old write strobe on the receiver's rising edge.
TRANSFER="""
const U event=(bus_we<<16)|(bus_re<<17)|(dq_out_en<<18)|
    ((bus_wdata!=(bus_wdata&255u)*0x01010101u)<<19)|(bus_addr<<8)|(bus_wdata&255u);
"""
FOOTER="""
    return event;
}
void reset_port(void) {
    csn=filter=hostnib=1;
    rst_n=sck=mosi=dq_in=fifo_status=bus_rdata=0;
    hostw=0x249;
    @RESET@
    step();
    rst_n=1;
    step();
}
U receive(U word) {
    csn=word&1;
    sck=(word>>1)&1;
    mosi=(word>>2)&1;
    dq_in=(word>>3)&7;
    return step();
}
"""


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("net",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    modules=json.loads(args.net.read_text())["modules"]
    need(list(modules)==["mimic_spi"],"expected serial module")
    port=Serial(modules["mimic_spi"])
    with args.output.open("x") as f:
        f.write(port.emit())
    print(len(port.regs),"registers and",len(port.logic),"combinational nodes")
