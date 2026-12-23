# SPDX-License-Identifier: Apache-2.0
"""Synthetic local probe evidence and corruptions. No signoff assertions."""
import json
import pytest

from check_clock_compare import build,write
import clock_compare
import clock_local
import probe_reports


def example(tmp_path):
    project=tmp_path/"ndr-none-post/06-project-repairrouting"
    run=project/"tmp-example/runs/wokwi"
    example_sta=build(tmp_path/"model")
    timed=json.loads((example_sta/"state_out.json").read_bytes())
    timed["metrics"]["route__wirelength"]=14
    write(project/"trial-metrics.json",timed["metrics"])
    entering=json.loads((example_sta/"state_in.json").read_bytes())
    write(project/"guides/state_out.json",{"odb":"input"})
    state={"odb":"input"}
    for n,name in enumerate(("openroad-detailedrouting","odb-removeroutingobstructions",
                              "openroad-checkantennas","odb-reportdisconnectedpins",
                              "odb-reportwirelength","openroad-fillinsertion","odb-cellfrequencytables",
                              "openroad-rcx","openroad-stapostpnr"),1):
        step=run/f"{n:02}-{name}"
        write(step/"state_in.json",state)
        state={8:entering,9:timed}.get(n,{"odb":str(n)})
        write(step/"state_out.json",state)
    for f in example_sta.glob("*/*.rpt"):
        write(step/f.relative_to(example_sta),f.read_text())
    (run/"final").mkdir()
    return project


def test_provisional_raw_pins_and_terms(tmp_path):
    project=example(tmp_path)
    before={p:p.read_bytes() for p in project.rglob("*") if p.is_file()}
    probe_reports.capture(project)
    assert before=={p:p.read_bytes() for p in project.rglob("*") if p.is_file()}
    out=clock_local.with_reports(project)
    assert out["wire_um"]==14
    assert out["probe_sha256"]==clock_compare.digest(project/"trial-metrics.json")
    assert all(s["setup"]["target"]["pin"]=="b" for s in out["skew_pins"].values())
    assert out["limiting"]["hold_skew_ns"]["value"]==-1.25
    assert len(out["terms_ns"])==3
    with pytest.raises(ValueError):
        probe_reports.capture(project)


@pytest.mark.parametrize("breakage",["guide","mid","metrics","skew","missing"])
def test_reject_other_probe(tmp_path,breakage):
    project=example(tmp_path)
    if breakage=="missing":
        next(project.rglob("ws.max.rpt")).unlink()
        with pytest.raises(ValueError,match="Missing records"):
            probe_reports.capture(project)
        return
    probe_reports.capture(project)
    dest=tmp_path/"ndr-none-post.probe"
    if breakage=="guide":
        write(project/"guides/state_out.json",{"odb":"other"})
    if breakage=="mid":
        write(next(dest.glob("05-*/state_out.json")),{"odb":"other"})
    if breakage=="metrics":
        write(project/"trial-metrics.json",{})
    if breakage=="skew":
        f=next(dest.rglob("skew.min.rpt"))
        write(f,f.read_text().replace("hold skew","setup skew"))
    with pytest.raises(ValueError):
        clock_local.with_reports(project)


def test_raw_probe_cannot_supply_final_values(tmp_path):
    with pytest.raises(ValueError,match="Use --probe"):
        clock_local.read(tmp_path,"ndr-none",reports=True)
