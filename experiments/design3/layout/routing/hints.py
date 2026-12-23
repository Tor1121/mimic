# SPDX-License-Identifier: Apache-2.0
"""Check all 31,552 movable positions against the actual dev4 placement input."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from . import partition


def reconstruct(folder,before,cell_lef):
    cells,edges=partition.graph(before,cell_lef)
    data=partition.hypergraph(cells,edges).encode()
    answer=gzip.decompress((folder/"e1-49-bands.part.gz").read_bytes())
    info,hints=partition.start(cells,edges,answer.decode(),rebalance=True)
    info.update(input=sha256(data).hexdigest(),answer=sha256(answer).hexdigest(),
                seed=sha256(hints.encode()).hexdigest())
    if info!=json.loads((folder/"e1-49-bands.json").read_bytes()):
        raise ValueError("Different cells, nets or seed positions")
    return hints


def verify(before,after,hints):
    """Reverse only the extra coordinates. Everything else must match byte for byte."""
    data=after.read_bytes()
    before_cells,rest=data.split(b"\nCOMPONENTS ")
    cells,after_cells=rest.split(b"END COMPONENTS")
    pattern=rb"^    - (\S+) (\S+) \+ PLACED \( (\d+) (\d+) \) N ;$"
    placed=re.findall(pattern,cells,re.M)
    if len(placed)!=31552 or [b" ".join((i,x,y)) for i,_,x,y in placed]!=hints.encode().splitlines():
        raise ValueError("Placement did not preserve every hint")
    stripped=re.sub(pattern,rb"    - \1 \2 ;",cells,flags=re.M)
    original=before.read_bytes()
    if before_cells+b"\nCOMPONENTS "+stripped+b"END COMPONENTS"+after_cells!=original:
        raise ValueError("Placement changed something besides coordinates")
    result=dict(cells=len(placed),before=sha256(original).hexdigest(),after=sha256(data).hexdigest(),
                seed=sha256(hints.encode()).hexdigest())
    if result["before"]!=partition.BEFORE:
        raise ValueError("Wrong starting DEF")
    return result
