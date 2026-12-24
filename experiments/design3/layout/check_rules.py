# SPDX-License-Identifier: Apache-2.0
"""Small samples of early and later Magic archives and deliberate inconsistencies."""
import json
import pytest
from rules import boxes, inspect, prepare, FIELD
from restore import digest, load

REPORT = """sample
----------------
distance (1)
----------------
 -1.000um 0.000um 0.003um 9.000um
 -1.000um 0.000um 0.003um 9.000um
----------------
minimum (2)
----------------
 1.015um 1.020um 1.510um 2.500um
----------------
[INFO] COUNT: 3
[INFO] Should be divided by 3 or 4
"""
LOG = "[INFO] COUNT: 3\n[INFO] DRC Checking DONE (report)\n[INFO] Saved\n"


def write(p, obj):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(obj if isinstance(obj,str) else json.dumps(obj))


def fixture(d, original=False):
    run = d/"chip/runs/wokwi"
    step = run/"55-magic-drc"
    hashes = {}
    for key in ("gds", "def"):
        p = run/"final"/key/("sample."+key)
        write(p, key)
        hashes[key] = digest(p)
    write(d/"evidence/verified.json", dict(verified_sha256=hashes))
    write(step/"state_in.json", dict(gds="/runner/sample.gds", metrics={}))
    write(step/"state_out.json", dict(metrics={FIELD: 3}))
    write(run/"final/metrics.json", {FIELD: 3})
    write(run/"resolved.json", dict(MAGIC_DRC_USE_GDS=True))
    write(step/"reports/drc.magic.rpt", REPORT)
    if original:
        write(step/"magic-drc.log", LOG)
        return step
    assert prepare(d) == "repeat"
    new = d/"chip/runs/rules/01-magic-drc"
    write(new.parent/"resolved.json", dict(MAGIC_DRC_USE_GDS=True))
    write(new/"state_in.json", load(d/"chip/rules-in.json"))
    write(new/"state_out.json", dict(metrics={FIELD: 3}))
    write(new/"magic-drc.log", LOG)
    write(new/"reports/drc.magic.rpt", REPORT)
    return new


@pytest.mark.parametrize("old", [True,False])
def test_completion(tmp_path, old):
    folder = fixture(tmp_path, old)
    if old:
        assert prepare(tmp_path) == "original"
    record = inspect(tmp_path, tmp_path)
    assert (record["repeated"], record["boxes"]) == (not old, 3)
    assert record["report_sha256"] == record["original_report_sha256"]
    assert record["log_sha256"] == digest(folder/"magic-drc.log")


def test_order_and_multiplicity():
    events = boxes(REPORT)
    assert sorted(events.values()) == [1, 2]
    lines = REPORT.splitlines()
    switched = lines[:2] + lines[7:11] + lines[2:7] + lines[11:]
    assert events == boxes("\n".join(switched))
    assert events != boxes(REPORT.replace("distance", "width"))


@pytest.mark.parametrize("wrong", ["missing", "head", "tail", "rule", "coordinate", "total", "carry",
                                   "gds", "copy", "unverified", "count", "change", "definition"])
def test_reject(tmp_path, wrong):
    step = fixture(tmp_path)
    path = step/"magic-drc.log"
    marker = step/"reports/drc.magic.rpt"
    if wrong == "missing":
        write(path, "")
    if wrong == "head":
        write(path, "\n".join(LOG.splitlines()[::-1]))
    if wrong == "tail":
        write(path, LOG.split("[INFO] Saved")[0])
    if wrong == "rule":
        write(marker, REPORT.replace("minimum", "width"))
    if wrong == "coordinate":
        write(marker, REPORT.replace("1.020", "1.021"))
    if wrong == "total":
        write(marker, REPORT.replace("COUNT: 3", "COUNT: 2"))
    if wrong in {"carry", "copy"}:
        p = step/"state_in.json"
        write(p, {**load(p), **({"metrics":{"v":1}} if wrong=="carry" else {"gds":"sample.gds"})})
    if wrong == "gds":
        write(step.parent/"resolved.json", dict(MAGIC_DRC_USE_GDS=False))
    if wrong == "unverified":
        write(tmp_path/"chip/runs/wokwi/final/gds/sample.gds", "another")
    if wrong == "definition":
        write(tmp_path/"chip/runs/wokwi/final/def/sample.def", "another")
    if wrong == "count":
        write(step/"state_out.json", dict(metrics={FIELD: 0}))
    if wrong == "change":
        write(tmp_path/"chip/runs/wokwi/final/metrics.json", {FIELD: 5})
    with pytest.raises(ValueError):
        inspect(tmp_path, tmp_path)
