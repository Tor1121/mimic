# SPDX-License-Identifier: Apache-2.0
"""Exercise the real staging changes and failed grid commands without launching a layout."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

import dev4
import grid


def source(tmp_path):
    chip = tmp_path / "copy"
    before = dev4.HERE.parents[2]
    for key in (*dev4.FILES, *dev4.UNCHANGED, "librelane_plugin_route.py", "src/config.json",
                "src/librelane_plugin_mimic_repair.py"):
        (chip/key).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(before/key, chip/key)
    return chip


def test_adaptation(tmp_path):
    root = source(tmp_path)
    config = root / "src/config.json"
    original = dev4.load(config)
    dev4.adapt(root, tmp_path)
    assert dev4.load(tmp_path / "toolchain.json") == dev4.identify()
    assert dev4.load(tmp_path / "flow-inputs.json") == dev4.fingerprint(root)
    actual = dev4.load(config)
    for name in set(original) - {"//", "meta"}:
        assert actual[name] == original[name]
    assert actual["meta"]["substituting_steps"] == dev4.STEPS
    for key in dev4.FILES:
        assert not any(s in (root/key).read_text() for s in ("swapMaster", "trim_macro", "MIMIC_CHECK_LEF"))
    dev4.validate(dict(actual, CLOCK_PERIOD=20.833333))
    with pytest.raises(ValueError, match="Unknown input"):
        dev4.adapt(root)


@pytest.mark.parametrize("key", [*dev4.FILES, *dev4.UNCHANGED])
def test_must_be_exact_input(key, tmp_path):
    root = source(tmp_path)
    with (root / key).open("a") as f:
        f.write("\n")
    with pytest.raises(ValueError, match="Unexpected"):
        dev4.adapt(root)


@pytest.mark.parametrize("key", ["PDK", "RUN_IRDROP_REPORT", "RUN_LVS", "ERROR_ON_PDN_VIOLATIONS",
                                "ERROR_ON_ILLEGAL_OVERLAPS", "EXTEND_STRIPES_SRAM_ARRAY_EVERY_OTHER",
                                "LEF", "EXTRA_LEFS", "tool", "replaced", "removed"])
def test_changed_config(tmp_path, key):
    root = source(tmp_path)
    dev4.adapt(root)
    config = dev4.load(root / "src/config.json")
    config.update(CLOCK_PERIOD=20.833333, PDK=dev4.PDK, PDK_ROOT="/pdk")
    config["meta"]["librelane_version"] = dev4.VERSION
    macro = config["MACROS"][dev4.RAM]
    macro["lef"] = [f"/pdk/{dev4.PDK}/{dev4.LEF}"]
    dev4.validate(config, resolved=True)
    if key == "tool":
        config["meta"]["librelane_version"] = "3.1.0rc1"
    elif key == "removed":
        del config["meta"]["substituting_steps"][dev4.SUPPLY]
    elif key == "replaced":
        config["meta"]["substituting_steps"] = dev4.OLD
    elif key == "LEF":
        macro["lef"] = ["mimic_check.lef"]
    elif key == "EXTRA_LEFS":
        config[key] = ["other.lef"]
    else:
        config[key] = False
    with pytest.raises(ValueError):
        dev4.validate(config, resolved=True)


@pytest.mark.parametrize("failure", ["VPWR", "VGND", "none"])
def test_propagates_tool_error(tmp_path, failure):
    settings = tmp_path / "openroad/common"
    settings.mkdir(parents=True)
    (settings / "io.tcl").write_text("proc read_current_odb {} {puts read}\n")
    (settings / "set_power_nets.tcl").write_text("set env(VDD_NETS) VPWR\nset env(GND_NETS) VGND\n")
    p = tmp_path / "test.tcl"
    p.write_text("""
set env(SCRIPTS_DIR) [pwd]
set env(STEP_DIR) [pwd]
proc check_power_grid {flag net name report} {
    if {$flag ne "-net" || $name ne "-error_file"} {error wrong}
    if {$net eq [lindex $::argv 1]} {error "PSM-0043 test on $net"}
}
source [lindex $argv 0]
""")
    r = subprocess.run(["tclsh", p, dev4.HERE/"foundry.tcl", failure],
                       cwd=tmp_path, capture_output=True, text=True)
    if failure == "none":
        assert r.returncode == 0
        assert r.stdout.splitlines() == ["read", "Mimic.CheckPowerGrid finished VPWR",
                                          "Mimic.CheckPowerGrid finished VGND"]
    else:
        assert r.returncode and f"PSM-0043 test on {failure}" in r.stderr
        assert "finished VGND" not in r.stdout


@pytest.mark.parametrize("issue", [*grid.REJECT, "inherited", "count", "missing"])
def test_clean_grid_required(tmp_path, issue):
    before = dict(metrics={}, odb="placed", sdc="timing")
    after = dict(before, metrics={dev4.GRID: 0})
    log = tmp_path / "mimic-checkpowergrid.log"
    for net in grid.NETS:
        (tmp_path / f"{net}-grid-errors.rpt").write_bytes(b"")
        with log.open("a") as f:
            f.write(f"All shapes on net {net} are connected.\nMimic.CheckPowerGrid finished {net}\n")
        after["metrics"][dev4.GRID + "__net:" + net] = 0
    def write():
        for key, value in (("in", before), ("out", after)):
            (tmp_path / f"state_{key}.json").write_text(json.dumps(value))
    write()
    assert grid.check_grid(tmp_path, fresh=True) == {"grid": 0, "VGND": 0, "VPWR": 0}
    if issue == "inherited":
        before["metrics"][dev4.GRID] = 0
    elif issue == "count":
        after["metrics"][dev4.GRID + "__net:VGND"] = 1
    elif issue == "missing":
        log.write_text(log.read_text().replace("finished VGND", ""))
    else:
        with log.open("a") as f:
            f.write(issue)
    write()
    with pytest.raises(ValueError):
        grid.check_grid(tmp_path, fresh=True)
