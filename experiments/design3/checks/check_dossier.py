# SPDX-License-Identifier: Apache-2.0
"""Mutation checks for receipt assembly, independent of workflow status."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0,str(Path(__file__).resolve().parent))
import dossier as d


def proof_log(extra):
    good=d.BASE+["check"]*19
    if not extra:
        good+=[f"pin_plan_sm{i}" for i in range(4)]
    bad=["mrx_boundary","sm_boundary","check"]
    return "\n".join(["Ran 43 tests in 1.5s","OK"]+
        [f"SBY 17:21:04 [{name}] DONE (PASS, rc=0)" for name in good]+
        [f"SBY 17:23:12 [{name}] DONE (FAIL, rc={2 if name=='check' else 0})" for name in bad]+
        [f"  {name} {kind} in 0.25 s" for kind,names in
         (("PASS",d.PROGRAM_PASS),("FAIL",d.PROGRAM_FAULT)) for name in names])


@pytest.mark.parametrize("supplement",[None,"a"*64])
def test_verdict(supplement):
    source=proof_log(supplement)
    assert d.proofs(source,supplement)["programs"]==11
    with pytest.raises(ValueError):
        d.proofs(source,None if supplement else "b"*64)


@pytest.mark.parametrize("old,new",[
    ("43 tests","42 tests"),("seq_prove","seq_cover"),
    ("check] DONE (PASS, rc=0)","check] DONE (FAIL, rc=0)"),
    ("sm_boundary","mrx_boundary"),("FAIL, rc=2","FAIL, rc=0"),
    ("pin_plan_sm3","pin_plan_sm1"),("mrx48_cover","mrx48_prove"),
    ("i2c_nop FAIL","i2c_nop PASS"),("can_late","can_early"),
    ("usb PASS","usb FAIL"),("spi_short FAIL","spi_short ERROR")])
def test_missing_control(old,new):
    raw=proof_log(False)
    assert old in raw
    with pytest.raises(ValueError):
        d.proofs(raw.replace(old,new,1))


def emulator():
    return """programs: 34 from 24 files under pio
programs: 22 from 11 files under ext
cases: 10000   instructions compared: 1194029   mismatching cases: 0
cases: 3400   instructions compared: 609513   mismatching cases: 0
cases: 3000   instructions compared: 500226   mismatching cases: 0
   16399  limit
       1  known:mov-pindirs
"""+"corrections applied to rp2040js: out32 123, exec16 4\n"*3+"70 passed in 0.73s\n"


@pytest.mark.parametrize("seconds", ["0.25s", "258.71s (0:04:18)", "3780.22s (1:03:00)"])
def test_elapsed_time(tmp_path,seconds):
    (tmp_path/"repeat.tsv").write_bytes((d.HERE/"evidence/conditional-decoders.tsv").read_bytes())
    for decoder in ("seven_segment","caliper"):
        (tmp_path/(decoder+".txt")).write_text(decoder)
    path=tmp_path/"repeat.log"
    raw=("replayed on the Verilog: 4 tests, 4 chips, 108557 clocks\n"
         "4 passed, 60 deselected in "+seconds+"\n")
    path.write_text(raw)
    assert d.repeat(tmp_path)["tests"]==4
    assert d.examples(emulator().replace("0.73s",seconds))["assembler"]==70
    for faulty in (raw+raw,raw+"1 failed\n",raw.replace(seconds,seconds+" invalid"),
                   raw.replace("108557","108558")):
        path.write_text(faulty)
        with pytest.raises(ValueError):
            d.repeat(tmp_path)


@pytest.mark.parametrize("key,bad",[
    ("1194029","1194028"),("70 passed","69 passed"),
    ("22 from","23 from"),("3400","3000"),("mismatching cases: 0","mismatching cases: 1"),
    ("16399 ","16400 "),("corrections applied","corrections absent")])
def test_emulator(key,bad):
    sample=emulator()
    assert d.examples(sample)["instructions"]==2303768
    with pytest.raises(ValueError):
        d.examples(sample.replace(key,bad,1))


def fake_pins(root,variant,storage):
    cases={}
    for name in d.PIN_JOBS[storage].split()+([] if variant=="c2" else ["issue"]):
        (root/(name+".xml")).write_text(
            f'<testsuites><testsuite><testcase name="{name}" classname="demo" '
            'sim_time_ns="4.25"/></testsuite></testsuites>')
        log=root/(name+".log")
        log.write_text("success")
        cases[name]=dict(duration_ns=4.25,passed=1,cases=["demo."+name],log_sha256=d.digest(log))
    return dict(storage=storage,tree=d.VARIANTS[variant]["tree"],checks=cases)


@pytest.mark.parametrize("variant",["c2","d2"])
@pytest.mark.parametrize("change",["tree","label","issue","duration","log","skip","duplication"])
def test_bound_pin_inputs(tmp_path,monkeypatch,variant,change):
    monkeypatch.setattr(d.pins,"discovered",lambda chip,key:["demo."+key])
    raw=fake_pins(tmp_path,variant,"latch")
    record=tmp_path/"receipt.json"
    record.write_text(json.dumps(raw))
    def read():
        return d.pin_suite(tmp_path,"latch",variant,None)
    assert read()["passed"]==(5 if variant=="c2" else 6)
    xml=tmp_path/"order.xml"
    if change=="tree":
        raw["tree"]=d.VARIANTS["d2" if variant=="c2" else "c2"]["tree"]
    elif change=="label":
        raw["storage"]="ff"
    elif change=="issue":
        if variant=="d2":
            del raw["checks"]["issue"]
        else:
            raw["checks"]["issue"]={}
    elif change=="duration":
        raw["checks"]["order"]["duration_ns"]=4.5
    elif change=="log":
        (tmp_path/"order.log").write_text("changed")
    elif change=="skip":
        xml.write_text(xml.read_text().replace('/>', '><skipped/></testcase>'))
    elif change=="duplication":
        xml.write_text(xml.read_text().replace('</testsuite>',
            '<testcase name="order" classname="demo" sim_time_ns="4.25"/></testsuite>'))
    record.write_text(json.dumps(raw))
    with pytest.raises(ValueError):
        read()
