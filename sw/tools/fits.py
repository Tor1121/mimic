#!/usr/bin/env python3
"""Count a set of simultaneous Mimic driver roles (docs/running-together.md).

Run with --list for role names. Pins are independent signals, before any
board reservations. A positive verdict is limited to a measured profile.
"""
import argparse
import ast
from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
import sys

SW = Path(__file__).resolve().parents[1]
if __name__ == "__main__":
    sys.path.insert(0, str(SW))

from mimic.asm import assemble, assemble_one
from mimic.drivers import (can_mixed, cjtag, dcf77, i2c_memory, jtag_store, logic_analyser,
                           onewire_memory, onewire_search, pdi_ram, peripheral_frames, register_targets,
                           reserve_i2c, reserve_serial, scan_registers, sda2506, swd_target, usb_device, usb_reports,
                           z80_ram)


@dataclass(frozen=True)
class Role:
    # Largest resident program per machine. Saved pages count in store too.
    words: tuple
    pins: int
    store: int = 0
    crc: bool = False
    coder: str = ""
    flags: str = ""
    resources: tuple = ()
    mhz: int = None
    ranges: tuple = ()  # half-open, local to bank. Default starts at zero.
    bank: int = 0
    pages: tuple = ()  # half-open range of saved page numbers
    tx: int = 0        # stream lengths in FIFO entries
    rx: int = 0
    wide: bool = False


