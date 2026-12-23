# SPDX-License-Identifier: Apache-2.0
"""A route name alone cannot establish the identity of a placement."""
from copy import deepcopy
from hashlib import sha256

import pytest
import reopen


def manifest():
    return [dict(id=i+1, bytes=17, run=20, head="1"*40,
                 name="d3-e1-49-"+s, folder="d3-e1-49-"+s,
                 sha256=sha256(s.encode()).hexdigest()) for i,s in enumerate(sorted(reopen.PARTS))]


def test_key():
    rows = manifest()
    prefix, variant, density, ref = reopen.inputs(list(reversed(rows)))
    assert (prefix, variant, density) == ("d3-e1-49", "e1", 49)
    report, = [r for r in rows if r["name"].endswith("-reports")]
    assert ref["archive_sha256"] == report["sha256"] and ref["artifact"] == report["id"]


@pytest.mark.parametrize("fault", [
    "missing", "extra", "id", "head", "run", "folder", "other", "reserved", "unsupported",
    "count", "low", "high", "anonymous", "repeated", "duplicate",
])
def test_archives(fault):
    rows = manifest()
    if fault == "missing":
        rows.pop()
    elif fault == "extra":
        rows.append(dict(rows[0], id=88, name="extra", folder="extra"))
    elif fault in ("id", "head", "run"):
        rows[1][fault] = {"id":rows[0]["id"], "head":"2"*40, "run":18}[fault]
    elif fault == "folder":
        rows[0]["folder"],rows[1]["folder"] = rows[1]["folder"],rows[0]["folder"]
    elif fault in ("other", "anonymous"):
        rows[1]["name"] = rows[1]["folder"] = ("d3-c2-49-paths" if fault == "other" else "x")
    elif fault in ("repeated", "duplicate"):
        rows[0]["name" if fault=="repeated" else "folder"] = rows[1]["name" if fault=="repeated" else "folder"]
    else:
        substitute = dict(reserved="held-d3-e1-49", unsupported="d3-d2-49",
                          count="d3-e1-049", low="d3-e1-34", high="d3-e1-66")[fault]
        for row in rows:
            row["name"] = row["folder"] = row["name"].replace("d3-e1-49", substitute)
    with pytest.raises(ValueError):
        reopen.inputs(rows)


def same():
    corners = {c:dict(setup_ns=1,hold_ns=.25) for c in reopen.change.CORNER}
    views = {key:sha256(key.encode()).hexdigest() for key in ("nl","def","gds","odb","sdc")}
    data = dict(toolchain=reopen.dev4.identify(), variant="e1", requested=49, clock_ns=20.833333,
                staged_tree="a"*40, source="b"*40, reported_checks=dict(overlaps=0), power=dict(errors=0))
    route = dict(data,phase="post-route",tool_exit=0,corners=corners,reported_views=views,
                 sta_sha256="d"*64,metrics=dict(cells=10))
    doc = dict(data,librelane_status=0,corners=dict(corners,sta_sha256="d"*64),verified_sha256=views,
               timing=dict(cells=10))
    return route, deepcopy(doc)


def test_bind_complete():
    route,doc = same()
    reopen.bind(route,doc,"e1",49)


@pytest.mark.parametrize("path", [
    ("variant",), ("requested",), ("librelane_status",), ("toolchain","version"), ("toolchain","pdk"),
    ("source",), ("staged_tree",), ("clock_ns",), ("power","errors"), ("reported_checks","overlaps"),
    ("timing","cells"), ("corners","sta_sha256"),
    *(("verified_sha256",k) for k in ("nl","def","gds","odb","sdc")),
    *(("corners",c,k) for c in reopen.change.CORNER for k in ("hold_ns","setup_ns")),
])
def test_different_result(path):
    route,doc = same()
    item = doc
    for key in path[:-1]:
        item = item[key]
    item[path[-1]] = "changed"
    with pytest.raises(ValueError):
        reopen.bind(route,doc,"e1",49)
