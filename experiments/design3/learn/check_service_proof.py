# SPDX-License-Identifier: Apache-2.0
"""Exercise the independent SAT proof reader with small artificial logs."""
import json

import pytest

from audit import HERE, check_log
from boundary import check

TRACE = """$scope module service $end
$var wire 4 v0 \\phase $end
$var wire 1 v1 \\rearm $end
$upscope $end
$enddefinitions $end
#0
$dumpvars
$end
b0100 v0
1v1
#2
"""
SCRIPT = "sat -seq 2"
CALL = "SAT solving finished - model found:\n"
GOOD = "SAT proof finished - no model found: SUCCESS!\n"
BAD = "SAT proof finished - model found: FAIL!\n"


def prepare(tmp_path, positive=True):
    sv=tmp_path / "fake.sv"
    sv.write_text("assume(on);\nassert(x);\nassert(y);\n")
    assumptions="Import constraint from assume cell: "+str(sv)+":1\n"
    assertions="".join(f"Import proof for assert: {sv}:{n}\n" for n in [2,3])
    commands="service.ys"
    (tmp_path/commands).write_text(SCRIPT)
    if positive:
        witnesses={"case.vcd":dict(phase=4,rearm=1)}
        (tmp_path/"case.vcd").write_text(TRACE)
    else:
        witnesses={}
        (tmp_path/"fault.vcd").write_text(TRACE)
    log=(assumptions+CALL if positive else "") + (assumptions+assertions)*2 + (GOOD if positive else BAD)
    (tmp_path/"log").write_text(log)
    return (tmp_path,commands,SCRIPT,sv,positive,witnesses)


@pytest.mark.parametrize("positive",[True,False])
def test_fixture(tmp_path,positive):
    check_log(*prepare(tmp_path, positive))


@pytest.mark.parametrize("before,after",[
    ("b0100","b0101"),("1v1","0v1"),("b0100","b100"),("b0100","b0x00"),
    ("b0100","b0z00"),("1v1\n",""),("1v1","1v1\n1v1"),("1v1","1v2"),
    ("#2","#3"),("rearm","phase"),("$enddefinitions $end",""),
    ("$var wire 1 v1","$var wire 1 v0"),("$var wire 4 v0","$var wire 0 v0"),
])
def test_trace(tmp_path,before,after):
    args=prepare(tmp_path)
    assert before in TRACE
    (tmp_path/"case.vcd").write_text(TRACE.replace(before,after))
    with pytest.raises(ValueError):
        check_log(*args)


@pytest.mark.parametrize("before,after",[
    ("fake.sv:2","fake.sv:3"), ("fake.sv:1","fake.sv:2"), ("fake.sv:3","other.sv:3"),
    ("Import proof","No proof"),("Import constraint","No constraint"),
    (CALL,""),(GOOD,""),(GOOD,BAD),(GOOD,GOOD+GOOD),(GOOD,GOOD+"ERROR: stopped\n"),
])
def test_log(tmp_path,before,after):
    args=prepare(tmp_path)
    file=tmp_path/"log"
    text=file.read_text()
    assert before in text
    file.write_text(text.replace(before,after,1))
    with pytest.raises(ValueError):
        check_log(*args)


@pytest.mark.parametrize("what",["spec","missing","extra","unexpected","wrong"])
def test_files(tmp_path,what):
    args=prepare(tmp_path,what!="wrong")
    if what=="spec":
        (tmp_path/"service.ys").write_text("sat -seq 1")
    if what=="missing":
        (tmp_path/"case.vcd").rename(tmp_path/"case.vcd.old")
    if what=="extra":
        (tmp_path/"unused.vcd").write_text(TRACE)
    if what=="unexpected":
        (tmp_path/"fault.vcd").write_text(TRACE)
    if what=="wrong":
        (tmp_path/"log").write_text((tmp_path/"log").read_text().replace(BAD,GOOD))
    with pytest.raises(ValueError):
        check_log(*args)


def test_boundary_bytes():
    assert check([])==json.loads((HERE/"evidence/boundary.json").read_bytes())
