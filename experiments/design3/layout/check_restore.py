# SPDX-License-Identifier: Apache-2.0
"""Synthetic archive round trip and rejection tests. No timing claims."""
import json
from pathlib import Path

import pytest

import restore as r
from measure import FAST, KEYS, SLOW, TYP
from reserve import grid


def write(p, value):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(value if isinstance(value, str) else json.dumps(value))


def archive(d):
    work, reports, physical, db, paths = [d/key for key in ("work", "reports", "physical", "db", "paths")]
    old = reports/"evidence"
    fresh = work/"evidence"
    chip = work/"chip"
    sta = old/"63-openroad-stapostpnr"
    ir = old/"64-mimic-openroad-irdropreport"
    cfg = dict(PL_TARGET_DENSITY_PCT=49, CLOCK_PERIOD=20.833333, OPENROAD_THREADS=5, DRT_OPT_ITERS=60)
    write(chip/"src/config_merged.json", cfg)
    write(chip/"src/module.v", "module sample; endmodule")
    files = "".join(f"{r.digest(p)}  src/{p.name}\n" for p in sorted((chip/"src").iterdir()))
    for root in (old, fresh):
        write(root/"source.sha256", files)
        write(root/"stage.txt", "Design 3 tree SAMPLE\nDesign 3 src/ SAMPLE_SOURCE\n")
        write(root/"variant.txt", "d2")
        write(root/"config_merged.json", cfg)
    write(old/"image.txt", r.IMAGE)
    write(old/"exit.code", "0")
    write(old/"resolved.json", cfg)
    write(old/"27-openroad-globalplacement/openroad-globalplacement.log", "Placement target density: 0.49")
    hashes, views = {}, {}
    for k in r.PHYSICAL + r.DATABASE:
        name = "sample." + ("nl.v" if k == "nl" else k)
        src = (physical if k in r.PHYSICAL else db)/k/name
        write(src, k)
        hashes["final/"+k+"/"+name] = r.digest(src)
        if k not in ("gds", "lef"):
            views[k] = "/prior/location/runs/wokwi/51-routing/"+name
    write(old/"final-hashes.json", hashes)
    metrics = {key: 0 for key in KEYS.values()}
    metrics[KEYS["setup_ns"]] = 1.125
    metrics[KEYS["hold_ns"]] = 0.25
    state = dict(views, metrics=metrics)
    write(sta/"state_out.json", state)
    write(ir/"state_in.json", state)
    write(old/"corners.json", dict(sta_sha256=r.digest(sta/"state_out.json"), nl_sha256=hashes["final/nl/sample.nl.v"]))
    for net in ("VPWR", "VGND"):
        metrics[f"design_powergrid__drop__worst__net:{net}__corner:{TYP}"] = 0.002
    write(ir/"state_out.json", state)
    write(old/"82-final/state_out.json", state)
    write(ir/"irdrop.rpt", "All shapes on net VPWR are connected.\nAll shapes on net VGND are connected.")
    write(old/"collection.json", {"measure": 0, "latches": 0})
    for c in (SLOW, TYP, FAST):
        for p in ("min.rpt", "max.rpt"):
            write(paths/c/p, c+p)
    row = {field: metrics[key] for field, key in KEYS.items()}
    row.update(request=49, initial=49, least_congested=None, VPWR_mV=2, VGND_mV=2,
               VPWR_connected=True, VGND_connected=True, nl_sha256=hashes["final/nl/sample.nl.v"],
               def_sha256=hashes["final/def/sample.def"])
    write(old/"measure.json", row)
    return work, reports, physical, db, paths


def test_complete(tmp_path):
    args = archive(tmp_path)
    result = r.restore(*args)
    assert result["initial"] == 49 and result["source"] == "SAMPLE_SOURCE"
    assert len(result["verified_sha256"]) == 9
    base = args[0]/"chip"
    run = base/"runs/wokwi"
    sums = (base/"raw-checksums").read_bytes()
    assert sums == (base/"runs/raw-checksums").read_bytes() and len(sums.splitlines()) == 7
    assert (run/"63-openroad-stapostpnr"/FAST/"min.rpt").read_text() == FAST+"min.rpt"
    assert json.loads(grid.prepare(run, tmp_path/"grid").read_text())["metrics"] == {}
    with pytest.raises(FileExistsError):
        r.restore(*args)


@pytest.mark.parametrize("item", ["work/chip/src/module.v", "work/chip/src/extra.v",
                                  "reports/evidence/config_merged.json", "reports/evidence/image.txt",
                                  "reports/evidence/variant.txt", "reports/evidence/source.sha256",
                                  "physical/gds/sample.gds", "db/odb/sample.odb", "db/sdc/sample.sdc",
                                  "physical/nl/sample.nl.v"])
def test_wrong_file(tmp_path, item):
    args = archive(tmp_path)
    write(tmp_path/item, "changed")
    with pytest.raises(ValueError):
        r.restore(*args)


