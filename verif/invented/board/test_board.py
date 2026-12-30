"""The board test of the invented round, as far as it can be tested without the board."""
from array import array
import copy
from pathlib import Path
import shutil
import sys
import types

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import plan  # noqa: E402
import rehearse  # noqa: E402
import requester  # noqa: E402


@pytest.fixture(scope="module")
def bundle():
    return plan.sheets()


def test_every_plan_is_the_scored_request_in_whole_ticks(bundle):
    """requests() itself checks that the original decoder still reads each request as before."""
    for number in plan.ALONE:
        for run in range(1, 6):
            a, wanted = plan.requests(*bundle, number, run)
            pins = {1: 1, 2: 2}.get(len(a.wires), 4)
            assert len(wanted) == 40 and sum(y is None for _, _, y in wanted) == 12
            for runs, x, y in wanted:
                words = plan.words_for(runs)
                assert sum((w >> 8) + 4 for w in words) * plan.TICK == \
                    plan.IDLE * plan.TICK + sum(t for _, t in runs) + 2 * plan.PUSH * plan.TICK
                assert (plan.IDLE + plan.window(*bundle, a, runs, x, y)) * pins // 32 + 1 <= requester.WORDS


def test_a_wire_is_pushed_high_only_after_it_was_low():
    low = 0
    for word in plan.words_for([(1, 1000), (0, 1000), (3, 1000), (2, 1000), (0, 1000), (1, 1000)]):
        levels, drive = word & 15, word >> 4 & 15
        assert levels & drive & ~low == 0
        low = drive & ~levels


@pytest.mark.parametrize("pins", [1, 2, 4])
def test_changes_are_found_at_their_tick(pins):
    log = [(80, 0b1110), (400, 0b1111), (408, 0b1100), (4096, 0b1101), (4400, 0b1111)]
    words = array("I", rehearse.pack(log, 0xF, 0, 700, pins))
    found = array("I", bytes(400))
    n = requester.changes(words, 700, pins, found, 100)
    full, expected, old = (1 << pins) - 1, [], (1 << pins) - 1
    for at, level in log:
        if level & full != old:
            old = level & full
            expected.append((at // 8 + 1) << 4 | old)
    assert list(found[:n]) == expected


def test_the_pio_programs_use_the_pins():
    """A local variable named like a word of the PIO language would silently change the program."""
    said = []

    def asm_pio(**_):
        def wrap(f):
            words = {n: n for n in ("pins", "pindirs", "x", "x_dec")}
            calls = {n: lambda *a, n=n: said.append((n, *a)) for n in ("out", "in_", "jmp", "label", "wrap", "wrap_target")}
            types.FunctionType(f.__code__, {**words, **calls}, None, None, f.__closure__)()
            return f
        return wrap
    pio = types.SimpleNamespace(IN_LOW=0, SHIFT_RIGHT=1, JOIN_TX=1, JOIN_RX=2)
    fake = types.SimpleNamespace(asm_pio=asm_pio, DMA=object,
                                 PIO=type("PIO", (), {**vars(pio), "__init__": lambda *a: None, "remove_program": lambda s: None}))
    pin = type("Pin", (), {"IN": 0, "__init__": lambda *a: None})
    sys.modules.update(rp2=fake, machine=types.SimpleNamespace(Pin=pin))
    try:
        requester.Wires().begin(4)
    finally:
        del sys.modules["rp2"], sys.modules["machine"]
    assert said == [("wrap_target",), ("out", "pins", 4), ("out", "pindirs", 4), ("out", "x", 24), ("label", "hold"),
                    ("jmp", "x_dec", "hold"), ("wrap",), ("in_", "pins", 1), ("in_", "pins", 2), ("in_", "pins", 4)]


def test_one_program_from_loading_to_the_verdict(bundle, tmp_path, monkeypatch):
    """Puffin, loaded over itself, on wires that rise in 40 ns. Then wrong recordings must fail."""
    monkeypatch.setattr(plan, "ALONE", (6,))
    plan.make(tmp_path)
    rehearse.rehearse(tmp_path, 6, 2, rise=40, drift=-60)
    assert plan.judge(*bundle, tmp_path, 6, 2)[0] is None

    path = tmp_path / "06.2.rec"
    words, at, good = array("I", path.read_bytes()), 0, []
    while at < len(words):
        good.append(list(words[at + 1:at + 1 + words[at]]))
        at += 1 + words[at]
    _, wanted = plan.requests(*bundle, 6, 2)
    asked = next(i for i, (_, _, y) in enumerate(wanted) if y is not None and i > 2)
    damaged = next(i for i, (_, _, y) in enumerate(wanted) if y is None)
    end = len(wanted[asked][0])
    silent, long, late, wrong = (copy.deepcopy(good) for _ in range(4))
    silent[asked] = silent[asked][:end + 1]
    long[asked] = long[asked][:end + 8] + [w + (60 << 4) for w in long[asked][end + 8:]]
    late[asked] = late[asked][:end + 1] + [w + (2500 << 4) for w in late[asked][end + 1:]]
    shift = (good[damaged][-1] >> 4) - (good[asked][end] >> 4) << 4
    wrong[damaged] += [w + shift for w in good[asked][end + 1:]]
    for bad, reason in ((silent, "missing answer"), (long, "answer mismatch"), (late, "turn time"), (wrong, "expected silence")):
        path.write_bytes(array("I", [v for one in bad for v in (len(one), *one)]).tobytes())
        assert reason in plan.judge(*bundle, tmp_path, 6, 2)[0]
    shutil.rmtree(tmp_path)
