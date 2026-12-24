# SPDX-License-Identifier: Apache-2.0
"""Reference pin captures for new arrival times, with both policies during polling."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from struct import pack
import sys

from mimic.sim import Sim

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"alarm"))
from signals import install  # noqa: E402


def sample(rise, fair, layers):
    m = Sim()
    install(m.host, fair, layers)
    assert len(m.inp) == 408 and 10 <= rise <= 300
    raw = bytearray()
    short = bytearray()
    for t in range(2500):
        m.pads_in = ((1 + t*5 % 14) << 1) | int(rise <= t < 657 or 1287 <= t < 1993) | (int(t >= 1200) << 5)
        active = m.host.page_busy()
        raw.extend(pack("<HHBBIHB3x", m.pads_in, 0, 12, 29, active, m.out[-1], m.oe[-1]))
        short.extend((m.pads_in, m.out[-1] >> 8, active))
    pending, high = short[2::3], short[1::3]
    assert not any(x & 8 for x in pending[:rise+5]) and pending[rise+5] & 8
    if fair:
        on = next(i for i, p in enumerate(high) if p & 64)
        assert pending[on-1] & 8 and not pending[on] & 8
        assert 99 <= on-1-(rise+4) <= 397
        assert high[660] & 15 == int(layers)
    else:
        assert all(p & 8 for p in pending[rise+5:])
        assert not any(p & 64 for p in high)
        on = None
    return {"request":rise+4,"release":on-1 if on else None,
            "pins":sha256(short).hexdigest(),"service":sha256(raw).hexdigest()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    args = p.parse_args()
    result = {}
    for rise in (10,42,196,197,300):
        result[str(rise)] = {str(f)+str(l):sample(rise,bool(f),bool(l)) for f in range(2) for l in range(2)}
        print(rise,result[str(rise)]["11"],flush=True)
    with args.output.open("x") as f:
        print(json.dumps(result,indent=2),file=f)
