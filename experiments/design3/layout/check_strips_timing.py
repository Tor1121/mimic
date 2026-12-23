# SPDX-License-Identifier: Apache-2.0
"""Check the increase in the peak after hold repair with proportional strips."""
import gzip
import json
from pathlib import Path

from restore import load
from routing import place_read


ROOT=Path(__file__).parent/"routing"
FRAME=load(ROOT/"e1-49-ndr-none-cuts.json")
STAGES=load(ROOT/"e1-49-strips8-cuts.json")


def test_timing_repair_changes_the_choice():
    control=load(ROOT/"e1-49-groups8-cuts.json")
    for step,peak,position,n,excess,total in [
        ("detailedplacement",1197,892800,32,1644,202100),
        ("cts",1214,892800,38,2289,208357),
        ("resizertimingpostcts",1356,1288800,83,7701,222197)
    ]:
        stats=place_read.totals(STAGES[step],FRAME)
        assert stats==dict(peak=peak,peak_x=[position],above=n,excess=excess,total=total)
        base=place_read.totals(control[step],FRAME)
        for key in ("peak","above","excess","total"):
            assert (stats[key]>base[key])==(step=="resizertimingpostcts")


def test_decompose_signal_increase():
    src=json.loads(gzip.decompress((ROOT/"e1-49-strips8-branches.json.gz").read_bytes()))
    i=FRAME["x"].index(1288800)
    for step in ("cts","resizertimingpostcts"):
        doc=src[step]
        assert doc["odb_sha256"]==STAGES[step]["odb_sha256"]
        for kind in ("SIGNAL","CLOCK"):
            row=doc["counts"][kind]
            assert row["physical"]==STAGES[step]["crossings"][kind]
            assert len(row["physical"])==238
            assert row["physical"]==[a+b+c-d for a,b,c,d in zip(
                *(row[k] for k in ("endpoints","repeat","local","inside")),strict=True)]
        assert doc["counts"]["CLOCK"]["physical"][i]==22
    def delta(label):
        return (src["resizertimingpostcts"]["counts"]["SIGNAL"][label][i]
                -src["cts"]["counts"]["SIGNAL"][label][i])
    assert [delta(k) for k in ("endpoints","repeat","local","inside")]==[142,91,25,5]
    assert delta("physical")==253
