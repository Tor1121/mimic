# SPDX-License-Identifier: Apache-2.0
"""Distinguish an exported first pass from completed native checks and later reroutes."""
import gzip
import json

import pytest

from check_clock_compare import build,write
from check_marker_grid import SHORT
from check_probe_first import setup
import clock_compare as cc
import clock_first
import probe_first as first
import probe_first_sta as replay


def sample(root):
    post=root/"ndr-none-post"
    project=post/"06-project-repairrouting"
    step=project/"tmpAB"/"runs"/"wokwi"/"01-openroad-detailedrouting"
    paths=dict(config=step/"config.json", resolved=post/"resolved.json", state=step/"state_in.json",
               commands=step/"COMMANDS", guides=project/"guides/state_out.json",
               odb=step/"drt-run-0/example.odb", drc=step/"drt-run-0/example.drc")
    for k in ("config","resolved"):
        write(paths[k],setup())
    for k in ("guides","state"):
        write(paths[k],dict(odb="original.odb"))
    write(paths["commands"],"openroad /x/openroad/drt.tcl\n")
    write(paths["odb"],"pass zero")
    write(paths["drc"],"")
    archive=root/"ndr-none-post.first"
    data=first.save(paths,archive)
    write(archive/"capture.json",dict(files=data, drt_script=first.SCRIPT, variant="ndr-none"))
    return archive,project


def test_copy(tmp_path):
    archive,project=sample(tmp_path)
    out=tmp_path/"other"
    assert replay.unpack(archive,out)==(project,"ndr-none")
    assert (out/"odb").read_bytes()==b"pass zero"
    assert (out/"drc").read_bytes()==b""
    with pytest.raises(FileExistsError):
        replay.unpack(archive,out)


@pytest.mark.parametrize("change",["config","odb","state","guides","drc","commands","resolved"])
def test_modified_copy(tmp_path,change):
    archive,_=sample(tmp_path)
    (archive/(change+".gz")).write_bytes(gzip.compress(b"substitute"))
    with pytest.raises(ValueError,match="Corrupt capture"):
        replay.unpack(archive,tmp_path/"other")


@pytest.mark.parametrize("change",["variant","script","next","missing","different guides","other step"])
def test_wrong_stage(tmp_path,change):
    archive,project=sample(tmp_path)
    path=archive/"capture.json"
    doc=json.loads(path.read_text())
    if change=="variant":
        doc["variant"]="original"
    if change=="script":
        doc["drt_script"]="0"*64
    if change=="next":
        odb=doc["files"]["odb"]
        odb["source"]=odb["source"].replace("drt-run-0","drt-run-1")
    if change=="missing":
        del doc["files"]["drc"]
    if change=="different guides":
        write(project/"guides/state_out.json",dict(odb="other.odb"))
    if change=="other step":
        doc["files"]["state"]["source"]=str(tmp_path/"other/step/state.json")
    write(path,doc)
    with pytest.raises(ValueError):
        replay.unpack(archive,tmp_path/"other")


def test_comparison_scope(tmp_path):
    a,b=tmp_path/"a",tmp_path/"b"
    build(a,"original")
    build(b)
    rows=cc.read(a),cc.read(b)
    with pytest.raises(ValueError,match="antenna repair stages"):
        cc.compare(rows[0],rows[1]|dict(first_sha256="a"*64))
    assert cc.compare(*[r|dict(first_sha256=str(i)*64) for i,r in enumerate(rows)])["hold_delta_ns"]==.125


def test_independent_marker_source():
    start="[INFO DRT-0195] Start 0th optimization iteration.\n"
    clean="[INFO DRT-0199] Number of violations = 0.\n"
    dirty="[INFO DRT-0199] Number of violations = 1.\nViol/Layer Metal2\nShort   1\n"
    tail="[INFO DRT-0267] cpu time = 00:00:04, elapsed time = 00:00:02, memory = 7.0 (MB).\n"
    short=start+dirty+tail
    complete=short+start.replace("0th","59th")+dirty+tail
    assert clock_first.markers(start+clean+tail,b"")["grid"]["count"]==0
    assert clock_first.markers(complete+start+clean+tail,SHORT)["grid"]["count"]==1
    for text,data in ((start,SHORT),(short,SHORT),(complete,b""),(start+clean+tail,SHORT)):
        with pytest.raises(ValueError):
            clock_first.markers(text,data)
