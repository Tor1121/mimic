# SPDX-License-Identifier: Apache-2.0
"""Run under dev4's openroad -python. This script only reads the database."""
import hashlib
import json
import os
from pathlib import Path

import odb


def box(r):
    return [r.xMin(),r.yMin(),r.xMax(),r.yMax()]


def snapshot(path):
    with path.open("rb") as source:
        sha = hashlib.file_digest(source,"sha256").hexdigest()
    db = odb.dbDatabase.create()
    odb.read_db(db,str(path))
    block = db.getChip().getBlock()
    ram, = [i for i in block.getInsts() if i.getMaster().getName()=="RM_IHPSG13_1P_1024x16_c2_bm_bist"]
    layer=db.getTech().findRoutingLayer(3)
    if layer.getName()!="Metal3" or layer.getDirection()!="HORIZONTAL":
        raise ValueError("Expected horizontal Metal3")
    grid=block.getGCellGrid()
    xs,ys=grid.getGridX(),grid.getGridY()
    die=box(block.getDieArea())
    def sample(read):
        matrix=[]
        for y in range(len(ys)):
            row=[]
            for x in range(len(xs)):
                n=read(layer,x,y)
                if n!=int(n) or not 0<=n<=255:
                    raise ValueError("Invalid track count")
                row.append(int(n))
            matrix.append(row)
        return matrix
    return dict(odb=sha,dbu=block.getDbUnitsPerMicron(),die=die,sram=box(ram.getBBox()),
                x=xs+[die[2]],y=ys+[die[3]],capacity=sample(grid.getCapacity),usage=sample(grid.getUsage))


with Path(os.environ["ROUTE_TILES"]).open("x") as destination:
    print(json.dumps(snapshot(Path(os.environ["ROUTE_ODB"])),separators=(",",":")),file=destination)
