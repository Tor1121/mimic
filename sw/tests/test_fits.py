"""Resource counts and conservative verdicts for docs/running-together.md."""
from dataclasses import replace
from itertools import permutations
import re
import subprocess
import sys

import pytest

from mimic.asm import assemble_one
from tools import fits
import test_together as trials


@pytest.mark.parametrize("names,sizes,pins,store,crc", [
    ("uart spi", (4, 2), 4, 0, 0),
    ("uart dmx", (4, 8), 2, 0, 0),
    ("spi dmx", (2, 8), 4, 0, 0),
    ("uart spi dmx ps2", (4, 2, 8, 5), 7, 1, 0),
    ("can uart", (21, 30, 10, 4), 3, 0, 1),
    ("can modbus-tx", (21, 30, 10, 15), 3, 0, 2),
    ("modbus-device modbus-device", (14, 15, 14, 15), 4, 0, 2),
    ("hdlc-tx hdlc-rx", (22, 22), 4, 0, 2),
    ("hdlc-tx hdlc-rx spi", (22, 22, 2), 7, 0, 2),
    ("ethernet-send uart-rx", (25, 9), 3, 1063, 1),
    ("ethernet-send uart-rx spi", (25, 9, 2), 6, 1063, 1),
])
def test_concurrent_trials(names, sizes, pins, store, crc):
    roles = names.split()
    result = fits.assess(roles)
    assert result.words == sizes
    for order in permutations(roles):
        r = fits.assess(order, mhz=48)
        assert r.verdict == "FITS"
        assert (r.machines, sorted(r.words), r.pins, r.store, r.crc) == (len(sizes), sorted(sizes), pins, store, crc)
        assert len(set(pin for pads in r.wiring.values() for pin in pads)) == pins
        assert fits.assess(order, mhz=24).verdict == "UNKNOWN"
        # A fourth or fifth unmeasured job must never inherit the trial.
        assert fits.assess((*order, "midi")).verdict != "FITS"
    assert fits.assess(roles + ["uart"] * (5 - len(sizes))).verdict == "DOES NOT FIT"


@pytest.mark.parametrize("names,words,pins", [
    ("dali-lamp uart-duplex", 44, 4),
    ("dali-lamp uart-tx uart-rx", 44, 4),
    ("dali-lamp spi midi-tx", 37, 6),
])
def test_paper_only(names, words, pins):
    for order in permutations(names.split()):
        r = fits.assess(order)
        assert (r.machines, sum(r.words), r.pins, r.store, r.crc) == (4, words, pins, 0, 0)
        assert r.verdict == "UNKNOWN" and "timing" in str(r)


@pytest.mark.parametrize("names,reason", [
    ("can hdlc-tx", "CRC"),
    ("can hdlc-tx", "line coder"),
    ("can-tx hdlc-tx", "startup"),
    ("can-tx modbus-rx", "startup"),
    ("can-rx hdlc-rx", "CRC"),
    ("can uart midi", "machines"),
    ("modbus-tx modbus-rx hdlc-rx", "two CRC units"),
    ("can modbus-tx spi", "machines"),
    ("modbus-device modbus-device spi", "machines"),
    ("hdlc-tx ethernet-send", "line coder"),
    ("ethernet-send uart-rx:0", "store addresses overlap"),
    ("can-paged usb-paged:1", "page bank"),
    ("can-paged ethernet-send:1", "TX stream"),
    ("buffered-spi-target=8:1 jtag-store", "RX stream / lookup"),
    ("net-keyboard spi", "machines"),
    ("pdi analyser-store:1 bcd", "store exceeds 2048"),
    ("usb-full uart", "machines"),
    ("ethernet-ping uart", "machines"),
    ("can dmx-rx", "IRQ 4"),
    ("ethernet-send:1 buffered-i2c-listener=800", "IRQ 4"),
    ("uart spi@8,10,6", "overlapping pins"),
    ("can@8,9 uart", "bidirectional"),
    ("sda2506 sda2506", "pin comparator"),
    ("buffered-spi-target=5+2 ethernet-send", "TX stream"),
    ("buffered-i2c-listener=8 jtag-store", "RX stream / lookup"),
    ("jtag-store bcd", "store addresses overlap"),
    ("pdi jtag-store", "store exceeds"),
    ("bcd z80", "pin positions"),
    ("ethernet-send can-paged", "incompatible profile clocks"),
    ("dshot easyset", "machine 0"),
])
def test_conflicts_in_either_order(names, reason):
    for order in permutations(names.split()):
        r = fits.assess(order)
        assert r.verdict == "DOES NOT FIT" and reason in str(r)


