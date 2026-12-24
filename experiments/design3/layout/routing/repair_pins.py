# SPDX-License-Identifier: Apache-2.0
"""Use the frozen repair planner's pin reader and map each STA hit to OpenDB."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from clock_loads import SCRIPT,check_logs
from dev4 import digest,require


MODULES={"verif/layout/electrical.py":"468d6d7431dbe4a91b957468a954d5e6e649e981e1e56e4565e8663b846ae7b9",
         "verif/layout/repair.py":"0fc80dfc5852cb564d6b6bb22860a15cb00e45d5ce1d3f0fc1a12947882ccc84",
         "src/mimic_repair.tcl":SCRIPT}


def recover(chip,nl,record):
    for key,value in MODULES.items():
        require(digest(chip/key)==value,"Unexpected planner "+key)
    sys.path.insert(0,str(chip.resolve()))
    from verif.layout import electrical,repair
    require(all(Path(m.__file__).resolve()==(chip/"verif/layout"/(m.__name__.split(".")[-1]+".py")).resolve()
                for m in (electrical,repair)),"Wrong planner import")
    require(check_logs(record["db"],record["fanout"])==record["counts"],"Different clock counts")
    raw=nl.read_bytes()
    if nl.suffix==".gz":
        raw=gzip.decompress(raw)
    require(sha256(raw).hexdigest()==record["source"]["nl"],"Different netlist")
    drivers,diodes=electrical.connections(raw.decode())
    clocks={a[1]:(a[-1],int(a[2]),int(a[3])) for a in
            (row.split() for row in record["db"].splitlines()) if a[0]=="Clock" and a[5]=="1"}
    result={}
    for kind,pin,limit,actual in electrical.failures(record["fanout"]):
        require(kind=="fanout" and actual>limit,"Expected a fanout violation")
        net=drivers[pin.removeprefix("\\")]
        require(clocks[net]==(pin,actual,diodes[net]),"Pin, load count or diode mismatch")
        require(net not in result,"Duplicate driver")
        result[net]=[pin,limit,actual,diodes[net]]
    # In this fanout-only query every entry has the first priority.
    # Do not feed this diagnostic subset to the actual split step.
    proposed=repair.settings(sorted(result))["MIMIC_REPAIR_NETS"]
    require(len(proposed)==record["counts"]["violations"],"Wrong count")
    return {n:result[n] for n in proposed}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("netlist",type=Path)
    p.add_argument("record",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    record=json.loads(gzip.decompress(args.record.read_bytes()))
    rows=recover(args.chip,args.netlist,record)
    result=dict(source=record["source"],planner=MODULES,proposed=rows)
    with args.output.open("xb") as out:
        out.write(gzip.compress(json.dumps(result).encode(),mtime=0))
    print(len(rows),"clocks in fanout repairs",list(rows.items())[:1])
