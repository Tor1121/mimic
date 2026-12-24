# SPDX-License-Identifier: Apache-2.0
"""The native grouped placement has its own two antenna repair rounds."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re


def test_grouped_with_metal1():
    root=Path(__file__).parent/"routing"
    doc,=json.loads(gzip.decompress((root/"e1-49-groups8-m1-antenna.json.gz").read_bytes())).values()
    first=json.loads((root/"e1-49-groups8-m1-route.json").read_bytes())
    assert doc["before"]==first["output_sha256"]
    assert doc["before"]["odb"]!=doc["after"]["odb"]
    assert doc["before"]["sdc"]==doc["after"]["sdc"]
    logs=doc["logs"]
    for row in logs.values():
        assert sha256(row["text"].encode()).hexdigest()==row["sha256"]
    assert (doc["nets"],doc["pins"])==(71,73)
    for stage,n,p in [("initial",71,73),("repeat",0,0)]:
        report=logs[stage]["text"]
        assert re.findall(r"^\[INFO ANT-0002\] Found (\d+) net violations\.$",report,re.M)==[str(n)]
        assert re.findall(r"^\[INFO ANT-0001\] Found (\d+) pin violations\.$",report,re.M)==[str(p)]
    log=logs["repair"]["text"]
    found=list(map(int,re.findall(r"\[INFO GRT-0012\] Found (\d+) antenna violations\.",log)))
    jumpers=list(map(int,re.findall(r"\[INFO GRT-0302\] Inserted (\d+) jumpers",log)))
    diodes=list(map(int,re.findall(r"\[INFO GRT-0015\] Inserted (\d+) diodes",log)))
    assert doc["rounds"]==found==[71,66,19,3,0]
    assert jumpers==[5,17] and sum(jumpers)==doc["jumpers"]
    assert diodes==[75,3] and sum(diodes)==doc["diodes"]
    assert abs(doc["area_um2"]-doc["diodes"]*1.44*3.78)<0.000501
