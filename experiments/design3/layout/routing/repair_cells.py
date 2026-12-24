# SPDX-License-Identifier: Apache-2.0
"""Measure timing repair from component changes, retaining the separate log count."""
from argparse import ArgumentParser
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

if __package__:
    from .partition import checked, CELLS, SRAM
else:
    from partition import checked, CELLS, SRAM

HERE = Path(__file__).parent
SITE = Decimal("0.48") * Decimal("3.78")
ANTENNA = "sg13cmos5l_antennanp"
HOLD = "sg13cmos5l_dlygate4sd3_1"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sizes(lef):
    lib = checked(lef,CELLS)
    out = {}
    for master,body in re.findall(r"^MACRO (\S+)\n(.*?)^END \1\s*$",lib,re.M|re.S):
        match = re.search(r" SIZE ([\d.]+) BY 3.78 ;",body)
        if match:
            n = Decimal(match[1])/Decimal("0.48")
            require(n==int(n) and n>0 and master not in out,"Wrong site count")
            out[master] = int(n)
    return out


def components(layout,netlist,missing):
    """Match both views by instance name. Only the old netlist can predate antenna repair."""
    (n,block), = re.findall(r"^COMPONENTS (\d+) ;\n(.*?)^END COMPONENTS",layout,re.M|re.S)
    cells = {}
    for name,master in re.findall(r"^    - (\S+) (\S+)",block,re.M):
        key = re.sub(r"\\([\[\].])",r"\1",name)
        require(key not in cells,"Duplicate DEF name")
        cells[key] = master
    require(len(cells)==int(n) and SRAM in cells,"Wrong component count")
    circuit = {}
    for master,name in re.findall(r"^ (\S+) (\S+)[ \t]+\(\.",netlist,re.M):
        key = name.removeprefix("\\")
        require(key not in circuit and cells.get(key)==master,"Different or duplicate cell in netlist")
        circuit[key] = master
    omitted = cells.keys() - circuit.keys()
    require(len(omitted)==missing and all(cells[k]==ANTENNA for k in omitted),
            "Missing cell in Verilog")
    return cells


def changes(before,after,widths):
    require(before.keys()<=after.keys() and before[SRAM]==after[SRAM],"Deleted cell or changed SRAM")
    new = {n:after[n] for n in sorted(after.keys()-before.keys())}
    changed = {n:[before[n],after[n]] for n in sorted(before) if before[n]!=after[n]}
    require(all((m==HOLD)==bool(re.fullmatch(r"hold\d+",n)) for n,m in new.items()),
            "Unknown delay cell")
    def sites(row):
        return sum(widths[m] for n,m in row.items() if n!=SRAM)
    added = sites(new)
    resized = sum(widths[b]-widths[a] for a,b in changed.values())
    require(added+resized==sites(after)-sites(before),"Area mismatch")
    classes = sorted({*new.values(),*(m for pair in changed.values() for m in pair)})
    return dict(inserted=new,resized=changed,sites_by_master={m:widths[m] for m in classes},
                before=len(before),after=len(after),counts=Counter(new.values()),
                added_sites=added,resized_sites=resized,area_delta_um2=float(SITE*(added+resized)))


def counter(log,metric):
    """OpenROAD emits RSZ-0032 only for a positive final counter."""
    counts = list(map(int,re.findall(rb"^\[INFO RSZ-0032\] Inserted (\d+) hold buffers\.",log,re.M)))
    require(type(metric) is int and metric>=0,"Missing hold metric")
    require(counts==([metric] if metric else []),"Metric differs from log")
    return metric


def measure(root,profile,lef,folder=HERE):
    antenna = profile+"-antenna" if profile in ("groups8-m1","groups8-m1-s7") else "global-antennas"
    first = json.loads(gzip.decompress((folder/f"e1-49-{antenna}.json.gz").read_bytes()))[profile]
    last = json.loads((folder/f"e1-49-{profile}-repair.json").read_bytes())
    step, = root.glob("*-openroad-resizertimingpostgrt")
    log = (step/"openroad-resizertimingpostgrt.log").read_bytes()
    require(sha256(log).hexdigest()==last["log_sha256"],"Wrong post-route timing log")
    entries = {}
    inputs = {}
    areas = {}
    for phase,ref,missing in [("in",first["after"],first["diodes"]),("out",last["output_sha256"],0)]:
        state = json.loads((step/("state_"+phase+".json")).read_bytes())
        metrics = state["metrics"]
        raw = {k:Path(state[k]).read_bytes() for k in ("odb","nl","sdc","def")}
        digest = {k:sha256(v).hexdigest() for k,v in raw.items()}
        require(all(ref[k]==digest[k] for k in ref),"Mismatched input or output hash")
        require(metrics["design__power_grid_violation__count"]==0,"Unexpected grid result")
        record = components(raw["def"].decode(),raw["nl"].decode(),missing)
        require(len(record)==metrics["design__instance__count"],"Count differs from database")
        require(Counter(record.values())[ANTENNA]==first["diodes"],"Different antenna cells")
        if phase=="out":
            count = counter(log,metrics["design__instance__count__hold_buffer"])
        inputs[phase] = digest
        areas[phase] = metrics["design__instance__area"]
        entries[phase] = record
    delta = changes(entries["in"],entries["out"],sizes(lef))
    require(abs((areas["out"]-areas["in"])-delta["area_delta_um2"])<=1,"Unexpected area change")
    return dict(scope="Timing repair after global routing, before detailed routing. Standard cells only.",
                profile=profile,step_sha256=inputs,log=last["log_sha256"],cell_lef=CELLS,
                reported_hold=count,design_areas_um2=areas,input_diodes=first["diodes"],**delta)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("profile",choices=["original","ndr-none","iters10","groups-floor","groups8-m1","groups8-m1-s7"])
    p.add_argument("lef",type=Path)
    p.add_argument("output",type=Path)
    a = p.parse_args()
    doc = measure(a.root,a.profile,a.lef)
    payload = json.dumps(doc,indent=2,allow_nan=False).encode()+b"\n"
    with a.output.open("xb") as f:
        f.write(gzip.compress(payload,mtime=0))
    print(a.profile,doc["before"],doc["after"],"added",dict(doc["counts"]),
          "resized",len(doc["resized"]),"logged",doc["reported_hold"],"delta",doc["area_delta_um2"])
