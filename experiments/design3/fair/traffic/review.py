# SPDX-License-Identifier: Apache-2.0
"""Read the retained SAT scripts, solver transcripts and binary counterexample frames."""
from argparse import ArgumentParser
from collections import Counter
from contextlib import redirect_stdout
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import sys

import prove
import rates
import spacing

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1]


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def frames(path):
    """The Yosys SAT exporter places state one at #0, and state two at #2."""
    text = path.read_text()
    names, widths = {}, {}
    for width, token, name in re.findall(r"^\$var wire (\d+) (\S+) (\S+(?: \[\d+(?:[:_]\d+)?\])?) \$end$", text, re.M):
        require(token not in names and int(width)>0, "duplicate or empty signal")
        names[token], widths[token] = name.lstrip("\\"), int(width)
    require(len(set(names.values()))==len(names)>0, "ambiguous signals")
    steps = re.split(r"^#(\d+)\n", text, flags=re.M)[1:]
    n = len(steps)//2-1
    require(n>=2 and list(map(int,steps[::2]))==[0,*range(2,n+2)] and not steps[-1].strip(),
            "missing frame")
    rows = []
    for block in steps[1:-1:2]:
        row, initial = {}, {}
        for line in block.splitlines():
            require(bool(line), "empty sample")
            if line=="$end":
                # SAT dumps initial registers, then the requested outputs.
                # A displayed state variable occurs once in each block.
                require(not rows and not initial and row, "misplaced initialization")
                initial,row=row,{}
                continue
            bits, token = line[1:].split() if line.startswith("b") else (line[0],line[1:])
            require(token in names and len(bits)==widths[token] and set(bits)<=set("01"),f"{path.name} missing bit in {line}")
            name = names[token]
            require(name not in row, "repeated value")
            value=int(bits,2)
            require(initial.get(name,value)==value, "conflicting state")
            row[name]=value
        require(row, "empty frame")
        if not rows:
            require(set(initial)|set(row)==set(names.values()), "lost initial value")
            displayed=set(row)
        else:
            require(set(row)==displayed,"partial witness frame")
        rows.append(initial | row)
    for name,value in rows[0].items():
        part=re.fullmatch(r"(\w+) \[(\d+)(?:[:_](\d+))?\]",name)
        if part and part[1] in rows[0]:
            top,lo=int(part[2]),int(part[3] or part[2])
            require(top>=lo and (rows[0][part[1]]>>lo)&((1<<(top-lo+1))-1)==value,
                    "bad initial slice")
    return rows


def edge_trace(rows, lo, hi):
    """Reconstruct the detected edges directly from the pin witnesses."""
    pins = [r["sck"] for r in rows]
    filt=rows[0]["filter"]
    changes=[i for i in range(1,len(pins)) if pins[i-1]!=pins[i]]
    for i,j in zip(changes,changes[1:]):
        require(j-i>=(hi if pins[i] else lo),"short input dwell")
    hits=[]
    for i,row in enumerate(rows):
        require(row["filter"]==filt, "filter changed in fixed trace")
        if i>=5:
            t=i-2-filt
            rise=pins[t] and not pins[t-1]
            require(row["rise"]==row["sample"]==rise, "wrong delayed edge")
            if rise:
                hits.append(i)
    require(hits[-2:]==[len(rows)-lo-hi-1,len(rows)-1], "missing tight pair")


def job_counts(name):
    """Assertions and assumptions per SAT step, and expected negative challenges."""
    if name.startswith("dwell"):
        return (1,0,1) if name=="dwell11" else (1,2,2)
    return {"events":(8,0,4), "spi":(4,0,2), "cost":(24,6,11), "bad":(24,5,1),
            "startup":(1,0,0), "decoder":(0,0,0)}[name]


