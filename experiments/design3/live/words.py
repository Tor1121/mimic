# SPDX-License-Identifier: Apache-2.0
"""Lower the single-clock, two-state replay_top netlist to freestanding C.

Each emitted value holds the unsigned bit pattern of one signal. Refuse an
unknown node, clock, reset, collision mode, width or signed arithmetic rule.
This is a build tool for this one design, not a general Verilog simulator.
"""
from argparse import ArgumentParser
from collections import defaultdict
import json
from pathlib import Path


def need(test, detail):
    if not test:
        raise ValueError(detail)


def number(bits):
    need(bits and not set(bits)-set('01'),"indeterminate number")
    return int(bits,2)


def mask(width):
    need(1<=width<=64,width)
    return hex((1<<width)-1)+("u" if width<=32 else "ull")


def word(width):
    need(1<=width<=64,width)
    return "U" if width<=32 else "W"


def cut(expr,width):
    return f"(({word(width)})({expr}) & {mask(width)})"


def shifts(amount,source,op):
    # Guard before the shift, including shifts produced from negative B.
    return f"(({amount})>=32 ? 0u : (({source}) {op} ({amount})))"


def shift(a,b,w,signed):
    right=shifts(b,a,">>")
    if not signed:
        return right
    negative=f"(({b}) & {hex(1<<(w-1))}ull)"
    count=f"((0ull-({b})) & {mask(w)})"
    return f"({negative} ? {shifts(count,a,'<<')} : {right})"


BINARY={"$add":"+","$and":"&","$eq":"==","$ge":">=","$gt":">","$le":"<=",
        "$logic_and":"&&","$logic_or":"||","$lt":"<","$mul":"*","$ne":"!=",
        "$or":"|","$sub":"-","$xor":"^"}
UNARY={"$not":"~","$logic_not":"!","$neg":"-"}
REDUCE=("$reduce_or","$reduce_bool","$reduce_and")
LOGIC=set(BINARY)|set(UNARY)|set(REDUCE)|{"$shift","$shiftx","$shl","$shr","$mux","$pmux"}
PORTS={"pads_in":16,"bus_addr":7,"bus_we":1,"bus_re":1,"bus_wdata":32,"rst_n":1}
OUTS={"pads_out":16,"pads_oe":8,"bus_rdata":32}


