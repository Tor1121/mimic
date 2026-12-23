# SPDX-License-Identifier: Apache-2.0
"""Mutation tests for direct and split clock branches, including the falling edge."""
from copy import deepcopy

import pytest

from clock_loads import BUF, DIODE, REG, track


PARENT = "clknet_leaf_0_clk_regs"
OTHER = "clknet_leaf_1_clk_regs"
PLAN = [PARENT, PARENT]


def circuit():
    before = {f"ff{i}": (REG, dict(CLK=PARENT)) for i in range(13)}
    before.update(clkbuf_leaf_0_clk_regs=("sg13cmos5l_buf_8", dict(A="trunk", X=PARENT)),
                  clkbuf_leaf_1_clk_regs=("sg13cmos5l_buf_8", dict(A="trunk", X=OTHER)),
                  falling=("sg13cmos5l_inv_1", dict(A=PARENT, Y="inverted")),
                  receive=(REG, dict(CLK="inverted", Q="u_core.u_mrx.n0")),
                  clkload42=(BUF, dict(A=PARENT)), direct=(REG, dict(CLK=OTHER)),
                  gate=("sg13cmos5l_lgcp_1", dict(CLK="input", GCLK="en")),
                  memory=("sram", dict(A_CLK="ram", A_BIST_CLK="test")))
    repaired = deepcopy(before)
    for i, pin in enumerate([*(f"ff{n}" for n in range(13)), "falling", "clkload42"]):
        repaired[pin][1]["CLK" if i < 13 else "A"] = "left" if i < 7 else "right"
    for child in ("left", "right"):
        repaired[child] = (BUF, dict(A=PARENT, X=child))
    return before, repaired, deepcopy(repaired)


def test_antenna_load():
    before, repaired, routed = circuit()
    routed["diode"] = (DIODE, dict(A="left"))
    result = track(before, repaired, routed, PLAN)
    assert result["child_loads"] == {8: 2}
    assert result["new_clock_diodes"] == {"child": 1}
    assert result["original_receivers"] == dict(buffered_register=13, direct_register=1,
                                                buffered_inverter=1, buffered_balance=1)
    routed["extra"] = (DIODE, dict(A="right"))
    with pytest.raises(ValueError, match="Clock fanout"):
        track(before, repaired, routed, PLAN)


@pytest.mark.parametrize("name,pin,target,reason", [
    ("left", "A", OTHER, "Changed branch buffer"),
    ("clkbuf_leaf_1_clk_regs", "A", "other", "Changed leaf driver"),
    ("clkload42", "A", "left", "Moved load"),
    ("ff2", "CLK", "right", "Moved load"),
    ("direct", "CLK", "right", "Sequential clock"),
    ("gate", "GCLK", "off", "Sequential clock"),
    ("memory", "A_CLK", "wrong", "Sequential clock"),
    ("memory", "A_BIST_CLK", "wrong", "Sequential clock"),
    ("falling", "Y", "lost", "Wrong inverted clock"),
    ("receive", "Q", "wrong", "Different falling-edge"),
])
def test_change(name, pin, target, reason):
    before, repaired, routed = circuit()
    routed[name][1][pin] = target
    with pytest.raises(ValueError, match=reason):
        track(before, repaired, routed, PLAN)


def test_missing_plan_or_added_cell():
    before, after, routed = circuit()
    with pytest.raises(ValueError, match="Wrong register clock plan"):
        track(before, after, routed, [PARENT])
    routed["extra"] = (BUF, dict(A="left", X="alien"))
    with pytest.raises(ValueError, match="Unexpected extra load"):
        track(before, after, routed, PLAN)
