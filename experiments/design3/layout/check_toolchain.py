# SPDX-License-Identifier: Apache-2.0
"""Synthetic dev4 archives exercise both readers, with no ASIC layout or timing claim."""
from copy import deepcopy
import shutil

import pytest

import assess
import certify
import check_assess
import check_dev4
import check_restore
import dev4
import grid
import power
import restore as r

write = check_restore.write


def grid_step(folder, state, fresh=False):
    before = dict(state, metrics={}) if fresh else state
    write(folder/"state_in.json", before)
    write(folder/"state_out.json", state)
    log = ""
    for net in grid.NETS:
        log += f"All shapes on net {net} are connected.\nMimic.CheckPowerGrid finished {net}\n"
        write(folder/f"{net}-grid-errors.rpt", "")
    write(folder/(grid.STEP+".log"), log)


def archive(root):
    """Use actual dev4 flow inputs with synthetic report bodies and tiny views."""
    work, reports, physical, db, paths = check_restore.archive(root)
    chip, fresh, old = work/"chip", work/"evidence", reports/"evidence"
    shutil.copytree(check_dev4.source(root), chip, dirs_exist_ok=True)
    dev4.adapt(chip, fresh)
    for name in ("flow-inputs.json", "toolchain.json"):
        shutil.copyfile(fresh/name, old/name)
    profile = dev4.identify()
    write(old/"image.txt", profile["image"]+"\n")
    write(old/"selection.txt", dev4.VERSION+" "+profile["pdk"]+"\n")
    assets = {line.split()[1]: line.split()[0] for line in (r.HERE/"pdk.sha256").read_text().splitlines()}
    write(old/"kit.json", dict(root="/kit", toolchain=profile, assets=assets))
    cfg = dict(r.load(chip/"src/config.json"), **r.load(old/"config_merged.json"))
    write(chip/"src/config_merged.json", cfg)
    files = "".join(f"{r.digest(p)}  src/{p.name}\n" for pat in ("*.v", "*.vh", "config*.json")
                    for p in sorted((chip/"src").glob(pat)))
    for source in (fresh, old):
        write(source/"config_merged.json", cfg)
        write(source/"source.sha256", files)
    cfg.update(PDK=dev4.PDK, PDK_ROOT="/kit", ERROR_ON_LVS_ERROR=True)
    cfg["meta"]["librelane_version"] = dev4.VERSION
    cfg["MACROS"][dev4.RAM]["lef"] = [f"/kit/{dev4.PDK}/{dev4.LEF}"]
    write(old/"resolved.json", cfg)
    write(old/"collection.json", {"power": 0, "measure": 0, "corners": 0})

    nl = physical/"nl/sample.nl.v"
    write(nl, "module sample(ena); input ena; endmodule\n")
    hashes = r.load(old/"final-hashes.json")
    hashes["final/nl/sample.nl.v"] = r.digest(nl)
    sta = old/"63-openroad-stapostpnr"
    ir = old/"64-openroad-irdropreport"
    (old/"64-mimic-openroad-irdropreport").rename(ir)
    timed = r.load(sta/"state_out.json")
    write(sta/"state_in.json", timed)
    detail = dict(r.load(old/"corners.json"), nl_sha256=r.digest(nl))
    write(old/"corners.json", detail)
    for c in r.corners.CORNERS:
        for field, mode in (("setup_ns", "max"), ("hold_ns", "min")):
            write(sta/c/f"ws.{mode}.rpt", f"{c}: {detail[c][field]}\n")
        write(sta/c/"filter_unannotated.log",
              "Reported nets:\n['ena']\nFiltered nets:\nFound 0 partially unannotated drivers.\n")
    write(ir/"irdrop.rpt", "".join(
        f"analyze_power_grid -net {net}\nAll shapes on net {net} are connected.\n"
        f"Net: {net}\nCorner: {r.corners.TYP}\nWorstcase IR drop: 0.002 V\n" for net in grid.NETS))

    # Initial stripe grid, native IR and extraction, and a separate fresh grid.
    extra = {k: 0 for k in (power.LVS, power.OVERLAP, "magic__drc_error__count")}
    write(old/"measure.json", dict(r.load(old/"measure.json"), nl_sha256=r.digest(nl), **extra))
    state = r.load(ir/"state_out.json")
    state["spice"] = "/route/sample.spice"
    state["metrics"].update(extra)
    for net in grid.NETS:
        state["metrics"][dev4.GRID+"__net:"+net] = 0
    for n, name in enumerate(power.FIRST, 10):
        for side in ("in", "out"):
            write(old/f"{n}-{name}/state_{side}.json", state)
    grid_step(old/("12-"+grid.STEP), state)
    for name in ("trial-metrics", "repairs"):
        write(old/("14-project-repairrouting/"+name+".json"), {"checked": True})
    for n, name in enumerate(power.COMMON[2:], 65):
        for side in ("in", "out"):
            write(old/f"{n}-{name}/state_{side}.json", state)
    write(old/"65-magic-spiceextraction/feedback.txt", "")
    write(old/"67-netgen-lvs/reports/lvs.netgen.rpt", "Netlists match")
    write(old/"67-netgen-lvs/reports/lvs.netgen.json", {"matched": True})
    write(old/"final/metrics.json", state["metrics"])
    hashes["final/metrics.json"] = r.digest(old/"final/metrics.json")
    write(old/"final-hashes.json", hashes)
    sums = {key: hashes["final/"+key+"/"+timed[key].split("/")[-1]]
            for key in (*r.DATABASE, "nl", "def")}
    write(old/"timed-hashes.json", sums)
    grid_step(old/"repeat-grid"/("01-"+grid.STEP), state, fresh=True)
    write(old/"grid.json", dict(grid=0, VPWR=0, VGND=0, odb_sha256=sums["odb"], sdc_sha256=sums["sdc"]))
    write(old/"grid.log", "complete")
    simulation = root/"simulated"
    (simulation/"chip/runs").mkdir(parents=True)
    (simulation/"chip/runs/wokwi").symlink_to(old)
    (simulation/"evidence").symlink_to(old)
    write(old/"power.json", power.check(simulation))
    return work, reports, physical, db, paths


