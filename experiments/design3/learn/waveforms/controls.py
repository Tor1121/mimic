# SPDX-License-Identifier: Apache-2.0
"""Damage intact recordings. Refresh digests to exercise the data checks themselves."""
from argparse import ArgumentParser
import json
from pathlib import Path

from observe import digest, expect, inspect, inspect_all


def damage(folder):
    inspect_all(folder)
    original = (folder/"w5-d3.bin").read_bytes()
    info = json.loads((folder/"w5-d3.json").read_bytes())
    first, stop = info["setup"], info["stop"]
    changed = []
    outcomes = {}
    def check(tag, row, byte, mask, reason):
        data = bytearray(original)
        data[row*16+byte] ^= mask
        changed.append((tag,bytes(data),{},reason))
    check("worker",first+102,11,4,"service clock 102")
    check("training",first+53,1,8,"service clock")
    check("select",first+1736,1,16,"unstable query")
    check("quiet",first+10,4,2,"non-silent host")
    check("turn",0,6,1,"arbitration setup")
    check("extra write",stop+79,4,2,"wrong readback")
    check("readback",stop+413,6,1,"wrong readback")
    check("high bit",stop+413,9,128,"wrong readback")
    check("enable",first+1000,12,4,"unexpected output enable")
    check("cable",first+1764,0,1,"missing loopback")
    check("clock",first+54,11,2,"service clock 54")
    check("padding",first,15,1,"reserved bits")
    changed.append(("short",original[:-16],{"clocks":info["clocks"]-1},"run boundary"))
    changed.append(("bad width",original,{"width":4},"recorder or enable"))
    changed.append(("slow/fast",original,{"divider":1},"service clock"))
    changed.append(("stale table",original,{"memory":[0]*480},"generated instructions"))
    changed.append(("order",original,{"order":info["order"][::-1]},"query identity"))
    for tag,data,fields,reason in changed:
        try:
            inspect(data,dict(info,sha256=digest(data),**fields))
        except ValueError as e:
            expect(reason in str(e), f"{tag} expected {reason} saw {e}")
            outcomes[tag]=str(e)
        else:
            raise ValueError("accepted "+tag)
    return outcomes


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    args=p.parse_args()
    print(json.dumps(damage(args.root),indent=2))
