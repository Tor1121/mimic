# SPDX-License-Identifier: Apache-2.0
"""Four native 49% snapshots from before the first route with grouping and Metal1."""
import gzip
from hashlib import sha256
import json
import re

import pytest

import grt_profile
from routing import metal3

BASE = metal3.HERE
KEY = "groups8-m1"
START = json.loads((BASE/f"e1-49-{KEY}.json").read_bytes())
CUTS = json.loads((BASE/f"e1-49-{KEY}-cuts.json").read_bytes())


def test_native_inputs_and_resizer():
    original = metal3.load(BASE/"e1-49-place-base.json")
    assert all(START[k]==original[k] for k in ("version","requested","pdk","previous","grid","src"))
    assert START["requested"]==49 and START["version"]=="3.1.0.dev4"
    assert START["overrides"]==grt_profile.OPTIONS[KEY]
    assert START["seed_positions"]==metal3.load(BASE/"e1-49-seeds.json")
    assert START["seeded"]["odb"]!=START["previous"]["odb"]
    for field in ("sdc","nl"):
        assert START["seeded"][field]==START["previous"][field]
    def raw(log,key):
        data = gzip.decompress((BASE/f"e1-49-{KEY}-{log}.log.gz").read_bytes())
        assert sha256(data).hexdigest()==START[key]
        return data.decode()
    place = raw("place","log_sha256")
    assert re.findall(r"Odb location = (\d+)\s+Core center = (\d+)\s+Region center = (\d+)",place)==[
        ("31552","0","0")]
    assert "Global placement finished at iteration 1268" in place
    assert "Target density at minimum routing congestion: 0.6558" in place
    assert "Routability final weighted congestion: 1.2086" in place
    log = raw("hold","hold_log_sha256")
    assert "[INFO RSZ-0098] No setup violations found" in log
    added, = map(int,re.findall(r"Inserted (\d+) hold buffers\.",log))
    metrics = START["metrics"]
    first,last = (metrics[stage] for stage in ("cts","resizertimingpostcts"))
    assert last["design__instance__count"]-first["design__instance__count"]==added==START["hold_buffers"]==4843
    assert abs(last["design__instance__area"]-first["design__instance__area"]-added*9*1.8144)<=1


@pytest.mark.parametrize("stage,count,peak,above,excess,total", [
    ("globalplacement",36190,1239,34,1875,199983),
    ("detailedplacement",38138,1247,38,2324,202682),
    ("cts",38742,1263,56,3324,208025),
    ("resizertimingpostcts",43585,1275,71,5076,215028),
])
def test_native_positions(stage,count,peak,above,excess,total):
    row = START["placement"] if stage=="globalplacement" else CUTS[stage]
    assert row["odb_sha256"]==START["outputs"][stage]["odb"]
    assert START["metrics"][stage]["design__instance__count"]==count
    a = row["crossings"]
    assert len(a["SIGNAL"])==len(a["CLOCK"])==238
    sums = [x+y for x,y in zip(a["SIGNAL"],a["CLOCK"])]
    assert [7200*(i+1) for i,v in enumerate(sums) if v==max(sums)]==row["at"]==[849600]
    assert max(sums)==peak and sum(sums)==total
    assert sum(n>1100 for n in sums)==above
    assert sum(max(0,n-1100) for n in sums)==excess
    assert metal3.placement_profiles()[KEY][stage]==dict(nets=sums,peak=peak,over=above,excess=excess)
