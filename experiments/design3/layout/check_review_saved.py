# SPDX-License-Identifier: Apache-2.0
"""Distinguish partial passes and proposed edits from completed ones."""
import pytest

from review_saved import inspect, plan, progress, timing


def test_separate_passes():
    log = ("Number of violations = 999.\nStart detail routing.\n"
           "[INFO DRT] Number of violations = 47.\n"
           "Completing 100% with 10 violations\nNumber of violations = 11.\n"
           "Start detail routing.\nNumber of violations = 3")
    assert progress(log) == [dict(summary_count=2,markers=[47,11]),dict(summary_count=0,markers=[])]


def test_clock_in_proposal():
    opts = dict(MIMIC_REPAIR_NETS=["clknet_leaf_0_clk_regs","net2"], MIMIC_HOLD_PINS=[],
                MIMIC_REPAIR_SIZES=["inst","old","new"])
    result = plan(opts)
    assert result["nets"] == opts["MIMIC_REPAIR_NETS"]
    assert result["sizes"]==1 and result["hold_pins"]==0
    with pytest.raises(ValueError):
        plan(opts | dict(MIMIC_REPAIR_SIZES=["inst","old"]))


def test_report_only_measured_fields():
    observed = {"clock__skew__worst_setup__corner:nom_slow":-0.4,"route__drc_errors":0}
    assert timing(observed | {"midpoint":13}) == observed


def test_reject_two_runs_before_fetch(tmp_path):
    rows = []
    for i,name in enumerate(("d3-e1-49-reports","d3-e1-49-diagnostics"),1):
        rows.append(dict(folder=name,name=name,id=i,run=i,head="a"*40,bytes=1,sha256="b"*64))
    with pytest.raises(ValueError,match="Distinct builds"):
        inspect({"archives":rows},tmp_path,False)
