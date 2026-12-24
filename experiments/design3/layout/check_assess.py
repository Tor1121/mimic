# SPDX-License-Identifier: Apache-2.0
"""Generated fixtures only. No synthetic result is used for a decision."""
from hashlib import sha256
import json
from pathlib import Path
import xml.etree.ElementTree as et

import pytest

from assess import decide, grade, IDENTITY
from certify import certify, prechecks, pins, LAB
from check_rules import LOG, REPORT
from reserve.decision import SLOW, FAST, TYP, VIEWS
from restore import digest


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data))


def sha(text):
    return sha256(text.encode()).hexdigest()


def fixture(d, n=49, hold=.15, setup=.5):
    src = IDENTITY["variants"]["c2"]
    views = {k: sha(k+str(n)) for k in ("def", "nl", "odb", "lef", "gds", "sdc")}
    row = dict(request=n, initial=n, setup_ns=setup, hold_ns=hold, cells=42, macro_um2=80,
               area_um2=12345, wire_um=12, nl_sha256=views["nl"], def_sha256=views["def"],
               disconnected=1, VPWR_connected=True, VGND_connected=True, VPWR_mV=.1, VGND_mV=.2,
               magic__drc_error__count=3)
    for key in ("drc", "open", "antenna", "antenna_pins", "slew", "cap", "fanout", "setup_fail",
                "hold_fail", "grid", "design__lvs_error__count", "magic__illegal_overlap__count"):
        row[key] = 0
    corners = dict(nl_sha256=views["nl"], sta_sha256=sha("timing"))
    for corner in SLOW, TYP, FAST:
        corners[corner] = dict(setup=0, hold=0, slew=0, cap=0, fanout=0, unexplained=0,
                               setup_ns=setup if corner == SLOW else setup+1.,
                               hold_ns=hold if corner == FAST else hold+1.)
    info = dict(timing=row, variant="c2", source=src["src"], staged_tree=src["tree"], clock_ns=20.833333,
                verified_sha256=views, librelane_status=0, corners=corners, requested=n,
                initial=n, reported_checks=dict(measure=0, latches=0))
    put(d/"post-suites.json", ["physical", "gate", "logic", "precheck"])
    for key in ("physical", "gate", "logic", "precheck"):
        put(d/key/"verified.json", info)
        put(d/key/"finished", key)
    logic = d/"logic"
    put(logic/"equivalence.sha256", views["nl"]+"  synthetic.nl.v")
    for key in ("zero", "one"):
        put(logic/(key+".cec"), "Networks are equivalent")
    put(logic/"wrong.cec", "Networks are NOT EQUIVALENT")
    physical = d/"physical"
    put(physical/"magic-drc.log", LOG)
    put(physical/"drc.magic.rpt", REPORT)
    put(physical/"rules.json", dict(log_sha256=sha(LOG), report_sha256=sha(REPORT), boxes=3,
                                    def_sha256=views["def"], gds_sha256=views["gds"]))
    put(physical/"boxes.log", "3 inside a macro's outline, 0 outside")
    put(physical/"overlaps.log", "0 overlap entries,")
    put(physical/"latches.log", "2963 latches\nPASS\n")
    put(physical/"supply.log", "sample: 22 supply stripes on its columns, 9 stretches of stripe over empty space")
    put(d/"grid.json", dict(grid=0, VPWR=0, VGND=0, odb_sha256=views["odb"], sdc_sha256=views["sdc"]))
    put(d/"precheck/submission.sha256", "\n".join(v+"  test."+k for k, v in views.items()))
    tests = et.Element("testsuite")
    for name in prechecks.REQUIRED:
        et.SubElement(tests, "testcase", name=name)
    et.ElementTree(tests).write(d/"precheck/results.xml")
    g = d/"gate/pins"
    checks = {}
    for key in ("chip", "features"):
        if key == "chip":
            modules = pins.SUITES["chip"][0].split(",")
            names = []
            import ast
            for mod in modules:
                module = ast.parse((LAB.parents[1]/"test"/(mod+".py")).read_text())
                for node in module.body:
                    if isinstance(node, ast.AsyncFunctionDef) and any(
                            ast.unparse(tag).startswith("cocotb.test(") for tag in node.decorator_list):
                        names.append(mod+"."+node.name)
        else:
            names = json.loads((LAB/"checks/evidence/c2-package.json").read_bytes())["checks"][key]["cases"]
        test = et.Element("testsuite")
        for full in names:
            mod, name = full.split(".")
            et.SubElement(test, "testcase", classname=mod, name=name, sim_time_ns="1")
        put(g/(key+".log"), "synthetic")
        xml = g/(key+".xml")
        et.ElementTree(test).write(xml)
        checks[key] = dict(pins.receipt(xml, sorted(names)), log_sha256=sha("synthetic"))
    put(g/"receipt.json", dict(storage="gates", nl_sha256=views["nl"], checks=checks))
    return d


