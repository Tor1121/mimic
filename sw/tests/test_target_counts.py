"""Reconcile the role table, the original evidence and the new trials."""
import re

from test_device_protocols import DECODERS
from test_protocol_count import ROOT, PAGE, rows, counted
from test_register_targets import READINGS, TARGETS, I2C, SPI


def test_roles_and_current_totals():
    ours, pico, other = counted()
    _, additions = rows("Seven families added on December 15", "The first 35 families")
    wire = ours | pico | {row[0] for row in additions}
    _, first = rows("Device protocols on existing buses", "Seven families added on December 15")
    header, current = rows("Device roles and replies", "Device protocols on existing buses")
    assert header[2] == "Chip side"
    devices = {row[0] for row in current}
    assert len(current) == len(devices)
    assert devices == DECODERS.keys() | TARGETS.keys()
    assert devices.isdisjoint(wire | other)
    assert TARGETS.keys() == READINGS.keys() == I2C.keys() | SPI.keys()
    assert f"an outside controller in {len(TARGETS)} trials" in PAGE
    assert f"For {len(TARGETS.keys() - {'EDID'})} writable targets" in PAGE
    first_bus = {}
    for name, bus, role, _, _ in first:
        assert role.startswith("**Both**" if name == "LM75A" else "**Controller**")
        first_bus[name] = bus

    inventory = (ROOT / "verif/heldout/decoders-71f4514.tsv").read_text()
    inputs = dict(row.split("\t")[:2] for row in inventory.splitlines() if not row.startswith("#"))
    for name, bus, side, decoder, result in current:
        assert bus in wire and result
        if name in first_bus:
            assert bus == first_bus[name]
        if name in TARGETS:
            assert READINGS[name] and bus == ("I2C" if name in I2C else "SPI")
        if name in first_bus and (name == "LM75A" or name in TARGETS):
            assert side == "Both"
        else:
            assert side == ("Controller" if name in first_bus else "Device")
        judge = TARGETS.get(name, DECODERS.get(name)).split(":")[0]
        assert decoder == f"`{judge}`" and inputs[judge] == bus.lower()

    for name, copies in (("docs/in-depth.md", 2), ("docs/status-in-detail.md", 1), ("docs/protocols.md", 1),
                         ("docs/check-it-yourself.md", 1), ("docs/tour.md", 0), ("docs/verification.md", 0)):
        page = (ROOT / name).read_text()
        assert re.findall(r"Wire protocols span \*\*(\d+) protocol families", page) == [str(len(wire))] * copies
        assert re.findall(r"\*\*(\d+) distinct device protocols", page) == [str(len(devices))] * copies
        links = int(name in ("docs/in-depth.md", "docs/status-in-detail.md", "docs/tour.md", "docs/verification.md"))
        assert re.findall(r"\[(\d+) distinct device protocols\]", page) == [str(len(devices))] * links


def candidate_names(table):
    entries = [line.split("|")[1].strip() for line in table.splitlines() if line.startswith("| ")]
    return set(entries[2:])


def test_wire_screen_and_reserves():
    reports = ROOT / "flow/reports"
    plan = (reports / "protocol-candidates-2026-12-17.md").read_text()
    followup = (reports / "protocol-targets-2026-12-17.md").read_text()
    wire = candidate_names(plan.split("## Wire protocols")[1].split("## Device protocols")[0])
    decisions, trials = followup.split("## Device trials")
    assert candidate_names(decisions) == wire
    assert f"**{len(wire)} wire candidates are deferred**" in PAGE
    reserves = candidate_names(plan.split("### Reserves")[1])
    promoted = TARGETS.keys() - DECODERS.keys()
    assert promoted == candidate_names(trials) and promoted <= reserves
    assert f"{len(TARGETS) - len(promoted)} existing protocols and {len(promoted)} new ones" in " ".join(PAGE.split())
    for line in trials.splitlines():
        if line.startswith("| ") and line.split("|")[1].strip() in promoted:
            name, decoder = [cell.strip() for cell in line.split("|")[1:3]]
            assert TARGETS[name] == decoder
    assert f"**{len(reserves - promoted)} device candidates remain untried**" in PAGE


def test_target_replays():
    record = ROOT / "verif/replay/targets-2026-12-17.tsv"
    clocks = {}
    for line in record.read_text().splitlines():
        test, models, cycles, result = line.split("\t")
        assert test not in clocks and models == "1" and int(cycles) > 0 and result == "identical"
        clocks[test] = int(cycles)
    for name in TARGETS:
        runs = [clocks[f"tests/test_register_targets.py::test_target_{kind}[{name}]"] for kind in ("pins", "sigrok")]
        assert runs[0] == runs[1]
    assert len(clocks) == 2 * len(TARGETS)
    assert f"{sum(clocks.values()):,} clocks across both runs" in PAGE
