# SPDX-License-Identifier: Apache-2.0
"""Check the unused package input by name against the final routed DEF."""
from argparse import ArgumentParser
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from restore import load, require

INPUTS = {"clk", "rst_n", "ena"} | {f"{b}[{i}]" for b in ("ui_in", "uio_in") for i in range(8)}
OUTPUTS = {f"{b}[{i}]" for b in ("uo_out", "uio_oe", "uio_out") for i in range(8)}


def section(data, label):
    head = b"\n"+label+b" "
    tail = b"\nEND "+label+b"\n"
    require(data.count(head)==data.count(tail)==1, "Missing or duplicate "+label.decode())
    start = data.index(head)+len(head)
    stop = data.index(tail, start)
    pieces = data[start:stop].split(b";")
    require(int(pieces[0]) == len(pieces)-2 and not pieces[-1].strip(), "DEF count or terminator")
    return pieces[1:-1]


def check(data, timing):
    digest = sha256(data).hexdigest()
    require(timing["def_sha256"] == digest, "Other placement")
    require(timing["open"]==0 and timing["disconnected"]==1, "Unexpected disconnected pins")
    pins = {}
    for entry in section(data, b"PINS"):
        fields = entry.split(b"+ PORT", 1)[0].decode().split()
        name = fields[1]
        require(name not in pins and fields[:5]==["-", name, "+", "NET", name],
                "Duplicate or renamed terminal")
        pins[name] = fields[fields.index("DIRECTION")+1]
    require(pins == {**dict.fromkeys(INPUTS, "INPUT"), **dict.fromkeys(OUTPUTS, "OUTPUT"),
                     "VPWR":"INOUT", "VGND":"INOUT"}, "Package directions")
    counts = {}
    for entry in section(data, b"NETS"):
        if b"PIN" not in entry:
            continue
        endpoints, _, attributes = entry.partition(b"+")
        pairs = re.findall(rb"\(\s*(\S+)\s+(\S+)\s*\)", endpoints)
        names = [name.decode() for inst, name in pairs if inst==b"PIN"]
        if not names:
            continue
        name, = names
        require(name not in counts and endpoints.split()[:2] == [b"-", name.encode()],
                "Duplicate or miswired package net")
        counts[name] = len(pairs)-1
        if name == "ena":
            require(attributes.split() == [b"USE", b"SIGNAL"], "Unexpected routing on ena")
    require(set(counts)==INPUTS|OUTPUTS, "Missing package net")
    unused = sorted(name for name, cells in counts.items() if not cells)
    require(unused==["ena"], "Unexpected unused package signal")
    return dict(def_sha256=digest, pins=len(pins), connected_signals=len(counts)-1, unused=unused)


def inspect(path, timing):
    data = path.read_bytes()
    return check(gzip.decompress(data) if path.suffix==".gz" else data, timing)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("verified", type=Path)
    p.add_argument("design", type=Path)
    a = p.parse_args()
    doc = load(a.verified)
    row = inspect(a.design, doc["timing"])
    require(doc["verified_sha256"]["def"] == row["def_sha256"], "Different route")
    print(json.dumps(row, indent=2))
