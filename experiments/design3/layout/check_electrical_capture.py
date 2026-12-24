# SPDX-License-Identifier: Apache-2.0
"""Exercise the independent capture with a real staged planner and small input files."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

import probe_electrical as probe


@pytest.fixture
def project(tmp_path):
    root=Path(__file__).resolve().parents[3]
    chip=tmp_path/"chip"
    planner=chip/"verif/layout/electrical.py"
    planner.parent.mkdir(parents=True)
    shutil.copyfile(root/"verif/layout/electrical.py",planner)
    patch=root/"experiments/design2/combined/memory-pin.patch"
    subprocess.run(["git","apply","--include=verif/layout/electrical.py",str(patch)],cwd=chip,check=True)
    trial=chip/"runs/test-post/06-project-repairrouting"
    work=trial/"tmp-trial/runs/wokwi"
    stage=work/probe.STA
    lengths=work/probe.LENGTHS
    lengths.parent.mkdir(parents=True)
    lengths.write_text("net,length_um\nclknet_leaf_0_clk_regs,100\nx,25\n")
    nl=work/"06-openroad-fillinsertion/test.nl.v"
    nl.parent.mkdir()
    nl.write_text("sg13cmos5l_buf_2 clkbuf_leaf_0_clk_regs (.A(clk), .X(clknet_leaf_0_clk_regs));\n"
                  "sg13cmos5l_buf_1 cell0 (.A(data), .X(x));\n")
    metrics={}
    for c in ("nom_slow_1p08V_125C","nom_fast_1p32V_m40C","nom_typ_1p20V_25C"):
        (stage/c).mkdir(parents=True)
        (stage/c/"checks.rpt").write_text(
            "max slew\ncell0/X 1 3 -2 (VIOLATED)\n"
            "max fanout\nclkbuf_leaf_0_clk_regs/X 8 14 -6 (VIOLATED)\n")
        for k,v in [("fanout",1),("slew",1),("cap",0)]:
            metrics[f"design__max_{k}_violation__count__corner:{c}"]=v
    state=json.dumps(dict(metrics=metrics,nl=str(nl)))
    (stage/"state_out.json").write_text(state)
    mirror=chip/"runs/test-post.probe"/probe.STA
    mirror.mkdir(parents=True)
    (mirror/"state_out.json").write_text(state)
    (trial/"trial-metrics.json").write_text(json.dumps(metrics))
    (work/"final").mkdir()
    return trial


def test_replay(project):
    output=probe.capture(project)
    result=probe.review(project)
    assert result["proposed"]==["clknet_leaf_0_clk_regs","x"]
    assert list(result["clock_leaves"].values())==[1,1,1]
    assert result["trace"].count("14/8  0 diodes  clkbuf_leaf_0_clk_regs/X")==3
    with pytest.raises(ValueError):
        probe.capture(project)
    (output/"runs/wokwi"/probe.LENGTHS).write_text("")
    with pytest.raises(ValueError,match="captured files"):
        probe.review(project)


def test_other_metrics(project):
    probe.capture(project)
    (project/"trial-metrics.json").write_text("{}")
    with pytest.raises(ValueError,match="measured metrics"):
        probe.review(project)


def test_foreign_netlist(project):
    state=project/"tmp-trial/runs/wokwi"/probe.STA/"state_out.json"
    state.write_text(json.dumps(dict(nl=str(project/"outside.nl.v"))))
    with pytest.raises(ValueError,match="netlist"):
        probe.capture(project)