def test_core_and_board_are_different_questions():
    ports = ["uart-tx", "spi-controller", "dmx-tx", "ps2-tx"]
    core = fits.assess(ports)
    assert core.verdict == "FITS" and core.clock == 48
    assert fits.assess(["UART_TX", "SPI", "DMX512", "PS/2"]) == core
    assert fits.assess(["uart", "spi@9,10,8"]).verdict == "UNKNOWN"
    assert fits.assess(["uart", "spi@9,10,8"], board=True).verdict == "DOES NOT FIT"
    assert fits.assess(["uart@4", "spi@9,10,4"]).verdict == "DOES NOT FIT"
    assert core.wiring == {"uart": (8,), "spi": (9, 10, 6), "dmx": (11,), "ps2": (0, 1)}
    assert fits.assess(["can-node", "uart"]).wiring["can"] == (trials.TXD, trials.RXD)
    assert "output 11" in str(fits.assess(ports, board=True))
    ports[2] = "dmx@12"
    assert fits.assess(ports, board=True).verdict == "UNKNOWN"
    assert "quad reads" in str(fits.assess(ports, quad_reads=True))
    assert "host IRQ" in str(fits.assess(ports, host_irq=True))


def test_every_concurrent_profile_has_a_successful_replay():
    log = fits.SW.parent / "verif/replay/together-2026-12-27.tsv"
    cases = set()
    for line in log.read_text().splitlines():
        node, chips, clocks, verdict = line.split("\t")
        assert chips == "1" and int(clocks) > 0 and verdict == "identical"
        cases.add(node)
    for roles, case in fits.TRIALS.items():
        report = fits.assess(roles)
        assert report.verdict == "FITS"
        assert report.evidence == "test_together.py::" + case
        assert "tests/" + report.evidence in cases
        assert callable(getattr(trials, case.split("[")[0]))
        assert not fits.assess(roles, board=True).evidence


def test_only_measured_maps_pass():
    assert fits.assess(["can-node", "modbus-tx"]).wiring == {"can": (4, 5), "modbus-tx": (8,)}
    assert fits.assess(["modbus-device"] * 2).wiring == {"modbus-device": (0, 1), "modbus-device-1": (2, 3)}
    for spec in ("hdlc-tx hdlc-rx spi@9,10,7", "hdlc-rx modbus-tx", "hdlc-tx spi",
                 "modbus-tx modbus-rx", "ethernet-send:1 uart-rx:0", "can-paged:1",
                 "ethernet-send:1 buffered-spi-target=800", "ethernet-send spi"):
        assert fits.assess(spec.split()).verdict == "UNKNOWN"
    assert fits.assess(["hdlc-tx", "hdlc-rx", "spi"], board=True).verdict == "UNKNOWN"
    assert fits.assess(["hdlc-tx", "hdlc-rx@4,7"]).verdict == "DOES NOT FIT"


def test_store_banks_and_network_keyboard():
    r = fits.assess(["ethernet-send:0", "uart-rx:1", "spi"])
    assert r.verdict == "FITS" and r.banks == (763, 300) and r.clock == 48
    assert "1063/2048" in str(r) and "1/2" in str(r)
    assert fits.assess(["ethernet-send"]).clock == 20
    assert fits.assess(["ethernet-send:2"]).verdict == "DOES NOT FIT"
    assert fits.assess(["ethernet-send", "uart-rx:0"]).verdict == "DOES NOT FIT"
    keyboard = fits.assess(["net-keyboard"], mhz=48)
    assert keyboard.verdict == "FITS" and keyboard.words == (32, 32, 32, 30)
    assert (keyboard.pins, keyboard.crc, keyboard.banks) == (3, 1, (1024, 0))
    assert fits.assess(["net-keyboard"], mhz=40).verdict == "UNKNOWN"
    assert fits.assess(["net-keyboard:1"]).verdict == "UNKNOWN"


