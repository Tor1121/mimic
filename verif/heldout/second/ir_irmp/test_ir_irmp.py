"""Run from sw with the pinned sigrok decoder and libirmp on the search paths."""

import os
import random
import re
import runpy
import sys
from itertools import groupby
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

HERE = Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(HERE), str(SW), str(SW / "tests")]

from mimic.asm import assemble
from mimic.sim import Sim
from sigrok import decode

ir = SimpleNamespace(**runpy.run_path(str(HERE / "driver.py")))
SOURCE = (HERE / "ir_irmp.pio").read_text()
PIN = 2
HZ = 200_000
WIDTHS = {
    "A1TVBOX": (8, 8),
    "APPLE": (0, 8),
    "ACP24": (0, 4),
    "B&O": (0, 16),
    "BOSE": (0, 8),
    "DENON": (5, 8),
    "FAN": (0, 11),
    "FDC": (8, 8),
    "GRUNDIG": (0, 9),
    "NOKIA": (8, 8),
    "IR60": (0, 7),
    "KATHREIN": (4, 7),
    "LGAIR": (0, 4),
    "NEC16": (8, 8),
    "MERLIN": (8, 10),
    "NETBOX": (3, 13),
    "Nikon": (0, 2),
    "NUBERT": (0, 10),
    "PANASONIC": (16, 16),
    "PENTAX": (0, 6),
    "RC6A": (14, 16),
    "RCCAR": (0, 13),
    "RCII": (0, 9),
    "RECS80": (3, 6),
    "RECS80EXT": (4, 6),
    "RCMM": (16, 15),
    "ROOMBA": (0, 7),
    "S100": (5, 7),
    "SAMSUNG": (16, 8),
    "RUWIDO": (9, 7),
    "SIEMENS": (11, 10),
    "TELEFUNKEN": (0, 15),
    "THOMSON": (4, 7),
}


def contents(code):
    rng = random.Random("20261215 " + code)
    customer = rng.getrandbits(14) if code == "RC6A" else None
    pairs = []
    while len(pairs) < 3:
        a, c = (rng.getrandbits(n) for n in WIDTHS[code])
        if code == "RC6A":
            a, c = customer, c & 0x7FFF
        if code == "APPLE":
            a = 0x20
        if code in ("ACP24", "LGAIR") and c < 3:
            continue
        if code == "LGAIR":
            a, c = 0x88, 0x804 | (c << 4)
        if code == "IR60":
            c |= 1  # bounded claim, see test_ir60_even
        if code == "DENON":
            c <<= 2
        if (a, c) not in pairs:
            pairs.append((a, c))
    return pairs


def runs(wave):
    return [(v, len(list(g)) * 5) for v, g in groupby(wave)][1:-1]


def check_times(symbols, wave):
    expected = []
    for level, first, second in symbols:
        for v, us in ((level, first), (1 - level, second)):
            if not us or (not expected and v):
                continue
            if expected and expected[-1][0] == v:
                expected[-1][1] += us
            else:
                expected.append([v, us])
    if expected[-1][0]:
        expected.pop()
    actual = runs(wave)
    assert len(actual) == len(expected)
    for (v, t), (w, u) in zip(actual, expected):
        assert v == w and abs(t - u) <= 5, (v, t, w, u)


def check_retries(code, wave):
    """Independent pad limits for the five retries, in microseconds."""
    if code not in {"PENTAX", "FAN", "ROOMBA", "SIEMENS", "RUWIDO"}:
        return
    spans = runs(wave)
    bursts = [t for v, t in spans if not v]
    pauses = [t for v, t in spans if v]
    if code == "PENTAX":
        assert bursts == ([2200] + [1000] * 7) * 3
        assert pauses.count(27100) == 3
        assert set(pauses) == {27100, 1000, 3000, 40000}
    elif code == "FAN":
        assert len(bursts) == 3 * 12 and set(bursts) == {380, 1280}
        assert all(
            x + y == 1660 + (40000 if i % 12 == 11 else 0)
            for i, (x, y) in enumerate(zip(bursts, pauses))
        )
    elif code == "ROOMBA":
        assert len(bursts) == 3 * 4 * 8 and set(bursts) == {930, 2790}
        for i, (x, y) in enumerate(zip(bursts, pauses), 1):
            gap = 40000 if i % 32 == 0 else 18000 if i % 8 == 0 else 0
            assert x + y == 3720 + gap
    else:
        assert set(bursts) == {275, 550}
        assert all(t in (275, 550, 40000, 40275) for t in pauses)


def judge(code, pairs, source=SOURCE, packet=ir.packet):
    symbols = []
    for a, c in pairs:
        symbols += packet(code, a, c) + [ir.dark(40000)]
    sim = Sim()
    sim.pads_in = 1 << PIN
    ir.send(sim.host, assemble(source)["ir_symbol"], PIN, HZ, symbols)
    sim.run(sum(round(x / 5) + round(y / 5) for _, x, y in symbols) + 500)
    wave = sim.line(PIN)
    if source == SOURCE:
        check_times(symbols, wave)
        if packet is ir.packet:
            check_retries(code, wave)
    return decode(wave, HZ, "ir_irmp:ir=0", channels=1, idle=1, lead=50)


# Decoder presentation only. These assignments never enter the sender.
NAMES = {"B&O": "BANG OLU", "Nikon": "NIKON", "RCMM": "RCMM32"}
READ = {
    "A1TVBOX",
    "B&O",
    "BOSE",
    "FDC",
    "GRUNDIG",
    "NOKIA",
    "IR60",
    "LGAIR",
    "NEC16",
    "Nikon",
    "NUBERT",
    "RC6A",
    "RCCAR",
    "RECS80",
    "RCMM",
    "SAMSUNG",
    "TELEFUNKEN",
    "THOMSON",
}


