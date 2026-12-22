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


@pytest.mark.parametrize("damage", [None, "wrong hash", "missing proof", "path escape", "newline"])
def test_unmodified_constraint_on_resumed_route(tmp_path, damage):
    args = archive(tmp_path)
    result = r.restore(*args)
    run = args[0]/"chip/runs/wokwi"
    original = "/prior/location/inputs/sdc/sample.sdc"
    if damage == "path escape":
        original = "/prior/../location/inputs/sdc/sample.sdc"
    if damage == "newline":
        original = "/prior/\nlocation/inputs/sdc/sample.sdc"
    for file in run.glob("[6-8]*-*/state_*.json"):
        write(file, dict(r.load(file), sdc=original))
    hashes = result["verified_sha256"]
    selection = {"inputs_sha256": dict(hashes)}
    if damage == "wrong hash":
        selection["inputs_sha256"]["sdc"] = "01"*32
    if damage == "missing proof":
        selection = None
    if damage:
        with pytest.raises(ValueError, match="Unrecognised timing path"):
            r.track(run, hashes, selection)
    else:
        sums = r.track(run, hashes, selection)
        write(run.parent/"raw-checksums", sums)
        fresh = r.load(grid.prepare(run, tmp_path/"new-grid"))
        assert fresh["metrics"] == {} and r.digest(Path(fresh["sdc"])) == hashes["sdc"]


@pytest.fixture(scope="module")
def guided(tmp_path_factory):
    """Use the actual overlay and verifier on a synthetic saved inventory."""
    import subprocess
    import sys

    root = tmp_path_factory.mktemp("guided")
    work, reports, *_ = archive(root)
    old = reports/"evidence"
    source = work/"chip/verif/layout/obstacle.py"
    source.parent.mkdir(parents=True)
    # Reconstruct just the original planner in scratch, without a chip checkout.
    key = b"diff --git a/verif/layout/obstacle.py "
    for name in ("timing/edge.patch", "combined/near-pins.patch"):
        patch = (r.HERE.parents[1]/"design2"/name).read_bytes()
        part = key + patch.split(key, 1)[1].split(b"diff --git ", 1)[0]
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1"], input=part, check=True, cwd=work/"chip")
    command = [sys.executable, "-B", r.HERE/"guides/stage.py", source, old/"guide-overlay"]
    manifest = json.loads(subprocess.check_output(command))
    db = root/"capture/before.odb"
    write(db, "Synthetic repair input")
    write(old/"repair.json", {"state_in": {"odb": r.digest(db)}})
    write(old/"collection.json", dict(r.load(old/"collection.json"), guides=0))
    audit = old/"51-project-repairrouting/guides/guide-audit.json"
    inspection = old/"inspection"
    report = dict(status="applied", inspect_only=False, original=manifest["original"],
                  overlay=manifest["overlay"], input_odb=r.digest(db), records={},
                  geometry=dict(instance="ram", sram_box=[1, 3, 95, 99], right=100, top=100,
                                pitch=10, dbu_per_micron=1000), net_count=1, guide_count=1,
                  counts=dict(outside=1, rim=0, special=0, preserve=0, detour=0, reject=0))
    write(audit, report)
    write(inspection/"audit.json", dict(report, status="inspected", inspect_only=True))
    receipt = dict(input_odb=r.digest(db), overlay=manifest["overlay"], counts=report["counts"],
                   audit_sha256=r.digest(audit))
    write(old/"guide-result.json", dict(receipt, checked_capture=False))
    write(inspection/"verified.json", dict(receipt, checked_capture=True))
    return root


@pytest.mark.parametrize("damage", [None, "missing archive", "changed database", "two captures",
                                    "missing receipt", "false receipt", "missing audit",
                                    "different audit", "changed first receipt", "failed collection"])
def test_guide_capture(guided, tmp_path, damage):
    import shutil
    shutil.copytree(guided, tmp_path, dirs_exist_ok=True)
    work, reports, physical, capture = (tmp_path/p for p in ("work", "reports", "physical", "capture"))
    old = reports/"evidence"
    inspection = old/"inspection"
    verified = work/"evidence/verified.json"
    if damage is None:
        result = r.restore(work, reports, physical, capture=capture)
        assert result["guide_plan"]["checked_capture"] is True
        assert r.load(verified)["guide_plan"] == r.load(inspection/"verified.json")
        return
    if damage == "missing archive":
        capture = None
    elif damage == "changed database":
        write(capture/"before.odb", "Different database")
    elif damage == "two captures":
        write(capture/"other/before.odb", "Synthetic repair input")
    elif damage == "missing receipt":
        (inspection/"verified.json").rename(inspection/"unverified.json")
    elif damage == "false receipt":
        write(inspection/"verified.json", r.load(old/"guide-result.json"))
    elif damage == "missing audit":
        (inspection/"audit.json").rename(inspection/"lost.json")
    elif damage == "different audit":
        write(inspection/"audit.json", dict(r.load(inspection/"audit.json"), guide_count=2))
    elif damage == "changed first receipt":
        write(old/"guide-result.json", r.load(inspection/"verified.json"))
    elif damage == "failed collection":
        write(old/"collection.json", {"guides": 1})
    with pytest.raises((ValueError, FileNotFoundError)):
        r.restore(work, reports, physical, capture=capture)
    assert not verified.exists()


def test_stopped_run_is_only_diagnostic(tmp_path):
    work, reports, *_ = archive(tmp_path)
    old = reports/"evidence"
    write(old/"exit.code", "1")
    audit = "51-project-repairrouting/guides/guide-audit.json"
    write(old/audit, {"status": "refused"})
    (old/"final-hashes.json").rename(old/"incomplete.json")
    with pytest.raises(ValueError, match="did not finish"):
        r.restore(work, reports, tmp_path/"physical")
    info = r.restore(work, reports, diagnostic=True)
    assert info["diagnostic_only"] and info["exit_code"] == "1"
    assert r.load(work/"chip/runs/wokwi"/audit) == {"status": "refused"}
    assert not (work/"evidence/verified.json").exists()
