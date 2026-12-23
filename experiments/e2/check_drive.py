# SPDX-License-Identifier: Apache-2.0
"""Reject timing list, cell and branch mixups before any edits of a route."""
import hashlib
import json
from pathlib import Path
import subprocess
import pytest

from drive_plan import data_cells, reserve
from drive_verify import components, position, check_fill
from size_data import drivers

HERE = Path(__file__).resolve().parent
CELL = "sg13cmos5l_nor3_2"
REG = "sg13cmos5l_dfrbpq_1"
PATH = f"""Startpoint: _50_
Endpoint: _51_
   1  0.257 2.51 1.966 12.0 ^ _10_/Y ({CELL})
                                _20_ (net)
               12.0 data arrival time
              -1.19 slack (VIOLATED)
"""


def test_drivers():
    hit = drivers(PATH)
    assert list(hit) == ["_20_"] and hit["_20_"]["pin"] == "_10_/Y"
    assert drivers(PATH + PATH.replace("1.966", "1.126")) == hit
    for before, after in [("2.51", "0.625"), ("0.257", "0.009"), ("nor3_2", "inv_2"),
                          ("_10_", "clkbuf_2"), ("_20_", "reset"), ("-1.19", "1.691")]:
        assert not drivers(PATH.replace(before, after))
    with pytest.raises(ValueError, match="Changed driver"):
        drivers(PATH + PATH.replace("_10_", "_11_"))
    with pytest.raises(ValueError, match="fanout"):
        drivers(PATH.replace("1  0.257", "9  0.257"))


def test_sizes():
    old, new = "sg13cmos5l_mux2_1", "sg13cmos5l_mux2_2"
    cells = {"_10_": (CELL, {"Y": "_20_"}), "_12_": (old, {})}
    change = dict(sources=drivers(PATH), stronger={"_12_": (old, new)}, attempts=2)
    data_cells(change, cells, {"_20_": 2})
    with pytest.raises(ValueError, match="Different data branch"):
        data_cells(change, cells, {"_20_": 1})
    with pytest.raises(ValueError, match="Search bounds"):
        data_cells(dict(change, attempts=577), cells, {"_20_": 2})
    for name, pair in [("_12_", (old, CELL)), ("_10_", (CELL, "sg13cmos5l_nor3_4")),
                       ("_12_", (old, old)), ("_12_", (REG, REG[:-1] + "2")),
                       ("clkload3", (old, new))]:
        with pytest.raises(ValueError, match="drive change|data instance"):
            data_cells(dict(change, stronger={name: pair}), cells, {"_20_": 2})


def test_extra_hold_reserve():
    early = {"_1_/D": (.329, REG), "_2_/D": (.330, REG), "_3_/D": (.280, REG),
             "_4_/RESET_B": (.121, REG), "_5_/D": (.155, REG)}
    assert reserve(early, {"_3_/D": (1.44, REG), "_5_/D": (1.45, REG)}) == ["_1_/D", "_5_/D"]
    with pytest.raises(ValueError, match="Unexpected data input"):
        reserve({"_1_/D": (.210, CELL)}, {})


def test_prefill():
    old = {"r": (REG, {"D": "x"})}
    assert check_fill(old, {**old, "FILLER_0": ("sg13cmos5l_decap_4", {})}) == 1
    for wrong in [(REG, {}), ("sg13cmos5l_fill_1", {"D": "x"})]:
        with pytest.raises(ValueError, match="Extra timed logic"):
            check_fill(old, {**old, "FILLER_0": wrong})
    with pytest.raises(ValueError, match="Different logic"):
        check_fill(old, {"r": (REG, {"D": "y"})})


def test_locations():
    text = """COMPONENTS 2 ;
    - a sg13cmos5l_buf_1 + PLACED ( 100 300 ) N ;
    - b memory + FIXED ( 100 221 ) FS ;
END COMPONENTS"""
    old = components(text)
    sizes = {"a": ["sg13cmos5l_buf_1", "sg13cmos5l_buf_2"]}
    new = components(text.replace("buf_1", "buf_2").replace("100 300", "95 291"))
    added = {"c": ("sg13cmos5l_buf_4", "PLACED", 77, 16, "S")}
    count = {"sg13cmos5l_buf_4": 1}
    summary = position(old, new | added, sizes, count)
    assert summary["max_movement_dbu"] == 14 and summary["original"] == 2
    with pytest.raises(ValueError, match="Unexpected movement"):
        position(old, new | added, {}, count)
    with pytest.raises(ValueError, match="Unexpected movement"):
        position(old, new | added | {"b": ("memory", "FIXED", 102, 221, "FS")}, sizes, count)
    with pytest.raises(ValueError, match="Different added components"):
        position(old, new, sizes, count)
    with pytest.raises(ValueError, match="Placement count"):
        components(text.replace("COMPONENTS 2", "COMPONENTS 3"))


def test_branch():
    spec = json.loads((HERE / "drive.json").read_text())
    patch, expected, _ = spec["layer"]
    assert hashlib.sha256((HERE / patch).read_bytes()).hexdigest() == expected
    # Exercise the new Tcl procedure even before generating a staged tree.
    lines = (HERE / patch).read_text().splitlines()
    start = lines.index("+proc source_branch {x y loads} {")
    stop = lines.index("+}", start)
    assert all(row.startswith("+") for row in lines[start:stop + 1])
    tcl = "\n".join(row[1:] for row in lines[start:stop + 1]) + """
proc check {} {
    set a {reg/D 150 301 0}
    set d {diode/A 220 629 1}
    set group [source_branch 120 231 [list $a $d]]
    if {$group ne [list {reg/D diode/A} 120.0 231.0]} { error "Wrong pins or location" }
    foreach invalid [list {} [list $d] [list $a $a] [lrepeat 9 $a]] {
        if {![catch {source_branch 120 231 $invalid}]} { error "Invalid branch accepted" }
    }
}
if {[catch check error]} { puts stderr $error; exit 1 }
puts verified
"""
    proc = subprocess.run(["tclsh"], input=tcl, capture_output=True, text=True, check=True)
    assert not proc.stderr and proc.stdout.strip() == "verified"
