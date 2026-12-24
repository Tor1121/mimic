# SPDX-License-Identifier: Apache-2.0
"""Check the grouped Metal1 measurements against the saved inputs and outputs."""
from base64 import b64decode
from collections import Counter
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from routing import metal3, repair_cells


ROOT = Path(__file__).parent/"routing"
PROFILE = "groups8-m1"


def read(suffix):
    p = ROOT/("e1-49-"+PROFILE+"-"+suffix)
    raw = gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()
    return raw if ".log" in suffix else json.loads(raw)


def test_native_grouped_repair():
    antennas = read("antenna.json.gz")[PROFILE]
    record = read("repair.json")
    report = read("guides.json")
    raw = read("repair.log.gz")
    assert record["input_sha256"] == antennas["after"]
    assert report["odb_sha256"] == record["output_sha256"]["odb"]
    assert sha256(raw).hexdigest() == report["log_sha256"] == record["log_sha256"]
    pins = re.findall(r"Missing route to pin (\S+) in net (\S+)\.",raw.decode())
    assert len(pins) == report["warnings"] == 1000 and report["log_capped"]
    unique = {p for p,n in pins}
    assert report["pins"] == len(unique) == report["nets"] == len({n for p,n in pins}) == 42
    assert sum(p.startswith("u_core.u_store.u_sram/") for p in unique) == 28
    assert len({p for p,n in pins if p==n}) == 14
    assert report["positive_area_by_layer"] == {"Metal2":28,"Metal4":14}
    assert report["without_overlap"] == []
    assert record["started"] == 2
    assert [(r["nets"],r["router_seconds"],r["layers"]["Metal3"]["overflow"],
             r["layers"]["Total"]["overflow"]) for r in record["completed"]] == [
                 (43528,1449,1631,2071),(43614,1390,1158,1468)]


def test_added_sites_and_master_changes():
    cells = read("repair-cells.json.gz")
    record = read("repair.json")
    raw = read("repair.log.gz")
    assert cells["profile"] == PROFILE and cells["cell_lef"] == repair_cells.CELLS
    assert sha256(raw).hexdigest() == cells["log"]
    for step,key in (("in","input_sha256"),("out","output_sha256")):
        assert {k:cells["step_sha256"][step][k] for k in record[key]} == record[key]
    assert cells["input_diodes"] == read("antenna.json.gz")[PROFILE]["diodes"] == 78
    assert repair_cells.counter(raw,2) == cells["reported_hold"] == 2
    assert (cells["before"],cells["after"]) == (43663,43749)
    assert Counter(cells["inserted"].values()) == cells["counts"] == {repair_cells.HOLD:86}
    assert len(cells["resized"]) == 2
    assert not cells["resized"].keys() & cells["inserted"].keys()
    widths = cells["sites_by_master"]
    added = sum(widths[m] for m in cells["inserted"].values())
    growth = sum(widths[b]-widths[a] for a,b in cells["resized"].values())
    assert added == cells["added_sites"] == 774
    assert growth == cells["resized_sites"] == 9
    expected = Decimal("1.8144") * (added+growth)
    assert expected == Decimal(str(cells["area_delta_um2"])) == Decimal("1420.6752")
    area = cells["design_areas_um2"]
    assert abs(area["out"]-area["in"]-expected) <= 1


def test_native_overflow_before_and_after():
    rows = {r["id"]:r for r in metal3.combined_routes()}
    before,after = rows[PROFILE],rows[PROFILE+"-resized"]
    assert after["pair"] == before["id"]
    assert (before["m1"],before["m3"],before["total"]) == (241,999,1300)
    assert (after["m1"],after["m3"],after["sum"],after["total"]) == (253,1158,1158,1468)
    a,b = map(b64decode,(before["excess"],after["excess"]))
    assert Counter(b) == {0:22348,1:992,2:80,3:2}
    assert sum(x>0 and y>0 for x,y in zip(a,b)) == 322
    assert sum(abs(y-x) for x,y in zip(a,b)) == 1501
