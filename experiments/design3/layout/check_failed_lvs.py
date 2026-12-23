# SPDX-License-Identifier: Apache-2.0
"""Bind the physical rejection to the extraction that also produced the positive slack."""
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest

import clock_compare
import macro_feedback as mf
import power
import route_failure as failure
from restore import digest, load

HERE = Path(__file__).resolve().parent
STEM = HERE/"routing"/failure.TAG
DEF = HERE/"feedback_cases/geometry.def"
DATA = load(STEM.with_name(failure.TAG+"-failure.json"))


@pytest.fixture(scope="module")
def report(tmp_path_factory):
    out = tmp_path_factory.mktemp("late")
    archive = STEM.with_name(failure.TAG+"-failure.zip")
    assert DATA["archives"][:2] == load(STEM.with_name(failure.TAG+"-archives.json"))
    assert {r["run"] for r in DATA["archives"]} == {failure.RUN}
    assert {r["id"] for r in DATA["archives"]} == {17714565112,17714390649,17713711455,17713637805}
    assert len({r["head"] for r in DATA["archives"]}) == 1
    with ZipFile(archive) as z:
        assert sorted(z.namelist())==sorted(DATA["sha256"])
        for name in z.namelist():
            path = out/name
            assert path.resolve().is_relative_to(out)
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(z.read(name))
            assert digest(path)==DATA["sha256"][name]
    assert failure.select(out)=={k:out/k for k in DATA["sha256"]}
    return out


def test_power_and_timing(report):
    row = failure.check_source(report)
    assert row==DATA["timing"]
    assert row["drc"]==0
    assert 0 < row["setup_ns"] < .5
    assert .15 <= row["hold_ns"] < .3
    assert row["setup_ns"]==pytest.approx(.02737721238)
    assert row["hold_ns"]==pytest.approx(.24336466864)
    assert row["limiting"]["setup_skew_ns"]["value"]==pytest.approx(1.2188088661)
    assert row["limiting"]["hold_skew_ns"]["value"]==pytest.approx(-.8994202304)
    timed = power.output(power.step(report,"openroad-stapostpnr"))
    assert failure.check_power(report,timed)==DATA["power"]==dict(
        grid={"grid":0,"VPWR":0,"VGND":0},drop_mv={"VPWR":.187,"VGND":.132})
    assert DATA["groups"]==power.group_placement(report)
    assert all(timed["metrics"][k]==v for k,v in DATA["metrics"].items())
    assert DATA["metrics"]["antenna__violating__nets"]==DATA["metrics"]["antenna__violating__pins"]==0
    repair = power.step(report,"project-repairrouting")
    assert DATA["trial"]==clock_compare.corner_metrics(load(repair/"trial-metrics.json"))
    proposed = load(repair/"repairs.json")
    nets = proposed["MIMIC_REPAIR_NETS"]
    assert not any(n.startswith("clk") for n in nets)
    assert DATA["repair"]==dict(signals=len(nets),holds=len(proposed["MIMIC_HOLD_PINS"]),
                                sizes=len(proposed["MIMIC_REPAIR_SIZES"])//3)==dict(signals=12,holds=0,sizes=60)


def test_lvs_rejection(report):
    lvs = power.step(report,"netgen-lvs")
    extraction = power.step(report,"magic-spiceextraction")
    assert power.output(extraction)["spice"]==load(lvs/"state_in.json")["spice"]
    assert not (lvs/"state_out.json").exists()
    raw = (lvs/"reports/lvs.netgen.json").read_text()
    text = (lvs/"reports/lvs.netgen.rpt").read_text()
    assert failure.check_raw(text,raw)==DATA["lvs"]==dict(
        devices=[44087,44087],nets=[37076,44016],final="Top level cell failed pin matching.",
        parser=r"Invalid \escape: line 102369 column 54 (char 2526589)")
    with pytest.raises(ValueError,match="invalid Netgen escape"):
        failure.check_raw(text,"{}")
    with pytest.raises(ValueError,match="top-level failure"):
        failure.check_raw(text.replace("37076","44016"),raw)


def test_pre_repair_geometry(report):
    original = load(report/"repair.json")["state_in"]
    entries = DATA["overlaps_before"]
    extract = power.step(report,"magic-spiceextraction")
    feedback = extract/"feedback.txt"
    assert entries["def_sha256"]==original["def"]!=load(report/"timed-hashes.json")["def"]
    assert digest(DEF)==DATA["projection"]!=original["def"]
    assert entries["stretches"]==9 and entries["entries"]==13
    assert mf.inspect(mf.ORIGINAL,DEF,feedback,13)==dict(entries,def_sha256=digest(DEF))
    with pytest.raises(ValueError,match="Unrelated overlap evidence"):
        mf.bind(entries,13,load(report/"timed-hashes.json")["def"],digest(feedback))
    drc = power.step(report,"magic-drc")/"reports/drc.magic.rpt"
    out = subprocess.run([sys.executable,"-B",mf.ORIGINAL/"macro_supply.py","drc",DEF,drc,
                          mf.ORIGINAL/mf.MAP],stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    assert out.returncode==1
    assert out.stdout==STEM.with_name(failure.TAG+"-outside.log").read_bytes()
    assert b"115237 inside a macro's outline, 233992 outside" in out.stdout
    magic = DATA["magic"]
    assert magic["total"]==349229==power.output(extract)["metrics"]["magic__drc_error__count"]
    assert magic["inside"]==115237
    assert magic["outside"]==sum(v for k,v in magic["counts"].items() if k.startswith("Metal1 "))==233992
    assert all((str(v)+"  "+k).encode() in out.stdout for k,v in magic["counts"].items())
