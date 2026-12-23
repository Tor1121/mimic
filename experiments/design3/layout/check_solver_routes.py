# SPDX-License-Identifier: Apache-2.0
"""Join the local controls and distinguish the solver test from clock trials."""
import gzip
from hashlib import sha256
from pathlib import Path

import pytest

import grt_read
from restore import load
from routing import signal_floor

HERE=Path(__file__).parent/"routing"


def test_default_reproduces_the_first_hosted_route():
    def read(name):
        data=gzip.decompress((HERE/f"e1-49-{name}.log.gz").read_bytes())
        return grt_read.log_metrics(data.decode(),"original")
    local=read("original")
    hosted=read("hosted-default-globalrouting")
    assert local["router_seconds"]==14379 and hosted["router_seconds"]==10607
    assert hosted|{"router_seconds":14379}==local
    assert local["iteration_messages"]["starts_at_least"]==1006
    assert len(local["relaxed"])==57
    union=set()
    for trial in ("iters5","iters10"):
        union.update(load(HERE/f"e1-49-{trial}.json")["trials"][trial]["relaxed"])
    assert union==set(local["relaxed"])
    tail=gzip.decompress((HERE/"e1-49-original-tail.log.gz").read_bytes())
    assert tail.count(b"GRT-0273")==6 and tail.count(b"GRT-0115")==1
    assert b"09:52:24" in tail and b"10:50:38" in tail


def test_257_is_a_different_placement():
    record=load(HERE/"e1-49-init257-route.json")
    raw=gzip.decompress((HERE/"e1-49-init257-route.log.gz").read_bytes())
    r=record["global_route"]
    original=load(HERE/"e1-49-ndr-none.json")["trials"]["ndr-none"]
    settings=load(HERE/"e1-49-init257-cuts.json")["resizertimingpostcts"]
    assert r["evidence"]["openroad-globalrouting.log"]==sha256(raw).hexdigest()
    for key,value in grt_read.log_metrics(raw.decode(),"ndr-none").items():
        assert r[key]==value
    assert r["config"]==original["config"] and record["initial_pins"]==257
    assert record["input_sha256"]["odb"]==settings["odb_sha256"]!=original["input_sha256"]["odb"]
    assert r["nets"]==sum(settings["nets"].values())==43765
    assert r["layers"]["Metal3"]["overflow"]==20070
    assert r["layers"]["Total"]["overflow"]==21002


def test_only_signal_floor_differs():
    cfg=dict(RT_MIN_LAYER="Metal2",RT_MAX_LAYER="Metal4",RT_CLOCK_MIN_LAYER=None,
             RT_CLOCK_MAX_LAYER=None,GRT_ADJUSTMENT=0.30,GRT_LAYER_ADJUSTMENTS=[0]*5,
             GRT_OVERFLOW_ITERS=50)
    assert signal_floor.changed(cfg,step=True)==cfg|dict(RT_MIN_LAYER="Metal1",RT_CLOCK_MIN_LAYER="Metal2")
    for patch in (dict(RT_MIN_LAYER="Metal1"),dict(RT_MAX_LAYER="TopMetal1"),
                  dict(RT_CLOCK_MIN_LAYER="Metal1"),dict(GRT_ADJUSTMENT=0.20),
                  dict(GRT_LAYER_ADJUSTMENTS=[1,0,0,0,0]),dict(GRT_OVERFLOW_ITERS=5)):
        with pytest.raises(ValueError):
            signal_floor.changed(cfg|patch,step=True)


def test_more_ordinary_iterations():
    from routing import iterations
    def log(n):
        return gzip.decompress((HERE/f"e1-49-ndr-none-probe{n}.log.gz").read_bytes())
    assert log(5).startswith(log(3))
    rows,=iterations.read(log(5).decode())
    assert iterations.totals(rows)==dict(completed=6,cpu=38455,elapsed=14550,last=6100,open_iteration=6)
    assert rows[4]["categories"]=={"Metal Spacing":2130,"Short":6111}
    assert rows[5]["categories"]=={"Metal Spacing":1627,"Short":4473}
    assert rows[5]["layers"]=={"Metal2":4418,"Via2":2,"Metal3":1448,"Via3":1,"Metal4":231}


def test_use_metal1_for_data_only(tmp_path):
    import grt_profile as profiles
    raw=tmp_path/"merged.json"
    raw.write_text('{"RT_MAX_LAYER":"Metal4","PL_TARGET_DENSITY_PCT":49}')
    old=load(raw)
    profiles.prepare(raw,"signal-m1")
    new=load(raw)
    assert new==old|{"CTS_APPLY_NDR":"none","RT_MIN_LAYER":"Metal1","RT_CLOCK_MIN_LAYER":"Metal2"}
    assert profiles.identify(new)=="signal-m1"
    assert profiles.identify(new|dict(GRT_OVERFLOW_ITERS=50),resolved=True)=="signal-m1"
    for patch in (dict(RT_MIN_LAYER="Metal2"),dict(RT_CLOCK_MIN_LAYER=None),
                  dict(RT_CLOCK_MIN_LAYER="Metal1"),dict(CTS_APPLY_NDR="half")):
        with pytest.raises(ValueError):
            profiles.identify(new|patch)


def test_floor_uses_the_same_database():
    control=load(HERE/"e1-49-ndr-none.json")["trials"]["ndr-none"]
    record=load(HERE/"e1-49-signal-floor.json")
    route=record["global_route"]
    assert control["input_sha256"]==record["input_sha256"]
    assert route["profile"]=="signal-m1" and route["config"]==control["config"]|signal_floor.FLOOR
    raw=gzip.decompress((HERE/"e1-49-signal-floor.log.gz").read_bytes())
    assert sha256(raw).hexdigest()==route["evidence"]["openroad-globalrouting.log"]
    assert b"signal min routing layer to: Metal1 and clock min routing layer to Metal2" in raw
    for key,value in grt_read.log_metrics(raw.decode(),"signal-m1").items():
        assert route[key]==value
    assert route["router_seconds"]==1048
    assert route["wire_um"]==5186858 and route["nets"]==control["nets"]
    assert [route["layers"][f"Metal{i}"]["overflow"] for i in range(1,5)]==[1943,106,8202,248]
    assert route["layers"]["Total"]["overflow"]==10499
