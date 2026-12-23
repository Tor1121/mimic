# SPDX-License-Identifier: Apache-2.0
"""Replay the portable release program without the experiment's setup helpers."""
from pathlib import Path
import pytest

from check_forward import release
from check_live import ACK, PROGRAMS, TOKEN, assemble, match_image
from live48 import _pack
from mimic import regs, isa
from mimic.drivers import e2_command
from mimic.sim import Sim

EXAMPLE = Path(regs.__file__).resolve().parents[1] / "examples/e2_command.pio"
IMAGE = assemble(EXAMPLE.read_text())


def test_constants():
    assert len(TOKEN) == 35 and len(ACK) == 19
    assert [_pack(x) for x in (TOKEN[:16], TOKEN[16:32], ACK[:-3])] == [0x55995999, 0x6a665a56, 0x569a5999]
    assert IMAGE["out_match"].instructions == match_image(TOKEN[:-3])
    sm2 = PROGRAMS["receive"]
    code = sm2.instructions.copy()
    code[sm2.public["crc"]] += 4
    assert IMAGE["receive"].instructions == code
    assert IMAGE["gate68"].instructions[26] == isa.encode_jmp(isa.JMP_NOT_X, 28)
    sim = Sim()
    assert sim.bus.read(regs.CRC_ROUTE) == 0
    e2_command.arm(sim.host, IMAGE)
    assert sim.bus.read(regs.CRC_ROUTE) & 15 == 4
    with pytest.raises(ValueError):
        e2_command.arm(sim.host, IMAGE)


@pytest.mark.parametrize("size", [64, 67, 68, 69, 1518])
@pytest.mark.parametrize("offset", [25, 333, 506])
def test_command(size, offset):
    assert release(offset, "clean", size, exact=True, image=IMAGE) == (size == 68)


@pytest.mark.parametrize("fault", ["usb", "eth", "both"])
def test_invalid(fault):
    assert not release(333, fault, exact=True, image=IMAGE)
