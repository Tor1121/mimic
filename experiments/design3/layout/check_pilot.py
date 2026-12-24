# SPDX-License-Identifier: Apache-2.0
"""Synthetic review archives with real extraction markers. No layout claim."""
from gzip import compress
from hashlib import sha256
from pathlib import Path

import pytest

import assess
from check_rules import LOG, REPORT, write
import dev4
import macro_feedback as mf
import pilot
from prechecks import REQUIRED
from restore import digest, load


def example(base):
    info = assess.LAB.parents[1]/"info.yaml"
    root = Path(__file__).resolve().parent
    physical, pre = (base/s/"results"/s for s in ("physical", "precheck"))
    for folder in (physical, pre):
        write(folder/"finished", folder.name+"\n")
        write(folder.parent/"post-suites.json", list(assess.PLAN))
    design = root/"feedback_cases/geometry.def"
    feedback = root/"feedback_cases/c2-dev4-feedback.txt"
    checked = mf.inspect(mf.ORIGINAL, design, feedback, 12)
    doc = assess.IDENTITY["variants"]["e1"]
    views = {k: sha256(k.encode()).hexdigest() for k in ("odb", "sdc", "lef", "nl", "gds")}
    views["def"] = digest(design)
    tool = dev4.identify()
    grid = dict(odb_sha256=views["odb"], sdc_sha256=views["sdc"], VPWR=0, VGND=0, grid=0)
    power = dict(toolchain=tool, resumed=False, overlap_review=checked, initial_grid=0, lvs_errors=0,
                 grid=grid, feedback_sha256=digest(feedback), illegal_overlaps=12,
                 ir_sha256="a"*64, lvs_sha256="b"*64)
    timing = dict(VGND_connected=True, VPWR_connected=True, VPWR_mV=3, VGND_mV=4,
                  magic__illegal_overlap__count=12, magic__drc_error__count=3, antenna=0,
                  antenna_pins=0, open=0, disconnected=0, drc=0, design__lvs_error__count=0,
                  def_sha256=views["def"])
    checks = dict.fromkeys("measure corners latches supply macro_drc overlaps completion power".split(), 0)
    verified = base/"verified.json"
    record = dict(toolchain=tool, variant="e1", requested=49, initial=49.0, clock_ns=20.833333,
                  source=doc["src"], staged_tree=doc["tree"], librelane_status=0, reported_checks=checks,
                  power=power, verified_sha256=views, timing=timing)
    for p in (verified, physical/"verified.json", pre/"verified.json"):
        write(p, record)
    write(pre/"names.json", list(REQUIRED))
    write(pre/"results.xml", "<testsuite>"+"".join(f'<testcase name="{n}"/>' for n in REQUIRED)+"</testsuite>")
    top = "tt_um_tor1121_mimic"
    write(pre/"submission.sha256", f"{digest(info)}  /input/info.yaml\n" +
          "".join(f"{views[key]}  /input/{top}.{ext}\n" for key,ext in
                  (("gds","gds"),("lef","lef"),("nl","v"))))
    write(physical.parent/"grid.json", grid)
    write(physical/"latches.log", "2963 latches\nPASS\n")
    write(physical/"supply.sha256", f'{tool["lef_sha256"]}  /a.lef\n{mf.GDS}  /a.gds\n{mf.MAP_HASH}  /{mf.MAP}\n')
    write(physical/"supply.log", "SRAM: 22 supply stripes on its columns, 9 stretches of stripe over empty space")
    write(physical/"magic-drc.log", LOG)
    write(physical/"drc.magic.rpt", REPORT)
    write(physical/"rules.json", dict(log_sha256=digest(physical/"magic-drc.log"),
                                      report_sha256=digest(physical/"drc.magic.rpt"), boxes=3,
                                      def_sha256=views["def"], gds_sha256=views["gds"]))
    write(physical/"boxes.log", "3 inside a macro's outline, 0 outside")
    write(physical/"overlaps.log",
          "12 overlap entries, on 9 stretches of supply stripe over a macro's blockage where its layout is empty\n")
    (physical/"checked.def.gz").write_bytes(compress(design.read_bytes(), mtime=0))
    (physical/"feedback.txt").write_bytes(feedback.read_bytes())
    return verified, physical, pre


def test_two_checks_only(tmp_path):
    verified, physical, pre = example(tmp_path)
    result = pilot.pilot(verified, physical.parents[1], pre.parents[1])
    assert result["scope"]=="pilot physical review only"
    assert len(result["precheck"])==10 and result["overlaps"]==12
    assert "grade" not in result and "post_suites" not in result


@pytest.mark.parametrize("fault", ["other", "failed", "unfinished", "changed", "repeated", "wrong name",
                                   "unreviewed", "grid", "antenna", "power", "old", "lef"])
def test_changed_review(tmp_path, fault):
    verified, physical, pre = example(tmp_path)
    inputs = pre/"submission.sha256"
    row = load(verified)
    if fault=="other":
        write(physical/"verified.json", dict(row, requested=50))
    if fault=="failed":
        xml = pre/"results.xml"
        write(xml, xml.read_text().replace("/>", "><failure/></testcase>", 1))
    if fault=="unfinished":
        write(pre/"finished", "")
    if fault=="changed":
        write(inputs, inputs.read_text().replace("  /input/info", "x  /input/info"))
    if fault=="repeated":
        write(inputs, inputs.read_text()+inputs.read_text().splitlines()[0])
    if fault=="wrong name":
        write(inputs, inputs.read_text().replace(".gds", ".v"))
    if fault=="unreviewed":
        dest = physical/"feedback.txt"
        write(dest, dest.read_text()+"\n")
    if fault=="grid":
        write(physical.parent/"grid.json", dict(row["power"]["grid"], VPWR=1))
    if fault=="antenna":
        row["timing"]["antenna_pins"]=1
        write(verified, row)
    if fault=="power":
        row["reported_checks"]["power"]=1
        write(verified, row)
    if fault=="old":
        write(verified, dict(row, toolchain_version="3.1.0rc1"))
    if fault=="lef":
        f = physical/"supply.sha256"
        write(f, f.read_text().replace(row["toolchain"]["lef_sha256"], "0"*64))
    with pytest.raises(ValueError):
        pilot.pilot(verified, physical.parents[1], pre.parents[1])
