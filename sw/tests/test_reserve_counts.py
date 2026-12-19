"""Reconcile current headlines, the reserve pool and the replay evidence."""
import re

from test_batch_counts import decoded_families
from test_protocol_count import ROOT, PAGE, counted, rows
from test_reserve_devices import BUS, DIAGNOSTICS, READINGS
from test_target_counts import candidate_names

TRIALS = "Device trials on December 18"
EXCLUDED = "Device candidates left out of the counts"
WIRES = "Wire trials on December 17"
PREVIOUS = "Further device trials"
ROLES = "Device roles and replies"


def test_current_protocol_totals():
    ours, existing, emulator = counted()
    _, december15 = rows("Seven families added on December 15", "The first 35 families")
    _, december17 = rows(WIRES, PREVIOUS)
    _, december19 = rows("Wire trials on December 19", TRIALS)
    wire = ours | existing | {row[0] for row in december15 + december17 + december19}
    decoded = decoded_families()
    assert decoded <= wire
    _, first = rows(ROLES, "Device protocols on existing buses")
    _, later = rows(PREVIOUS, ROLES)
    header, latest = rows(TRIALS, EXCLUDED)
    assert header[2] == "Chip side"
    assert sorted(r[0] for r in latest) == sorted(READINGS)
    devices = {r[0] for r in first + later + latest}
    assert len(devices) == len(first + later + latest)
    assert devices.isdisjoint(wire | emulator)

    _, rejected = rows(EXCLUDED, WIRES)
    assert devices.isdisjoint(r[0] for r in rejected)
    for name in ("README.md", "STATUS.md", "docs/protocols.md", "docs/tour.md",
                 "docs/check-it-yourself.md", "docs/verification.md"):
        page = (ROOT / name).read_text()
        copies = 2 if name == "README.md" else 1
        for pattern, names in ((r"\*\*(\d+) wire families\*\*", wire),
                               (r"(?:Sigrok reads |wire families\*\*, )(?:\*\*)?(\d+)", decoded),
                               (r"\*\*(\d+)\*\* \[device protocols\]\(", devices)):
            assert re.findall(pattern, page) == [str(len(names))] * copies, name


def test_reserve_dispositions():
    reports = ROOT / "flow/reports"
    pool = (reports / "protocol-candidates-2026-12-17.md").read_text()
    plan = (reports / "protocol-reserves-2026-12-18.md").read_text()
    _, first = rows(ROLES, "Device protocols on existing buses")
    _, later = rows(PREVIOUS, ROLES)
    remaining = candidate_names(pool.split("### Reserves")[1]) - {r[0] for r in first + later}
    _, latest = rows(TRIALS, EXCLUDED)
    header, rejected = rows(EXCLUDED, WIRES)
    assert header[2] == "Chip side"
    assert sorted(r[0] for r in latest + rejected) == sorted(remaining)
    assert candidate_names(plan) == remaining
    assert f"**{len(rejected)} candidates remain unqualified**" in PAGE
    assert f"**{len(remaining - candidate_names(plan))} unscreened device candidates**" in PAGE

    inventory = (ROOT / "verif/heldout/decoders-71f4514.tsv").read_text()
    inputs = dict(row.split("\t")[:2] for row in inventory.splitlines() if not row.startswith("#"))
    planned = [line.split("|")[1:4] for line in plan.splitlines() if line.startswith("| ")][2:]
    planned = {name.strip(): (bus.strip(), dec.strip()) for name, bus, dec in planned}
    assert BUS.keys() == (remaining - {"LTC2420"}) | {"LTC2422 diagnostic"}
    for name, bus, role, decoder, description in latest + rejected:
        assert description and (bus, decoder.strip("`")) == planned[name]
        assert role == ("Controller" if name == "DAC8562" else "Device")
        if name in READINGS:
            device = READINGS[name][0]
        else:
            case = "LTC2422 diagnostic" if name == "LTC2420" else name
            device = DIAGNOSTICS.get(case)
        if device:
            assert decoder == f"`{device}`" and inputs[device] == bus.lower()
        else:
            assert decoder == "–" and name.lower() not in inputs


def test_reserve_replay():
    record = ROOT / "verif/replay/reserves-2026-12-18.tsv"
    clocks = {}
    for line in record.read_text().splitlines():
        test, chips, ticks, verdict = line.split("\t")
        assert test not in clocks and chips == "1" and int(ticks) > 0 and verdict == "identical"
        clocks[test] = int(ticks)
    prefix = "tests/test_reserve_devices.py::test_reserve_"
    expected = {prefix + f"pins[{name}]" for name in BUS}
    for name in READINGS.keys() | DIAGNOSTICS.keys():
        check = prefix + f"sigrok[{name}]"
        assert clocks[check] == clocks[prefix + f"pins[{name}]"]
        expected.add(check)
    assert clocks.keys() == expected
    assert f"**{sum(clocks.values()):,} clocks**" in PAGE