def test_complete(tmp_path):
    rows = [certify(fixture(tmp_path/str(n), n, h)) for n, h in zip(range(49, 53), (.15, .31, .33, .30))]
    assert all(r["checks"]["routed_gate"] == 64 for r in rows)
    assert not decide(rows[:2])["physical_bar"]
    exact = decide(rows[:3])
    assert exact["physical_bar"] and not exact["preferred"] and exact["recommended"] == 2
    preferred = decide(rows)
    assert preferred["physical_bar"] and preferred["preferred"] and preferred["selection"] == (1, 2, 3)
    rows[0]["initial"] = rows[1]["initial"]
    assert not decide(rows[:3])["physical_bar"]
    rows[0]["src"] = IDENTITY["variants"]["d2"]["src"]
    with pytest.raises(ValueError, match="one source"):
        decide(rows)


@pytest.mark.parametrize("key,corner,value,expected", [
    ("hold_ns", FAST, .149999999999, "positive only"),
    ("setup_ns", SLOW, .499999999999, "positive only"),
    ("hold_ns", FAST, 0., "timing failed"),
    ("setup_ns", SLOW, -.01, "timing failed"),
    ("hold_ns", FAST, .299999999, "floor"),
    ("hold_ns", FAST, .300000000, "preferred"),
])
def test_full_precision(tmp_path, key, corner, value, expected):
    row = certify(fixture(tmp_path))
    row[key] = row["corners"][corner][key] = value
    assert grade(row) == expected


@pytest.mark.parametrize("key", ["slew", "open", "design__lvs_error__count", "hold_fail", "antenna",
                                 "magic__illegal_overlap__count", "cap", "grid", "setup_fail", "drc"])
def test_bad_metric(tmp_path, key):
    row = certify(fixture(tmp_path))
    row[key] = 1
    assert grade(row) == "check failed"


@pytest.mark.parametrize("key", ["sdc", "def", "gds", "nl", "odb"])
def test_different_file(tmp_path, key):
    row = certify(fixture(tmp_path))
    row["views"][key] = sha("changed")
    with pytest.raises(ValueError):
        grade(row)


@pytest.mark.parametrize("file,old,new", [
    ("gate/pins/chip.xml", "identity_and_reset_values", "wrong_case"),
    ("gate/pins/chip.log", "synthetic", "other"), ("gate/finished", "gate", "logic"),
    ("physical/boxes.log", "0 outside", "1 outside"), ("physical/overlaps.log", "0 overlap", "10 overlap"),
    ("physical/magic-drc.log", "Saved", "Stopped"), ("precheck/results.xml", "Pin check", "Unknown"),
    ("logic/zero.cec", "equivalent", "unmatched"), ("logic/wrong.cec", "NOT ", ""),
    ("logic/verified.json", '"c2"', '"d2"'), ("grid.json", '"VPWR": 0', '"VPWR": 1'),
])
def test_corrupt_evidence(tmp_path, file, old, new):
    folder = fixture(tmp_path)
    path = folder/file
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
    with pytest.raises(ValueError):
        certify(folder)


