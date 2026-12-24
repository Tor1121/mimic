# SPDX-License-Identifier: Apache-2.0
"""Recover actual physical repair choices and separate the two routing steps."""
import gzip
import json
from pathlib import Path

import pytest

import review_saved
from routing import save_markers


@pytest.mark.parametrize("suffix,leaves,n", [("",106,122),("-s7",0,12)])
def test_electrical_prefix(suffix,leaves,n):
    prefix = "e1-49-hosted-groups8-m1"+suffix+"-"

    def get(part):
        path = Path(__file__).parent/"routing"/(prefix+part+".gz")
        return gzip.decompress(path.read_bytes())

    flow = get("electrical.log")
    metrics = json.loads(get("trial-metrics.json"))
    names = json.loads(get("repairs.json"))["MIMIC_REPAIR_NETS"]
    result = review_saved.decisions(flow,metrics,names)
    assert result["electrical"]+result["remaining"]==names and len(names)==n
    assert len(result["corners"])==3
    assert all(row["leaf_fanout"]==leaves for row in result["corners"].values())
    with pytest.raises(ValueError,match="prefix"):
        review_saved.decisions(flow,metrics,names[1:])


def test_separate_steps(tmp_path):
    root = tmp_path/"chip/runs/wokwi"
    steps = [root/"47-project-repairrouting/tmp_A/runs/wokwi/01-openroad-detailedrouting",
             root/"48-openroad-detailedrouting"]
    raw = (b"violation type: Short\n\tsrcs: net:n1\n"
           b"\tbbox = (7.1000, 0.0000) - (7.3000, 0.2000) on Layer Metal2\n")
    assert review_saved.locations(tmp_path) is None
    for count, folder in enumerate(steps,1):
        (folder/"drt-run-0").mkdir(parents=True)
        (folder/"drt-run-0/chip.drc-5.rpt").write_bytes(raw*count)
        summary = (f"[INFO DRT-0199]   Number of violations = {count}.\n"
                   f"Viol/Layer     Metal2\nShort         {count}\n"
                   "[INFO DRT-0267] cpu time = 00:00:03, elapsed time = 00:00:01, mem\n")
        (folder/"openroad-detailedrouting.log").write_text(
            "[INFO DRT-0195] Start 0th optimization iteration.\n"+summary+
            "[INFO DRT-0195] Start 5th optimization iteration.\n"+summary)
    with (tmp_path/"periodic-markers.tar.gz").open("wb") as f:
        save_markers.save(root,f)
    result = review_saved.locations(tmp_path)
    assert {r["stage"]:r["measured"][0]["count"] for r in result}==dict(probe=1,outer=2)
