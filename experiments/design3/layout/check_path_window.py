# SPDX-License-Identifier: Apache-2.0
"""The printed fast paths cannot justify removing delay gates."""
from pathlib import Path
from zipfile import ZipFile

import pytest

import path_window as windows
from restore import load
from route_failure import TAG

HERE = Path(__file__).resolve().parent/"routing"
POST = load(HERE/(TAG+"-failure.json"))
DOC = load(HERE/(TAG+"-paths.json"))


def test_matches_trial():
    assert DOC["archives"]==[r for r in POST["archives"] if r["name"].endswith(("-reports","-paths"))]
    assert DOC["sta"]==POST["timing"]["sta_sha256"]
    assert DOC["profile"]==POST["timing"]["profile"]=="groups8-m1-s7"
    for corner,metrics in POST["timing"]["corners"].items():
        for mode,field in windows.hold_paths.SPECS:
            report = DOC["reports"][corner][mode]
            assert set(report["groups"])=={"clk","asynchronous"}
            assert all(item["paths"]==1000 for item in report["groups"].values())
            assert min(item["min_ns"] for item in report["groups"].values())==pytest.approx(
                metrics[field],abs=0.000001)
    assert DOC["reports"][windows.SLOW]["max"]["below"]=={
        "0.15":6,"0.3":15,"0.5":20,"0.65":25,"1.0":38}
    assert DOC["reports"][windows.FAST]["min"]["below"]["0.15"]==0


def test_all_saved_paths():
    records = {"max":{},"min":{}}
    with ZipFile(HERE/(TAG+"-paths.zip")) as z:
        for name in z.namelist():
            mode,tail = name.split("/")
            p = windows.path_record(z.read(name))
            assert p["end"]==tail.removesuffix(".rpt")+"/D"
            assert p["end"] not in records[mode]
            records[mode][p["end"]] = p
    assert records==DOC["paths"]
    assert windows.select(records)=={k:DOC[k] for k in ("launches","delay_use")}
    assert len(records["max"])==sum(v["slack_ns"]<.50 for v in records["max"].values())==20
    assert sum(v["slack_ns"]<.30 for v in records["min"].values())==16
    assert DOC["launches"]=={"u_core.g_sm[3].pc[2]":3,"u_core.g_sm[2].pc[0]":3,
                            "u_core.g_sm[1].pc[0]":2,"u_core.u_crc.setb":12}
    worst=min(records["max"].values(),key=lambda v:v["slack_ns"])
    assert worst["start"]+"/D"==worst["end"]=="_51370_/D"
    assert len(worst["delay_ns"])==7 and sum(worst["delay_ns"].values())==pytest.approx(5.237567)
    assert len(DOC["delay_use"])==38
    assert sum(v["worst_fast_ns"] is None for v in DOC["delay_use"].values())==32
    assert worst["end"] not in records["min"]
    assert DOC["delay_use"]["hold21189"]==dict(
        slow_paths=3,printed_fast_paths=1,worst_slow_ns=.027377,worst_fast_ns=.363056)


def test_truncated_path():
    with ZipFile(HERE/(TAG+"-paths.zip")) as z:
        raw=z.read("max/_51370_.rpt")
    with pytest.raises(ValueError,match="delay count"):
        windows.path_record(raw.replace(b"hold21501/A (sg13cmos5l_dlygate",b"hold21501/A (sg13cmos5l_buf",1))
    with pytest.raises(ValueError,match="data arrival"):
        windows.path_record(raw.split(b"data arrival time")[0])
