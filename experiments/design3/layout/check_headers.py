# SPDX-License-Identifier: Apache-2.0
"""Header recovery must not accept an alternate layout or source."""
from pathlib import Path

import pytest

from check_restore import archive, write
from headers import finish, prepare, port
from restore import digest, load


def setup(d):
    work, reports, physical, database, _ = archive(d)
    for r in (work, reports):
        write(r/"evidence/variant.txt", "c2")
    return work, reports, database, physical


def build(d):
    args = setup(d)
    work, _, database, _ = args
    for name in ("pnl", "vh", "json_h"):
        (database/name).rename(d/name)
    assert prepare(*args) == "needed"
    stage = work/"chip/header-input"
    write(stage/"netlist.v", "nl")
    write(stage/"powered.v", "pnl")
    top = work/"chip/runs"
    write(top/"early/01-yosys-jsonheader/mod.h.json", "json_h")
    write(top/"port/01-odb-writeverilogheader/mod.vh", "vh")
    port(work)
    state = load(stage/"port.json")
    assert state["metrics"] == {}
    for k in ("json_h","odb"):
        assert Path(state[k]).read_text() == k
    return args


def test_present(tmp_path):
    assert prepare(*setup(tmp_path)) == "intact"


def test_archive(tmp_path):
    args = build(tmp_path)
    work, reports, db, _ = args
    old = reports/"evidence"
    src = work/"chip/runs/early/01-yosys-jsonheader/mod.h.json"
    write(src, str(work/"chip")+"/src/test")
    ref = tmp_path/"ref"
    write(ref, "/prior/location/src/test")
    manifest = load(old/"final-hashes.json")
    manifest["final/json_h/sample.json_h"] = digest(ref)
    write(old/"final-hashes.json", manifest)
    record = finish(*args)
    assert set(record["regenerated"]) == {"pnl","vh","json_h"}
    assert digest(db/"json_h/sample.json_h") == digest(ref)
    assert prepare(*args) == "intact"


@pytest.mark.parametrize("path", [
    "work/chip/header-input/saved.odb", "work/chip/header-input/netlist.v",
    "work/chip/header-input/powered.v", "work/chip/runs/early/01-yosys-jsonheader/mod.h.json",
    "work/chip/runs/port/01-odb-writeverilogheader/mod.vh",
    "db/sdc/sample.sdc", "physical/nl/sample.nl.v",
])
def test_mutation(tmp_path, path):
    args = build(tmp_path)
    write(tmp_path/path, "other")
    with pytest.raises(ValueError):
        finish(*args)
    assert not (args[0]/"evidence/headers.json").exists()


def test_partial(tmp_path):
    args = setup(tmp_path)
    (args[2]/"pnl").rename(tmp_path/"pnl")
    with pytest.raises(ValueError, match="Partial"):
        prepare(*args)


def test_newer_trial(tmp_path):
    work, reports, physical, db, _ = archive(tmp_path)
    (db/"pnl").rename(tmp_path/"pnl")
    with pytest.raises(ValueError, match="Unexpected missing"):
        prepare(work, reports, db, physical)
