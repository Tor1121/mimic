# SPDX-License-Identifier: Apache-2.0
"""The seven-sink clock result and the two electrical checks that still depend on wires."""
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import sys

import pytest

from check_clock_loads import ROOT, read
import clock_compare
import dev4
from hold_paths import choose
from routing import mid
import strength_setup

sys.path.insert(0, str(ROOT.parents[3]))
from verif.layout import electrical  # noqa: E402


DATA = json.loads(gzip.decompress((ROOT/"e1-49-after-clustering.json.gz").read_bytes()))
INPUTS = {name: json.loads((ROOT/f"e1-49-{name}-repair.json").read_bytes())["output_sha256"]
          for name in ("ndr-none", "groups8-m1", "groups8-m1-s7")}
TAGS = {inputs["odb"]: name for name, inputs in INPUTS.items()}
ROWS = {(TAGS[r["views"]["odb"]], r["corner"]): r for r in DATA["rows"]}
FAST, SLOW, TYP = mid.CORNERS
AUTO, SEVEN = "groups8-m1", "groups8-m1-s7"


def test_saved_estimates_only():
    assert DATA["estimated"] is True and DATA["version"] == dev4.VERSION
    assert DATA["pdk"] == dev4.identify()["pdk"]
    assert len(ROWS) == len(DATA["rows"]) == 7
    assert set(ROWS) == {(p, c) for p in (AUTO, SEVEN) for c in mid.CORNERS} | {("ndr-none", TYP)}
    for (name, corner), row in ROWS.items():
        assert row["views"] == INPUTS[name]
        assert len(row["report_sha256"]) == 15 and len(row["libraries"]) == 3
        assert row["sdc"] == strength_setup.SDC
        if corner == SLOW:
            assert row["libraries"] == {Path(k).name: v for k, v in strength_setup.LIBS}
        assert row["libraries"] == ROWS[SEVEN, corner]["libraries"]
        with pytest.raises(ValueError):
            clock_compare.corner_metrics({k + "__corner:" + corner: v for k, v in row["metrics"].items()})
    baseline = json.loads((ROOT/"e1-49-ndr-none-after-global.json").read_bytes())
    for key, report in baseline["reports"].items():
        assert ROWS["ndr-none", TYP]["reports"][key] == report["text"]


@pytest.mark.parametrize("name,corner", ROWS)
def test_clocks_and_violations(name, corner):
    row = ROWS[name, corner]
    saved = read("s7-resized" if name == SEVEN else name)
    assert saved["source"]["odb"] == row["views"]["odb"]
    assert saved["source"]["nl"] == row["views"]["nl"]
    hits = list(electrical.failures(row["reports"]["electrical"]))
    assert sorted(hits) == sorted(electrical.failures(saved["fanout"]))
    counts = Counter(kind for kind, *_ in hits)
    for kind in ("cap", "slew", "fanout"):
        assert counts[kind] == row["metrics"]["design__max_" + kind + "_violation__count"]
    assert counts == {"fanout": 1 if name == SEVEN else 106}
    description = saved.get("db", saved.get("clock_db"))
    clocks = {words[6]: words[1] for line in description.splitlines()
              if (words := line.split())[0] == "Clock" and len(words) == 7}
    if name == SEVEN:
        assert hits == [("fanout", saved["driver"], 8, 10)]
        assert saved["driver"] not in clocks and saved["net"] == "net15985"
        assert row["unloaded"] == 154
    else:
        nets = sorted(clocks[pin] for _, pin, limit, actual in hits if actual > limit == 8)
        assert len(nets) == 106 and nets[0] == "clknet_leaf_0_clk_regs"
    assert "Found 0 partially unannotated drivers." in row["reports"]["electrical"]


