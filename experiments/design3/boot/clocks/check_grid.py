# SPDX-License-Identifier: Apache-2.0
"""Small independent edge-by-edge oracle for the integer interval reader."""
import pytest

from margin import evaluate, spans
from review import original_inputs
from timing import Side, U, bus_times, wire


def fixture(offset, phase):
    # A 12-clock transfer with four-clock symbols and idle at both ends.
    levels = [8]*6+[4]*4+[0]*4+[8]*10
    raw = b"".join(bytes([1, 0, val, 12 if 4<=i<16 else 0, val, val]) for i, val in enumerate(levels))
    host = Side("host", U, 0, raw)
    groups = host.groups()
    p = U+offset
    # Enumerate edges rather than converting an interval's two endpoints.
    steps = [((2*i-1)*U, lev) for i, lev in enumerate(levels)]
    samples = []
    for i in range(2*len(levels)):
        t = phase+i*p
        samples.append([v for time, v in steps if time<t][-1])
    other = b"".join(bytes([1, 0, 0, 0, a, b]) for a,b in zip(samples[::2],samples[1::2],strict=True))
    return Side("device", p, phase, other), groups, steps


@pytest.mark.parametrize("offset", [-2000, -77, 0, 93, 2500])
@pytest.mark.parametrize("phase", [0, 1, 514937, 999999, 1000000, 1000001, 1449331, 1980000])
def test_transition(offset, phase):
    target, groups, steps = fixture(offset, phase)
    record = wire(groups, target)
    changes = list(spans(groups, target, None))
    assert record["transitions"] == len(changes) == 3
    for rising in (False, True):
        data = evaluate(changes, target, rising)
        samples = [phase+i*target.half for i in range(int(rising), target.n*2, 1+int(rising))]
        nearest = min(t-s for t in samples for s, _, _ in changes if s<t)
        assert nearest == data["delay_ticks"]

    # Reconstruct the falling edge incorrectly, and then the rising edge.
    for column, error in (("mid", "Falling"), ("rd", "Rising")):
        clean = getattr(target, column)
        setattr(target, column, clean[:8]+bytes([clean[8]^12])+clean[9:])
        with pytest.raises(ValueError, match=error):
            wire(groups, target)
        setattr(target, column, clean)
    with pytest.raises(ValueError, match="input mismatch"):
        wire(groups, target, tuple(groups[0][:2]))
    with pytest.raises(ValueError, match="Overlapping"):
        list(spans(groups+groups, target, None))


@pytest.mark.parametrize("offset,phase,first", [
    (0, 0, 12), (0, U, 12), (0, U+1, 11),
    (93, 514937, 12), (-77, 1449331, 11),
])
def test_first_select(offset, phase, first):
    def side(name, period, origin, start, count):
        ui = bytearray([1])*start
        rows = []
        for i in range(count):
            value, ticks = ("800f0f0000", 6) if i else ("0c00000000", 8)
            rows.append([len(ui), name[0], ticks, value, "0000000000"])
            for bit in f"{int(value, 16):040b}":
                for clock in (0, 2):
                    ui.extend([clock+int(bit)*4]*(ticks//2))
            ui.extend([1]*(ticks*2))
        raw = bytearray(len(ui)*6)
        raw[0::6] = ui
        return Side(name, period, origin, bytes(raw)), rows

    host, hh = side("host", U, 0, 500, 148)
    for shift in (-1, 0, 1):
        device, dd = side("device", U+offset, phase, first+shift, 1)
        if not shift:
            assert bus_times(host, device, dd+hh) == (hh, dd)
            continue
        error = "Bad CSn" if shift < 0 else "First peripheral select"
        with pytest.raises(ValueError, match=error):
            bus_times(host, device, dd+hh)


def test_original_inputs():
    example = dict(phase=0, period_ppm=0, missing=[1, 2],
                   send=[{"report": x} for x in ("ecfe96a539a46629", "ec2375e6a0662f49")])
    assert original_inputs(example)
    for change in (dict(phase=1), dict(period_ppm=-1), dict(missing=None),
                   dict(send=example["send"][::-1])):
        assert not original_inputs(example | change)