def replay(folder,name,specification):
    require((folder/(name+".ys")).read_text()==specification, "different Yosys script")
    text=(folder/(name+".log")).read_text()
    require("ERROR:" not in text and "timeout" not in text.lower(), "incomplete run")
    results=[s for s in text.splitlines() if s.startswith("SAT proof finished")]
    good="SAT proof finished - no model found: SUCCESS!"
    bad="SAT proof finished - model found: FAIL!"
    assertions,assumptions,negative=job_counts(name)
    positive=int(name not in ("bad","decoder"))
    require(results==[good]*positive+[bad]*negative, "unexpected proof results "+name)
    groups=[s.split() for s in specification.splitlines() if s.startswith("sat ")]
    require(len(groups)==len(results),"unexpected number of SAT calls")
    total,proof=0,0
    for tokens in groups:
        count=int(tokens[tokens.index("-seq")+1])
        total+=count
        if "-prove-asserts" in tokens:
            proof+=count
        path=folder/tokens[tokens.index("-dump_vcd")+1]
        if "-verify" in tokens:
            require(not path.exists(),"unexpected counterexample")
            continue
        rows=frames(path)
        require(len(rows)==count, "wrong proof length")
        for i,word in enumerate(tokens):
            if word in ("-set","-set-at"):
                j=i+1+(word=="-set-at")
                checks=rows if word=="-set" else [rows[int(tokens[i+1])-1]]
                for row in checks:
                    key,value=tokens[j],int(tokens[j+1])
                    if key=="duplicate":
                        # The checker does not need access to the internal predicate.
                        require(row["owner"]==row["id"] and row["pend"]&(1<<row["id"])
                                and row["rank"]>=397 and value==1, "no active duplicate")
                    else:
                        require(row.get(key)==value,f"{path.name} expected {key}={value}")
        if name.startswith("dwell"):
            edge_trace(rows,int(name[-2]),int(name[-1]))
        if "-prove" in tokens:
            key,value=tokens[tokens.index("-prove")+1:tokens.index("-prove")+3]
            if key=="next":
                require(rows[1]["id"]==rows[0]["id"],"wrong target")
            else:
                require(rows[-1][key]!=int(value),"stronger bound not violated")
        elif name=="bad":
            a,b=rows
            require(a["h_we"] and a["host_sequenced"] and fifo(a["h_addr"])
                    and b["paid"]==1 and
                    (b["rank"]>a["rank"] or b["to_grant"]>a["to_grant"]),
                    "missing FIFO counterexample")
    for prefix,label,n,k in [("Import proof for assert:","assert",assertions,proof),
                              ("Import constraint from assume cell:","assume",assumptions,total)]:
        lines=Counter(s for s in text.splitlines() if s.startswith(prefix))
        require(len(lines)==n and all(v==k for v in lines.values()),f"{name} lost {label} sites")
    return text


def fifo(a):
    return 32<=a<96 and a%16 in (6,7)


def check_chip(chip,folder):
    src=chip/"src"
    variant,=[v for v in ("c2","d2")
               if json.loads((LAB/"identity.json").read_text())["variants"][v]["tree"]==
               subprocess.check_output(["git","write-tree"],cwd=chip,text=True).strip()]
    subprocess.run(["git","diff","--exit-code","--quiet","--","src"],cwd=chip,check=True)
    state=json.loads((folder/"source.json").read_bytes())
    files=["mimic_"+n+".v" for n in ("seq","spi","store","core")]+["mimic_regs.vh"]
    require({f:digest(src/f) for f in files}==state["files"], "source differs")
    require(prove.wiring(src,folder,replay)==state["sequenced"],"wrong decoder")
    require(not any(fifo(x) for x in state["sequenced"]), "FIFO decoded as sequenced")
    return variant


def read(chip,folder,edges):
    chip=chip.resolve()
    src=chip/"src"
    with redirect_stdout(sys.stderr):
        variant=check_chip(chip,folder)
        prove.startup(src,folder,replay)
        prove.wire_rates(src,folder,replay)
        prove.charge(src,folder,False,replay)
        prove.charge(src,folder,True,replay)
        spacing.events(src,edges,replay)
        for lo,hi in spacing.CASES:
            spacing.dwell(src,edges,lo,hi,replay)
    for path,count in [(folder,14),(edges,19)]:
        require(len(list(path.glob("*.vcd")))==count,"extra or missing witness files")
    tables=rates.bounds()
    require(set(tables)=={2*(l+h) for l,h in spacing.CASES},"unproved rate")
    names=["charge.sv","spi.sv","start.sv","spacing.sv","dwell.sv","../progress.sv"]
    return dict(variant=variant,source=json.loads((LAB/"identity.json").read_bytes())["variants"][variant]["src"],
                arguments={n:digest(HERE/n) for n in names},witnesses=33,
                samples=spacing.CASES,bounds=tables)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    p = ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("loads",type=Path)
    p.add_argument("edges",type=Path)
    a=p.parse_args()
    print(json.dumps(read(a.chip,a.loads,a.edges),indent=2))
