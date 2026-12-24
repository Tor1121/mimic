# SPDX-License-Identifier: Apache-2.0
"""Keep counts from capped chatter distinct from the final routing tables."""
import gzip
import json
from pathlib import Path
import re

import pytest

import grt_read as g
import partial_grt as p

HERE=Path(__file__).parent/"routing"
LOG=gzip.decompress((HERE/"e1-49-hosted-default-globalrouting.log.gz").read_bytes()).decode()


def test_hosted_default():
    data=g.log_metrics(LOG,"original")
    counts=data["iteration_messages"]
    assert data["iterations"]==1000 and data["rounds"]==[49]*20+[20]
    assert counts==dict(limit=1000,inherited=False,starts_shown=1000,sequences_shown=21,
                        later_reductions=6,starts_at_least=1006,sequences_at_least=22)
    archived=json.loads((HERE/"e1-49-hosted-default.json").read_bytes())
    assert p.scan(LOG,"original")==archived["steps"]["globalrouting"]["calls"]
    assert archived["steps"]["globalrouting"]["calls"][0]["iteration_messages"]==counts
    assert data["router_seconds"]==10607 and data["layers"]["Metal3"]["overflow"]==32109


def test_no_trigger_on_other_limits():
    assert g.iteration_visibility(g.LIMIT.replace("GRT-0102","EST-0026"),[50],50)=={}
    assert g.iteration_visibility(g.LIMIT,[49]*20+[20],50,complete=True)["iteration_messages"][
        "starts_at_least"]==1000


def test_hosted_tail():
    tail=gzip.decompress((HERE/"e1-49-hosted-default-tail.log.gz").read_bytes()).decode()
    assert tail.startswith(g.LIMIT)
    marks=re.findall(r"^\[(\d+:\d+:\d+)\] WARNING\s+\[GRT-(?:0273|0115)\]",tail,re.M)
    times=[g.seconds(t) for t in marks]
    assert [b-a for a,b in zip(times,times[1:])]==[384,386,386,387,390,399]
    assert times[-1]-times[0]==2332
    assert "Global routing runtime = 02:56:47" in tail
    assert tail.count("GRT-0273")==6 and tail.count("GRT-0115")==1
    for name in g.log_metrics(LOG,"original")["relaxed"][-6:]:
        assert name.replace("\\[","[") in tail


def test_next_call_in_same_process():
    other="\n".join(line for line in LOG.splitlines()
                     if "GRT-0102" not in line)+"\n"
    repaired=g.repair_log(LOG+other,"original",finished=True)
    assert len(repaired["completed"])==2
    late=repaired["completed"][-1]
    counts=late["iteration_messages"]
    assert counts["inherited"] and counts["starts_shown"]==0
    assert late["layers"]["Metal3"]["overflow"]==32109
    assert counts==p.scan(LOG+other,"original")[-1]["iteration_messages"]


def test_incomplete_tail():
    cut=LOG.split("Final congestion report:")[0]
    item,=p.scan(cut,"original")
    counts=item["iteration_messages"]
    assert counts["starts_at_least"]==1005 and counts["sequences_at_least"]==21
    assert item["metal3"] is None and item["seconds"] is None


def test_dont_allow_mixed_counters():
    with pytest.raises(ValueError):
        g.log_metrics(LOG.replace(g.LIMIT,g.LIMIT+"\n[INFO GRT-0102] Start extra iteration 21/50"),"original")
    with pytest.raises(ValueError):
        g.iteration_visibility(g.LIMIT,[],50)
    with pytest.raises(ValueError):
        g.iteration_visibility(g.LIMIT+"\n"+g.LIMIT,[35],50)