class Circuit:
    def __init__(self,module):
        self.drivers={}
        self.logic={}
        self.port={n:p["bits"] for n,p in module["ports"].items()}
        need(set(self.port)==set(PORTS)|set(OUTS)|{"clk"},"ports")
        for name,width in (PORTS|OUTS|{"clk":1}).items():
            need(len(self.port[name])==width and module["ports"][name]["direction"]==
                 ("output" if name in OUTS else "input"),name)
            if name in PORTS:
                self.drive(self.port[name],name)
        # Use the order of the widest buses to pack bits which share
        # a write enable. Each bit still has its own D and reset value.
        order={}
        for net in sorted(module["netnames"].values(),key=lambda n:-len(n["bits"])):
            need("init" not in net["attributes"],"initial state")
            for bit in net["bits"]:
                if type(bit) is int:
                    order.setdefault(bit,len(order))
        groups=defaultdict(list)
        self.mem=None
        for i,cell in enumerate(module["cells"].values()):
            typ=cell["type"]
            p=cell["parameters"]
            t=cell["connections"]
            if typ=="$scopeinfo":
                need(not t,"scope ports")
            elif typ=="$mem_v2":
                self.memory(p,t)
            elif typ in ("$adff","$adffe"):
                need(t["ARST"]==self.port["rst_n"] and t["CLK"]==self.port["clk"] and
                     number(p["ARST_POLARITY"])==0,"reset or clock")
                en=tuple(t.get("EN",[]))
                need(len(en)==(typ=="$adffe") and (not en or number(p["EN_POLARITY"])==1),"enable")
                edge=number(p["CLK_POLARITY"])
                need(edge in (0,1) and len(t["Q"])==number(p["WIDTH"]),"register")
                for q,d,r in zip(t["Q"],t["D"],p["ARST_VALUE"][::-1],strict=True):
                    groups[edge,en].append((order[q],q,d,number(r)))
            else:
                need(typ in LOGIC and cell["port_directions"]["Y"]=="output",typ)
                sym=f"v{i}"
                self.drive(t["Y"],sym)
                self.logic[sym]=cell
        need(self.mem is not None,"store missing")
        self.regs=[]
        for (edge,en),group in groups.items():
            group.sort()
            for start in range(0,len(group),32):
                bunch=group[start:start+32]
                src=[d for j,q,d,r in bunch]
                rst=sum(r<<i for i,(j,q,d,r) in enumerate(bunch))
                name=f"q[{len(self.regs)}]"
                self.drive([q for j,q,d,r in bunch],name)
                self.regs.append((name,edge,en,src,f"{hex(rst)}u"))
        need(sum(len(src) for _,e,_,src,_ in self.regs if not e)==1,"falling bit")
        self.coverage=set()

    def memory(self,p,t):
        expect={"ABITS":10,"SIZE":1024,"WIDTH":16,"OFFSET":0,"RD_PORTS":1,"WR_PORTS":1,
                "RD_CLK_ENABLE":1,"WR_CLK_ENABLE":1,"RD_CLK_POLARITY":1,"WR_CLK_POLARITY":1,
                "RD_TRANSPARENCY_MASK":0,"RD_COLLISION_X_MASK":1,"WR_PRIORITY_MASK":0,
                "WR_WIDE_CONTINUATION":0,"RD_WIDE_CONTINUATION":0}
        need(self.mem is None and all(number(p[k])==v for k,v in expect.items()),"store")
        need(t["RD_CLK"]==t["WR_CLK"]==self.port["clk"] and t["RD_ADDR"]==t["WR_ADDR"]
             and t["RD_SRST"]==t["RD_ARST"]==["0"] and len(set(t["WR_EN"]))==1
             and p["INIT"]=="0"*16384 and set(p["RD_INIT_VALUE"])=={"x"},"store wiring")
        self.mem=t
        self.drive(t["RD_DATA"],"dout")

    def drive(self,bits,name):
        word(len(bits))
        for j,b in enumerate(bits):
            need(type(b) is int and b not in self.drivers,("driver",name,b))
            self.drivers[b]=(name,j,len(bits))

    def read(self,bits):
        """Reassemble an RTLIL SigSpec in runs of consecutive bit positions."""
        size=len(bits)
        cast="(W)" if size>32 else ""
        terms=[]
        const=i=0
        while i<size:
            b=bits[i]
            if type(b) is str:
                const|=number(b)<<i
                i+=1
                continue
            sym,start,width=self.drivers[b]
            if sym in self.logic:
                self.lower(sym)
            n=1
            while i+n<size and self.drivers.get(bits[i+n])==(sym,start+n,width):
                n+=1
            s=sym if not start else f"({sym}>>{start})"
            if start+n!=width:
                s=f"({s}&{mask(n)})"
            if n>32 and size<=32:
                raise ValueError("cast")
            if i:
                s=f"({cast}{s}<<{i})"
            terms.append(s)
            i+=n
        if const or not terms:
            terms.append(hex(const)+("ull" if size>32 else "u"))
        if len(terms)==1:
            return terms[0]
        return "("+" | ".join(terms)+")"

    def lower(self,sym):
        if sym in self.done:
            return
        need(sym not in self.visiting,"combinational cycle")
        self.visiting.add(sym)
        c=self.logic[sym]
        t=c["connections"]
        p=c["parameters"]
        op=c["type"]
        width=len(t["Y"])
        def read(port):
            return self.read(t[port])
        need(set(t)<=set("ABSY") and "A" in t,"logic ports")
        if "A_SIGNED" in p:
            need(op=="$neg" or not number(p["A_SIGNED"]),op)
        signed=number(p.get("B_SIGNED","0"))
        need(not signed or op in ("$shift","$shiftx"),op)
        if op=="$pmux":
            a=read("A")
            sel=read("S")
            need(len(t["B"])==width*len(t["S"]),"pmux width")
            choices=[self.read(t["B"][i:i+width]) for i in range(0,len(t["B"]),width)]
            terms=[f"((({sel})>>{i}&1u) ? {v} : 0u)" for i,v in enumerate(choices)]
            out=f"(({sel}) ? ({'|'.join(terms)}) : {a})"
        elif op=="$mux":
            out=f"({read('S')} ? {read('B')} : {read('A')})"
        elif op=="$shiftx" and len(t["A"])>32:
            # A 32-bit window with a zero word at either end. Handle
            # negative positions as well as the last partial window.
            size=len(t["A"])
            need(size in (128,512) and len(t["B"])==32 and signed and width<=32,"wide shift")
            chunks=[self.read(t["A"][j:j+32]) for j in range(0,size,32)]
            self.lines.append(f"const U b{sym}[]={{0,{','.join(chunks)},0}};")
            out=f"slice(b{sym},{size},{read('B')})"
        elif op in ("$shiftx","$shift","$shl","$shr"):
            need(len(t["A"])<=32 and width<=32,"shift")
            if op=="$shl":
                out=shifts(read("B"),read("A"),"<<")
            else:
                out=shift(read("A"),read("B"),len(t["B"]),signed)
        elif op in UNARY:
            a=read("A")
            if width>32:
                a=f"(W)({a})"
            out=f"{UNARY[op]}({a})"
        elif op in REDUCE:
            a=read("A")
            out=f"({a}=={mask(len(t['A']))})" if op=="$reduce_and" else f"!!({a})"
        else:
            need(width<=32 and len(t["A"])<=32 and len(t["B"])<=32,op)
            out=f"({read('A')} {BINARY[op]} {read('B')})"
        self.lines.append(f"const {word(width)} {sym}={cut(out,width)};")
        self.done.add(sym)
        self.visiting.remove(sym)

    def phase(self,which):
        self.lines=[]
        self.visiting=set()
        self.done=set()
        writes=[]
        if which=="pins":
            a=self.read(self.port["pads_out"])
            b=self.read(self.port["pads_oe"])
            writes.append(f"return {a} | ({b}<<16);")
        else:
            if which=="rise":
                mem=self.mem
                for name,field in zip(("addr","rd","wr","data"),("RD_ADDR","RD_EN","WR_EN","WR_DATA")):
                    v=self.read(mem[field][:1] if field=="WR_EN" else mem[field])
                    self.lines.append(f"const U {name}={v};")
                # Snapshot all inputs before any register changes.
                self.lines.append(f"answer={self.read(self.port['bus_rdata'])};")
                writes.append("if(wr) ram[addr]=data; else if(rd) dout=ram[addr];")
            for i,(name,edge,en,src,rst) in enumerate(self.regs):
                if edge!=(which=="rise"):
                    continue
                data=self.read(src)
                if en:
                    data=f"({self.read(en)} ? {data} : {name})"
                self.lines.append(f"const U n{i}=rst_n ? {data} : {rst};")
                writes.append(f"{name}=n{i};")
        self.coverage.update(self.done)
        ret="U" if which=="pins" else "void"
        return f"static {ret} {which}(void) {{\n"+"\n".join(self.lines+writes)+"\n}\n"

    def emit(self):
        init="\n".join(f"  {name}={rst};" for name,_,_,_,rst in self.regs)
        setup=f"static U {','.join(PORTS)},q[{len(self.regs)}];\n"
        phases="\n".join(self.phase(p) for p in ("fall","rise","pins"))
        need(len(self.coverage)==len(self.logic),("unused",len(self.logic)-len(self.coverage)))
        return PRELUDE+setup+phases+HARNESS.replace("@RESET@",init)


