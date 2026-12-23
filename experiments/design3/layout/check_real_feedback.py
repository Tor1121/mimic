# SPDX-License-Identifier: Apache-2.0
"""Recheck actual dev4 Magic markers from a fresh extraction of the archived C2 DEF."""
from gzip import decompress
from hashlib import sha256
import json
from pathlib import Path
import re
import runpy

import pytest

import dev4
import macro_feedback as gate

HERE = Path(__file__).resolve().parent
CASES = HERE / "feedback_cases"
CASE = runpy.run_path(str(CASES/"cases.py"))
MARKERS = CASES/"c2-dev4-feedback.txt"
HASH = "fc612009eb2802a4f015e49a92fd0fb6b5b3e09b9f515b1518345220411d0fc3"


def test_actual_markers():
    route = dev4.load(HERE/"evidence/c2-40.json")
    lab = dev4.load(CASES/"c2-extraction.json")
    metal = dev4.load(CASES/"c2-metal.json")
    assert lab["scope"] == "extraction only"
    assert lab["extraction"] == dev4.VERSION == "3.1.0.dev4"
    assert lab["magic"] == "8.3.677"
    assert lab["lef"] == dev4.identify()["lef_sha256"]
    assert lab["pdk"] == dev4.identify()["pdk"]
    assert lab["checked"] == metal["extraction"]
    assert metal["gds"] == route["reported_views"]["gds"]
    assert metal["sram"] == dev4.GDS_HASH
    assert dev4.digest(MARKERS) == HASH
    gate.bind(lab["checked"], 12, route["reported_views"]["def"], HASH)
    # This compact DEF contains just the placed instance and all the
    # stripes. The original full DEF hash must stay separate.
    projected = CASE["GEOMETRY"]
    live = gate.inspect(gate.ORIGINAL, projected, MARKERS, 12)
    assert live == dict(lab["checked"], def_sha256=dev4.digest(projected))
    assert (live["entries"], live["stretches"], metal["stripes"]) == (12, 9, 22)
    shapes = dev4.load(gate.ORIGINAL/gate.MAP)["shapes"]
    boxes = [tuple(map(int, line.split()[1:])) for line in MARKERS.read_text().splitlines()[::2]]
    assert CASE["feedback"](*boxes) == MARKERS.read_text()
    placed = [CASE["placed"](r) for r in shapes]
    assert min(CASE["clearance"](b, placed) for b in boxes) == metal["clearance_nm"] == 260


def test_same_extraction_in_lvs():
    route = dev4.load(HERE/"evidence/c2-40.json")
    lab = dev4.load(CASES/"c2-extraction.json")
    lvs = dev4.load(CASES/"c2-lvs.json")
    assert lvs["scope"] == "LVS rehearsal only" and lvs["lvs_errors"] == 0
    assert all(lvs[k] == lab[k] for k in ("layout", "lef", "pdk", "extraction"))
    assert lvs["spice"] == lab["spice_sha256"]
    assert lvs["manifest"] == route["manifest_sha256"]
    assert lvs["feedback"] == HASH and lvs["entries"] == 12
    assert all(lvs["views"][k] == route["reported_views"][k] for k in ("def", "gds"))
    assert lvs["views"]["pnl"] == "d270123a81fe631203fe78463e1e3a4c8df6cff9241a0efdc945f987c86fd4cc"
    text = decompress((CASES/"c2-lvs-report.rpt.gz").read_bytes())
    data = decompress((CASES/"c2-lvs-report.json.gz").read_bytes())
    assert sha256(text).hexdigest() == "5ea38ade36d4b7ab941483edf73f1c8ef619b52720b98a54cef1b31b865a2358"
    assert sha256(data).hexdigest() == "d8ef5e4724d05ef399cf796a91657d044c3083ee4cac2e206f72b82acc1945d7"
    assert text.splitlines()[-2:] == [b"Final result: Circuits match uniquely.", b"."]
    *leaves, top = json.loads(data)
    assert len(leaves) == 54
    for row in leaves:
        left, right = row["pins"]
        if sorted(left) != sorted(right):
            # The Verilog netlist escapes the three SRAM supply names.
            assert len(left) == 113 and set(left)-set(right) == {"VDD", "VDDARRAY", "VSS"}
            assert sorted(left) == sorted(v.removeprefix("\\") if v in
                                          {"\\VDD", "\\VDDARRAY", "\\VSS"} else v for v in right)
    assert top["badnets"] == top["badelements"] == []
    assert len(top["pins"][0]) == 45 and top["pins"][0] == top["pins"][1]
    assert top["nets"] == [lvs["nets"]]*2 == [43788, 43788]
    a, b = map(dict, top["devices"])
    assert a == b and len(a) == lvs["device_types"] == 54
    assert sum(a.values()) == lvs["devices"] == 43856 and a[dev4.RAM] == 1


@pytest.mark.parametrize("name,box", [
    ("kind", (1600, 59500, 1800, 59600)),
    ("outside", (1600, 69000, 1800, 69200)),
    ("off", (2200, 59500, 2400, 59600)),
    ("metal", (1600, 40000, 1800, 41000)),
])
@pytest.mark.parametrize("at", [0, 6, 12])
def test_one_bad_entry(tmp_path, name, box, at):
    raw = MARKERS.read_bytes().splitlines(keepends=True)
    kind = CASE["KIND"].replace("obsm4", "obsm3") if name == "kind" else CASE["KIND"]
    raw.insert(at*2, CASE["feedback"](box, kind=kind).encode())
    markers = tmp_path/"feedback.txt"
    markers.write_bytes(b"".join(raw))
    reason = dev4.load(CASES/"c2-extraction.json")["rejected"][name]
    with pytest.raises(ValueError, match=re.escape(reason)):
        gate.inspect(gate.ORIGINAL, CASE["GEOMETRY"], markers, 13)


def test_do_not_count_command_after_note(tmp_path):
    raw = MARKERS.read_bytes()
    markers = tmp_path/"feedback.txt"
    markers.write_bytes(raw.replace(b"medium\n", b'medium feedback  add "Other warning" medium\n', 1))
    with pytest.raises(ValueError):
        gate.inspect(gate.ORIGINAL, CASE["GEOMETRY"], markers, 12)