@pytest.mark.parametrize(("name", "key"), [
    ("82-final/state_out.json", "nl"),
    ("64-mimic-openroad-irdropreport/state_in.json", "odb"),
    ("measure.json", "setup_ns"), ("corners.json", "sta_sha256")])
def test_changed_after_timing(tmp_path, name, key):
    args = archive(tmp_path)
    path = args[1]/"evidence"/name
    write(path, {**r.load(path), key: "changed"})
    with pytest.raises(ValueError):
        r.restore(*args)


def test_duplicate_view(tmp_path):
    args = archive(tmp_path)
    write(args[2]/"older/gds/sample.gds", "gds")
    with pytest.raises(ValueError):
        r.restore(*args)


def test_early_database(tmp_path):
    args = archive(tmp_path)
    for key in ("vh", "json_h", "pnl"):
        (args[3]/key).rename(args[3]/("other-"+key))
    assert set(r.restore(*args)["verified_sha256"]) == {*r.PHYSICAL, "odb", "sdc"}


def test_measured_input_differs(tmp_path):
    args = archive(tmp_path)
    old = args[1]/"evidence"
    values = {Path(p).parent.name: sha for p,sha in r.load(old/"final-hashes.json").items()}
    write(old/"timed-hashes.json", dict(values, sdc="untimed"))
    with pytest.raises(ValueError, match="Untimed final sdc"):
        r.restore(*args)


def test_delay_selection(tmp_path):
    """Use original parser, selection, input copier and setup guards on a tiny fixture."""
    import shutil
    import subprocess
    import delay

    base, reports, *other = archive(tmp_path)
    old, fresh = reports/"evidence", base/"evidence"
    cfg = dict(r.load(fresh/"config_merged.json"), DESIGN_NAME="sample",
               PL_RESIZER_HOLD_SLACK_MARGIN=.30, GRT_RESIZER_HOLD_SLACK_MARGIN=.30,
               meta={"substituting_steps": {"-OpenROAD.DetailedRouting": "Project.RepairRouting"}},
               PDN_CFG="dir::x", VERILOG_FILES=["dir::mimic_store.v"], FP_DEF_TEMPLATE="dir::y")
    write(old/"resolved.json", cfg)
    src = base/"chip/src"
    write(src/"config_merged.json", cfg)
    (src/"module.v").rename(src/"mimic_store.v")
    index = base/"index"
    subprocess.run(["git", "init", "-q", "-b", "fixture", index], check=True)
    write(index/"src/mimic_store.v", (src/"mimic_store.v").read_text())
    subprocess.run(["git", "add", "src/mimic_store.v"], cwd=index, check=True)
    rev, idx = delay.index(index)
    for root in (old, fresh):
        write(root/"config_merged.json", cfg)
        write(root/"stage.txt", f"Design 3 tree {rev}\nDesign 3 src/ {idx}\n")
        write(root/"source.sha256", "".join(f"{r.digest(p)}  src/{p.name}\n" for p in sorted(src.iterdir())))

    def path(pin, slack):
        return ("Startpoint: test\n   0.0 test/"+pin+" (sg13cmos5l_dfrbpq_1)\n"
                "    1.0 data arrival time\n   "+str(slack)+" slack (MET)\n")

    write(other[-1]/FAST/"min.rpt", path("D", .25)+path("RESET_B", .41))
    write(other[-1]/SLOW/"max.rpt", path("D", 1.125)+path("RESET_B", 2.56))
    work = tmp_path/"second"
    shutil.copytree(base, work)
    r.restore(base, reports, *other)
    choice = delay.prepare(base, work)
    assert choice["delay_types"] == {"medium": 1} and choice["selected"] == 1
    assert len(choice["inputs_sha256"]) == 7
    assert (work/"evidence/reserve-pins.txt").read_text() == "test/D medium\n"
    assert r.load(work/"chip/reserve.json")["VERILOG_FILES"] == ["dir::src/mimic_store.v"]
    with pytest.raises(ValueError, match="new destination"):
        delay.prepare(base, work)


@pytest.mark.parametrize("fault", [None, "error", "failure", "skipped", "duplicate", "missing"])
def test_precheck_list(tmp_path, fault):
    import xml.etree.ElementTree as et
    import prechecks
    suite = et.Element("testsuite")
    names = list(prechecks.REQUIRED)
    if fault == "duplicate":
        names[-1] = names[0]
    if fault == "missing":
        names.pop()
    for name in names:
        case = et.SubElement(suite, "testcase", name=name)
    if fault in ("error", "failure", "skipped"):
        et.SubElement(case, fault)
    xml = tmp_path/"result.xml"
    et.ElementTree(suite).write(xml)
    if fault:
        with pytest.raises(ValueError):
            prechecks.check(xml)
    else:
        assert len(prechecks.check(xml)) == 10
