# SPDX-License-Identifier: Apache-2.0
"""Exercise type-based classification and both sources of load counts."""
from collections import Counter

import pytest
import saved_clocks


DATA = ("CLOCK\tclk\t1\t0\n"
        "CLOCK\tanonymous\t9\t1\n"
        "SIGNAL\tclknet_leaf_0_clk_regs\t10\t3\n"
        "SIGNAL\tclean\t8\t0\n")
HITS = [("fanout","p/X",8,9),("fanout","q/X",8,10)]
PINS = {"p/X":"anonymous","q/X":"clknet_leaf_0_clk_regs"}
DIODES = Counter({"anonymous":1,"clknet_leaf_0_clk_regs":3})
METRICS = {"design__max_"+k+"_violation__count":n for k,n in (("fanout",2),("slew",0),("cap",0))}


def test_follow_the_database_type_even_when_the_names_mislead():
    nets = saved_clocks.inventory(DATA)
    stats = saved_clocks.count(nets)
    assert stats["CLOCK"]==dict(total=2,maximum=9,eight=0,diodes=1,over=1)
    assert stats["SIGNAL"]==dict(total=2,maximum=10,eight=1,diodes=3,over=1)
    findings = saved_clocks.summary(nets,HITS,PINS,DIODES,METRICS)
    assert [r[3] for r in findings] == ["CLOCK","SIGNAL"]


@pytest.mark.parametrize("text",[DATA+DATA, DATA.replace("SIGNAL","POWER"),
                                  DATA.replace("9\t1","9\t10"), DATA.replace("CLOCK","SIGNAL")])
def test_reject_bad_or_missing_data(text):
    with pytest.raises(ValueError):
        saved_clocks.inventory(text)


def test_a_clock_cannot_disappear_from_one_report():
    nets = saved_clocks.inventory(DATA)
    for hits in (HITS[1:], HITS*2, [("fanout","p/X",8,10),HITS[1]]):
        with pytest.raises(ValueError):
            saved_clocks.summary(nets,hits,PINS,DIODES,METRICS)
    with pytest.raises(ValueError):
        saved_clocks.summary(nets,HITS,PINS,Counter(),METRICS)
