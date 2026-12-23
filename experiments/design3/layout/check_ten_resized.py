# SPDX-License-Identifier: Apache-2.0
"""Ten congestion iterations on the shared E1 placement through all three GRT calls."""
from base64 import b64decode
import gzip
from hashlib import sha256
import json
import re

import check_repair_cells
from routing import clock_spans,metal3


ROOT=metal3.HERE
STEM="e1-49-iters10-"


def test_later_calls_and_guides():
    repair=json.loads((ROOT/(STEM+"repair.json")).read_bytes())
    guides=json.loads((ROOT/(STEM+"guides.json")).read_bytes())
    text=gzip.decompress((ROOT/(STEM+"repair.log.gz")).read_bytes())
    assert sha256(text).hexdigest()==repair["log_sha256"]==guides["log_sha256"]
    assert guides["odb_sha256"]==repair["output_sha256"]["odb"]
    hits=re.findall(r"Missing route to pin (\S+) in net (\S+)\.",text.decode())
    assert guides["log_capped"] and len(hits)==guides["warnings"]==1000
    assert len({p for p,n in hits})==guides["pins"]==334
    assert len({n for p,n in hits})==guides["nets"]==157
    assert guides["positive_area_by_layer"]=={"Metal1":334} and not guides["without_overlap"]
    a,b=repair["completed"]
    for r,seconds,relax,m3,total,nets in [(a,15916,56,33897,34333,43889),(b,7039,55,31463,31879,44031)]:
        assert (r["router_seconds"],len(r["relaxed"]),r["nets"])==(seconds,relax,nets)
        assert r["iterations"]==226 and r["config"]["GRT_OVERFLOW_ITERS"]==10
        assert (r["layers"]["Metal3"]["overflow"],r["layers"]["Total"]["overflow"])==(m3,total)
    assert repair["step_seconds"]==23487.361 and repair["cpu_seconds"]==7334.029
    check_repair_cells.test_assigned_area_change("iters10",0,133,9,20,1233,41)


def test_metal3_and_clocks():
    start=next(r for r in metal3.records() if r["id"]=="iters10")
    end,=metal3.resized([start])
    before,after=(b64decode(row["excess"]) for row in (start,end))
    assert (start["m3"],end["m3"],end["total"])==(31007,31463,31879)
    assert (sum(after),sum(n>0 for n in after),max(after))==(31463,12077,8)
    assert sum(n>=8 for n in after)==1 and max(before)==7
    assert sum(abs(a-b) for a,b in zip(before,after,strict=True))==7544
    assert clock_spans.resized("iters10")==dict(nets=598,before=13302,after=13165,
            spans_equal=341,layers_equal=328,boxes_equal=189,different_sinks=[])
