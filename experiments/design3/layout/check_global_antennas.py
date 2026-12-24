# SPDX-License-Identifier: Apache-2.0
"""Global antenna repair at 49%. These reports precede both detailed routes."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import re

import pytest

from restore import load

BASE=Path(__file__).parent/"routing"


@pytest.mark.parametrize("name,nets,pins,jumpers,diodes",[
    ("original",127,132,28,144), ("ndr-none",66,67,21,61),
    ("iters10",105,107,24,108), ("groups-floor",82,82,34,90),
])
def test_both_antenna_checks(name,nets,pins,jumpers,diodes):
    doc=json.loads(gzip.decompress((BASE/"e1-49-global-antennas.json.gz").read_bytes()))[name]
    initial=load(BASE/f"e1-49-{name}.json")
    if "trials" in initial:
        initial=initial["trials"][name]
    assert doc["before"]==initial["output_sha256"]
    assert doc["after"]["odb"]!=doc["before"]["odb"]
    assert doc["after"]["sdc"]==doc["before"]["sdc"]
    logs=doc["logs"]
    for item in logs.values():
        assert sha256(item["text"].encode()).hexdigest()==item["sha256"]
    assert (doc["nets"],doc["pins"])==(nets,pins)
    for step,n,p in [("initial",nets,pins),("repeat",0,0)]:
        text=logs[step]["text"]
        assert re.findall(r"^\[INFO ANT-0002\] Found (\d+) net violations\.$",text,re.M)==[str(n)]
        assert re.findall(r"^\[INFO ANT-0001\] Found (\d+) pin violations\.$",text,re.M)==[str(p)]
    text=logs["repair"]["text"]
    found=list(map(int,re.findall(r"\[INFO GRT-0012\] Found (\d+) antenna violations\.",text)))
    assert doc["rounds"]==found and found[0]==nets and found[-1]==0
    assert sum(map(int,re.findall(r"\[INFO GRT-0302\] Inserted (\d+) jumpers",text)))==doc["jumpers"]==jumpers
    assert sum(map(int,re.findall(r"\[INFO GRT-0015\] Inserted (\d+) diodes",text)))==doc["diodes"]==diodes
    assert abs(doc["area_um2"]-diodes*1.44*3.78)<0.000501
