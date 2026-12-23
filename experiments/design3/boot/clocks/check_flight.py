# SPDX-License-Identifier: Apache-2.0
"""A small receiver that samples an explicit list of delayed level changes."""
import pytest

from check_grid import fixture
from margin import evaluate, spans
from timing import Side, U, wire


@pytest.mark.parametrize("offset,phase", [
    (0, 0), (0, U), (0, 480000), (0, 480001),
    (93, 514937), (-77, 1449331), (2500, 1980000),
])
@pytest.mark.parametrize("delay", [1, 480000, U, 2*U, 2880000])
def test_flight(offset, phase, delay):
    original, groups, events = fixture(offset, phase)
    other = []
    for i in range(original.n*2):
        sample_time = phase+i*original.half
        level = 8
        for time, value in events:
            if time+delay < sample_time:
                level = value
        other.append(level)
    raw = b"".join(bytes((1, 0, 0, 0, a, b)) for a,b in zip(other[::2], other[1::2], strict=True))
    target = Side("device", original.half, phase, raw)
    seen = wire(groups, target, flight=delay)
    assert seen["transitions"] == 3
    for k, (edge, values) in enumerate((("falling", original.mid), ("rising", original.rd))):
        count = sum(x != y for x, y in zip(other[k::2], values, strict=True))
        assert seen["shifted"][edge] == count
    changes = list(spans(groups, target, None, delay))
    assert [t for t, _, _ in changes] == [(2*i-1)*U+delay for i in (6, 10, 14)]
    for rising in (True, False):
        margin = evaluate(changes, target, rising)
        samples = [phase+i*target.half for i in range(int(rising), target.n*2, 1+int(rising))]
        assert margin["delay_ticks"] == min(t-s for t in samples for s, _, _ in changes if t>s)
    if sum(seen["shifted"].values()):
        with pytest.raises(ValueError, match="input mismatch"):
            wire(groups, target)
    with pytest.raises(ValueError, match="input mismatch"):
        wire(groups, target, tuple(groups[0][:2]), delay)


def test_arrival_during_local_drive():
    device, groups, _ = fixture(0, 0)
    # The host releases at 31 U. The peripheral asserts exactly then,
    # so one tick of flight produces real overlap at its pins.
    device.oe = bytes(16)+bytes([12])*4+bytes(4)
    device.line = bytes([2])*24
    all_groups = groups + device.groups()
    wire(all_groups, device)
    with pytest.raises(ValueError, match="local transmission"):
        wire(all_groups, device, flight=1)