def test_one_bank_per_engine():
    def check(**changes):
        errors = []
        fits.check_store([replace(fits.ROLES["spi"], store=1024, **changes)], errors)
        return " ".join(errors)

    assert not check(wide=True, tx=512)
    assert "512 pairs" in check(wide=True, tx=513)
    assert not check(tx=1023) and not check(rx=1023)
    assert "1023 words" in check(tx=1024) and "1023 words" in check(rx=1024)
    assert not check(pages=(0, 32))
    assert "0..31" in check(pages=(31, 33))
    assert "exceed reservation" in check(pages=(0, 1), wide=True, tx=497)
    assert "outside selected bank" in check(ranges=((1000, 1100),))


def test_paged_trials():
    def page(*sources):
        return max(len(assemble_one(".program trial\n.side_set 1 opt\n" + s).instructions) for s in sources)

    usb = fits.assess(["usb-paged"], mhz=48)
    assert usb.verdict == "FITS"
    assert (usb.machines, usb.pins, usb.store, usb.crc) == (3, 2, 2 * 32 + 22, 1)
    assert usb.words == (17, 31, page(trials.LISTEN, trials.REPLY))
    late = fits.assess(["usb-paged"], mhz=24)
    assert late.clock == 24 and late.verdict == "DOES NOT FIT" and "deadline" in str(late)
    can = fits.assess(["can-paged"], mhz=48)
    assert can.verdict == "FITS"
    assert (can.machines, can.pins, can.store, can.crc) == (2, 2, 2 * 32 + 8, 1)
    assert can.words == (page(trials.ARM, trials.SEND), 30)
    for name in ("usb-paged", "can-paged"):
        assert fits.assess([name], mhz=36).verdict == "UNKNOWN"
        assert fits.assess([name, "uart"]).verdict == "UNKNOWN"


@pytest.mark.parametrize("name,machines,store,crc", [
    ("ethernet-linked", 4, 0, 1), ("ethernet-store", 4, 761, 1),
    ("ethernet-ping", 4, 761, 1), ("ethernet-burst", 4, 1023, 1),
    ("ethernet-send", 1, 763, 1), ("usb-low", 4, 0, 1), ("usb-full", 4, 0, 1),
    ("usb-retry", 4, 0, 1), ("usb-interrupt", 4, 71, 1), ("usb-keyboard", 4, 71, 1),
    ("can-tx", 2, 0, 0), ("can-mixed", 4, 0, 1), ("can-extended", 4, 0, 1),
    ("can-errors", 4, 0, 1), ("can-dlc", 4, 0, 1), ("dmx-leds", 2, 0, 0),
    ("jtag-store", 1, 256, 0), ("cjtag", 2, 258, 0), ("swd-target", 4, 128, 1),
    ("sda2506", 1, 192, 0), ("dcf77", 2, 704, 1), ("pdi", 2, 1024, 1),
    ("vga", 3, 960, 0), ("analyser-4", 4, 0, 0), ("analyser-store", 1, 1024, 0),
    ("buffered-spi-target=1023+1", 1, 1024, 0), ("buffered-i2c-target=64+5", 3, 69, 0),
    ("buffered-i2c-listener=33", 2, 33, 0), ("z80=32", 1, 1024, 0),
    ("amulet=8", 2, 32, 0), ("rfm12=12", 1, 44, 0),
])
def test_single_profiles(name, machines, store, crc):
    r = fits.assess([name])
    assert r.verdict == "FITS"
    assert (r.machines, r.store, r.crc) == (machines, store, crc)
    assert r.pins and all(0 < w <= 32 for w in r.words)


