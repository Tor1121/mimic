# SPDX-License-Identifier: Apache-2.0
"""The full E1 pilot reached the guarded split. Rebuild its ordered list from the reports."""
import gzip
from hashlib import sha256
import json
import re

from check_clock_loads import ROOT, read
from clock_compare import corner_metrics, CORNERS, FIELDS
from routing import iterations, repair_targets


def raw(suffix):
    path = ROOT / ("e1-49-hosted-groups8-m1" + suffix)
    return gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()


def test_frozen_pilot():
    record = json.loads(raw(".json"))
    assert record["profile"] == "groups8-m1" and record["requested"] == 49
    assert record["tool_exit"] == 1 and record["last_step"] == "48-project-repairrouting"
    assert record["archives"] == json.loads(raw("-archives.json"))
    assert len(record["archives"]) == 2
    assert {a["run"] for a in record["archives"]} == {51377657190}
    assert {a["head"] for a in record["archives"]} == {"8cb8d099a75c700e8d32336cec140a331d300bfd"}
    assert record["version"] == "3.1.0.dev4"
    assert record["source"] == "7239f6f45000627f9e97f9d0e987a4254d120329"
    calls = []
    for name in ("globalrouting", "resizertimingpostgrt"):
        step = record["steps"][name]
        assert sha256(raw("-"+name+".log.gz")).hexdigest() == step["log_sha256"]
        calls.extend(step["calls"])
    assert all(c["complete"] and not c["relaxed"] and c["rounds"] == [50] for c in calls)
    assert [(c["seconds"], c["metal3"]["overflow"], c["total"]) for c in calls] == [
        (292, 999, 1300), (459, 1631, 2071), (456, 1158, 1468)]


def test_detailed_route_and_timing_before_split():
    log = raw("-drt.log.gz")
    assert sha256(log).hexdigest() == "bba169224c93784c7946b2c0067367ad42918dbfad1fce2068d658b023d0a391"
    text = log.decode()
    assert [iterations.totals(r) for r in iterations.read(text)] == [
        dict(completed=n, elapsed=t, cpu=c, last=0, open_iteration=None)
        for n,t,c in ((8,7476,28539), (5,426,1642), (4,211,797))]
    assert re.findall(r"Found (\d+) net violations", text) == ["51", "4", "0"]
    assert re.findall(r"Found (\d+) pin violations", text) == ["53", "4", "0"]
    assert re.findall(r"Inserted (\d+) diodes", text) == ["58", "4"]
    trial = raw("-trial-metrics.json.gz")
    assert sha256(trial).hexdigest() == "af4285182310cfd9a71ec14683b8c8d9656f07fb70d4196a6a75caa42eebbf7d"
    m = json.loads(trial)
    assert m["route__drc_errors"] == m["antenna__violating__nets"] == m["antenna__violating__pins"] == 0
    assert m["timing__setup_vio__count"] == 43 and m["timing__hold_vio__count"] == 0
    assert round(m["timing__setup__tns"], 6) == -75.492439
    assert m["route__wirelength"] == 3210388
    assert m["design__instance__count__stdcell"] == 43810
    assert m["design__instance__area__stdcell"] == 643018
    rows = corner_metrics(m)
    assert [[round(rows[c][k], 6) for k in FIELDS] for c in CORNERS] == [
        [-2.864230, 1.020659, 1.066387, -.805626],
        [5.309968, .506958, .775059, -.755611],
        [5.916144, .164878, .709809, -.710919]]


def test_issued_plan_against_saved_tree():
    text = raw("-electrical.log.gz")
    assert repair_targets.trace(raw("-drt.log.gz")) == text
    order, reports, clocks = repair_targets.targets(text, json.loads(raw("-trial-metrics.json.gz")))
    plan = raw("-repairs.json.gz")
    assert sha256(plan).hexdigest() == "b6d301c071cfeedc2e5102e5ec14ddac5ab62009963eda6e70b622b514eaeb7d"
    settings = json.loads(plan)
    nets = settings["MIMIC_REPAIR_NETS"]
    assert len(nets) == len(set(nets)) == 122
    assert len(order) == 117 and nets[:117] == order
    assert len(settings["MIMIC_HOLD_PINS"]) == 7 and len(settings["MIMIC_REPAIR_SIZES"]) == 60*3
    prior = json.loads(gzip.decompress((ROOT/"e1-49-clock-pins-groups8-m1.json.gz").read_bytes()))
    assert prior["source"]["odb"] == read("groups8-m1")["source"]["odb"]
    assert sorted(prior["proposed"]) == nets[:106]
    for corner in CORNERS:
        actual = {net: [hit["pins"][0], hit["limit"], hit["actual"], hit["diodes"]]
                  for net, hit in clocks[corner].items()}
        assert actual == prior["proposed"]
        assert not any(net in actual and kind != "fanout" for kind, net in reports[corner])
    assert nets[0] == "clknet_leaf_0_clk_regs"
    assert prior["proposed"][nets[0]] == ["clkbuf_leaf_0_clk_regs/X", 8, 14, 0]
    error = "Error: mimic_repair.tcl, 266 expected a routed internal signal on " + nets[0]
    apply = raw("-apply.log.gz").decode()
    assert apply.rstrip().endswith(error)
    assert "Splitting " not in apply and "Strengthening " not in apply
    failures = raw("-errors.log").decode()
    assert "ValueError: Incomplete project-repairrouting" in failures
    assert "Expected units" not in failures
