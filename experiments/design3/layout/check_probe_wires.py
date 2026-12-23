# SPDX-License-Identifier: Apache-2.0
"""Reject mismatched layouts even after a temporary probe disappears."""
import gzip
from hashlib import sha256
import json

import pytest

from check_clock_compare import write
from check_connections import DEF, SPEF, WARN
from check_probe_reports import example
import probe_reports
import probe_wires as wires


def build(path):
    project=example(path)
    root=project/"tmp-example/runs/wokwi"
    layout=root/"06-openroad-fillinsertion/top.def"
    rc=root/wires.RCX/"nom/top.nom.spef"
    write(layout,DEF)
    write(rc,SPEF)
    write(project.parent/"04-openroad-resizertimingpostgrt/openroad-resizertimingpostgrt.log",WARN)
    for phase in (f"{wires.RCX}/state_out.json",f"{wires.STA}/state_in.json",f"{wires.STA}/state_out.json"):
        state=wires.load(root/phase)
        state["def"]=str(layout)
        state["spef"]={"nom_*":str(rc)}
        write(root/phase,state)
    for rel in wires.PATHS:
        write(root/wires.STA/rel,"path for "+rel)
    return project,root


def test_capture_resistor_proof(tmp_path):
    project,root=build(tmp_path)
    before={p:p.read_bytes() for p in project.rglob("*") if p.is_file()}
    probe_reports.capture(project)
    wires.capture(project)
    assert before=={p:p.read_bytes() for p in project.rglob("*") if p.is_file()}
    root.rename(tmp_path/"archived")
    result=wires.review(project)
    assert result["spef_sha256"]==sha256(SPEF.encode()).hexdigest()
    assert result["def_sha256"]==sha256(DEF.encode()).hexdigest()
    assert (result["nets"],result["terminals"],result["resistors"])==(1,2,2)
    assert result["changed_net"]==[] and result["warnings"]==1
    assert result["scope"].startswith("First detailed route")


@pytest.mark.parametrize("item",["extracted.spef","placed.def",*wires.PATHS])
def test_tampered_input(tmp_path,item):
    project,root=build(tmp_path)
    out=wires.capture(project)
    probe_reports.capture(project)
    (out/(item+".gz")).write_bytes(gzip.compress(b"different"))
    with pytest.raises(ValueError,match="Changed"):
        wires.review(project)


@pytest.mark.parametrize("fault",["state","external","extraction","partial","reuse","other"])
def test_refuse_mixed_evidence(tmp_path,fault):
    project,root=build(tmp_path)
    if fault=="state":
        write(root/wires.RCX/"state_out.json",{})
    if fault in ("external","extraction"):
        state=wires.load(root/wires.STA/"state_in.json")
        if fault=="external":
            write(tmp_path/"other.def",DEF)
            state["def"]=str(tmp_path/"other.def")
        else:
            state["spef"]["another"]="unknown"
        for phase in (f"{wires.RCX}/state_out.json",f"{wires.STA}/state_in.json"):
            write(root/phase,state)
    if fault in ("state","external","extraction"):
        with pytest.raises(ValueError):
            wires.capture(project)
        return
    out=wires.capture(project)
    if fault=="reuse":
        with pytest.raises(ValueError,match="new local probe"):
            wires.capture(project)
        return
    probe_reports.capture(project)
    if fault=="partial":
        data=json.loads((out/"inputs.json").read_bytes())
        data["raw"].pop(wires.PATHS[0])
        write(out/"inputs.json",data)
    else:
        write(tmp_path/"ndr-none-post.probe"/wires.STA/"state_in.json",{})
    with pytest.raises(ValueError,match="Incomplete probe|Different timing probe"):
        wires.review(project)
