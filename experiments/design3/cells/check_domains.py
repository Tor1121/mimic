# SPDX-License-Identifier: Apache-2.0
"""Reject clock reassignment, missing cells and shared-key errors before solving."""
import sys
from pathlib import Path
from functools import lru_cache
from copy import deepcopy

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from domains import GATE, LATCH, RAM, detach, perturb, check_domains


@lru_cache(maxsize=1)
def sample():
    def node(typ, **pins):
        return {"type": typ, "connections": pins}
    cells = {"u_store.u_sram": node(RAM)}
    for i in range(2963):
        cells[f"latch_{i}"] = node(LATCH, Q=[100+i], D=[4+(i%2)], GATE=[8+(i%2)], RESET_B=[3])
    for i in range(40):
        cells[f"gate_{i}"] = node(GATE, CLK=[2], GATE=[12+i], GCLK=[4000+i])
        start = 5000+32*i
        cells[f"bank_{i}"] = node("$adff", CLK=[4000+i], Q=list(range(start,start+32)))
    cells["main"] = node("$dff", CLK=[2], Q=[6400])
    return dict(cells=cells, ports={"clk":{"bits":[2]}, "rst_n":{"bits":[3]}}, netnames={})


def test_detach():
    mod = deepcopy(sample())
    latches, gates, bits = detach(mod)
    assert (len(latches), len(gates), len(bits)) == (2963,40,1281)
    assert all(p["connections"]["CLK"] == [2] for k,p in mod["cells"].items() if k != "u_store.u_sram")
    assert bits[5000] == bits[5031] == "gate_0" and bits[5032] == "gate_1" and bits[6400] == "clk"
    perturb(mod, latches, gates, True)
    for i, key in enumerate(("latch_data","latch_write","clock_enable")):
        pins = mod["cells"]["fault_"+key]["connections"]
        assert pins["S"][0] == mod["ports"]["miswire"]["bits"][i]
        assert pins["A"] != pins["B"]
        assert pins["Y"][0] == mod["ports"][key]["bits"][0]


@pytest.mark.parametrize("cell,pin,value", [
    ("latch_0","RESET_B",11), ("latch_0","Q",101), ("latch_0","GATE",4007),
    ("latch_2","D",4015), ("gate_0","CLK",8), ("gate_5","GCLK",4000),
    ("gate_6","GATE",4001), ("gate_7","GCLK",2), ("bank_4","CLK",2),
    ("bank_1","CLK",4003), ("bank_0","D",4006), ("main","Q",5001),
])
def test_bad_connection(cell,pin,value):
    mod = deepcopy(sample())
    mod["cells"][cell]["connections"][pin] = [value]
    with pytest.raises(ValueError):
        detach(mod)


@pytest.mark.parametrize("cell", ["latch_3", "gate_7", "bank_1"])
def test_deleted(cell):
    mod = deepcopy(sample())
    del mod["cells"][cell]
    with pytest.raises(ValueError):
        detach(mod)


def test_attachment():
    old = {1:"gate_a", 2:"gate_b"}
    new = {5:"gate_b", 4:"gate_a", 6:"clk"}
    pairing = {1:4, 2:5}
    check_domains(pairing, old, new)
    with pytest.raises(ValueError, match="different clock"):
        check_domains({1:5,2:4}, old, new)
    new[6]="gate_a"
    with pytest.raises(ValueError, match="New state"):
        check_domains(pairing, old, new)
    with pytest.raises(ValueError, match="Missing shared"):
        check_domains({1:4}, old, new)
