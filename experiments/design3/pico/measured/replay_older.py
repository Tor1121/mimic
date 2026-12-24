# SPDX-License-Identifier: Apache-2.0
"""Replay earlier Pico results through a real chip interface and an isolated model."""
import sys

import pytest

from evidence import SILICON, archived_programs
from replay_pico import port, save
from mimic import regs as R
from mimic.host import SMConfig
from mimic.program import Program

sys.path.insert(0, str(SILICON))
from pico_random import UpyAsm

PIN = 15
NOP, PULL, PUSH, OSR = 0xa042, 0x80a0, 0x8020, 0xa0c7


def configure(words, level=0, in_shift=(False, False, 32), out_shift=(True, False, 32)):
    sim = port().sim
    sim.pads_in = level << PIN
    program = Program("probe", words, wrap=len(words) - 1)
    sim.host.load_program(program, 0)
    conf = SMConfig.for_program(program)
    conf.set_in_pins(PIN).set_jmp_pin(PIN)
    conf.set_in_shift(*in_shift).set_out_shift(*out_shift)
    sim.host.sm_init(0, conf)
    sim.run(3)
    return sim


def answer(words, tx=(), **settings):
    sim = configure((*words, len(words)), **settings)  # park at final JMP
    for value in tx:
        sim.host.put(0, value)
    sim.host.set_enabled(1)
    sim.run(60)
    return sim.host.get(0) if sim.host.rx_level(0) else 0xdeaddead


def stalled(case, initial, final, *, div=1, bypass=False):
    words = [0x4000] if case == "whole_word" else [0x4078, 0x4008]
    sim = configure(words, initial, in_shift=(False, True, 32))
    sim.bus.write(R.INPUT_SYNC_BYPASS, int(bypass) << PIN)
    sim.bus.write(R.sm_reg(0, R.SM_CLKDIV), div << 16)
    sim.host.enable_in_sync(1)
    sim.run(16 * div)
    assert sim.host.rx_level(0) == 4
    sim.pads_in = final << PIN
    sim.run(16 * div)
    result = []
    for _ in range(6):
        assert sim.host.rx_level(0)
        result.append(sim.host.get(0) & 1)
        sim.run(5 * div)
    return result


def test_corners():
    data = {
        "A": answer((0x6028, PULL, OSR, PUSH), (0x11223344, 0x55667788), out_shift=(True, True, 32)),
        "B": answer((0x6028, PULL, 0x6048, 0xa0c2, PUSH), (0xa1, 0xb2, 0xc3), out_shift=(True, True, 8)),
        "C": answer((0x6028, NOP, NOP, OSR, PUSH), (0xa1, 0xb2), out_shift=(True, True, 8)),
    }
    data["D"], data["D'"] = stalled("whole_word", 1, 0)[4:]
    data["F"] = answer((PULL, 0x6020, OSR, PUSH), (0xffffffff,))
    save("corners", data.items())


@pytest.mark.parametrize("div,bypass", [(1, False), *((d, b) for d in (3, 4, 5) for b in (False, True))])
def test_input(div, bypass):
    rows = {}
    for case, first in (("whole_word", 1), ("whole_word", 0), ("last_byte", 0), ("last_byte", 1)):
        rows[f"{case}-{first}{1-first}"] = stalled(case, first, 1-first, div=div, bypass=bypass)
    if div == 1:
        save("IN", rows.items())
    else:
        # Supplemental digital controls. The four measured rows count only once.
        assert all(words == [int(key[-2])] * 4 + [int(key[-1])] * 2 for key, words in rows.items())


def test_reserved():
    data = {
        "G": answer((0xa0cb, 0x4081, PUSH), in_shift=(True, False, 32)),
        "G'": answer((0x4081,), in_shift=(True, True, 1)),
        "H": answer((0xe035, 0xa024, 0xa0c1, PUSH)),
        "H'": answer((0xe035, 0xa02c, 0xa0c1, PUSH)),
        "I": answer((PULL, 0x6048, 0xa0fb, OSR, PUSH), (0x12345678,)),
        "I'": answer((0xe035, PULL, 0xa0f9, OSR, PUSH), (0x12345678,)),
    }
    save("reserved", data.items())


def test_debug():
    result = {}
    for key, word in (("noblock", 0x80c0), ("block", PULL), ("no-pull", NOP),
                      ("ready", 0x80c0), ("empty", 0x80c0)):
        sim = configure([word])
        if key == "ready":
            sim.host.put(0, 1)
        mask = 1 << R.FDEBUG_TXSTALL_LSB
        sim.bus.write(R.FDEBUG, mask)
        clear = int(bool(sim.bus.read(R.FDEBUG) & mask))
        sim.host.set_enabled(1)
        sim.run(80)
        sim.host.set_enabled(1, False)
        after = int(bool(sim.bus.read(R.FDEBUG) & mask))
        result[key] = (after,) if key in ("noblock", "block") else (clear, after)
    save("TXSTALL", result.items())


PROGRAMS = list(archived_programs())


@pytest.mark.parametrize("i", range(300))
def test_random_program(i):
    obs, (body, settings, level, x, y, tx) = PROGRAMS[i]
    assert obs.key == f"{i:03d}"
    words = UpyAsm(body).words
    # <=13 forward-only instructions and a terminal JMP, <=3 delay
    # ticks each. Allow an extra tick per instruction for refill.
    assert len(words) <= 14 and max((w >> 8) & 31 for w in words) <= 3
    assert words[-1] == len(words) - 1
    assert all((w >> 13) or j < (w & 31) for j, w in enumerate(words[:-1]))
    sim = configure(words, level, (bool(settings["in_shiftdir"]), settings["autopush"], settings["push_thresh"]),
                    (bool(settings["out_shiftdir"]), settings["autopull"], settings["pull_thresh"]))
    h = sim.host

    def issue(word):
        h.sm_exec(0, word)
        sim.run(3)

    for cmd in (0xe020 | x, 0xe040 | y, 0xa0c3, 0xa0e3, 0x6060):
        issue(cmd)
    for value in tx:
        h.put(0, value)
    h.set_enabled(1)
    sim.run(80)
    output = []
    while h.rx_level(0) and len(output) < 40:
        output.append(h.get(0))
        sim.run(80)
    h.set_enabled(1, False)
    sim.run(3)
    got = {"rx": output, "tx_left": h.tx_level(0)}
    for key, cmd in (("isr", None), ("x", 0xa0c1), ("y", 0xa0c2), ("osr", OSR)):
        if cmd is not None:
            issue(cmd)
        issue(0x8000)         # PUSH NOBLOCK
        got[key] = h.get(0) if h.rx_level(0) else None
    save(f"random-{obs.key}", [(obs.key, got)])
