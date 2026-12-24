# SPDX-License-Identifier: Apache-2.0
"""Replay all four combinations including the failed controls, with and without polling."""
from base64 import b64encode
from hashlib import sha256
import json
from os import getenv
from pathlib import Path
from struct import pack
from zlib import compress

import pytest
from mimic.sim import Sim
from signals import install, pins

N = 2500
ALERTS = ((300, 660, 10), (1488, 1996, 5))


def mirror(t):
    return (pins(t-2) >> 1) & 15 if t >= 2 else 0


def observe(fair, layers, poll):
    sim = Sim()
    install(sim.host, fair, layers)
    setup = len(sim.inp)
    status = []
    for t in range(N):
        sim.pads_in = pins(t)
        if poll:
            status.append(sim.host.page_busy())
        else:
            sim.run(1)
    assert len(sim.inp) == setup + N and sim.inp[setup:] == [pins(t) for t in range(N)]
    levels = [v >> 8 for v in sim.out[setup:]]
    # Each worker pulses after the common initial pulse and then once
    # per completed page. SM3 visits a code page and the arm page twice.
    skipped = (300, 795, 1488, 2181) if fair else ()
    expected = [t for t in range(102, N, 99) if t not in skipped]
    assert [(t, v >> 4 & 3) for t, v in enumerate(levels) if v & 48] == (
        [(0, 3)] + [(t, 1 << (k % 2)) for k, t in enumerate(expected)])
    alerts = ALERTS if fair else ()
    for t, v in enumerate(levels):
        normal = mirror(t)
        wanted = normal
        flag = False
        for start, stop, code in alerts:
            if start <= t < stop:
                flag = True
                if layers or t in (start, start+3):
                    wanted = 15 if t < start+3 else code
            if t == stop and not layers:
                wanted = 0
        assert (v >> 6, v & 15) == (int(flag), wanted), (fair, layers, poll, t, v, wanted)
    if poll:
        # The read returns the state *before* the edge. First request
        # at edge 46, last held sample at edge 299, first instruction 300.
        spans = ([(47, 300), (662, 795), (1292, 1488), (1998, 2181)]
                 if fair else [(47, N)])
        assert all(0 <= s < 16 for s in status)
        assert [t for t, s in enumerate(status) if s & 8] == [
            t for a, b in spans for t in range(a, b)]
    return setup, levels, status


@pytest.mark.parametrize("fair", [False, True])
@pytest.mark.parametrize("layers", [False, True])
def test_warning(fair, layers):
    setup, levels, _ = observe(fair, layers, False)
    other, repeated, status = observe(fair, layers, True)
    assert (setup, levels) == (other, repeated)
    path = getenv("D3_ALARM")
    if path:
        # Each row has the input, current output and pre-edge PAGE_LOAD
        # status observed by the second instance. Samples exclude setup.
        raw = b"".join(pack("BBB", pins(t), v, status[t]) for t, v in enumerate(levels))
        data = dict(fair=fair, layers=layers, setup=setup, n=N,
                    sha256=sha256(raw).hexdigest(), tape=b64encode(compress(raw, 9)).decode())
        with (Path(path)/f"{int(fair)}{int(layers)}.json").open("x") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
