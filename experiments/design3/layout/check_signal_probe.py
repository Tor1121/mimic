# SPDX-License-Identifier: Apache-2.0
"""Keep the failed Metal1 trial separate from both same-placement controls."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from clock_compare import CORNERS, FIELDS, corner_metrics, limiting
from routing import iterations


ROOT = Path(__file__).parent/"routing"
PREFIX = "e1-49-hosted-signal-m1-logs"


def stored(suffix):
    p = ROOT/(PREFIX+suffix)
    return gzip.decompress(p.read_bytes()) if p.suffix == ".gz" else p.read_bytes()


def test_report_and_global_calls():
    stopped = json.loads(stored(".json"))
    assert stopped["tool_exit"] == 1
    assert stopped["last_step"] == "47-project-repairrouting"
    assert stopped["version"] == "3.1.0.dev4" and stopped["requested"] == 49
    assert stopped["profile"] == "signal-m1-logs"
    assert [r["run"] for r in stopped["archives"]] == [51334817332]*2
    assert stopped["source"] == "7239f6f45000627f9e97f9d0e987a4254d120329"
    failures = stored("-errors.log").decode().splitlines()
    assert [line.split(" ",1)[1] for line in failures if "ValueError" in line] == [
        "ValueError: Expected units, a corner and three libraries",
        "ValueError: Incomplete project-repairrouting"]
    calls = []
    for name in ("globalrouting","resizertimingpostgrt"):
        raw = stored("-"+name+".log.gz")
        step = stopped["steps"][name]
        assert sha256(raw).hexdigest() == step["log_sha256"]
        calls.extend(step["calls"])
    assert all(r["complete"] and r["relaxed"] == 0 for r in calls)
    assert [(r["seconds"],r["metal3"]["overflow"],r["total"]) for r in calls] == [
        (274,5618,7173),(379,6845,8771),(388,6101,7890)]


def test_three_detailed_passes_with_antenna_repairs():
    raw = stored("-drt.log.gz")
    assert sha256(raw).hexdigest() == "4216965fe3dcd59c953622dca92f67ee7645f8fb1448c4d37140852fefb4167a"
    text = raw.decode()
    assert [iterations.totals(r) for r in iterations.read(text)] == [
        dict(completed=n,elapsed=t,cpu=c,last=0,open_iteration=None)
        for n,t,c in ((17,7885,28826),(9,1007,3350),(5,134,511))]
    for name in ("net","pin"):
        assert re.findall(r"Found (\d+) "+name+" violations",text) == ["51","3","0"]
    assert re.findall(r"Inserted (\d+) diodes",text) == ["52","3"]


def test_post_route_pre_repair_metrics():
    raw = stored("-trial-metrics.json.gz")
    assert sha256(raw).hexdigest() == "50b2608bfe0e426ff202513218321d2f7f0b09ed317e0c64ca797e6c199f0e14"
    values = json.loads(raw)
    assert values["route__drc_errors"] == values["antenna__violating__nets"] == 0
    assert values["antenna__violating__pins"] == 0
    assert values["route__wirelength"] == 3399178
    assert values["design__instance__count__stdcell"] == 44042
    assert values["design__instance__area__stdcell"] == 647129
    assert values["timing__setup_vio__count"] == 82 and values["timing__hold_vio__count"] == 0
    assert round(values["timing__setup__tns"],6) == -75.927036
    for key,n in (("slew",17),("fanout",110),("cap",1)):
        assert values["design__max_"+key+"_violation__count"] == n
    rows = corner_metrics(values)
    assert FIELDS == ("setup_ns","hold_ns","setup_skew_ns","hold_skew_ns")
    assert [[round(rows[c][k],6) for k in FIELDS] for c in CORNERS] == [
        [-3.276657,1.078372,1.294656,-0.928815],
        [5.585658,0.577726,0.950867,-0.808850],
        [5.810164,0.298318,0.762948,-0.718888]]
    worst = limiting(rows)
    assert [worst[k]["corners"] for k in FIELDS] == [[CORNERS[i]] for i in (0,2,0,0)]
