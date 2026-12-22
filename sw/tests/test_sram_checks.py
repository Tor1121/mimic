"""The SRAM view belongs to one check, even when that check fails."""
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from types import SimpleNamespace

import pytest

from test_trim_macro_lef import LEF, MAP, ROOT, T


@pytest.fixture
def plugin(monkeypatch, tmp_path):
    """Stand in for the flow and the layout reader. Use the real trim."""
    class Report:
        step_dir = tmp_path
        macro = SimpleNamespace(lef=[tmp_path / "m.lef"], gds=["m.gds"], instances={"store": {}})
        config = {"MACROS": {"m": macro}}

        def extract_env(self, kwargs):
            return {}, kwargs["env"]

        def get_script_path(self):
            return "irdrop.tcl"

        def prepare_env(self, env, state):
            return dict(env, MACRO_LEFS=str(self.macro.lef[0]))

        def run(self, state, env):
            return state(self.prepare_env(env, state)), {}

    (tmp_path / "m.lef").write_text(LEF)
    factory = SimpleNamespace(register=lambda: lambda step: step)
    modules = {
        "common": dict(TclUtils=SimpleNamespace(join=" ".join), aggregate_metrics=lambda m, rules: m),
        "logging": dict(info=lambda message: None),
        "steps": dict(Step=SimpleNamespace(factory=factory), StepError=ValueError),
        "steps.magic": dict(SpiceExtraction=Report),
        "steps.openroad": dict(OpenROADStep=Report, IRDropReport=Report, get_psm_error_count=None),
    }
    for name, attrs in modules.items():
        monkeypatch.setitem(sys.modules, "librelane." + name, SimpleNamespace(**attrs))
    monkeypatch.syspath_prepend(str(ROOT))
    spec = importlib.util.spec_from_file_location("plugin", ROOT / "librelane_plugin_mimic.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.make_map = lambda lef, gds: MAP
    return module


@pytest.mark.parametrize("step", ["SRAMCheckPowerGrid", "SRAMIRDropReport", "SRAMSpiceExtraction"])
@pytest.mark.parametrize("fails", [False, True])
def test_only_the_report_sees_the_copy(plugin, step, fails):
    check = getattr(plugin, step)()
    original = check.macro.lef[0]
    caller = {}
    seen = []

    def report(env):
        copy = Path(env["MIMIC_CHECK_LEF"])
        seen.append(copy)
        assert copy.read_text() == T.trim(LEF, MAP)[0]
        assert original.read_text() == LEF
        if step == "SRAMSpiceExtraction":
            assert env["MACRO_LEFS"] == str(copy)
        else:
            assert env["MACRO_LEFS"] == str(original)
            assert env["MIMIC_INSTANCE"] == "store"
            script = "irdrop.tcl" if step == "SRAMIRDropReport" else "check_power_grid.tcl"
            assert Path(env["_MIMIC_REPORT"]).name == script
            assert Path(check.get_script_path()) == ROOT / "flow/sram_check.tcl"
        if fails:
            raise RuntimeError("check failed")
        return {"result": 42}

    if fails:
        with pytest.raises(RuntimeError, match="check failed"):
            check.run(report, env=caller)
    else:
        assert check.run(report, env=caller) == ({"result": 42}, {})
    assert len(seen) == 1 and not seen[0].exists()
    assert caller == {} and check.macro.lef == [original] and original.read_text() == LEF


def test_metal_stops_the_step_before_the_check(plugin):
    plugin.make_map = lambda lef, gds: dict(MAP, shapes=[[5, 11, 6, 12]])
    with pytest.raises(ValueError, match="inside the piece"):
        plugin.SRAMCheckPowerGrid().run(lambda env: pytest.fail("ran the check"), env={})


@pytest.mark.parametrize("fails", [False, True])
def test_openroad_restores_the_same_master(tmp_path, fails):
    # Run the Tcl wrapper with a small stand-in for OpenDB.
    if not shutil.which("tclsh") and not os.environ.get("CI"):          # (the automatic runs may not leave it out)
        pytest.skip("tclsh is not installed (on Debian, the package tcl)")
    report = tmp_path / "report.tcl"
    report.write_text('read_db\nputs "during $master"\n' + ('error "failed"' if fails else ''))
    script = tmp_path / "test.tcl"
    script.write_text("""
namespace eval ord {
    proc get_db_block {} { return block }
    proc get_db {} { return db }
}
proc read_db {} { set ::master foundry }
proc block {op name} { if {$op eq "findInst" && $name eq "store"} {return inst} }
proc inst {op args} {
    switch $op {
        getName { return store }
        getMaster { return $::master }
        swapMaster { set ::master [lindex $args 0]; return 1 }
    }
}
proc foundry {op} { return m }
proc read_lef {flag file} { if {$flag ne "-library" || $file ne "mimic_check.lef"} {error "bad LEF"} }
proc db {op name} { if {$op eq "findLib" && $name eq "mimic_check"} {return lib} }
proc lib {op name} { if {$op eq "findMaster" && $name eq "m"} {return copy} }
set env(MIMIC_INSTANCE) store
set env(MIMIC_CHECK_LEF) mimic_check.lef
set env(_MIMIC_REPORT) [lindex $argv 1]
set status [catch {source [lindex $argv 0]} result]
puts "after $master status $status $result"
""")
    out = subprocess.check_output(["tclsh", script, ROOT / "flow/sram_check.tcl", report], text=True)
    assert "during copy" in out
    assert ("after foundry status 1 failed" if fails else "after foundry status 0") in out


def test_flow_uses_the_foundry_lef_and_keeps_the_checks(plugin):
    config = json.loads((ROOT / "src/config.json").read_text())
    (name, macro), = config["MACROS"].items()
    assert macro["lef"] == [f"pdk_dir::libs.ref/sg13cmos5l_sram/lef/{name}.lef"]
    steps = config["meta"]["substituting_steps"]
    # every check reads the foundry's own outline, on the version that can
    assert steps["+Project.ExtendPowerStripes"] == plugin.CheckPowerGrid.id
    assert not {"OpenROAD.IRDropReport", "Magic.SpiceExtraction"} & set(steps)
    workflow = (ROOT / ".github/workflows/gds.yaml").read_text()
    assert re.search(r"^ +librelane-version: 3\.1\.0\.dev4$", workflow, re.M)
    assert config["ERROR_ON_MAGIC_DRC"] is False
    for setting in ("ERROR_ON_PDN_VIOLATIONS", "RUN_IRDROP_REPORT"):
        assert setting not in config
    # the flow's stop on overlaps is off only because the supply job judges every entry
    assert config["ERROR_ON_ILLEGAL_OVERLAPS"] is False
    supply = workflow[workflow.index("\n  supply:"):workflow.index("\n  equiv:")]
    assert "macro_supply.py overlaps" in supply and "continue-on-error" not in supply
