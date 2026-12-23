# SPDX-License-Identifier: Apache-2.0
"""Compare only placement screens from the fixed pre-clock state."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import re

import pytest

from routing import place_read,router_place

HERE=Path(__file__).parent/"routing"


def test_placement_screens():
    grid=json.loads((HERE/"e1-49-ndr-none-cuts.json").read_bytes())
    storage=json.loads((HERE/"e1-49-cut-history.json").read_bytes())["positions"]["globalplacement"]
    baseline=json.loads((HERE/"e1-49-place-base.json").read_bytes())
    assert baseline["placement"]==storage
    flags={"base":"","retain":" -keep_resize_below_overflow 0.3",
           "later":" -routability_check_overflow 0.21","grt":" -routability_use_grt"}
    commands={}
    for f in sorted(HERE.glob("e1-49-place-*.json")):
        key=f.stem.removeprefix("e1-49-place-")
        data=json.loads(f.read_bytes())
        log=gzip.decompress(f.with_suffix(".log.gz").read_bytes())
        assert sha256(log).hexdigest()==data["log_sha256"]
        assert data["grid"]==grid["odb_sha256"]
        assert data["version"]=="3.1.0.dev4" and data["requested"]==49
        assert data["counts"]==place_read.totals(data["placement"],grid)
        for k in ("src","previous","pdk","version","requested"):
            assert data[k]==baseline[k]
        raw=log.decode()
        cmd,=re.findall(r"^\+ global_placement (.*)$",raw,re.M)
        matrix=data["metrics"]
        assert f'Routability final weighted congestion: {matrix["final"]:.4f}' in raw
        assert f'Minimum observed routing congestion: {matrix["minimum"]:.4f}' in raw
        commands[key]=cmd
    assert {"base","retain"}<=set(commands)
    assert "-density 0.49 -timing_driven -routability_driven" in commands["base"]
    for key,cmd in commands.items():
        if key=="base":
            continue
        assert cmd.count(flags[key])==1 and cmd.replace(flags[key],"")==commands["base"]


def test_no_unpinned_tcl_or_altered_inputs():
    with pytest.raises(ValueError):
        router_place.script(router_place.LINE)
    with pytest.raises(ValueError):
        router_place.same_inputs({"A":True},{"A":False})
    with pytest.raises(ValueError):
        router_place.same_inputs({"A":True},{"A":True,"B":0})
