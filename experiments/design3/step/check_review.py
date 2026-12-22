# SPDX-License-Identifier: Apache-2.0
"""Temporary reader fixtures. No solver credit is claimed for these files."""
import json
from pathlib import Path

import pytest

from controls import COMMON, DIRECT, control_script, edit
from prove import HERE, step_script
from review import controls, read_steps


def replace(path, old, new):
    src = path.read_text()
    assert old in src
    path.write_text(src.replace(old,new,1))


def example(root, direct):
    rtl = root/"mimic_sm.v"
    origins = dict(test="temporary")
    sites = dict(assume=[30,31,32,36,37,38,108,110],
                 assert_=[112,*range(119,131),140,141,142,*range(144,149)])
    smt = "".join(f"; yosys-smt2-{kind.rstrip('_')} {i} /fixture/induction.sv:{line}.1\n"
                  for kind,rows in sites.items() for i,line in enumerate(rows))
    msgs = ["Solver: bitwuzla", "Checking assumptions in step 0..", "Checking assertions in step 0..",
            "waiting for solver (5 minutes)", "Checking assumptions in step 1..",
            "Checking assertions in step 1..", "Status: PASSED"]
    for i in range(4):
        job = root/f"sm{i}"
        job.mkdir()
        spec = step_script((rtl, HERE/"contract.sv", HERE/"induction.sv"), i, direct, False)
        (job/"step.ys").write_text(spec)
        (job/"step.smt2").write_text(smt)
        receipt = dict(machine=i,direct=direct,legacy=False,files=origins,solver="bitwuzla",
                       assertions=21,result="passed")
        (job/"receipt.json").write_text(json.dumps(receipt))
        (job/"step.log").write_text("".join("##   0:01:27  "+s+"\n" for s in msgs))
    return [root],direct,origins,rtl


@pytest.mark.parametrize("direct", [False,True])
def test_machines(tmp_path,direct):
    assert read_steps(*example(tmp_path,direct)) == [21]*4


@pytest.mark.parametrize("name,old,new", [
    ("step.ys","-set SM_ID 3","-set SM_ID 2"),
    ("step.ys","-DDIRECT","-DLEGACY"),
    ("step.ys","async2sync","async2sync\nchformal -remove -assert"),
    ("step.smt2","assume 2 ","assume 3 "),
    ("step.smt2","sv:110.","sv:108."),
    ("step.smt2","sv:148.","sv:147."),
    ("step.smt2","assert 2 ","assert 1 "),
    ("step.smt2","assert 2 ","removed 2 "),
    ("step.log","Checking assumptions in step 0..",""),
    ("step.log","Checking assertions in step 1..","Checking assertions in step 0.."),
    ("step.log","Status: PASSED","Status: PREUNSAT"),
    ("receipt.json","temporary","wrong digest"),
    ("receipt.json",'"legacy": false','"legacy": true'),
])
def test_bad_proof(tmp_path,name,old,new):
    args = example(tmp_path,True)
    replace(tmp_path/"sm3"/name,old,new)
    with pytest.raises(ValueError):
        read_steps(*args)


def test_duplicate_and_missing(tmp_path):
    args = example(tmp_path,False)
    with pytest.raises(ValueError):
        read_steps([tmp_path]*2,*args[1:])
    (tmp_path/"sm0").rename(tmp_path/"ignored")
    with pytest.raises(ValueError):
        read_steps(*args)


def mutations(work, direct):
    cases = COMMON + (DIRECT if direct else ())
    rtl = "    reg [4:0]  delay;\n"+"\n".join(c.site for c in cases)
    (work/"mutant.v").write_text(edit(rtl,cases))
    (work/"check.ys").write_text(control_script(cases,direct))
    pair = "SAT proof finished - no model found: SUCCESS!\nSAT proof finished - model found: FAIL!\n"
    (work/"check.log").write_text(pair*len(cases))
    for n in range(1,len(cases)+1):
        (work/f"fault-{n}.vcd").write_text(f"$var wire 4 v12 \\dut.fault $end\nb{n:04b} v12\n#5\n")
    return work,rtl,direct


@pytest.mark.parametrize("direct,size",[(False,9),(True,14)])
def test_reset_records(tmp_path,direct,size):
    assert len(controls(*mutations(tmp_path,direct)))==size


@pytest.mark.parametrize("name,old,new", [
    ("mutant.v","anyconst","anyseq"),
    ("check.ys","-DREACH","-DLEGACY"),
    ("check.ys","-set dut.fault 0","-set dut.fault 1"),
    ("check.ys","-set-at 3 fetched","-set-at 4 fetched"),
    ("check.log","FAIL!","SUCCESS!"),
    ("fault-3.vcd","0011","0001"),
    ("fault-9.vcd","#5","#4"),
    ("fault-1.vcd","0001 v12","0001 v12\nb0010 v12")
])
def test_bad_witness(tmp_path,name,old,new):
    args=mutations(tmp_path,True)
    replace(tmp_path/name,old,new)
    with pytest.raises(ValueError):
        controls(*args)
