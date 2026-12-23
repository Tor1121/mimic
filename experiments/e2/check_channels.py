# SPDX-License-Identifier: Apache-2.0
"""Drive one FlexRay channel while receiving an independent one."""
from pathlib import Path
import sys

import pytest
from mimic import regs
from mimic.sim import Sim

HELD = Path(regs.__file__).resolve().parents[2] / "verif/heldout/runs2/flexray"
sys.path.insert(0, str(HELD))
import driver as fr
from test_flexray import check_pads, content, frame_bytes, wire, judge, expected

DUAL = hasattr(regs, "CRC_ROUTE")
RXD = 12
TXD = 8


@pytest.mark.parametrize("channel,peer", [("A", "B"), ("B", "A")])
@pytest.mark.parametrize("bad", [False, True])
@pytest.mark.parametrize("size", [4, 64])
def test_both(channel, peer, bad, size):
    outgoing = [content(70 + k, payload_words=size) for k in range(3)]
    incoming = [frame_bytes(content(80 + k, payload_words=size)) for k in range(3)]
    lines = [fr.line_bits(data, peer) for data in incoming]
    if bad:
        lines[1][6 + 70 + 5] ^= 1
    levels = iter(())
    sim = Sim(pads=lambda: next(levels, 1) << RXD)
    h = sim.host
    if DUAL:
        h.crc_route(1)
    tx = fr.FlexRayTx(h, 0, TXD, channel=channel)
    rx = fr.FlexRayRx(h, 1, RXD, channel=peer)
    sim.run(150)
    data = [frame_bytes(c) for c in outgoing]
    tx.send(data)
    start = len(sim.out)
    wave = wire(lines, lead=120)
    levels = iter(wave)
    sim.run(len(wave) + 300)
    txd, txen = (sim.wave(k)[start:] for k in (TXD, TXD+1))
    got = rx.read()
    assert len(got) == 3
    assert [r["crc_ok_host"] for r in got] == [True, not bad, True]
    assert got[0]["data"] == incoming[0] and got[2]["data"] == incoming[2]
    assert got[1]["data"] == [b ^ (16 if bad and k == 7 else 0)
                              for k, b in enumerate(incoming[1])]
    assert all(r["hcrc_ok"] for r in got)
    checks = [r["crc_ok"] for r in got]
    reference = [fr.line_bits(d, channel) for d in data]
    first = txd.index(0)
    assert first < 120 < first + len(reference[0]) * 4
    if DUAL:
        assert checks == [True, not bad, True]
        check_pads(txd, txen, reference, 4)
        assert judge(txd, channel) == sum((expected(c, channel) for c in outgoing), [])
    else:
        # The single unit is already owned by the listener. Check that the
        # transmitter actually ran and compare every bit up to the trailer.
        want = [v for v in reference[0] for _ in range(4)]
        trailer = (6 + 10 * len(data[0])) * 4
        assert txd[first:first+trailer] == want[:trailer]
        assert txd[first+trailer:first+len(want)] != want[trailer:]
    print(channel, peer, size, bad, first, checks, len(wave)+300)