def test_restored(tmp_path):
    args = archive(tmp_path)
    fresh, old = (folder/"evidence" for folder in args[:2])
    shutil.copyfile(old/"image.txt", fresh/"image.txt")
    result = r.restore(*args)
    assert result == r.load(fresh/"verified.json")
    assert r.toolchain(result) == dev4.VERSION
    dev4.verify(args[0])
    assert result["power"] == r.load(old/"power.json") == power.check(args[0])
    grid.prepare(args[0]/"chip/runs/wokwi", tmp_path/"independent")
    assert r.load(tmp_path/"independent/state.json")["metrics"] == {}
    for name in ("kit.json", "selection.txt", "power.json", "grid.json", "grid.log",
                 "flow-inputs.json", "timed-hashes.json"):
        assert r.digest(fresh/name) == r.digest(old/name)


@pytest.mark.parametrize("wrong", ["fresh image", "old image", "unknown", "absent", "flow", "plugin",
                                    "kit", "selection", "grid", "legacy", "timing", "power", "LVS"])
def test_damaged(tmp_path, wrong):
    args = archive(tmp_path)
    fresh, old = (folder/"evidence" for folder in args[:2])
    if wrong == "fresh image":
        write(fresh/"image.txt", dev4.identify()["image"])
    elif wrong == "old image":
        write(old/"image.txt", r.IMAGE)
    elif wrong == "unknown":
        for folder in (fresh, old):
            write(folder/"toolchain.json", dict(dev4.identify(), pdk="0"*40))
    elif wrong == "absent":
        (old/"toolchain.json").unlink()
    elif wrong == "flow":
        write(old/"flow-inputs.json", (old/"flow-inputs.json").read_text()+"\n")
    elif wrong == "plugin":
        write(args[0]/"chip/librelane_plugin_mimic.py", "modified")
    elif wrong == "kit":
        write(old/"kit.json", dict(r.load(old/"kit.json"), assets={}))
    elif wrong == "selection":
        write(old/"selection.txt", r.LEGACY)
    elif wrong == "grid":
        write(old/"repeat-grid/01-mimic-checkpowergrid/VGND-grid-errors.rpt", "failure")
    elif wrong == "legacy":
        (old/"64-openroad-irdropreport").rename(old/"64-mimic-openroad-irdropreport")
    elif wrong == "timing":
        write(old/"timed-hashes.json", dict(r.load(old/"timed-hashes.json"), nl="0"*64))
    elif wrong == "power":
        write(old/"power.json", dict(r.load(old/"power.json"), lvs_errors=1))
    elif wrong == "LVS":
        write(old/"67-netgen-lvs/reports/lvs.netgen.rpt", "failed")
    with pytest.raises(ValueError):
        r.restore(*args)
    assert not (fresh/"verified.json").exists()


def current(root, n):
    folder = check_assess.fixture(root, n)
    profile = dev4.identify()
    write(folder/"physical/supply.sha256", profile["lef_sha256"]+"  /kit/"+dev4.LEF+"\n")
    for path in folder.glob("*/verified.json"):
        info = r.load(path)
        info["reported_checks"]["power"] = 0
        info["toolchain"] = profile
        info["power"] = dict(toolchain=profile, grid=r.load(folder/"grid.json"), resumed=False,
                             lvs_errors=0, illegal_overlaps=0, initial_grid=0)
        write(path, info)
    return certify.certify(folder)


def test_cross_version(tmp_path):
    rows = [current(tmp_path/str(i), i) for i in (49, 50, 51)]
    verdict = assess.current_decision(rows)
    assert verdict["physical_bar"] and verdict["toolchain_version"] == dev4.VERSION
    old = certify.certify(check_assess.fixture(tmp_path/"old", 52))
    assert r.toolchain(old) == r.LEGACY
    with pytest.raises(ValueError, match="rc1"):
        assess.current_decision([old])
    with pytest.raises(ValueError, match="Mixed"):
        assess.decide(rows+[old])
    for key in dev4.identify():
        trial = deepcopy(rows)
        trial[0]["toolchain"][key] = "wrong"
        with pytest.raises(ValueError, match="toolchain"):
            assess.decide(trial)
    write(tmp_path/"49/physical/supply.sha256", "1"*64+"  /kit/"+dev4.LEF+"\n")
    with pytest.raises(ValueError, match="LEF"):
        certify.certify(tmp_path/"49")
    rows[0]["power"]["grid"]["VPWR"] = 1
    with pytest.raises(ValueError, match="power"):
        assess.decide(rows)


def test_wrong_hold_pass(tmp_path):
    row = current(tmp_path/"ordinary", 50)
    row["ordinary"] = dict(verified_sha256=row["views"])
    row["power"]["resumed"] = True
    row["selection"] = {}
    row["compare"] = {}
    with pytest.raises(ValueError, match="original layout toolchain"):
        assess.grade(row)
