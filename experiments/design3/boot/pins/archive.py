# SPDX-License-Identifier: Apache-2.0
"""Save a lossless recording only after its independent readers agree."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from shutil import copyfile

from read_pair import HERE, open_capture, require, review
from service import audit as read_service
from read_bridge import read as read_bridge


def capture(folder):
    raw, commands, run = open_capture(folder)
    require(run["source"] == sha256((HERE/"package.cpp").read_bytes()).hexdigest(),
            "Different simulator source")
    result = {}
    if "lost_ack" in run:
        result["receipt.json"] = read_bridge(folder)
    else:
        result["receipt.json"] = review(raw, commands, run)
        result["service.json"] = read_service(raw, commands, run)
    return result


def check(folder, out=None):
    records = capture(folder)
    run = json.loads((folder/"run.json").read_bytes())
    if out:
        files = ["pins.gz", "run.json"] + (["inputs.gz"] if "lost_ack" in run else [])
        access = (folder/"access.json").read_bytes()
        out.mkdir()
        for name in files:
            copyfile(folder/name, out/name)
        (out/"access.json.gz").write_bytes(compress(access, compresslevel=6, mtime=0))
        for name, data in records.items():
            (out/name).write_text(json.dumps(data, indent=2)+"\n")
        require(open_capture(folder) == open_capture(out), "Changed recording")
        folder = out
    for name, data in records.items():
        require(json.loads((folder/name).read_bytes()) == data, "Mismatched " + name)
    print(folder.name, run["clocks"], "clocks", run["accesses"], "commands",
          records["receipt.json"]["packets"], "USB packets", run["pins"])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--save", type=Path, help="New evidence folder for a live run")
    a = p.parse_args()
    check(a.folder, a.save)