def test_delayed(tmp_path):
    row = certify(fixture(tmp_path))
    inputs = {k: sha(k) for k in VIEWS}
    inputs["sdc"] = row["views"]["sdc"]
    row["ordinary"] = dict(source=row["src"], requested=49, initial=49, verified_sha256=inputs)
    row["selection"] = dict(src=row["src"], base=row["staged_tree"], request=49,
                            selected=1, report_hashes={str(i): sha(str(i)) for i in range(6)},
                            inputs_sha256=dict(inputs))
    row["compare"] = dict(positions_checked=100, original_cells_checked=100, pins_checked=1, added={"buffer":1})
    assert grade(row) == "floor"
    row["selection"]["inputs_sha256"]["def"] = sha("different layout")
    with pytest.raises(ValueError):
        grade(row)


@pytest.mark.parametrize("corner,field", [(TYP, "hold_ns"), (TYP, "setup_ns"),
                                          (SLOW, "hold_ns"), (FAST, "setup_ns")])
def test_unexpected_worst_corner(tmp_path, corner, field):
    row = certify(fixture(tmp_path, hold=.35, setup=.6))
    assert grade(row) == "preferred"
    row["corners"][corner][field] = .149999999
    assert grade(row) == "positive only"
    row["corners"][corner][field] = 0
    assert grade(row) == "timing failed"
    for broken in (float("nan"), float("inf"), "0.4", None, True):
        row["corners"][corner][field] = broken
        with pytest.raises(ValueError, match="corner"):
            grade(row)


def test_choose_by_actual_minimum(tmp_path):
    rows = [certify(fixture(tmp_path/str(n), n, hold=h)) for n, h in
            zip(range(47, 51), (.45, .35, .38, .4))]
    rows[0]["corners"][SLOW]["hold_ns"] = .16
    rows[3]["corners"][TYP]["hold_ns"] = .31
    rows[1]["corners"][FAST]["setup_ns"] = .51
    result = decide(rows)
    assert result["selection"] == (1, 2, 3) and result["recommended"] == 2
    assert result["minimum_hold_ns"] == .31 and result["minimum_setup_ns"] == .5


def test_explicit_plan(tmp_path):
    root = fixture(tmp_path)
    path = root/"post-suites.json"
    base = json.loads(path.read_bytes())
    for plan in (base + ["links"], base[:-1], base + ["fake"], base + ["gate"]):
        put(path, plan)
        with pytest.raises(ValueError):
            certify(root)
    put(path, base)
    put(root/"ext/post-suites.json", base + ["overlay"])
    with pytest.raises(ValueError, match="conflicting"):
        certify(root)


@pytest.mark.parametrize("name", ["overlay", "links", "return", "additional", "pair", "gate"])
def test_failed_extra_check(tmp_path, name):
    root = fixture(tmp_path)
    put(root/"extra"/name/"verified.json", (root/"gate/verified.json").read_text())
    with pytest.raises(ValueError, match="Unfinished"):
        certify(root)


def test_workflow_has_whole_plan():
    plan = Path(__file__).with_name("post-suites.json").read_text().strip()
    workflow = LAB.parents[1]/".github/workflows/design3.yaml"
    assert workflow.read_text().count("'"+plan+"'") == 1


@pytest.mark.parametrize("base", [True, False])
@pytest.mark.parametrize("missing", ["guides", "guide_plan", "checked_capture"])
def test_partial_inspection(tmp_path, base, missing):
    folder = fixture(tmp_path)
    for path in folder.rglob("verified.json"):
        record = json.loads(path.read_bytes())
        affected = record.setdefault("ordinary", {"reported_checks": {}}) if base else record
        if missing != "guides":
            affected["reported_checks"]["guides"] = 0
        if missing != "guide_plan":
            affected["guide_plan"] = {"checked_capture": missing != "checked_capture"}
        put(path, record)
    with pytest.raises(ValueError, match="Missing independent inspection"):
        certify(folder)