PRELUDE="""typedef unsigned U;
typedef unsigned long long W;
_Static_assert(sizeof(U)==4 && sizeof(W)==8,"unexpected word size");
static U ram[1024],dout,answer;
static U slice(const U *v,U n,U b) {
    U index=b+32u;
    if (index>=n+32u) return 0;
    U j=index>>5;
    return (U)(((W)v[j] | ((W)v[j+1]<<32))>>(index&31));
}
"""
HARNESS="""
unsigned readback(void) { return answer; }
unsigned boot(void) {
    pads_in=bus_addr=bus_we=bus_re=bus_wdata=rst_n=0;
@RESET@
    for(U i=0;i<3;i++) { rise(); fall(); }
    rst_n=1;
    rise();
    return pins();
}
unsigned tick(U pads, U mid, U flags, U addr, U data) {
    if(flags&1) pads_in=mid&65535u;
    fall();
    pads_in=pads&65535u;
    bus_we=(flags>>1)&1;
    bus_re=(flags>>2)&1;
    if(flags&6) {
        bus_addr=addr&127u;
        bus_wdata=bus_we?data:0;
    }
    rise();
    return pins();
}
"""


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("netlist",type=Path)
    parser.add_argument("source",type=Path)
    args=parser.parse_args()
    modules=json.loads(args.netlist.read_text())["modules"]
    need(list(modules)==["replay_top"],"wrong top")
    circuit=Circuit(modules["replay_top"])
    src=circuit.emit()
    with args.source.open("x") as f:
        f.write(src)
    print(len(circuit.logic),"combinational nodes,",len(circuit.regs),"register groups")
