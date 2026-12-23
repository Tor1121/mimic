# SPDX-License-Identifier: Apache-2.0
"""Match signal nets by physical pin, including identical cell types with equal fanout."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from decimal import Decimal
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory

from connections import unescape, wires
from restore import digest, require

TOP="tt_um_tor1121_mimic"
RAM="RM_IHPSG13_1P_1024x16_c2_bm_bist"
READER="6ac64a3713288c9932a3380f064dedb38b55c698f60b40f33e2685a763554341"
LEFS={
    "sg13cmos5l_stdcell/lef/sg13cmos5l_stdcell.lef":
        "c47c436758ae87288324aa1f5a84fcc8faf813bf19df1a400b32258fff4e1219",
    "sg13cmos5l_sram/lef/"+RAM+".lef":
        "a3eb8384eb52222fddc36d042a2fef81deb6f048fd7b825ad91e3cae00179d0a",
}


def sizes(library):
    result={}
    for name,sha in LEFS.items():
        path=library/name
        require(digest(path)==sha,"Changed LEF "+name)
        for macro in re.split(r"(?m)^MACRO ",path.read_text())[1:]:
            master=macro.splitlines()[0].strip()
            require(master not in result and re.search(r"(?m)^  ORIGIN 0 0 ;$",macro)
                    and "  FOREIGN "+master+" 0 0 ;" in macro,"Unexpected master origin")
            dims,=re.findall(r"(?m)^  SIZE ([\d.]+) BY ([\d.]+) ;$",macro)
            dbu=[Decimal(v)*1000 for v in dims]
            require(all(x==int(x)>0 for x in dbu),"Bad dimensions")
            result[master]=tuple(map(int,dbu))
    require(RAM in result,"Missing SRAM")
    return result


def transform(x,y,orient,width,height):
    # DEF gives the lower left corner. GDS translates the cell origin.
    require(orient in ("N","S","FN","FS"),"Unexpected orientation")
    return (x+(width if orient in ("FN","S") else 0),
            y+(height if orient in ("FS","S") else 0),
            {"N":0,"S":2,"FN":2,"FS":0}[orient],orient.startswith("F"))


def placed(design,dimensions):
    lookup={}
    names=set()
    with design.open() as f:
        units=False
        for line in f:
            if line.startswith("UNITS "):
                units=line.strip()=="UNITS DISTANCE MICRONS 1000 ;"
            if line.startswith("COMPONENTS "):
                count=int(line.split()[1])
                break
        else:
            raise ValueError("No DEF placement")
        require(units,"Wrong DEF units")
        for line in f:
            if line.startswith("END COMPONENTS"):
                break
            m=re.fullmatch(r"\s*- (\S+) (\S+) (?:\+ SOURCE (?:DIST|TIMING) )?"
                           r"\+ (?:PLACED|FIXED) \( (\d+) (\d+) \) (\w+) ;\s*",line)
            require(m,"Bad component "+line[:80])
            instance,kind,x,y,orientation=m.groups()
            instance=unescape(instance)
            loc=(kind,*transform(int(x),int(y),orientation,*dimensions[kind]))
            require(loc not in lookup and instance not in names,"Duplicate placement")
            names.add(instance)
            lookup[loc]=instance
        else:
            raise ValueError("Truncated DEF")
    require(len(lookup)==count,"Incomplete placement")
    return lookup


def order(gds,locations):
    import klayout.db as k
    layout=k.Layout()
    layout.read(str(gds))
    top=layout.top_cell()
    require(layout.dbu==.001 and top.name==TOP,"Unexpected geometry")
    names=[(TOP,None)]
    todo=locations.copy()
    for inst in top.each_inst():
        kind=inst.cell.name
        if kind.startswith("VIA_"):
            continue
        require(not inst.is_regular_array() and not inst.is_complex(),"Unsupported placement")
        tr=inst.trans
        key=(kind,tr.disp.x,tr.disp.y,tr.angle,tr.is_mirror())
        require(key in todo,"Unexpected instance "+str(key))
        names.append((kind,todo.pop(key)))
    require(not todo,"Missing instances")
    return names


def match(names,cells,design):
    """Compare sets of named terminals, independently of extracted net numbers."""
    require(names and names[0]==(TOP,None),"Bad top")
    actual=defaultdict(set)
    floating={"ena"}
    for (kind,instance),(master,pins) in zip(names,cells,strict=True):
        require(kind==master,"Unexpected order")
        if instance and re.fullmatch(r"clkload\d+",instance):
            m=re.fullmatch(r"sg13cmos5l_(buf|inv)_\d+",kind)
            require(m,"Unexpected clock load cell")
            pin="X" if m[1]=="buf" else "Y"
            require(set(pins)=={"A",pin},"Missing load output")
            floating.add(instance+"/"+pin)
        for pin,net in pins.items():
            label=instance+"/"+pin if instance else pin
            actual[net].add(label)
    isolated={next(iter(group)) for group in actual.values() if len(group)==1}
    require(floating==isolated,"Unexplained single terminal")
    expected=Counter(frozenset(group) for group in design.values())
    observed=Counter(frozenset(group) for group in actual.values() if len(group)>1)
    require(expected==observed,"Different physical connections on "+str(sum((expected-observed).values()))+" nets")
    return dict(placed=len(names)-1,ports=len(cells[0][1]),isolated_buffer_outputs=len(isolated)-1,
                extracted_nets=len(actual),connected_nets=len(design),
                connected_pins=sum(map(len,design.values())))


def compare(physical,reader,pdk):
    files={k:physical/k/(TOP+ext) for k,ext in (("gds",".gds"),("nl",".nl.v"),("def",".def"))}
    hashes={k:digest(p) for k,p in files.items()}
    require(digest(reader)==READER,"Expected the original signal extractor")
    dims=sizes(pdk/"ihp-sg13cmos5l/libs.ref")
    with TemporaryDirectory() as work:
        output=subprocess.check_output([sys.executable,"-B",str(reader.resolve()),
                                        str(files["gds"].resolve()),str(files["nl"].resolve())],
                                       cwd=work,text=True)
        data=Path(work)/"extracted.json"
        cells=json.loads(data.read_bytes())
        report=match(order(files["gds"],placed(files["def"],dims)),cells,wires(files["def"]))
        report["extraction_sha256"]=digest(data)
    require(digest(reader)==READER and hashes=={k:digest(p) for k,p in files.items()},
            "Changed inputs during read")
    return dict(scope="Routing metal and labelled pins, abstract SRAM",sha256=hashes,
                reader_sha256=READER,lef_sha256=LEFS,netlist=output.strip(),**report)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("physical",type=Path)
    p.add_argument("reader",type=Path)
    p.add_argument("pdk_root",type=Path)
    args=p.parse_args()
    print(json.dumps(compare(args.physical,args.reader,args.pdk_root),indent=2))
