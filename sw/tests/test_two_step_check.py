# SPDX-License-Identifier: Apache-2.0
"""The checks of docs/two-step-check.md are in every build, and cannot be skipped."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "flow"), str(ROOT / "verif" / "layout")]
import lef_pins  # noqa: E402
import recheck  # noqa: E402

WORKFLOW = (ROOT / ".github/workflows/gds.yaml").read_text()


def job(name):
    return re.search(r"^  %s:\n(.*?)(?=^  \w+:\n|\Z)" % name, WORKFLOW, re.S | re.M)[1]


def test_both_jobs_run_on_every_build():
    for name in ("dev4", "pins"):
        text = job(name)
        assert "needs: gds" in text and "continue-on-error" not in text
        assert not re.search(r"^    if:", text, re.M), "the job must not be skippable"
    assert "librelane==3.1.0.dev4" in job("dev4")
    assert "flow/recheck.py report" in job("dev4") and "pipefail" in job("dev4")
    assert "lef_pins.py" in job("pins")


def test_the_recheck_places_and_routes_nothing():
    assert recheck.STEPS == ["Mimic.LoadLayout", "Mimic.CheckPowerGrid", "OpenROAD.IRDropReport",
                             "Magic.SpiceExtraction", "Netgen.LVS", "Checker.LVS"]


def test_the_build_itself_does_not_use_the_recheck_step():
    config = json.loads((ROOT / "src/config.json").read_text())
    assert "Mimic.LoadLayout" not in json.dumps(config)


LEF = """
  PIN VPWR
    DIRECTION INOUT ;
    PORT
      LAYER Metal4 ;
        RECT 1.0 2.0 3.0 4.0 ;
    END
    PORT
      LAYER TopMetal1 ;
        RECT 5.0 6.0 7.0 8.0 ;
    END
  END VPWR
  PIN uo_out[0]
    PORT
      LAYER Metal4 ;
        RECT 9.0 0.0 9.3 1.0 ;
    END
  END uo_out[0]
"""


def test_the_pins_of_a_lef_are_read_in_full():
    assert lef_pins.read_lef(LEF) == {
        "VPWR": [("Metal4", (1.0, 2.0, 3.0, 4.0)), ("TopMetal1", (5.0, 6.0, 7.0, 8.0))],
        "uo_out[0]": [("Metal4", (9.0, 0.0, 9.3, 1.0))]}


def test_the_outline_is_compared_with_that_of_the_same_memory(tmp_path, monkeypatch):
    # The first of the two hashes a machine happened to list used to decide.
    monkeypatch.chdir(recheck.__file__.rsplit("/flow/", 1)[0])
    hashes = {p.name.removesuffix(".supply.json"): json.loads(p.read_text())["lef_sha256"]
              for p in Path("verif/layout").glob("*.supply.json")}
    assert len(hashes) == 2
    for name, other in zip(hashes, reversed(hashes)):
        (tmp_path / (name + ".lef")).write_text("not the foundry's file")
        assert not recheck.foundry_outline(tmp_path / (name + ".lef"))
        for claimed, right in ((hashes[name], True), (hashes[other], False)):
            monkeypatch.setattr(recheck, "sha", lambda path, claimed=claimed: claimed)
            assert recheck.foundry_outline(tmp_path / (name + ".lef")) == right
        monkeypatch.undo()
        monkeypatch.chdir(recheck.__file__.rsplit("/flow/", 1)[0])
    assert not recheck.foundry_outline(tmp_path / "another_memory.lef")