def catalogue():
    programs = {}
    for path in (SW / "examples").glob("*.pio"):
        programs.update(assemble(path.read_text()))
    for module in (can_mixed, onewire_search, swd_target, sda2506, dcf77, pdi_ram, i2c_memory):
        programs.update(module.programs())

    # These drivers pass literal PIO programs straight to their loader.
    for driver in ("wire_links", "wire_trials", "peripheral_frames"):
        tree = ast.parse((SW / "mimic" / "drivers" / (driver + ".py")).read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                source = node.args[1].value
                if not isinstance(source, str) or ".program " not in source:
                    continue
                programs.update(assemble(source))

    roles = {}

    def add(names, code, pins, **options):
        if isinstance(code, str):
            code = [programs[name] for name in code.split()]
        sizes = tuple(len(p.instructions) if hasattr(p, "instructions") else p for p in code)
        for name in names.split():
            roles[name] = Role(sizes, pins, **options)

    add("uart uart-tx", "uart_tx", 1)
    add("midi midi-tx", "uart_tx", 1)
    add("uart-rx", "uart_rx", 1)
    add("midi-rx", "uart_rx", 1)
    add("uart-duplex", "uart_rx uart_tx", 2)
    add("dmx dmx-tx", "dmx_tx", 1)
    add("dmx-rx", "dmx_rx", 1, flags="4")
    add("dmx-leds", "dmx_rx leds", 2, flags="4")
    add("ps2 ps2-tx", "ps2_tx", 2)
    add("ps2-rx", "ps2_rx", 2)
    for name, pins in (("rc5", 1), ("sbus", 1), ("wiegand", 2), ("dali", 1)):
        for direction in ("rx", "tx"):
            add(f"{name}-{direction}", f"{name}_{direction}", pins)
    add("dali-lamp dali-controller", "dali_rx dali_tx", 2)
    add("ppm-tx sent-tx", "pulse_pair", 1)
    add("ppm-rx sent-rx", "fall_period", 1)
    add("lin-master", "lin_tx", 1)
    add("lin-node", "lin_rx lin_tx", 2)
    add("spi spi-controller", "spi_mode0", 3)
    add("spi-target", "spi_target", 4)
    add("i2c-controller", "i2c_48", 2, mhz=48)
    add("i2c-listener", "i2c_watch i2c_listen", 2, flags="04")
    add("i2c-target", "i2c_watch i2c_target i2c_answer", 2, flags="045")
    add("i2c-clone", "i2c_watch i2c_target i2c_answer_wait", 2, flags="045")
    add("onewire-rom", "onewire_cmd onewire_rom", 1, flags="4")
    add("onewire-fast", "rom_discovery rom_read", 1, flags="4")
    add("onewire-search", "rom_command rom_read rom_search", 1, flags="456")
    add("jtag-controller", "jtag", 4)
    add("jtag-target", "tap tap_route tap_registers", 4, flags="0123567")
    add("mdio", "mdio", 2)
    for direction in ("rx", "tx"):
        add("hdlc-" + direction, "hdlc_" + direction, 2, crc=True,
            coder="HDLC" if direction == "tx" else "")
        add("modbus-" + direction, "modbus_" + direction, 1, crc=True)
    add("modbus-device", "modbus_rx modbus_tx", 2, crc=True)

    can = dict(crc=True, coder="CAN")
    add("can can-node", "can_tx can_rx can_arb", 2, flags="4567", **can)
    add("can-rx", "can_rx", 2, crc=True, coder="CAN", flags="6")
    add("can-tx", "can_tx can_arb", 2, coder="CAN", flags="4567")
    add("can-mixed", "can_tx can_format can_mixed_rx can_arb", 2, flags="34567", **can)
    add("can-extended", "can_tx can_extended_rx can_arb can_ack", 2, flags="04567", **can)
    add("can-dlc", "can_tx can_length can_dlc_rx can_arb", 2, flags="34567", **can)
    runs = max(len(programs[k].instructions) for k in ("can_runs", "can_recover"))
    add("can-errors", [programs["can_checked_tx"], programs["can_extended_rx"], runs,
                       programs["can_finish"]], 2, flags="034567", **can)
    add("can-paged", [20, programs["can_rx"]], 2, store=72, mhz=48,
        resources=("pin comparator",), pages=(0, 2), tx=4, wide=True, flags="567", **can)

    usb = dict(crc=True, coder="USB", flags="01234567")
    low = usb_device._low_speed_programs(programs)
    full = usb_device._full_speed_programs(programs)

    def device(p):
        return [p["usb_" + name] for name in ("token", "data", "in", "hs")]

    add("usb-low", device(low), 2, **usb)
    add("usb-paged", device(low)[:2] + [13], 2, store=86, mhz=48, pages=(0, 2), tx=11, wide=True,
        crc=True, coder="USB", flags="034567")
    add("usb usb-full", device(full), 2, mhz=48, resources=("pin comparator",), **usb)
    add("usb-interrupt usb-keyboard", device(full)[:3] + [usb_reports._program(1)], 2,
        store=71, ranges=((0, 64), (1017, 1024)), resources=("pin comparator", "lookup"), mhz=48, **usb)
    usb_device._track_acks(full, 1)
    add("usb-retry", device(full), 2, mhz=48, resources=("pin comparator",), **usb)

    eth = dict(crc=True, coder="Manchester", flags="45", mhz=40)
    add("ethernet ethernet-linked", "ethernet_rx relay relay ethernet_tx", 3, **eth)
    add("ethernet-store", "ethernet_store_rx relay relay ethernet_tx", 3, store=761,
        rx=761, **eth)
    add("ethernet-ping", "ethernet_store_rx relay relay ethernet_tx_fcs", 3, store=761,
        rx=761, **eth)
    add("ethernet-burst", "ethernet_burst_rx relay relay ethernet_tx_fcs", 3, store=1023,
        rx=1023, **eth)
    add("ethernet-send", "ethernet_tx", 2, store=763, crc=True, coder="Manchester",
        flags="4", mhz=20, tx=763)

    # Resident phase only. SM0 uses the same CRC for Ethernet and then USB.
    resident = SW.parent / "flow/fpga/de10_standard/net_keyboard/resident.pio"
    pages = list(assemble(resident.read_text()).values())
    sm0 = {0, 1, 5, 6, 7, 8}
    largest = [max(len(p.instructions) for i, p in enumerate(pages[:32]) if (i in sm0) == first)
               for first in (True, False)]
    add("net-keyboard", largest + pages[32:], 3, store=1024, pages=(0, 32), mhz=48,
        crc=True, coder="Manchester", flags="01234567", resources=("pin comparator", "second comparator"))

    lookup = ("lookup", "quiet bus")
    add("jtag-store", [jtag_store._program(3)], 4, store=256, resources=lookup)
    add("cjtag", [cjtag._select(1), cjtag._scan(1)], 2, store=258,
        ranges=((0, 256), (1022, 1024)), resources=lookup, flags="01")
    add("swd-target", swd_target.programs().values(), 2, store=128, crc=True, resources=lookup)
    add("sda2506", "sda_bus", 3, store=192, pages=(4, 6), mhz=40, resources=("lookup", "pin comparator"))
    add("z80", [z80_ram._program()], 16, store=32, mhz=40, resources=lookup)
    add("bcd", "seven_segment", 13, store=32, resources=("lookup",))
    pages = [len(p.instructions) for name, p in dcf77.programs().items() if name != "dcf_marks"]
    add("dcf77", [max(pages), programs["dcf_marks"]], 1, store=704, pages=(14, 22), crc=True,
        flags="4567", resources=lookup)
    add("pdi", "pdi_char pdi_memory", 2, store=1024, crc=True, flags="45", mhz=40, resources=lookup)
    add("i2c-memory m24c02 ds1307 pcf8563 tca6408a mcp23017 edid", i2c_memory.programs().values(),
        2, store=256, flags="234567", resources=lookup)
    for n in range(1, 5):
        add(f"analyser-{n}", [logic_analyser.program()] + [logic_analyser.RELAY] * (n-1), 1)
    add("analyser-store", [logic_analyser._capture_program(32)], 16, store=1024,
        resources=("lookup", "pin comparator"))
    for name, pins in (("dht11", 1), ("am2302", 1), ("em4100", 1), ("hx711", 2),
                       ("st7920", 7), ("caliper_word", 2), ("maple_tx", 2),
                       ("adb_device", 1), ("adb_controller", 1)):
        add(name.replace("_", "-"), name, pins)

    vga = SW.parent / "flow/fpga/de10_standard/vga/vga.pio"
    add("vga", assemble(vga.read_text()).values(), 7, store=960, ranges=((1, 961),),
        flags="014", resources=("lookup",), mhz=48)
    add("iso7816-card", "t0", 2)
    add("iso7816-reader", "t0", 1)
    add("joybus-controller joybus-device", "joybus", 1)
    add("hd44780-host", "lcd_host", 7)
    add("hd44780-device", "lcd_status", 7)
    add("ad5626", "dac", 4, resources=("machine 0",))
    add("max7219 ws2801 adf4351", "spi_write0", 3, mhz=8)

    # Programs outside the checkout. Sizes are checked against docs/protocols.md.
    add("pca9571 ltc2607", [18], 2, mhz=8)
    add("onewire-master", [17], 1)
    add("swd-probe", [11], 2)
    add("nec-tx", [5, 11], 1, flags="7")
    add("nec-rx", [9], 1)
    add("manchester-tx manchester-rx", [6], 1)
    add("differential-manchester-tx differential-manchester-rx", [10], 1)
    add("usb-packet-tx", [5], 2)
    add("usb-packet-rx", [10, 17], 2)
    add("hub75", [3, 16], 14)
    add("ws2812 spdif", [4], 1)
    add("apa102 st7789", [2], 2)
    add("quadrature", [24], 2)
    add("pwm", [7], 1)
    add("i2s", [8], 3)

    for name, program, pins in (
        ("dshot", "dshot300", 1), ("dcc", "pulse_pair", 1), ("tlc5940", "grayscale", 5),
        ("pdm", "pdm", 2), ("parallel-load", "chain", 4), ("i3c", "broadcast", 2),
        ("biss-c", "encoder", 2), ("easyscale", "easyscale", 1), ("easyset", "easyset", 1),
        ("hdq", "hdq", 1), ("ultrasonic", "sonar", 2), ("cc25xx", "debug_id", 2),
        ("parallel-fifo", "fifo_load", 6), ("parallel-adc", "convert", 15), ("ieee1284", "printer", 11),
        ("hdb3", "hdb3", 2), ("codirectional", "codirectional", 2), ("ti-8x", "ti_link", 2),
        ("genesis", "genesis", 7), ("cobra", "cobra", 2), ("grip", "grip", 2), ("interact", "interact", 5),
    ):
        add(name, program, pins, resources=("machine 0",))
    for name, size in (("lm75a", 0), ("nunchuk", 6), ("atsha204a", 4)):
        roles[name] = replace(roles["i2c-target"], store=size)
    add("mxc6225xu xfp", [programs["i2c_watch"], programs["i2c_target"], assemble_one(reserve_i2c.ANSWER)],
        2, store=2, flags="045")
    spi = [assemble_one(register_targets.SPI_PROGRAM.format(launch=0, sample=1))]
    add("mrf24j40 adxl345 cc1101 nrf24l01+ nrf905 enc28j60 st25r3916", spi, 4, store=64)
    add("w25q80dv avr-isp", spi, 4, store=256)
    add("ds28ea00 ds2408 ds2433", [assemble_one(onewire_memory.PROGRAM)], 1, store=256)
    serial = [assemble_one(peripheral_frames.SERIAL.format(active=0, idle=1, launch=0, sample=1,
                                                           before="wait 0 pin 1", after=""))]
    add("ade7758 x2444", serial, 4, store=32)
    add("adns-5020", serial, 3, store=32)
    add("rfm12", serial, 4, store=None)
    add("nes", "pad", 3, store=1)
    add("stm32-jtag-dp ejtag", [assemble_one(scan_registers.PROGRAM)], 4, store=2)
    add("cfp", [assemble_one(reserve_serial.MDIO)], 2, store=2)
    add("pan1321", [assemble_one(reserve_serial.RX), assemble_one(reserve_serial.TX)], 2, store=1)
    roles["amulet"] = replace(roles["pan1321"], store=None)
    return roles


ROLES = catalogue()
for name in ("spi-target", "i2c-target", "i2c-listener"):
    ROLES["buffered-" + name] = replace(ROLES[name], store=None, rx=None)

# Exact direct-bus profiles and their successful replay cases. Do not
# infer a subset, an extra port or an alternative wiring from a trial.
TRIALS = {
    ("uart", "spi"): "test_parallel_outputs[uart+spi]",
    ("uart", "dmx"): "test_parallel_outputs[uart+dmx]",
    ("spi", "dmx"): "test_parallel_outputs[spi+dmx]",
    ("uart", "spi", "dmx", "ps2"): "test_parallel_outputs[uart+spi+dmx+ps2]",
    ("can", "uart"): "test_can_and_uart",
    ("can", "modbus-tx"): "test_can_modbus[separate]",
    ("modbus-device", "modbus-device"): "test_two_modbus_devices[separate]",
    ("hdlc-tx", "hdlc-rx"): "test_hdlc_duplex[separate-alone]",
    ("hdlc-tx", "hdlc-rx", "spi"): "test_hdlc_duplex[separate-with-spi]",
    ("ethernet-send", "uart-rx"): "test_ethernet_uart_capture[separate-alone]",
    ("ethernet-send", "uart-rx", "spi"): "test_ethernet_uart_capture[separate-with-spi]",
}
ALIASES = {"uart-tx": "uart", "ps2-tx": "ps2", "dmx-tx": "dmx", "can-node": "can",
           "spi-controller": "spi"}
PADS = {"uart": (8,), "spi": (9, 10, 6), "dmx": (11,), "ps2": (0, 1), "can": (4, 5),
        "modbus-tx": (8,), "modbus-device": (0, 1), "hdlc-tx": (2, 3), "hdlc-rx": (4, 5),
        "ethernet-send": (4, 5), "uart-rx": (1,)}
INPUTS = {"spi": 1, "can": 1, "modbus-device": 1, "hdlc-rx": 2, "uart-rx": 1}


def reservation(name, value):
    parts = value.split("+")
    if not all(s.isdecimal() for s in parts) or int(parts[0]) < 1:
        raise ValueError("invalid reservation")
    role = ROLES[name]
    if name == "z80":
        return replace(role, store=32 * int(value))
    if name in ("amulet", "rfm12"):
        return replace(role, store=4 * int(value) if name == "amulet" else 32 + int(value))
    if not name.startswith("buffered-"):
        raise ValueError("unexpected reservation")
    incoming, _, replies = value.partition("+")
    count, reply = int(incoming), int(replies or 0)
    if replies and name.endswith("listener"):
        raise ValueError("invalid capture reservation")
    return replace(role, store=count + reply, rx=count, tx=reply)


def total(values):
    return sum(values) if None not in values else None


@dataclass
class Report:
    machines: int
    words: tuple
    pins: int
    store: int
    crc: int
    verdict: str
    reasons: list
    wiring: dict
    clock: int = None
    banks: tuple = (None, None)
    evidence: str = ""

    def __str__(self):
        def show(n):
            return "?" if n is None else str(n)

        sizes = " + ".join(map(show, self.words))
        lines = [f"machines {show(self.machines)}/4   instruction words {show(total(self.words))} ({sizes})",
                 f"pins {show(self.pins)}   store words {show(self.store)}/2048   CRC users {show(self.crc)}/2",
                 "   ".join(f"bank {i}: {show(n)}/1024" for i, n in enumerate(self.banks))]
        if self.clock:
            lines.append(f"trial clock {self.clock} MHz")
        if self.wiring:
            lines.append("core pads " + "  ".join(f"{k} {','.join(map(str, v))}" for k, v in self.wiring.items()))
        if self.evidence:
            lines.append(f"tested by {self.evidence}")
        return "\n".join(lines + [self.verdict] + self.reasons)


def check_pins(names, overrides, board, quad_reads, host_irq, errors, unknown):
    wiring = {}
    used, outputs = set(), set()
    for name, assignment in zip(names, overrides):
        if name not in PADS:
            continue
        default = (2, 3) if name == "modbus-device" and name in wiring else PADS[name]
        pads = assignment or default
        if len(pads) != len(PADS[name]) or max(pads) > 15:
            errors.append(f"invalid pads for {name}")
        elif name == "ethernet-send" and (pads[0] >= 7 or pads[1] != pads[0] + 1):
            errors.append("Ethernet needs an adjacent bidirectional pair")
        elif name == "hdlc-rx" and pads[1] != pads[0] + 1:
            errors.append("HDLC receive needs an adjacent clock")
        elif name == "ps2" and max(pads) >= 8:
            errors.append("PS/2 needs bidirectional pads")
        elif name == "can" and (pads[0] >= 8 or pads[1] != pads[0] + 1):
            errors.append("CAN needs bidirectional TX and adjacent RX")
        # Pads 0..7 are bidirectional. Above that number an input and
        # an output at the same index are different physical pins.
        nout = len(pads) - INPUTS.get(name, 0)
        outputs.update(pads[:nout])
        positions = {(n, n >= 8 and i >= nout) for i, n in enumerate(pads)}
        if len(positions) != len(pads) or used.intersection(positions):
            errors.append(f"overlapping pins for {name}")
        if pads != default:
            unknown.append(f"unmeasured {name} pad map")
        used.update(positions)
        wiring[name if name not in wiring else f"{name}-{len(wiring)}"] = pads
    if board or quad_reads or host_irq:
        if any(n in (8, 9, 10) and is_input for n, is_input in used):
            errors.append("inputs 8 through 10 belong to host SPI on the board")
        if 11 in outputs:
            errors.append("output 11 belongs to host SPI on the board")
        if host_irq and 10 in outputs:
            errors.append("output 10 reserved for host IRQ")
        if quad_reads and outputs.intersection((8, 9, 10)):
            errors.append("quad reads borrow outputs 8 through 10")
        unknown.append("board pin and host bus timing not measured")
    return wiring


def check_store(roles, errors):
    """Each engine selects one bank, even if the other bank is empty."""
    usage = tuple(total([r.store for r in roles if r.bank == bank]) for bank in (0, 1))
    if sum(r.store or 0 for r in roles) > 2048:
        errors.append("store exceeds 2048 words")
    for bank in (0, 1):
        if sum(r.store or 0 for r in roles if r.bank == bank) > 1024:
            errors.append(f"store exceeds 1024 words in bank {bank}")
    occupied = [set(), set()]
    for r in roles:
        if r.bank not in (0, 1):
            errors.append("invalid store bank")
            continue
        addresses = set()
        for lo, hi in r.ranges or ((0, r.store or 0),):
            if not 0 <= lo <= hi <= 1024:
                errors.append("store range outside selected bank")
                continue
            span = range(lo, hi)
            if not addresses.isdisjoint(span) or not occupied[r.bank].isdisjoint(span):
                errors.append(f"store addresses overlap in bank {r.bank}")
            addresses.update(span)
        occupied[r.bank].update(addresses)
        page_words = 0
        if r.pages:
            first, end = r.pages
            if not 0 <= first < end <= 32:
                errors.append("pages must be in 0..31 of one bank")
            elif not addresses.issuperset(range(32 * first, 32 * end)):
                errors.append("saved pages outside reservation")
            page_words = 32 * (end - first)
        if (r.rx or 0) > 1023 or (not r.wide and r.tx > 1023):
            errors.append("narrow stream limited to 1023 words per bank")
        if r.wide and r.tx > 512:
            errors.append("wide TX stream limited to 512 pairs per bank")
        if r.store is not None and page_words + (r.rx or 0) + r.tx * (2 if r.wide else 1) > r.store:
            errors.append("pages and streams exceed reservation")
    if len({r.bank for r in roles if r.pages}) > 1:
        errors.append("all page loads share one page bank selector")
    return usage


def assess(specs, mhz=None, board=False, quad_reads=False, host_irq=False):
    roles, names, errors, unknown = [], [], [], []
    overrides, banks = [], []
    for spec in specs:
        request, at, pads = spec.lower().partition("@")
        request, colon, bank = request.partition(":")
        name, sep, value = request.replace("_", "-").partition("=")
        name = {"dmx512": "dmx", "ps/2": "ps2"}.get(name, name)
        if name not in ROLES:
            unknown.append(f"unknown role {name}")
            continue
        try:
            role = reservation(name, value) if sep else ROLES[name]
            if name == "usb-paged" and mhz == 24:
                role = replace(role, mhz=24)
        except ValueError:
            errors.append(f"invalid reservation for {name}")
            role = ROLES[name]
        if role.store is None:
            unknown.append(f"{name} needs a reservation")
        if role.pins is None or None in role.words:
            unknown.append(f"{name} lacks an instruction or pin bound")
        canonical = ALIASES.get(name, name)
        assignment = None
        if at:
            if canonical not in PADS:
                unknown.append(f"no pad map for {name}")
            elif not all(n.isdecimal() and len(n) <= 2 for n in pads.split(",")):
                errors.append(f"invalid pads for {name}")
            else:
                assignment = tuple(map(int, pads.split(",")))
        if colon and bank not in ("0", "1"):
            errors.append("invalid store bank")
        banks.append(int(bank) if bank in ("0", "1") else None)
        overrides.append(assignment)
        names.append(canonical)
        roles.append(role)

    trial = next((case for case in TRIALS if sorted(case) == sorted(names)), None)
    wiring = check_pins(names, overrides, board, quad_reads, host_irq, errors, unknown)
    if trial and "ps2" in trial:
        i = names.index("uart")
        roles[i] = replace(roles[i], store=1, tx=1)
    if trial and "ethernet-send" in trial:
        i = names.index("ethernet-send")
        roles[i] = replace(roles[i], mhz=48)
        i = names.index("uart-rx")
        roles[i] = replace(roles[i], store=300, rx=300, bank=1, ranges=((400, 700),))
    for i, (role, bank) in enumerate(zip(roles, banks)):
        if bank is not None:
            if not role.store:
                errors.append(f"{names[i]} has no store reservation")
            elif bank != role.bank:
                unknown.append(f"unmeasured {names[i]} bank selection")
                roles[i] = replace(role, bank=bank)

    words = tuple(w for r in roles for w in r.words)
    pins = [r.pins for r in roles]
    stores = [r.store for r in roles]
    crc = sum(r.crc for r in roles)
    if len(words) > 4:
        errors.append(f"{len(words)} machines exceed 4")
    if any(w is not None and w > 32 for w in words):
        errors.append("a machine exceeds 32 instruction words")
    if sum(p or 0 for p in pins) > 24:
        errors.append("more than 24 independent physical pin positions")
    usage = check_store(roles, errors)
    if crc > 2:
        errors.append("more than two CRC units")
    if crc and "can-tx" in names:
        errors.append("CAN send configures both CRC parameter sets at startup")
    if any(r.coder == "CAN" for r in roles) and any(n.startswith("hdlc-") for n in names):
        errors.append("stock CAN and HDLC drivers overwrite each other's CRC parameters at startup")
    if len({r.coder for r in roles if r.coder}) > 1:
        errors.append("incompatible line coder settings")

    shared = Counter()
    for r in roles:
        if r.tx:
            shared["TX stream"] += 1
        if r.rx is None or r.rx:
            shared["RX stream / lookup"] += 1
        shared.update("IRQ " + flag for flag in r.flags)
        shared.update("RX stream / lookup" if x == "lookup" else x for x in r.resources)
    for resource, count in shared.items():
        if count > 1:
            errors.append("shared " + resource)
    if shared["quiet bus"] and len(roles) > 1:
        unknown.append("exclusive store and host bus idle time unverified")

    clocks = {r.mhz for r in roles if r.mhz}
    if trial or (len(names) == 1 and wiring and not clocks):
        clocks.add(48)
    if len(clocks) > 1:
        errors.append("incompatible profile clocks")
    if "usb-paged" in names and mhz == 24:
        errors.append("USB replies missed the deadline at 24 MHz")
    elif mhz is not None and clocks != {mhz}:
        unknown.append(f"no timing bound for this profile at {mhz} MHz")
    if len(roles) > 1 and not trial:
        unknown.append("concurrent timing not measured")
    if "hub75" in names:
        unknown.append("row and pixel programs tested separately")
    if not roles:
        unknown.append("no known roles")

    verdict = "DOES NOT FIT" if errors else "UNKNOWN" if unknown else "FITS"
    if len(names) != len(specs):
        # An unrecognised role is not a zero-cost role.
        return Report(None, words + (None,), None, None, None, verdict, errors or unknown, {})
    clock = next(iter(clocks)) if len(clocks) == 1 else None
    evidence = ""
    if verdict == "FITS":
        if trial:
            evidence = "test_together.py::" + TRIALS[trial]
        elif names == ["net-keyboard"]:
            evidence = "net_keyboard/sim/test_bench_session.py"
    return Report(len(words), words, total(pins), total(stores), crc, verdict, errors or unknown,
                  wiring, clock, usage, evidence)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Use buffered-spi-target=RX+TX, buffered-i2c-target=RX+TX, buffered-i2c-listener=RX, "
        "z80=BANKS, amulet=SLOTS or rfm12=BYTES. Defaults to the core at the trial clock. "
        "Use :0 or :1 for a store bank, then @ to assign mapped outputs first, then inputs."))
    parser.add_argument("roles", nargs="*", help="optional @pad,pad,... for mapped roles")
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--mhz", type=int)
    parser.add_argument("--board", action="store_true", help="check the trial map against host SPI")
    parser.add_argument("--quad-reads", action="store_true")
    parser.add_argument("--host-irq", action="store_true")
    args = parser.parse_args()
    if args.list:
        print(" ".join(sorted(ROLES)))
        return 0
    result = assess(args.roles, args.mhz, args.board, args.quad_reads, args.host_irq)
    print(result)
    return {"FITS": 0, "DOES NOT FIT": 1, "UNKNOWN": 2}[result.verdict]


if __name__ == "__main__":
    sys.exit(main())
