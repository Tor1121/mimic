"""Count the catalogue by family, by device and by independent coverage."""
import re

from test_peripheral_trials import CASES
from test_protocol_count import ROOT, PAGE, counted, rows
from test_target_counts import candidate_names

WIRE_TESTS = {
    "DShot": "pulses[DShot]",
    "NMRA DCC": "pulses[NMRA DCC]",
    "TLC5940": "grayscale",
    "PDM microphone": "microphone",
    "Parallel load shift chain": "parallel",
    "I3C SDR": "i3c",
    "BiSS C": "biss",
}
CONTROLLERS = {"ADF4351", "AD5626", "LTC2607"}
DEFERRED = {"MIPI DSI D-PHY", "PSRAM HyperBus"}


def decoded_families():
    _, readings = rows("Read by a decoder nobody here wrote", "Controller and target")
    aliases = {
        "SPI controller": "SPI", "SPI target": "SPI", "I2C controller": "I2C",
        "I2C target": "I2C", "I2C stand-in": "I2C", "WS2812 LED strip": "WS2812",
        "APA102 LED strip": "APA102", "Infrared remote control (NEC)": "NEC",
        "JTAG target": "JTAG", "Serial Wire Debug": "SWD", "Modbus RTU": "Modbus",
        "AM2302 (DHT22)": "DHT sensors", "Infrared remote control (RC5)": "RC5",
        "I2S audio": "I2S", "S/PDIF audio": "S/PDIF",
    }
    families = set()
    for name, _, decoder, reading in readings:
        assert decoder and reading
        if name == "The chip's own logic analyser":
            continue
        key = name if name == "USB, low speed" else name.split(",")[0]
        families.add(aliases.get(key, key))
    return families


def test_published_totals():
    ours, existing, emulator = counted()
    _, december15 = rows("Seven families added on December 15", "The first 35 families")
    old = ours | existing | {r[0] for r in december15}
    header, additions = rows("Wire trials on December 17", "Further device trials")
    assert header[-1] == "Outside decoder"
    assert all(scope and damage and outside == "No" for _, scope, damage, outside in additions)
    assert sorted(r[0] for r in additions) == sorted(WIRE_TESTS)
    assert WIRE_TESTS.keys().isdisjoint(old | emulator)
    wire = old | WIRE_TESTS.keys()
    decoded = decoded_families()
    assert decoded <= old

    _, earlier = rows("Device roles and replies", "Device protocols on existing buses")
    header, new = rows("Further device trials", "Device roles and replies")
    assert header[2] == "Chip side"
    assert sorted(r[0] for r in new) == sorted(CASES)
    devices = {r[0] for r in earlier + new}
    assert len(devices) == len(earlier) + len(new) and devices.isdisjoint(wire | emulator)
    inventory = (ROOT / "verif/heldout/decoders-71f4514.tsv").read_text()
    inputs = dict(line.split("\t")[:2] for line in inventory.splitlines() if not line.startswith("#"))
    for name, bus, side, decoder, result in new:
        assert bus in wire and result
        assert side == ("Controller" if name in CONTROLLERS else "Device")
        assert decoder == f"`{CASES[name][1]}`"
        assert inputs[decoder.strip("`")] == ("onewire_network" if bus == "1-Wire" else bus.lower())

    for path in ("README.md", "STATUS.md", "docs/protocols.md", "docs/tour.md",
                 "docs/check-it-yourself.md", "docs/verification.md"):
        text = (ROOT / path).read_text()
        copies = 2 if path == "README.md" else 1
        for pattern, names in ((r"\*\*(\d+) wire families\*\*", wire),
                               (r"\*\*(\d+)\*\* device protocols", devices),
                               (r"(?:Sigrok reads |wire families\*\*, )(?:\*\*)?(\d+)(?:\*\*)?", decoded)):
            assert re.findall(pattern, text) == [str(len(names))] * copies, path


def test_followup_pool():
    reports = ROOT / "flow/reports"
    pool = (reports / "protocol-candidates-2026-12-17.md").read_text()
    review = (reports / "protocol-wire-review-2026-12-17.md").read_text()
    wires = candidate_names(pool.split("## Wire protocols")[1].split("## Device protocols")[0])
    plans, trials = review.split("## Device selection")
    assert wires == candidate_names(plans) == WIRE_TESTS.keys() | DEFERRED
    assert all(name in PAGE for name in DEFERRED)
    remaining = candidate_names(pool.split("### Reserves")[1])
    _, earlier = rows("Device roles and replies", "Device protocols on existing buses")
    remaining -= {row[0] for row in earlier}
    assert CASES.keys() == candidate_names(trials) <= remaining
    assert f"**{len(remaining - CASES.keys())} untried device candidates**" in PAGE


def test_all_new_rows_replayed():
    for stem, names in (
        ("wires", {f"tests/test_wire_trials.py::test_{case}" for case in WIRE_TESTS.values()}),
        ("peripherals", {f"tests/test_peripheral_trials.py::test_peripheral_{kind}[{name}]"
                         for kind in ("pins", "sigrok") for name in CASES}),
    ):
        record = ROOT / f"verif/replay/{stem}-2026-12-17.tsv"
        clocks = {}
        for line in record.read_text().splitlines():
            case, chips, ticks, verdict = line.split("\t")
            assert chips == "1" and int(ticks) > 0 and verdict == "identical"
            assert case not in clocks
            clocks[case] = int(ticks)
        assert clocks.keys() == names
        assert f"**{sum(clocks.values()):,} clocks**" in PAGE
        for case in names:
            assert clocks[case] == clocks[case.replace("_pins[", "_sigrok[")]
