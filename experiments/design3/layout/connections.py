# SPDX-License-Identifier: Apache-2.0
"""Follow the final extracted resistor paths, including any earlier EST-0026 pins."""
from argparse import ArgumentParser
from collections import Counter
import gzip
import json
import math
from pathlib import Path
import re

from grt_read import step
from restore import digest, load, require


def read(path):
    return gzip.open(path,"rt") if path.suffix==".gz" else path.open()


def unescape(name):
    return re.sub(r"\\([\[\].])",r"\1",name)


def wires(path):
    # Only connections, never coordinate pairs or rectangles from the routes.
    design = {}
    with read(path) as f:
        for line in f:
            if line.startswith("NETS "):
                count = int(line.split()[1])
                break
        else:
            raise ValueError("Missing DEF nets")
        for line in f:
            if line.startswith("END NETS"):
                break
            if not line.startswith("    - "):
                continue
            while " + " not in line and ";" not in line:
                line += next(f)
            header = line.split(" + ",1)[0]
            name = unescape(header.split(None,2)[1])
            require(name not in design,"Repeated net "+name)
            connections = set()
            for cell,pin in re.findall(r"\( (\S+) (\S+) \)",header):
                label = unescape(pin if cell=="PIN" else cell+"/"+pin)
                require(label not in connections,"Repeated DEF pin "+label)
                connections.add(label)
            require(connections and len(connections)==header.count("("),"Unreadable net "+name)
            design[name] = connections
        else:
            raise ValueError("Incomplete DEF")
    require(len(design)==count,"Wrong net count")
    require(design.pop("ena",None)=={"ena"},"Unexpected unused input")
    return design


def extracted(path,design):
    names = {}
    seen = set()
    resistors = terminals = 0
    def resolve(label):
        return names[label] if label.startswith("*") else unescape(label)

    with read(path) as f:
        for line in f:
            if line.startswith("*NAME_MAP"):
                break
        else:
            raise ValueError("No SPEF name map")
        for line in f:
            if not line.strip():
                continue
            if line.startswith("*D_NET "):
                net = resolve(line.split()[1])
                require(net in design and net not in seen,"Unexpected extracted net "+net)
                seen.add(net)
                pins = {}
                parent = {}

                def find(a):
                    while a in parent:
                        a = parent[a]
                    return a

                require(next(f).strip()=="*CONN","Missing connections "+net)
                for entry in f:
                    if entry.strip()=="*CAP":
                        break
                    kind,ref,*_ = entry.split()
                    if kind=="*I":
                        cell,pin = ref.split(":",1)
                        label = resolve(cell)+"/"+unescape(pin)
                    else:
                        require(kind=="*P","Unknown terminal "+entry)
                        label = resolve(ref)
                    require(label not in pins,"Repeated extracted pin "+label)
                    pins[label] = ref
                if pins.keys()!=design[net]:
                    raise ValueError(f"Different terminals on {net}: {sorted(pins.keys() ^ design[net])[:4]}")
                terminals += len(pins)
                for entry in f:
                    if entry.strip()=="*RES":
                        break
                    require(not entry.startswith("*"),"Missing resistance "+net)
                for entry in f:
                    if entry.strip()=="*END":
                        break
                    _,a,b,r = entry.split()
                    require(math.isfinite(float(r)) and float(r)>=0,"Bad resistance "+net)
                    left,right = find(a),find(b)
                    if left!=right:
                        parent[left] = right
                    resistors += 1
                else:
                    raise ValueError("Incomplete resistance "+net)
                require(len({find(x) for x in pins.values()})==1,"Disconnected terminals "+net)
            elif line.startswith("*PORTS"):
                for port in f:
                    if not port.strip():
                        break
            else:
                code,value = line.split()
                require(re.fullmatch(r"\*\d+",code) and code not in names,"Bad SPEF name")
                names[code]=unescape(value)
    if seen!=design.keys():
        raise ValueError("Missing extracted net "+min(design.keys()-seen))
    return dict(nets=len(seen),terminals=terminals,resistors=resistors)


def warnings(text,design):
    messages = re.findall(r"^\[WARNING EST-0026\] Missing route to pin (\S+) in net (\S+)\.$",text,re.M)
    limit = text.count("[WARNING EST-0026] message limit (1000) reached.")
    require(len(messages)+limit==text.count("[WARNING EST-0026]"),"Unexpected EST-0026 warning")
    affected = Counter((unescape(pin),unescape(net)) for pin,net in messages)
    moved = []
    for pin,net in sorted(affected):
        if pin not in design.get(net,set()):
            targets = [n for n,links in design.items() if pin in links]
            require(len(targets)==1,"Missing or ambiguous warned pin "+pin)
            moved.append(dict(pin=pin,before=net,after=targets[0]))
    return dict(warnings=len(messages),log_capped=bool(limit),unique_pins=len({pin for pin,_ in affected}),
                named_nets=len({net for _,net in affected}),changed_net=moved)


def review(design,spef,log):
    nets = wires(design)
    observed = warnings(log.read_text(),nets)
    proved = extracted(spef,nets)
    return dict(scope="Final DEF connections and extracted SPEF resistors only",
                def_sha256=digest(design),spef_sha256=digest(spef),log_sha256=digest(log),
                unused_port="ena",**proved,**observed)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("run",type=Path,help="Local continuation through final STA")
    root=p.parse_args().run
    timing=load(step(root,"stapostpnr")/"state_in.json")
    require(timing==load(step(root,"rcx")/"state_out.json"),"Different extracted views")
    log=step(root,"resizertimingpostgrt")/"openroad-resizertimingpostgrt.log"
    record=review(Path(timing["def"]),Path(timing["spef"]["nom_*"]),log)
    print(json.dumps(record,indent=2))
