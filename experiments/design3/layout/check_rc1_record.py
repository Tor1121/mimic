# SPDX-License-Identifier: Apache-2.0
"""The provisional and final routes must never share a timing row."""
import pytest
from rc1 import record


def values(delta):
    metrics = {"route__drc_errors": delta, "clock__skew__worst_setup": 50}
    for i, c in enumerate(record.corners.CORNERS, 1):
        for arc in ("setup","hold"):
            metrics["timing__"+arc+"__ws__corner:"+c] = delta + i/10
            sign = 1 if arc=="setup" else -1
            metrics["clock__skew__worst_"+arc+"__corner:"+c] = sign*i/4
    return metrics


def test_stopped_route_and_second_extraction(tmp_path):
    before = tmp_path/"44-project-repairrouting"
    after = tmp_path/"58-openroad-stapostpnr"
    for path in (before, after):
        path.mkdir()
    record.write(before/"trial-metrics.json", values(3))
    (tmp_path/"start").write_text("2026-12-24T02:30:00Z\n")
    early = record.read(tmp_path)
    assert "after" not in early and "seconds" not in early
    record.write(after/"state_out.json", {"metrics":values(0)})
    (tmp_path/"end").write_text("2026-12-24T03:00:33Z\n")
    both = record.read(tmp_path)
    assert both["seconds"] == 1833 and early["before"]==both["before"]
    assert both["before"]["counts"]["route__drc_errors"]==3
    assert both["after"]["counts"]["route__drc_errors"]==0
    for i, c in enumerate(record.corners.CORNERS, 1):
        assert both["before"]["corners"][c]["hold_ns"] == 3+i/10
        assert both["after"]["corners"][c]["setup_ns"] == i/10
        assert both["after"]["corners"][c]["setup_skew_ns"] == i/4
        assert both["before"]["corners"][c]["hold_skew_ns"] == -i/4


def test_lost_skew():
    raw = values(1)
    del raw["clock__skew__worst_hold__corner:"+record.corners.FAST]
    with pytest.raises(ValueError):
        record.timing(raw)


def test_two_congestion_tables_are_distinct():
    text = """Final congestion report:
Metal1 0 0 0.00% 0 / 0 / 0
Metal2 110 45 40.91% 0 / 0 / 0
Metal3 100 99 99.00% 1 / 2 / 3
Metal4 130 100 76.92% 0 / 0 / 0
Total 340 244 71.76% 1 / 2 / 3
"""
    both = record.layers(text + text.replace("1 / 2 / 3", "0 / 0 / 0"))
    assert [v["Metal3"]["overflow"] for v in both]==[3,0]
    with pytest.raises(ValueError):
        record.layers(text.replace("Total 340", "Total 341"))


def test_retain_last_available_views_with_origins(tmp_path):
    run = tmp_path/"chip/runs/wokwi"
    file = run/"15-openroad-rcx/top.spef"
    file.parent.mkdir(parents=True)
    file.write_bytes(b"existing\n")
    record.write(file.parent/"state_out.json", {"spef":{"nom_*":str(file)}})
    record.preserve_partial(tmp_path,run)
    partial = tmp_path/"partial"
    row = record.load(partial/"views.json")["spef"]
    assert row["step"]=="15-openroad-rcx"
    assert row["sha256"]==record.digest(partial/"spef/top.spef")==record.digest(file)
    assert not (run/"final").exists()
