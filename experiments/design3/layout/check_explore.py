# SPDX-License-Identifier: Apache-2.0
"""Separate partial estimates, complete timing and post-layout certificates."""
from zipfile import ZipFile

import pytest

import explore as e
from check_restore import archive, write


def fixture(directory):
    area = archive(directory)[1]/"evidence"
    info = e.load(e.HERE.parent/"identity.json")
    source = info["variants"]["d2"]
    write(area/"stage.txt", "\n".join(
        (info["parent"], info["parent_src"], source["tree"], source["src"])))
    write(area/"start", "2026-12-22T00:00:00Z")
    write(area/"end", "2026-12-22T01:10:05Z")
    write(area/"exit.code", "3")
    return area


def partial(area):
    sta = area/"63-openroad-stapostpnr/state_out.json"
    prior = area/"32-openroad-stamidpnr"
    sta.parent.rename(prior)
    return prior


def test_earlier_typical_is_not_post_route(tmp_path):
    area = fixture(tmp_path)
    prior = partial(area)
    write(prior/"state_out.json", {"metrics": {"timing__hold__ws__corner:"+e.corners.TYP: .2}})
    row = e.inspect_reports(area)
    assert row["phase"] == "incomplete" and row["tool_exit"] == 3
    assert row["stage_seconds"] == 4205 and "minima_ns" not in row
    assert list(row["intermediate_only"].values()) == [.2]


def test_all_corners_before_drc(tmp_path):
    area = fixture(tmp_path)
    keys = e.corners.COUNTERS
    metrics = {}
    for c in e.corners.CORNERS:
        for name in keys.values():
            metrics[name+"__corner:"+c] = 0
        metrics["timing__setup__ws__corner:"+c] = .41 if c == e.corners.TYP else .51
        metrics["timing__hold__ws__corner:"+c] = -.0002 if c == e.corners.SLOW else .29
    sta = area/"63-openroad-stapostpnr/state_out.json"
    write(sta, {"metrics": metrics})
    (area/"corners.json").unlink()
    row = e.inspect_reports(area)
    assert row["minima_ns"] == {"setup": .41, "hold": -.0002}
    assert row["phase"] == "post-route" and "metrics" not in row
    write(area/"exit.code", "0")
    with pytest.raises(ValueError, match="Missing final"):
        e.inspect_reports(area)
    metrics["timing__setup__ws__corner:"+e.corners.TYP] = float("nan")
    write(sta, {"metrics": metrics})
    with pytest.raises(ValueError, match="Invalid corner"):
        e.inspect_reports(area)


@pytest.mark.parametrize("damage", ["digest", "clock", "source", "image", "path", None])
def test_zip_inputs(tmp_path, damage):
    area = fixture(tmp_path)
    partial(area)
    if damage == "clock":
        write(area/"config_merged.json", {"CLOCK_PERIOD": 25})
    if damage in ("source", "image"):
        write(area/("stage.txt" if damage == "source" else "image.txt"), "wrong")
    path = tmp_path/"measure.zip"
    with ZipFile(path, "w") as out:
        for name in area.rglob("*"):
            if name.is_file():
                out.write(name, name.relative_to(tmp_path))
        if damage == "path":
            out.writestr("../other-file", "X")
    rec = {"archive_sha256": e.digest(path) if damage != "digest" else "0"*64}
    if damage:
        with pytest.raises(ValueError):
            e.read_zip(path, rec)
    else:
        assert e.read_zip(path, rec)["variant"] == "d2"
