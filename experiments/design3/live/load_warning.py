# SPDX-License-Identifier: Apache-2.0
"""Produce just the alarm upload, checking both modes vary only a single bit."""
import argparse
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from struct import pack
import sys
from zlib import compress

from mimic.store import MimicStore, StoreBus, StoreHost

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"alarm"))
from signals import install  # noqa: E402


class Upload(MimicStore):
    def __init__(self):
        super().__init__()
        self.setup = bytearray()

    def step(self, pads_in=0, bus=None, mid=None):
        value = super().step(pads_in, bus, mid)
        assert not pads_in and mid is None
        flags, addr, data = 0, 0, 0
        if bus:
            addr = bus[1]
            if bus[0] == "w":
                flags, data = 2, bus[2]
            else:
                flags, data = 12, value
        self.setup.extend(pack("<HHBBIHB3x", 0, 0, flags, addr, data, self.pads_out, self.pads_oe))
        return value


def program():
    base = {}
    for fair in range(2):
        for layers in range(2):
            model = Upload()
            install(StoreHost(StoreBus(model, lambda: 0), model.n_sm), fair, layers)
            base[fair,layers] = bytes(model.setup)
    raw = base[0,0]
    assert len(raw) == 408*16
    switches = {}
    for pos, key, addr in [((1,0),"fair",0x6b),((0,1),"layers",0x6a)]:
        offset, = [i for i,(x,y) in enumerate(zip(raw,base[pos],strict=True)) if x != y]
        assert offset % 16 == 6 and raw[offset-2:offset+1] == bytes((2,addr,0))
        assert base[pos][offset] == 1
        switches[key] = offset
    both = bytearray(raw)
    for off in switches.values():
        both[off] = 1
    assert both == base[1,1]
    return dict(size=len(raw),sha256=sha256(raw).hexdigest(),**switches,
                setup=b64encode(compress(raw,9)).decode("ascii"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    with args.output.open("x") as f:
        print(json.dumps(program(), indent=2), file=f)
