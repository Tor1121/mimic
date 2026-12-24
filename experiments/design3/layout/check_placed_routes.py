# SPDX-License-Identifier: Apache-2.0
"""Validate the native grouped start and each route plotted outside the clock trial."""
import gzip
from hashlib import sha256
import json
import shutil

import pytest

from routing import metal3


def test_same_native_placement():
    root = metal3.HERE
    doc = metal3.load(root/"e1-49-groups8-native.json")
    expected = metal3.load(root/"e1-49-groups8.json")
    assert all(doc[k] == expected[k] for k in ("src", "version", "pdk"))
    assert doc["grid_errors"] == 0
    assert set(doc["equal_outputs"]) == {"odb","def","nl.v","pnl.v","sdc"}
    assert doc["equal_outputs"]["odb"] == expected["placement"]["odb_sha256"]
    assert doc["equal_outputs"]["sdc"] == expected["previous"]["sdc"]
    assert doc["seed_positions"] == sha256((root/"e1-49-seeds.json").read_bytes()).hexdigest()
    for prefix,key in (("groups8","diagnostic_log"), ("groups8-native","native_log")):
        log = gzip.decompress((root/f"e1-49-{prefix}.log.gz").read_bytes())
        assert sha256(log).hexdigest() == doc[key]
        assert b"Odb location = 31552" in log and b"[InitialPlace]" not in log
        command, = [s for s in log.splitlines() if s.startswith(b"+ global_placement ")]
        assert all(x in command for x in (b"-density 0.49", b"-timing_driven",
                                           b"-routability_driven", b"-skip_initial_place"))


def test_read_every_route():
    records = metal3.placed_routes()
    assert "init257" in [r["id"] for r in records]
    for r in records:
        assert 0 <= r["ten"] <= r["eight"] <= r["positive"] <= 239*98
        assert 0 <= r["sum"] <= r["m3"] <= r["total"]
        assert r["changed"] and r["seconds"] > 0
        assert r["m1"] == 0 or r["id"] == "signal-m1"


@pytest.mark.parametrize("issue", ["input", "output", "setting", "log", "total", "id", "capacity"])
def test_wrong_placement(tmp_path, issue):
    root = metal3.HERE
    for name in ("ndr-none-metal3.json.gz","init257-metal3.json.gz","init257-route.json",
                 "init257-route.log.gz","init257-cuts.json"):
        shutil.copyfile(root/("e1-49-"+name), tmp_path/("e1-49-"+name))
    assert len(metal3.placed_routes(tmp_path)) == 1
    report = tmp_path/"e1-49-init257-route.json"
    doc = metal3.load(report)
    route = doc["global_route"]
    if issue in ("input", "output"):
        doc[issue+"_sha256"]["odb"] = "a"*64
    elif issue == "setting":
        route["config"]["CTS_APPLY_NDR"] = "half"
    elif issue == "log":
        route["evidence"]["openroad-globalrouting.log"] = "b"*64
    elif issue == "total":
        route["layers"]["Metal3"]["overflow"] += 1
    elif issue == "id":
        doc["initial_pins"] = 150
    else:
        f = tmp_path/"e1-49-init257-metal3.json.gz"
        m = json.loads(gzip.decompress(f.read_bytes()))
        m["capacity"][0][0] += 1
        f.write_bytes(gzip.compress(json.dumps(m).encode(), mtime=0))
    report.write_text(json.dumps(doc))
    with pytest.raises(ValueError):
        metal3.placed_routes(tmp_path)
