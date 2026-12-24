# SPDX-License-Identifier: Apache-2.0
"""The live recorder starts with three constant program loads, no input traces."""
from argparse import ArgumentParser
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
import sys
import zlib

from mimic.store import StoreBus, StoreHost

from capture import arm
import quad
from pair import clear_at_power_on, prepare
from replay import run, STEP

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"boot"))
from tape import Tape


def upload(fn, idle, simulations):
    chip = Tape()
    host = StoreHost(StoreBus(chip, lambda: idle))
    if fn is prepare:
        clear_at_power_on(host)
    fn(host)
    raw = bytes(chip.raw)
    rows = list(STEP.iter_unpack(raw))
    assert {r[0] for r in rows} == {idle} and rows[-1][2:4] == (2,0)
    assert all(r[2] in (0,2,12) for r in rows)
    for binary in simulations:
        run(binary, raw)
    return dict(clocks=len(rows), sha256=sha256(raw).hexdigest(),
                data=b64encode(zlib.compress(raw,9)).decode())


if __name__ == "__main__":
    if not __debug__:
        sys.exit("Assertions required")
    p = ArgumentParser(description=__doc__)
    p.add_argument("replay", nargs="+", type=Path)
    args = p.parse_args()
    programs = {"sender":(prepare,8), "three":(arm,2), "four":(quad.arm,2)}
    result = {name:upload(fn,idle,args.replay) for name,(fn,idle) in programs.items()}
    print(json.dumps(result,indent=2))
