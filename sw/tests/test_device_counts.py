"""Keep the wire catalogue and protocols layered over its buses separate."""
import re

from test_protocol_count import ROOT, counted, rows
from test_device_protocols import DECODERS, EXPECTED


def test_two_protocol_counts():
    ours, pico, emulator = counted()
    _, additions = rows("Seven families added on December 15", "The first 35 families")
    wire = ours | pico | {r[0] for r in additions}
    _, devices = rows("Device protocols on existing buses", "Seven families added on December 15")
    assert len(devices) == len(DECODERS)
    assert {r[0] for r in devices} == DECODERS.keys() == EXPECTED.keys()
    assert DECODERS.keys().isdisjoint(wire | emulator)
    for device, bus, operation, decoder, reading in devices:
        assert bus in wire and operation and reading and EXPECTED[device]
        assert decoder == "`" + DECODERS[device].split(":")[0] + "`"

    for name, copies in (("docs/in-depth.md", 2), ("docs/status-in-detail.md", 1), ("docs/check-it-yourself.md", 1),
                         ("docs/protocols.md", 1), ("docs/tour.md", 0), ("docs/verification.md", 0)):
        page = (ROOT / name).read_text()
        assert re.findall(r"Wire protocols span \*\*(\d+) protocol families", page) == [str(len(wire))] * copies
        assert re.findall(r"\*\*(\d+) device protocols", page) == [str(len(devices))] * copies
        assert all(int(n) == len(devices) for n in re.findall(r"(\d+) device protocols", page))
        if copies:
            assert "unlike the held-out rounds" in page


def test_selected_devices_match_the_plan_and_pinned_inventory():
    plan = (ROOT / "flow/reports/protocol-candidates-2026-12-17.md").read_text()
    selected, reserves = plan.split("### Selected for this batch")[1].split("### Reserves")
    wire = plan.split("## Wire protocols")[1].split("## Device protocols")[0]
    remaining_wire = len(re.findall(r"^\| ", wire, re.M)) - 2
    remaining_devices = len(re.findall(r"^\| ", reserves, re.M)) - 2
    page = (ROOT / "docs/protocols.md").read_text()
    assert f"leaves {remaining_wire} wire and {remaining_devices} device candidates" in page
    candidates = [line.split("|")[1:4] for line in selected.splitlines() if line.startswith("| ")][2:]
    inventory = (ROOT / "verif/heldout/decoders-71f4514.tsv").read_text()
    inputs = dict(line.split("\t")[:2] for line in inventory.splitlines() if not line.startswith("#"))
    _, devices = rows("Device protocols on existing buses", "Seven families added on December 15")
    assert sorted((name.strip(), bus.strip(), decoder.strip()) for name, bus, decoder in candidates) == sorted(
        (name, bus, decoder.strip("`")) for name, bus, _, decoder, _ in devices)
    for _, bus, _, decoder, _ in devices:
        assert inputs[decoder.strip("`")] == bus.lower()


def test_each_device_has_both_replays():
    record = ROOT / "verif/replay/devices-2026-12-17.tsv"
    clocks = {}
    for row in record.read_text().splitlines():
        test, models, cycles, verdict = row.split("\t")
        assert test not in clocks and models == "1" and int(cycles) > 0
        assert verdict == "identical"
        clocks[test] = int(cycles)
    assert set(clocks) == {f"tests/test_device_protocols.py::test_device_{kind}[{device}]"
                           for device in DECODERS for kind in ("pins", "sigrok")}
    page = (ROOT / "docs/protocols.md").read_text()
    assert f"{sum(clocks.values()):,} clocks across the two runs per row" in page