def expected(code, a, c):
    if code == "FDC":
        a, c = a & 63, c | ((a >> 6) << 8)
    elif code == "RCCAR":
        a, c = (c >> 2) & 3, ((c >> 4) & 255) | ((c & 3) << 8) | ((c >> 12) << 10)
    elif code == "RCMM":
        a, c = int(f"{a:016b}"[::-1], 2), int(f"{c:015b}"[::-1], 2)
    return NAMES.get(code, code), a, c


def unpack(lines):
    result = []
    for line in lines:
        m = re.fullmatch(
            r"Protocol: (.+) \(\d+\), Address 0x([0-9a-f]+), Command: 0x([0-9a-f]+), Flags: (.+)", line
        )
        assert m, line
        result.append((m[1], int(m[2], 16), int(m[3], 16)))
    return result


@pytest.mark.parametrize("code", WIDTHS)
def test_code(code):
    pairs = contents(code)
    raw = judge(code, pairs)
    print(code, pairs, raw)
    got = unpack(raw)
    want = [expected(code, a, c) for a, c in pairs]
    if code not in READ:
        # Record cross-identifications too. A silent decoder alone cannot
        # pass the positive controls in this suite.
        observed = {
            "APPLE": [("ONKYO", a, (c << 8) | 0xE0) for a, c in pairs],
            "ACP24": [("SPEAKER", 0, 0)] * 3,
            "FAN": [("NUBERT", 0, 0x1B6)],
            "RCII": [("GRUNDIG", 0, 0x53)],
            "S100": [("RC5", 3, 22), ("RC5", 2, 6)],
        }
        assert got == observed.get(code, []), raw
        return
    assert got == want and len(set(got)) == 3
    assert all(line.endswith("Flags: -") for line in raw)
    assert SOURCE.count("jmp y-- first") == 1
    wrong = judge(code, pairs, SOURCE.replace("jmp y-- first", "nop"))
    print("short first phase", code, wrong)
    assert not set(unpack(wrong)).intersection(want)


def test_rc6a_other_toggle():
    def zero(code, a, c):
        return ir.packet(code, a, c, rc6a_toggle=0)

    assert judge("RC6A", contents("RC6A"), packet=zero) == []


@pytest.mark.parametrize("code", ["FAN", "PENTAX", "ROOMBA"])
def test_alternate_reading(code):
    def alternate(k, a, c):
        symbols = ir.packet(k, a, c)
        if k == "FAN":
            return symbols + [ir.dark(6600)] + symbols
        if k == "PENTAX":
            # 4 ms/div in the article's camera scope trace.
            return [ir.pulse(13000, 3000)] + symbols[1:]
        return symbols[:26]  # three frames total, two gaps

    raw = judge(code, contents(code), packet=alternate)
    print("alternate", code, raw)
    assert all(name != code for name, _, _ in unpack(raw))


def test_ir60_even():
    pairs = [(0, 76), (0, 63), (0, 34)]
    assert unpack(judge("IR60", pairs)) == [("IR60", 0, c) for c in (77, 63, 34)]


@pytest.mark.skipif(not os.getenv("IR_IRMP_40MHZ"), reason="slow full-rate simulation")
def test_real_clock():
    a, c = contents("A1TVBOX")[0]
    sim = Sim()
    sim.pads_in = 1 << PIN
    ir.send(sim.host, assemble(SOURCE)["ir_symbol"], PIN, 40_000_000, ir.packet("A1TVBOX", a, c))
    sim.run(40_000 * 25)
    assert decode(sim.line(PIN), 40_000_000, "ir_irmp:ir=0", channels=1, idle=1, lead=50) == [
        f"Protocol: A1TVBOX (32), Address 0x{a:04x}, Command: 0x{c:04x}, Flags: -"
    ]


@pytest.fixture(scope="module")
def original():
    # The original test imports its local driver by the same bare name.
    first = HERE.parents[1] / "runs" / "ir_irmp"
    old = SimpleNamespace(**runpy.run_path(str(first / "driver.py")))
    with patch.dict(sys.modules, driver=old), patch.object(sys, "path", sys.path.copy()):
        return SimpleNamespace(**runpy.run_path(str(first / "test_ir_irmp.py")))


@pytest.mark.parametrize(
    "code",
    [
        "JVC",
        "MATSUSHITA",
        "NEC42",
        "NEC",
        "RC5",
        "RC6",
        "SAMSUNG32",
        "SAMSUNG48",
        "SIRCS",
        "SPEAKER",
        "TECHNICS",
        "VINCENT",
    ],
)
def test_baseline(original, code):
    pairs = original.contents(code)
    frames = [(code, a, c, {"times": original.TIMES.get(code, 1)}) for a, c in pairs]
    want = original.expected(code, pairs)
    if code == "SAMSUNG48":
        frames = [(code, a, c, {"times": 2, "gap_ms": 5}) for a, c in pairs]
        want = [copy for row in want for copy in (row, row[:3] + ("repeat",))]
    lines = original.judged(original.transmit(frames))
    print(code, lines)
    assert lines == want
    family = original.driver.PROTOCOLS[code][0]
    _, good, bad = next(v for k, v in original.WRONG.items() if k.startswith(family[3:] + ":"))
    assert original.SOURCE.count(good) == 1
    wrong = assemble(original.SOURCE.replace(good, bad))
    got = original.judged(original.transmit(frames, wrong))
    assert not {row[:3] for row in got} & {row[:3] for row in want}
