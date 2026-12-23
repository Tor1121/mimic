# SPDX-License-Identifier: Apache-2.0
"""Run two E1 RTL cores from initial connection to an interrupt poll."""
from argparse import ArgumentParser
from gzip import compress
from hashlib import sha256
import json
from pathlib import Path
from subprocess import Popen, PIPE

from commands import START, END, inputs, prepare, require

CASES = {
    "ones": ("ok", 0, "ffffffffffffffff"),
    "zero": ("ok", 0, "0000000000000000"),
    "mixed": ("ok", 0, "0001027effffffaa"),
    "valid": ("ok", 19001, "7fc3ff018000a601"),
    "bad": ("crc", 19001, "7fc3ff018000a601"),
    "empty": ("empty", 0, "0000000000000000"),
    "missed": ("ok", 46000, "7fc3ff018000a601"),
}


def run(wire, folder, cases=None):
    if not folder.exists():
        folder.mkdir()
        meta = prepare(folder)
    else:
        data, prefixes = inputs()
        require((folder/"commands.bin").read_bytes() == data, "Changed register program")
        meta = dict(commands=sha256(data).hexdigest(), bytes=len(data), expected_start=prefixes)
    require(not any(folder.glob("start.*")) and not any(folder.glob("finish.*")),
            "Use a new work directory")
    meta["binary"] = sha256(wire.read_bytes()).hexdigest()
    print("Starting both circuits at 48 MHz.", flush=True)
    with Popen([wire], cwd=folder, stdin=PIPE, stdout=PIPE, text=True) as child:
        require(child.stdout.readline().strip() == f"ready {START}", "No configuration")
        for who, expected in meta["expected_start"].items():
            raw = (folder/f"start.{who}").read_bytes()
            require(sha256(raw).hexdigest() == expected, f"Changed {who} startup")
        print(f"Configured. Both circuits agree through clock {START - 1}.", flush=True)
        if cases is None:
            value = input("Enter the eight report bytes in hex: ")
            data = bytes.fromhex(value)
            require(len(data) == 8, "Need exactly eight bytes")
            cases = {"fresh": ("ok", 0, data.hex())}
        for label, (mode, delay, payload) in cases.items():
            child.stdin.write(f"{mode} {delay} {payload}\n")
            child.stdin.flush()
            require(child.stdout.readline().strip() == "done", "No completion")
            for who in ("host", "device"):
                raw = (folder/f"finish.{who}").read_bytes()
                require(len(raw) == 16*(END-START), "Wrong sample count")
                with (folder/f"{label}.{who}.gz").open("xb") as stream:
                    stream.write(compress(raw, compresslevel=3, mtime=0))
            print(f"Captured {label} at {START + delay}.", flush=True)
        child.stdin.close()
        require(child.wait() == 0, "Simulation failed")
    meta["cases"] = cases
    with (folder/"run.json").open("x") as f:
        print(json.dumps(meta, indent=2), file=f)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("wire", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--suite", action="store_true", help="Test seven trials at the same release")
    a = p.parse_args()
    run(a.wire.resolve(), a.out.resolve(), CASES if a.suite else None)
