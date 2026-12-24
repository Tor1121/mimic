# SPDX-License-Identifier: Apache-2.0
"""Track the grouped control from antenna repair through both timing routes."""
from base64 import b64decode
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

from routing import metal3

ROOT=Path(__file__).parent/"routing"
TRIAL="groups-floor"


def test_grouped_guide_overlap_and_repairs():
    prefix=f"e1-49-{TRIAL}"
    initial=json.loads(gzip.decompress((ROOT/"e1-49-global-antennas.json.gz").read_bytes()))[TRIAL]
    doc=metal3.load(ROOT/(prefix+"-repair.json"))
    report=metal3.load(ROOT/(prefix+"-guides.json"))
    raw=gzip.decompress((ROOT/(prefix+"-repair.log.gz")).read_bytes())
    assert doc["input_sha256"]==initial["after"]
    assert report["odb_sha256"]==doc["output_sha256"]["odb"]
    assert sha256(raw).hexdigest()==report["log_sha256"]==doc["log_sha256"]
    pins=re.findall(r"Missing route to pin (\S+) in net (\S+)\.",raw.decode())
    assert len(pins)==report["warnings"]==1000 and report["log_capped"]
    unique={p for p,n in pins}
    assert report["pins"]==len(unique)==report["nets"]==len({n for p,n in pins})==37
    assert sum(p.startswith("u_core.u_store.u_sram/") for p in unique)==23
    assert len({p for p,n in pins if p==n})==14
    assert report["positive_area_by_layer"]=={"Metal2":23,"Metal4":14}
    assert report["without_overlap"]==[]
    assert doc["started"]==2 and doc["cpu_seconds"]<doc["step_seconds"]
    assert [(r["nets"],r["router_seconds"],r["layers"]["Metal3"]["overflow"],
             r["layers"]["Total"]["overflow"]) for r in doc["completed"]]==[
                 (43692,3393,1362,1691),(44028,2462,1082,1380)]


def test_recheck_maps_before_and_after():
    before,=[r for r in metal3.fixed_routes() if r["id"]==TRIAL]
    after,=[r for r in metal3.combined_routes() if r["id"]==TRIAL+"-resized"]
    assert after["pair"]==before["id"]
    assert (after["m1"],after["m3"],after["sum"],after["total"])==(256,1082,1082,1380)
    a,b=map(b64decode,(before["excess"],after["excess"]))
    assert Counter(b)=={0:22474,1:831,2:102,3:13,4:2}
    assert sum(x>0 and y>0 for x,y in zip(a,b))==298
    assert sum(abs(y-x) for x,y in zip(a,b))==1308
