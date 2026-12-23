# SPDX-License-Identifier: Apache-2.0
"""Synthetic folder and placement controls for the job-archive reader."""
from copy import deepcopy
from hashlib import sha256
from zipfile import ZipFile

import pytest
import read_jobs as rj
from check_pilot import example
from check_reopen import same
from check_rules import write
from restore import digest, load


def manifest(key="d3-e1-49", plan=rj.assess.PLAN):
    rows = []
    for i,suite in enumerate(plan):
        name = f"result-{key}-{suite}"
        run = 11 if suite in rj.PILOT else 22
        rows.append(dict(name=name,folder=name,bytes=500,id=i+40,run=run,head=str(run)*20,
                         sha256=sha256(name.encode()).hexdigest()))
    return rows


@pytest.mark.parametrize("key",["d3-e1-49","held-d3-e1-52","d3-c2-48","held-d3-c2-51"])
def test_complete_list(key):
    expected = (key,key.split("-")[-2],int(key[-2:]),key.startswith("held-"))
    prefix,v,d,h,slots = rj.select(manifest(key)[::-1],pilot_only=False)
    assert (prefix,v,d,h)==expected and set(slots)==set(rj.assess.PLAN)
    with pytest.raises(ValueError):
        rj.select(manifest(key),pilot_only=True)
    with pytest.raises(ValueError):
        rj.select(manifest(key,rj.PILOT),pilot_only=False)


@pytest.mark.parametrize("error",[
    "short","extra","swapped","held","revision","repeated","wrong","missing","different","name",
])
def test_no_incomplete_or_mixed_set(error):
    rows = manifest()
    if error=="short":
        rows.pop()
    elif error=="extra":
        rows.append(dict(rows[-1],id=300,folder="extra",name="extra"))
    elif error=="swapped":
        rows[0]["folder"],rows[1]["folder"]=rows[1]["folder"],rows[0]["folder"]
    elif error=="held":
        rows[0]=manifest("held-d3-e1-49")[0]
    elif error=="revision":
        rows[0]["head"]="0"*40
    elif error=="repeated":
        rows[0]["id"]=rows[1]["id"]
    elif error=="wrong":
        rows[1]["folder"]=rows[1]["name"]="result-d3-e1-49-reserve"
    elif error=="missing":
        rows=manifest("d3-e1-49",rj.PILOT)
    elif error=="different":
        rows[-1]=manifest("d3-e1-50")[-1]
    else:
        rows=manifest("d3-d2-49")
    with pytest.raises(ValueError):
        rj.select(rows,pilot_only=False)


@pytest.mark.parametrize("key",["d3-c2-49","held-d3-e1-49","d3-e1-50"])
def test_not_the_pilot(key):
    with pytest.raises(ValueError,match="original E1 layout"):
        rj.select(manifest(key,rj.PILOT),pilot_only=True)


def test_both_sources_of_a_hold_pass(tmp_path,monkeypatch):
    monkeypatch.setattr(rj,"HERE",tmp_path)
    route,doc = same()
    route["power"]["resumed"] = doc["power"]["resumed"] = False
    base = tmp_path/"evidence"/"e1-49.json"
    write(base,dict(route,archive=dict(name="d3-e1-49-reports")))
    later,record = deepcopy(route),deepcopy(doc)
    later["power"]["resumed"] = record["power"]["resumed"] = True
    later["reported_views"]["def"]=record["verified_sha256"]["def"]="a"*64
    record.update(ordinary=doc,selection={})
    later["archive"]=dict(name="held-d3-e1-49-reports")
    write(tmp_path/"evidence"/"held-e1-49.json",later)
    rj.compare_layout("held-d3-e1-49","e1",49,True,record)
    with pytest.raises(ValueError):
        rj.compare_layout("d3-e1-49","e1",49,False,record)
    doc["verified_sha256"]["def"]="b"*64
    with pytest.raises(ValueError,match="Different def"):
        rj.compare_layout("held-d3-e1-49","e1",49,True,record)


def test_crossed_folders(tmp_path):
    rows = manifest(plan=rj.PILOT)
    *_,slots = rj.select(rows,pilot_only=True)
    for suite,name in slots.items():
        write(tmp_path/name/suite/"finished",suite)
        write(tmp_path/name/suite/"verified.json",dict(source=42))
        write(tmp_path/name/"post-suites.json",list(rj.assess.PLAN))
    rj.read_results(tmp_path,slots)
    write(tmp_path/slots["physical"]/"precheck"/"finished","precheck")
    with pytest.raises(ValueError,match="extra check"):
        rj.read_results(tmp_path,slots)


def test_two_archives_never_issue_a_certificate(tmp_path,monkeypatch):
    monkeypatch.setattr(rj,"HERE",tmp_path)
    verified,physical,pre = example(tmp_path)
    doc = load(verified)
    corners = {c:dict(setup_ns=1,hold_ns=.25) for c in rj.reopen.change.CORNER}
    doc.update(corners=dict(corners,sta_sha256="7"*64))
    for f in (verified, physical/"verified.json",pre/"verified.json"):
        write(f,doc)
    trial = dict(doc,archive=dict(name="d3-e1-49-reports"),tool_exit=0,phase="post-route",
                 sta_sha256="7"*64,corners=corners,metrics=doc["timing"],reported_views=doc["verified_sha256"])
    write(tmp_path/"evidence"/"e1-49.json",trial)
    rows = manifest(plan=rj.PILOT)
    for i,source in enumerate((physical,pre)):
        path = tmp_path/(rows[i]["name"]+".zip")
        with ZipFile(path,"x") as output:
            for f in source.parent.rglob("*"):
                if f.is_file():
                    output.write(f,f.relative_to(source.parents[1]))
        rows[i].update(bytes=path.stat().st_size,sha256=digest(path))
    result = rj.run(rows,tmp_path,tmp_path,pilot_only=True,external=verified)
    assert result["scope"]=="pilot physical review only"
    assert len(result["precheck"])==10 and result["overlaps"]==12
    assert "grade" not in result
    rows[-1]["sha256"]="0"*64
    with pytest.raises(ValueError,match="Different ZIP digest"):
        rj.run(rows,tmp_path,tmp_path,pilot_only=True)
