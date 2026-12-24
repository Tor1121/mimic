# SPDX-License-Identifier: Apache-2.0
"""Recover the interrupted 49% router from its one intact reports archive."""
import gzip
from hashlib import sha256
from pathlib import Path

import grt_read
from restore import load
from routing import iterations

HERE = Path(__file__).parent
PREFIX = "e1-49-hosted-ndr-none"


def data(name):
    return load(HERE/"routing"/(name+".json"))


def raw(name):
    return gzip.decompress((HERE/"routing"/(name+".log.gz")).read_bytes())


def test_stopped_global_calls():
    stopped = load(HERE/"evidence/e1-49-ndr-none.json")
    remote = data(PREFIX)
    base = data("e1-49-ndr-none")
    assert stopped["archive"]["run"] == 51269938222
    assert stopped["last_step"] == "47-project-repairrouting"
    assert stopped["phase"] == "incomplete"
    assert stopped["source"] == remote["src"] == base["src"]
    assert remote["requested"] == base["requested"] == 49
    assert remote["version"] == base["version"] == "3.1.0.dev4"
    assert remote["pdk"] == base["pdk"]
    assert remote["flow_seconds"] is None and remote["exit_code"] is None
    first = raw(PREFIX+"-globalrouting")
    repair = raw(PREFIX+"-resizertimingpostgrt")
    assert sha256(first).hexdigest() == remote["route"]["evidence"]["openroad-globalrouting.log"]
    assert sha256(repair).hexdigest() == remote["repair"]["log_sha256"]
    parsed = grt_read.repair_log(repair.decode(), "ndr-none", finished=True)
    assert parsed["completed"] == remote["repair"]["completed"]
    hosted = [grt_read.log_metrics(first.decode(), "ndr-none"), *parsed["completed"]]
    local = [base["trials"]["ndr-none"], *data("e1-49-ndr-none-repair")["completed"]]
    assert [x["router_seconds"] for x in hosted] == [474,611,505]
    assert sum(x["router_seconds"] for x in hosted) == remote["completed_router_seconds"]
    for observed, ref in zip(hosted, local, strict=True):
        for key, value in observed.items():
            if key != "router_seconds":
                assert ref[key] == value


def test_completed_iterations_only():
    raw_log = raw(PREFIX+"-drt")
    assert sha256(raw_log).hexdigest() == "718ce127ab432330e1a8416d777841c088a320e3b7bc2be5441f87c48e003371"
    append = raw(PREFIX+"-append")
    assert len(append) == 324
    hosted, = iterations.read(raw_log.decode())
    # The later upload includes two more progress messages and no new result.
    assert iterations.read((raw_log+append).decode()) == [hosted]
    assert iterations.totals(hosted) == dict(completed=15, elapsed=17372,
        cpu=63895, last=1282, open_iteration=15)
    assert hosted[-2]["layers"] == {"Metal2":947, "Metal3":285, "Metal4":50}
    assert hosted[-2]["categories"] == {"Short":910, "Metal Spacing":372}
    local, = iterations.read(raw("e1-49-ndr-none-probe7").decode())
    assert len(local) == 9 and "count" not in local[-1]
    for observed, ref in zip(hosted[:8], local[:-1], strict=True):
        for key in ("iteration", "mode", "layers", "categories", "count"):
            assert ref[key] == observed[key]
