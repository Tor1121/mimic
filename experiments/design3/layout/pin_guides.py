# SPDX-License-Identifier: Apache-2.0
"""Under dev4 openroad -python, inspect pins named during global route estimation."""
from collections import Counter,defaultdict
import hashlib
import json
import os
from pathlib import Path
import re

import odb


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def overlap(a,b):
    return (max(a.xMin(),b.xMin())<min(a.xMax(),b.xMax()) and
            max(a.yMin(),b.yMin())<min(a.yMax(),b.yMax()))


def inspect(source):
    log=source.with_name("openroad-resizertimingpostgrt.log")
    text=log.read_text()
    marked=Counter(re.findall(r"^\[WARNING EST-0026\] Missing route to pin (\S+) in net (\S+)\.$",
                              text,re.M))
    limit=text.count("[WARNING EST-0026] message limit (1000) reached.")
    if sum(marked.values())+limit!=text.count("[WARNING EST-0026]"):
        raise ValueError("Unknown warning form")

    db=odb.dbDatabase.create()
    odb.read_db(db,str(source))
    block=db.getChip().getBlock()
    groups=defaultdict(set)
    for pin,net in marked:
        groups[net].add(pin)
    missing=[]
    covered=[]
    for name,pins in sorted(groups.items()):
        net=block.findNet(name)
        if not net:
            raise ValueError("Missing net "+name)
        shapes=defaultdict(list)
        for guide in net.getGuides():
            shapes[guide.getLayer().getName()].append(guide.getBox())
        terms={t.getInst().getName()+"/"+t.getMTerm().getName():t for t in net.getITerms()}
        ports={b.getName():b for b in net.getBTerms()}
        for pin in sorted(pins):
            if pin in terms and pin in ports:
                raise ValueError("Ambiguous terminal "+pin)
            if pin in terms:
                geometries=terms[pin].getGeometries()
            elif pin in ports:
                geometries=[(r.getTechLayer(),r) for p in ports[pin].getBPins() for r in p.getBoxes()]
            else:
                raise ValueError("Missing terminal "+pin)
            hits={layer.getName() for layer,rect in geometries
                  if any(overlap(rect,guide) for guide in shapes[layer.getName()])}
            if not hits:
                missing.append([name,pin])
            else:
                covered.append(",".join(sorted(hits)))
    return dict(scope="Guide intersecting a pin shape on its own layer, before detailed routing",
                odb_sha256=digest(source),log_sha256=digest(log),log_capped=bool(limit),
                warnings=sum(marked.values()),pins=len(marked),nets=len(groups),
                positive_area_by_layer=dict(Counter(covered)),without_overlap=missing)


print(json.dumps(inspect(Path(os.environ["ROUTE_ODB"])),indent=2))
