# SPDX-License-Identifier: Apache-2.0
"""Verify stopped DRT iteration reports without accepting partial files as maps."""
import json
import tarfile

import pytest

from routing import marker_grid as grid, save_markers


SHORT = (b"violation type: Short\n\tsrcs: net:n1 iterm:S/A\n"
         b"\tbbox = (7.1000, 0.0000) - (7.3000, 0.2000) on Layer Metal2\n")
CUT = (b"violation type: Cut Short\n\tsrcs:\n\tcomment: x\n"
       b"\tbbox = (1724.0000, 710.0000) - (1724.1600, 710.6400) on Layer Via2\n")
ROW = dict(layers=dict(Metal2=1,Via2=1), categories=dict(Short=2), count=2)


def test_shapes_source_order_and_edge_cells():
    d, old = grid.compare(CUT+SHORT, ROW)
    assert d["unchanged"] is None
    assert d["busiest"] == [[1,0,1],[238,97,1]]
    new, _ = grid.compare(SHORT.replace(b"net:n1 iterm:S/A",b"iterm:S/A net:n1")+CUT, ROW, old)
    assert new["unchanged"] == 2
    new, _ = grid.compare(SHORT.replace(b"net:n1", b"net:n2")+CUT, ROW, old)
    assert new["unchanged"] == 1
    assert grid.compare(SHORT[:-6], {}) == (dict(status="no completed iteration"),None)


@pytest.mark.parametrize("raw", [
    SHORT, SHORT*2, SHORT+CUT[:-1], SHORT+CUT.replace(b": Cut Short",b": Short 2"),
    SHORT+CUT.replace(b"1724.1600",b"1724.1610"), SHORT+CUT.replace(b"710.0000",b"710.0001"),
    SHORT+CUT.replace(b"710.0000",b"710.6410"), SHORT+CUT.replace(b"srcs:",b"sets:"),
    SHORT+CUT.replace(b"Via2",b"Via3"), SHORT+CUT.replace(b"Via2",b"Outside"),
])
def test_log_and_file_must_agree(raw):
    with pytest.raises(ValueError):
        grid.compare(raw,ROW)


def test_category_limit_never_returns_a_peak():
    row = dict(layers=dict(Metal2=10000,Metal3=1), categories=dict(Short=10001), count=10001)
    d, previous = grid.compare(10000*SHORT,row)
    assert previous is None and d==dict(status="incomplete at category limit",saved=10000,count=10001)


def sample(tmp_path):
    root = tmp_path/"run"
    probe = root/"47-project-repairrouting/tmp_X/runs/wokwi/01-openroad-detailedrouting"
    for where in (probe, root/"48-openroad-detailedrouting"):
        for a in (0,1):
            f = where/f"drt-run-{a}"
            f.mkdir(parents=True)
            (f/"chip.drc-5.rpt").write_bytes(SHORT+CUT)
            (f/"chip.drc-10.rpt").write_bytes(SHORT+CUT[:15])
    target=tmp_path/"stopped.tar.gz"
    with target.open("wb") as stream:
        save_markers.save(root,stream)
    return target


def test_select_step_and_antenna_round(tmp_path):
    archive = sample(tmp_path)
    done = (b"[INFO DRT-0199]   Number of violations = 2.\n"
            b"Viol/Layer     Metal2 Via2\nShort         1  1\n"
            b"[INFO DRT-0267] cpu time = 00:00:03, elapsed time = 00:00:01, mem\n")
    start = b"[INFO DRT-0195] Start 0th optimization iteration.\n"
    end = b"[INFO DRT-0195] Start 5th optimization iteration.\n"
    data = start+done+start+done+end+done+b"[INFO DRT-0195] Start 10th optimization iteration.\n"
    for stage in ("probe","outer"):
        results = grid.read(archive,data,stage,1)["measured"]
        assert [(r["iteration"], r["status"]) for r in results] == [
            (5,"matched"),(10,"no completed iteration")]
        with pytest.raises(ValueError):
            grid.read(archive,data,stage,0)
        with pytest.raises(ValueError):
            grid.read(archive,data,stage,2)


@pytest.mark.parametrize("edit", ["hash","size","step","iteration","duplicate","link","extra"])
def test_reject_changed_index(tmp_path, edit):
    archive = sample(tmp_path)
    with tarfile.open(archive) as t:
        items = {e.name:t.extractfile(e).read() for e in t}
    manifest = json.loads(items.pop("index.json"))
    first = next(iter(manifest))
    if edit=="hash":
        items[first] = items[first].replace(b"net:n1",b"net:n2")
    elif edit=="size":
        manifest[first]["size"] += 1
    elif edit=="step":
        manifest[first]["source"] = "../other-run"
    elif edit=="iteration":
        manifest[first]["iteration"] += 1
    with tarfile.open(archive,"w:gz") as t:
        for key, data in items.items():
            save_markers.add(t,key,data)
        if edit=="duplicate":
            save_markers.add(t,first,items[first])
        elif edit=="extra":
            save_markers.add(t,"other",b"x")
        elif edit=="link":
            link=tarfile.TarInfo("name")
            link.type=tarfile.SYMTYPE
            link.linkname=first
            t.addfile(link)
        save_markers.add(t,"index.json",json.dumps(manifest).encode())
    with pytest.raises(ValueError):
        list(grid.members(archive))
