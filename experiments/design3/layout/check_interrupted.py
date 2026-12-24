# SPDX-License-Identifier: Apache-2.0
"""Never infer successful completion from positive slack in an interrupted job."""
import pytest
from check_explore import fixture, partial, write
import explore as e


@pytest.mark.parametrize("missing", [("end",), ("exit.code",), ("end", "exit.code")])
def test_stopped_after_extraction(tmp_path, missing):
    area = fixture(tmp_path)
    for name in missing:
        (area/name).unlink()
    values = {"design__instance__count__stdcell": 101}
    for corner in e.corners.CORNERS:
        for key in e.corners.COUNTERS.values():
            values[key+"__corner:"+corner] = 0
        values["timing__setup__ws__corner:"+corner] = .8
        values["timing__hold__ws__corner:"+corner] = .33
    write(area/"63-openroad-stapostpnr/state_out.json", {"metrics":values})
    row = e.inspect_reports(area)
    assert row["phase"] == "post-route" and row["interrupted"]
    assert row["stage_seconds"] is row["tool_exit"] is None
    assert "metrics" not in row and "reported_views" not in row
    assert row["minima_ns"] == {"setup":.8, "hold":.33}
    assert row["sta_only"] == {"design__instance__count__stdcell":101}
    partial(area)
    row = e.inspect_reports(area)
    assert row["interrupted"] and row["phase"] == "incomplete"
    assert "minima_ns" not in row and "sta_only" not in row


def test_duration(tmp_path):
    area = fixture(tmp_path)
    write(area/"end", "2026-12-21T00:00:00Z")
    with pytest.raises(ValueError,match="End before"):
        e.inspect_reports(area)
