# SPDX-License-Identifier: Apache-2.0
"""A read-only inventory of the net cited in DRT-0218. No guide edits."""
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
from guides.runtime import box_coords, guide_data, inventory, file_hash


def overlap(a,b):
    return a[0]<b[2] and a[1]<b[3] and a[2]>b[0] and a[3]>b[1]


def inspect(block,name):
    net = block.findNet(name)
    if not net:
        raise ValueError("No such net in saved database")
    data = [guide_data(g,box_coords(g.getBox())) for g in net.getGuides()]
    contacts = []
    for t in net.getITerms():
        shapes = [(layer.getRoutingLevel(),box_coords(box)) for layer,box in t.getGeometries()]
        hits = [i for i,g in enumerate(data) if any(layer in g["layers"] and overlap(rect,g["box"])
                                                    for layer,rect in shapes)]
        contacts.append(dict(instance=t.getInst().getName(),pin=t.getMTerm().getName(),io=t.getIoType(),
                             cell=t.getInst().getMaster().getName(),shapes=shapes,guides=hits))
    result = dict(net=name,kind=net.getSigType(),special=net.isSpecial(),guides=data,contacts=contacts,
                  ports=sorted(p.getName() for p in net.getBTerms()))
    print("TARGET",json.dumps(result),flush=True)
    population,_,_ = inventory(block)
    record = population.pop("records").get(name)
    result.update(population,classification=record)
    print("MEMORY",json.dumps(dict(population,classification=record)),flush=True)
    return result


def main(path,out):
    from openroad import Design, Tech
    info = json.loads((path/"views.json").read_text())["odb"]
    db = path/"odb"/Path(info["file"]).name
    if file_hash(db)!=info["sha256"]:
        raise ValueError("Changed input")
    tech = Tech()
    design = Design(tech)
    design.readDb(str(db))
    result = inspect(tech.getDB().getChip().getBlock(),"_16068_")
    if file_hash(db)!=info["sha256"]:
        raise ValueError("Changed database")
    result["input"] = info
    with out.open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")


if __name__=="__main__":
    main(Path(sys.argv[1]),Path(sys.argv[2]))
