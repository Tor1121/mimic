# SPDX-License-Identifier: Apache-2.0
"""Publish only the serial stimulus, clock plan, jitter and pre-input digests."""
from argparse import ArgumentParser
from base64 import b64encode
from gzip import compress, decompress
from hashlib import sha256
import json
from pathlib import Path
from random import Random
import struct

HERE = Path(__file__).resolve().parent
SAVED = HERE.parent/"clocks/evidence"
U = 1_000_000


def digest(data):
    return sha256(data).hexdigest()


def blob(data):
    return b64encode(compress(data, compresslevel=9, mtime=0)).decode("ascii")


def jitter(seed):
    """One draw for each level change. Even 576 bits of all ones fit."""
    rng = Random(seed)
    return b64encode(b"".join(struct.pack("<d",rng.uniform(-5,5)) for _ in range(1152))).decode("ascii")


def plan(name):
    result = {"prefix":{}}
    keys = ("host_idle","switch","phase","offset","accesses","armed","host_cycles","device_cycles","slots")
    for delay, suffix in ((0,""), (5000,"-5ns")):
        folder = SAVED/(name+suffix)
        run = json.loads((folder/"run.json").read_bytes())
        if run.get("delay_ps",0)!=delay:
            raise ValueError("Wrong delay")
        period = U+run["offset"]
        time = run["phase"] + (2*run["armed"]-1)*period
        host = 1+(time-U)//(2*U)
        config = {k:run[k] for k in keys}
        config["host_cut"] = host
        result["prefix"][delay] = {}
        for side, length in (("host",host), ("device",run["armed"])):
            raw = decompress((folder/(side+".gz")).read_bytes())
            if digest(raw)!=run[side] or len(raw)!=run[side+"_cycles"]*6:
                raise ValueError("Corrupt capture")
            ui = raw[0::6]
            if set(ui)!={0,1,2,4,6} or set(ui[length:])!={1} or any(v&64 for v in raw[5:6*length:6]):
                raise ValueError("SPI still active or early receiver activity")
            config[side] = blob(ui[:length])
            result["prefix"][delay][side] = digest(raw[:length*6])
        if delay and config!=result["config"]:
            raise ValueError("Cable changed the drive plan")
        result["config"] = config
    return result


def stimulus():
    return dict(jitter=[jitter(819+i) for i in range(3)],slower=plan("slower"),faster=plan("faster"))


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with a.out.open("x") as stream:
        print(json.dumps(stimulus(), separators=(",",":")),file=stream)