@pytest.mark.parametrize("name,corner", ROWS)
def test_signed_reports(name, corner):
    row = ROWS[name, corner]
    for arc, mode in mid.TIMING:
        for report, key in (("ws", f"timing__{arc}__ws"), ("skew", f"clock__skew__worst_{arc}")):
            filename = f"{report}.{mode}.rpt"
            raw = row["reports"][filename]
            assert mid.digest(raw.encode()) == row["report_sha256"][filename]
            prefix = f"Writing metric {key}__corner:{corner}: "
            value, = map(float, re.findall("^" + prefix + r"(\S+)$", raw, re.M))
            assert value == pytest.approx(row["metrics"][key], rel=5e-6)
            if report == "skew":
                terms = clock_compare.parse_skew(raw, corner, arc)
                assert terms["skew"] == pytest.approx(value, abs=.000001)
            else:
                table = row["paths"][mode]
                assert len(table) == 2000
                assert min(t for t, _ in table.values()) == pytest.approx(value, abs=.000001)
                first = row["reports"][mode]
                assert "clock source latency" in first and "clk (in)" in first
                assert "clock uncertainty" in first
                assert "data arrival time" in first


def test_clock_properties_directly():
    for which in (("ndr-none", TYP), (SEVEN, SLOW)):
        data = ROWS[which]
        assert data["reports"]["unpropagated"] == ""
        assert "Virtual: yes\nPropagated: no\n" in data["reports"]["clock"]
        assert data["query"].startswith("Routing query: 1 1\nClock query: clk 0 1\n")
        assert data["replayed_sha256"] == data["report_sha256"]
    query = ROWS[SEVEN, SLOW]["query"]
    assert "0.194330    0.400870 (MET)" in query
    assert "0.012215    0.051785 (MET)" in query


def test_four_estimated_short_paths_have_one_input():
    for name, counts in ((AUTO, [73, 883]), (SEVEN, [4, 459])):
        values = ROWS[name, FAST]["paths"]["min"]
        assert [sum(t < limit for t, _ in values.values()) for limit in (.15, .30)] == counts
    data = ROWS[SEVEN, FAST]
    early, late = data["paths"]["min"], ROWS[SEVEN, SLOW]["paths"]["max"]
    short = {k: t for k, (t, _) in early.items() if t < .15}
    assert short == {"_52087_/D": .134084, "_52055_/D": .141352,
                     "_51991_/D": .143288, "_52023_/D": .143292}
    assert min(late[k][0] for k in short) == 5.871877
    cells = list(electrical.cells("\n".join(data["short"].values())))
    assert {name + "/D" for name, _, _ in cells} == set(short)
    assert {kind for _, kind, _ in cells} == {choose.REGISTER}
    fifo = "u_core.g_sm[3].u_fifo."
    assert {pins["D"] for _, _, pins in cells} == {fifo + "b_wdata[3]"}
    assert {pins["Q"] for _, _, pins in cells} == {fifo + f"g_word[{i}].word[3]" for i in range(4, 8)}
    assert early["u_core.u_store.u_sram/A_WEN"][0] == .306900
    with pytest.raises(ValueError, match=r"Unexpected short path to .*A_WEN"):
        choose.select(early, late, .330, .400, paired=True)
    # Replay a separate threshold for its count only, without editing any layout.
    choice = choose.select(early, late, .300, .400, paired=True)
    assert Counter(choice.values()) == dict(medium=259, long=101, short=98, pair=1)


def test_missing_control_or_new_result_cannot_be_merged():
    ctrl = dict(views={"odb": "A"}, corner=FAST, report_sha256={"clock.rpt": "X"})
    extra = dict(ctrl, query="details")
    assert mid.join([ctrl, extra])["rows"][0]["query"] == "details"
    for records in ([extra], [ctrl, ctrl], [ctrl, dict(extra, report_sha256={"clock.rpt": "Y"})]):
        with pytest.raises(ValueError):
            mid.join(records)


def test_report_bytes_across_compression(tmp_path):
    for i in range(14):
        (tmp_path/f"{i}.rpt").write_bytes(b"report\n")
    compressed = tmp_path/"min.rpt.gz"
    compressed.write_bytes(gzip.compress(b"slack\n", mtime=1))
    raw = mid.hashes(tmp_path)
    assert raw["min.rpt"] == mid.digest(b"slack\n")
    compressed.write_bytes(gzip.compress(b"slack\n", mtime=2))
    assert raw == mid.hashes(tmp_path)
    compressed.write_bytes(gzip.compress(b"changed\n", mtime=1))
    assert raw != mid.hashes(tmp_path)
    (tmp_path/"min.rpt").write_bytes(b"slack\n")
    with pytest.raises(ValueError, match="repeated report"):
        mid.hashes(tmp_path)
