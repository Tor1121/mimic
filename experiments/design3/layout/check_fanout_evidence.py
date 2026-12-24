# SPDX-License-Identifier: Apache-2.0
"""Compare declared pin limits and the actual CTS grouping mode on one placement."""
import pytest

from check_clock_loads import ROOT,read
import dev4
import strength_setup as sta


LIMITS=dev4.load(ROOT/"e1-49-fanout-limits.json")


def test_pin_limits():
    assert LIMITS["version"]==dev4.VERSION and LIMITS["pdk"]==dev4.identify()["pdk"]
    files=LIMITS["libraries"]
    assert len(files)==3
    assert files[sta.LIBS[0][0].split("/")[-1]]["sha256"]==sta.LIBS[0][1]
    for v in files.values():
        assert v["attributes"]=={"31":"default_fanout_load : 1;","36":"default_max_fanout : 8;"}


@pytest.mark.parametrize("key,size",[("auto",None),("s7",7),("s8",8)])
def test_clustering_mode(key,size):
    log=LIMITS["trees"][key]
    run=read(key)
    assert log["log_sha256"]==run["clock_log_sha256"]
    assert log["MAX_FANOUT_CONSTRAINT"]==sta.SETTINGS["MAX_FANOUT_CONSTRAINT"]==10
    assert log["CTS_SINK_CLUSTERING_SIZE"]==size
    rows=log["messages"]
    assert sum(n for s,n in rows.items() if "Macro  sinks" in s)==1
    by_cap=sum(n for s,n in rows.items() if "based on buffer max cap." in s)
    by_count=sum(n for s,n in rows.items() if "Register sinks" in s)
    if size is None:
        assert (by_cap,by_count)==(41,0)
        assert any("Best clustering solution" in s and "size of 8" in s for s in rows)
        assert run["counts"]["maximum"]>8 and run["counts"]["violations"]==106
    else:
        assert (by_cap,by_count)==(0,41)
        assert any(f"groups of up to {size} " in s and n==41 for s,n in rows.items())
        assert run["counts"]["maximum"]==8 and run["counts"]["violations"]==0