def test_catalogue_bounds_and_missing_data():
    for name, role in fits.ROLES.items():
        if role.ranges:
            addresses = [i for a, b in role.ranges for i in range(a, b)]
            assert len(set(addresses)) == len(addresses) == role.store and max(addresses) < 1024
        if None in (*role.words, role.pins, role.store):
            assert fits.assess([name]).verdict == "UNKNOWN"
    for name in ("buffered-spi-target=1024", "buffered-i2c-target=1023+2",
                 "buffered-i2c-listener=0", "z80=33", "amulet=-4", "rfm12=993"):
        assert fits.assess([name]).verdict == "DOES NOT FIT"
    for roles in ([], ["missing"], ["uart", "missing"], ["uart-rx", "spi"], ["midi", "spi"]):
        assert fits.assess(roles).verdict == "UNKNOWN"


def test_instruction_limit_is_local(monkeypatch):
    monkeypatch.setitem(fits.ROLES, "long", replace(fits.ROLES["spi"], words=(33,)))
    assert "32 instruction" in str(fits.assess(["long"]))


@pytest.mark.parametrize("args,code,verdict", [
    (["uart", "spi", "dmx", "ps2"], 0, "FITS"), (["can", "hdlc-tx"], 1, "DOES NOT FIT"),
    (["dali-lamp", "uart-duplex"], 2, "UNKNOWN"),
    (["usb-paged", "--mhz", "24"], 1, "DOES NOT FIT"), (["buffered-spi-target"], 2, "UNKNOWN")
])
def test_cli(args, code, verdict):
    p = subprocess.run([sys.executable, fits.__file__, *args], text=True, capture_output=True)
    assert p.returncode == code and verdict in p.stdout.splitlines()
    assert all(label in p.stdout for label in ("machines", "instruction words", "pins", "store words", "CRC"))


def test_published_sizes_for_programs_outside_the_checkout():
    page = (fits.SW.parent / "docs/protocols.md").read_text()
    sizes = {name: int(size) for name, size in re.findall(r"`(\w+)` \((\d+)\)", page)}
    for role, names, pins in [
        ("pca9571", "i2c", 2), ("ltc2607", "i2c", 2),
        ("onewire-master", "onewire", 1), ("swd-probe", "probe", 2),
        ("nec-tx", "nec_carrier_burst nec_carrier_control", 1), ("nec-rx", "nec_receive", 1),
        ("manchester-tx", "manchester_tx", 1), ("manchester-rx", "manchester_rx", 1),
        ("differential-manchester-tx", "differential_manchester_tx", 1),
        ("differential-manchester-rx", "differential_manchester_rx", 1),
        ("usb-packet-tx", "usb_tx_dpdm", 2), ("usb-packet-rx", "usb_nrzi_decoder usb_edge_detector", 2),
        ("hub75", "hub75_row hub75_data_rgb888", 14), ("ws2812", "ws2812", 1),
        ("spdif", "audio_spdif", 1), ("apa102", "apa102_mini", 2), ("st7789", "st7789_lcd", 2),
        ("quadrature", "quadrature_encoder", 2), ("pwm", "pwm", 1), ("i2s", "audio_i2s", 3),
    ]:
        r = fits.assess([role])
        assert r.words == tuple(sizes[name] for name in names.split())
        assert (r.pins, r.crc, r.store) == (pins, 0, 0)
        assert r.verdict == ("UNKNOWN" if role == "hub75" else "FITS")


def test_missing_measurement_cannot_pass(monkeypatch):
    monkeypatch.setitem(fits.ROLES, "uart", replace(fits.ROLES["uart"], words=(None,)))
    assert fits.assess(["uart", "spi"]).verdict == "UNKNOWN"
    monkeypatch.setitem(fits.ROLES, "spi", replace(fits.ROLES["spi"], pins=None))
    assert fits.assess(["spi"]).verdict == "UNKNOWN"
    assert fits.assess(["can", "hdlc-tx", "unknown"]).verdict == "DOES NOT FIT"
