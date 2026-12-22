# SPDX-License-Identifier: Apache-2.0
"""Pack a local build of replay_top with the precise staged RTL identity."""
from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from zlib import compress

HERE = Path(__file__).resolve().parent


def source(chip):
    names = json.loads((HERE.parent/"identity.json").read_bytes())["variants"]
    staged = subprocess.check_output(["git","write-tree"],cwd=chip,text=True).strip()
    subprocess.run(["git","diff","--exit-code","--","src","verif/replay"],cwd=chip,check=True)
    variant, = [key for key in ("c2","d2","e1") if names[key]["tree"] == staged]
    return variant.upper(), names[variant]["src"]


def package(chip,web):
    name,identity=source(chip)
    raw=web.read_bytes()
    if raw[:8] != bytes.fromhex("0061736d01000000"):
        raise ValueError("Expected WebAssembly")
    return dict(variant=name,source=identity,core=sha256((HERE/"words.py").read_bytes()).hexdigest(),
                sha256=sha256(raw).hexdigest(),model=b64encode(compress(raw,9)).decode("ascii"))


if __name__ == "__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("chip",type=Path)
    p.add_argument("wasm",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    payload=package(a.chip,a.wasm)
    with a.output.open("x") as out:
        print(json.dumps(payload,indent=2),file=out)
    print(payload["variant"],payload["sha256"],len(payload["model"]),"base64 bytes")
