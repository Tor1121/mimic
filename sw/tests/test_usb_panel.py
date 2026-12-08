"""The USB device as something a computer can use: two requests on endpoint
0 that read five switches and set five lights (mimic/drivers/usb_panel.py),
the tables that make Windows load its WinUSB driver for it, the board's
script (sw/board/usb_demo.py) and the computer's program
(sw/pc/usb_panel.py), which here talks to the model through a modelled
computer in place of a USB library."""
import importlib.util
import pathlib
import sys

import pytest

from mimic import peers_usb as usb_ls
from mimic import regs as R
from mimic.drivers import usb_device
from mimic.drivers.usb_panel import Panel, WinUsb, requests
from test_usb_device import BIT, DESCRIPTORS, ENUMERATION, Bus

SW = pathlib.Path(__file__).resolve().parents[1]
GUID = "{01234567-89ab-cdef-0123-456789abcdef}"
SWITCH_PADS, LIGHT_PADS = (11, 12, 13, 14, 15), (9, 12, 13, 14, 15)
ADDR = 0x2C


def pc_program():
    spec = importlib.util.spec_from_file_location("pc_usb_panel", SW / "pc" / "usb_panel.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Board(Bus):
    """The USB bench with five switches on the chip's input pads."""
    switches = 0

    def pads(self):
        return super().pads() | sum(((self.switches >> i) & 1) << pad for i, pad in enumerate(SWITCH_PADS))

    def lights(self):
        out = self.b.model.pads_out
        return sum(((out >> pad) & 1) << i for i, pad in enumerate(LIGHT_PADS))


def plug_in(log, addr, reset_bits=100, recovery_bits=200, **how):
    """The least a computer does before it lets a program talk to a device:
    reset, an address, a configuration. (The whole enumeration is in
    test_usb_device.py; here it would only be done again for every test.)"""
    def script(h):
        yield from h.idle(8)
        yield from h.reset(reset_bits)
        yield from h.idle(recovery_bits)
        log.append(("set address", (yield from usb_ls.control(h, 0, [0x00, 5, addr, 0, 0, 0, 0, 0], **how))))
        yield from h.idle(recovery_bits)
        log.append(("set configuration", (yield from usb_ls.control(h, addr, [0x00, 9, 1, 0, 0, 0, 0, 0], **how))))
    return script


PLUGGED_IN = [("set address", b""), ("set configuration", b"")]


class Desk:
    """A board, the script's side of endpoint 0, and a computer that has
    found the device and now does the requests it is handed. windows: the
    computer first does the whole enumeration and what Windows adds to it."""

    def __init__(self, every=64, pause=0, windows=False, **line):
        self.log, self.todo, self.done, self.said = [], [], [], []
        how = dict(reset_bits=max(100, 3 * every // BIT), recovery_bits=3000 if every > 640 else 200, tries=400)
        if windows:
            steps = [usb_ls.enumerate_device(self.log, ADDR, **how), usb_ls.ms_os_queries(self.log, ADDR, tries=400)]
        else:
            steps = [plug_in(self.log, ADDR, **how)]
        steps += [usb_ls.on_request(self.todo, self.done, ADDR, tries=400)]
        self.pc = usb_ls.Host(usb_ls.one_after_the_other(*steps), BIT * 1.0025, **line)
        self.board = Board(self.pc, addr=0, pause=pause)
        self.every, self.winusb = every, WinUsb(GUID)
        self.panel = Panel(self.board.b.host, log=lambda *a: self.said.append(" ".join(a)))
        descriptors = dict(DESCRIPTORS)
        descriptors.update(self.winusb.descriptors)
        self.ep0 = usb_device.Control(self.board.dev, descriptors, vendor=requests(self.winusb, self.panel))
        self.step(lambda: len(self.log) == (len(ENUMERATION) + 5 if windows else 2))
        assert windows or self.log == PLUGGED_IN, self.log

    def step(self, until, limit=3_000_000):
        start = self.board.i
        while not until():
            assert self.board.i - start < limit, (self.log, self.done)
            self.board.b.run(self.every)
            self.ep0.poll()
        assert not self.pc.babble

    def transfer(self, kind, request, value, index, length):
        """One control request, as a USB library does it for a program."""
        self.todo.append([kind, request, value & 0xFF, value >> 8, index & 0xFF, index >> 8, length & 0xFF, length >> 8])
        n = len(self.done)
        self.step(lambda: len(self.done) > n)
        if not isinstance(self.done[-1], bytes):
            raise OSError(self.done[-1])
        return self.done[-1]


# ---- the tables for Windows, byte for byte -------------------------------------

def test_the_microsoft_os_string():
    """Microsoft OS Descriptors 1.0, "OS string descriptor": 18 bytes,
    "MSFT100" in UTF-16, the request number, a zero."""
    w = WinUsb(GUID, code=0x20)
    assert w.string == bytes.fromhex("1203" "4d0053004600540031003000" "3000" "20" "00")
    assert w.descriptors == {(3, 0xEE): w.string}


def test_the_compatible_id_table():
    """"Extended compat ID OS feature descriptor": a 16-byte head (length
    40, version 1.00, index 4, one section) and one section of 24 bytes
    (interface 0, a 1, "WINUSB" filled to eight bytes, eight and six zeros)."""
    table = WinUsb(GUID).compatible
    assert table == (bytes.fromhex("28000000" "0001" "0400" "01" "00000000000000")
                     + bytes.fromhex("00" "01") + b"WINUSB\0\0" + bytes(8) + bytes(6))
    assert len(table) == 40


def test_the_properties_table():
    """"Extended properties OS feature descriptor": a 10-byte head and one
    property, DeviceInterfaceGUIDs, of the kind "list of strings" (7), whose
    value is the GUID, its closing zero and the zero that closes the list."""
    table = WinUsb(GUID).properties
    name = "DeviceInterfaceGUIDs\0".encode("utf-16-le")
    data = (GUID + "\0\0").encode("utf-16-le")
    assert len(name) == 42 and len(data) == 80
    section = (len(name).to_bytes(2, "little") + name + len(data).to_bytes(4, "little") + data)
    section = (8 + len(section)).to_bytes(4, "little") + (7).to_bytes(4, "little") + section
    assert table == ((10 + len(section)).to_bytes(4, "little") + bytes.fromhex("0001" "0500" "0100") + section)
    assert len(table) == 146


def test_only_its_own_request_number_and_only_those_two_tables():
    w = WinUsb(GUID, code=0x33)
    assert w.string[16] == 0x33
    assert w(0xC0, 0x33, 0, 4, 40) == w.compatible
    assert w(0xC1, 0x33, 0, 5, 146) == w.properties and w(0xC0, 0x33, 0, 5, 146) == w.properties
    assert w(0xC0, 0x32, 0, 4, 40) is None          # somebody else's number
    assert w(0xC0, 0x33, 0, 6, 40) is None          # a table that does not exist
    assert w(0xC1, 0x33, 0, 4, 40) is None          # the compatible ID is the device's, not an interface's
    assert w(0x40, 0x33, 0, 4, 0) is None           # nothing here can be written


# ---- a computer with Windows on it finds the device -------------------------------

def test_windows_asks_which_driver_and_is_told_winusb():
    """After the enumeration of test_usb_device.py, what Windows adds:
    string 0xEE, then with the request number found there the compatible ID
    and the properties, head first. The properties are 146 bytes in
    nineteen packets, the longest answer this device gives."""
    desk = Desk(windows=True)
    w = desk.winusb
    assert desk.log[:len(ENUMERATION)] == ENUMERATION
    assert desk.log[len(ENUMERATION):] == [
        ("string 0xEE", w.string),
        ("compatible ID, head", w.compatible[:16]),
        ("compatible ID", w.compatible),
        ("properties, head", w.properties[:10]),
        ("properties", w.properties),
    ]
    assert all(2.0 <= t <= 6.5 for t in desk.pc.turnaround), desk.pc.turnaround
    assert desk.said == []                          # none of this is the panel's business


def test_a_device_without_the_tables_stalls_the_question():
    """Without WinUsb, string 0xEE is a string the device does not have:
    STALL, and Windows asks no further."""
    log = []
    pc = usb_ls.Host(usb_ls.one_after_the_other(usb_ls.enumerate_device(log, ADDR), usb_ls.ms_os_queries(log, ADDR)), BIT)
    board = Board(pc, addr=0)
    ep0 = usb_device.Control(board.dev, DESCRIPTORS)
    while not pc.done and board.i < 600_000:
        board.b.run(64)
        ep0.poll()
    assert pc.done and log == ENUMERATION + [("string 0xEE", "STALL")]


@pytest.mark.parametrize("first,last,jitter,seed", [(1.44, 7.2, 0.9, 0), (-1.44, -0.96, 0.9, 2)])
def test_the_long_table_on_a_line_as_bad_as_usb_allows(first, last, jitter, seed):
    """The 146 bytes again, with the computer's edges moved as far as the
    USB tables for low speed allow (test_usb_device.py has the figures)."""
    desk = Desk(windows=True, first_bit=first, last_bit=last, jitter=jitter, seed=seed)
    assert desk.log[-1] == ("properties", desk.winusb.properties)
    assert all(2.0 <= t <= 6.5 for t in desk.pc.turnaround), desk.pc.turnaround


# ---- switches and lights ---------------------------------------------------------

@pytest.mark.parametrize("switches", [0b00000, 0b00001, 0b10000, 0b10101, 0b01010, 0b11111])
def test_the_computer_reads_the_switches(switches):
    desk = Desk()
    desk.board.switches = switches
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([switches, 0])
    assert desk.said == ["the computer reads the switches: {:05b}".format(switches)]


@pytest.mark.parametrize("lights", [0b00001, 0b00010, 0b00100, 0b01000, 0b10000, 0b11111, 0b00000])
def test_the_computer_sets_the_lights(lights):
    """Each light is its own pad, and no other output pad moves. The USB
    pair goes on working: the next request is answered."""
    desk = Desk()
    assert desk.board.lights() == 0
    assert desk.transfer(0x40, Panel.WRITE, lights, 0, 0) == b""
    assert desk.board.lights() == lights
    others = desk.board.b.model.pads_out & 0xFF00 & ~sum(1 << pad for pad in LIGHT_PADS)
    assert others & ~(1 << 11) == 0                 # (pad 11 is the host's MISO: whatever SPI left there)
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([0, lights])


def test_lights_stay_as_they_are_until_set_again_and_switches_are_read_fresh():
    desk = Desk()
    desk.transfer(0x40, Panel.WRITE, 0b10110, 0, 0)
    for switches in (0b00011, 0b11000, 0b00000):
        desk.board.switches = switches
        assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([switches, 0b10110])
    assert desk.board.lights() == 0b10110
    desk.transfer(0x40, Panel.WRITE, 0b01001, 0, 0)
    assert desk.board.lights() == 0b01001


def test_more_bits_than_lights_are_dropped():
    desk = Desk()
    desk.transfer(0x40, Panel.WRITE, 0xFFE5, 0, 0)
    assert desk.board.lights() == 0b00101
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2)[1] == 0b00101


def test_a_shorter_read_gets_what_it_asked_for():
    desk = Desk()
    desk.board.switches = 0b01100
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 1) == bytes([0b01100])


@pytest.mark.parametrize("request_bytes", [
    (0xC0, 3, 0, 0, 2),             # a request number nobody has
    (0x40, 9, 1, 0, 0),             # SET_CONFIGURATION's number, but as a vendor request: not the same thing
    (0xC1, Panel.READ, 0, 0, 2),    # the panel's request sent to an interface
    (0xA1, 1, 0, 0, 1),             # a class request
    (0xC0, Panel.WRITE, 0b111, 0, 1),   # "write", but asking for data: not the write request
])
def test_a_request_nobody_knows_is_stalled_and_the_next_one_works(request_bytes):
    desk = Desk()
    with pytest.raises(OSError, match="STALL"):
        desk.transfer(*request_bytes)
    desk.board.switches = 0b00111
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([0b00111, 0])
    assert desk.ep0.configuration == 1 and desk.board.lights() == 0


def test_a_class_request_goes_to_the_same_handler():
    """Requests of a device class (bit 5 of the first byte) are not the
    standard ones either; a handler may know some."""
    desk = Desk()
    desk.ep0.vendor = requests(lambda kind, request, *rest: b"\x07" if (kind, request) == (0xA1, 1) else None, desk.panel)
    assert desk.transfer(0xA1, 1, 0, 0, 1) == b"\x07"
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([0, 0])


def test_a_request_that_brings_data_is_not_passed_on():
    """The driver has no data stage towards the device. A vendor request
    that announces one is stalled before the panel sees it. (The host's
    DATA packet after the SETUP is not sent here: a host that is stalled in
    the data stage stops, and this modelled one goes straight to asking.)"""
    seen = []
    control = usb_device.Control(None, {}, vendor=lambda *a: seen.append(a) or b"")

    class Dev:
        addr = rx_addr = 0
        stalled = 0

        def reset_seen(self):
            return False

        def request(self):
            return ("SETUP", bytes([0x40, Panel.WRITE, 1, 0, 0, 0, 2, 0])) if not self.stalled else None

        def stall(self):
            self.stalled += 1

        def sent(self):
            return True

        def queue(self, *a):
            raise AssertionError("nothing should be queued")
    control.dev = Dev()
    control.poll()
    assert control.dev.stalled == 1 and seen == []


def test_the_lights_leave_the_pull_up_pad_alone_and_the_other_way_round():
    """The pull-up resistor of the board's script hangs on a pad made a
    3.3 V supply with the same register the lights use."""
    sys.path.insert(0, str(SW / "board"))
    import usb_demo
    desk = Desk()
    host = desk.board.b.host
    usb_demo.pull_up(host, 6, True)
    desk.transfer(0x40, Panel.WRITE, 0b11111, 0, 0)
    assert host.bus.read(R.PAD_OUT_INV) >> 6 & 1 and desk.board.lights() == 0b11111
    usb_demo.pull_up(host, 6, False)
    assert desk.board.lights() == 0b11111
    desk.transfer(0x40, Panel.WRITE, 0, 0, 0)
    assert host.bus.read(R.PAD_OUT_INV) == 0


def test_with_a_driver_as_slow_as_a_real_one():
    """The script on the Pico looks once a millisecond (24,000 clocks) and
    every register access takes its time; the computer keeps the bus alive
    in between. The device says NAK until the answer is there."""
    desk = Desk(every=24000, pause=40, frame=1500)
    desk.board.switches = 0b10011
    assert desk.transfer(0xC0, Panel.READ, 0, 0, 2) == bytes([0b10011, 0])
    desk.transfer(0x40, Panel.WRITE, 0b01110, 0, 0)
    assert desk.board.lights() == 0b01110
    assert all(2.0 <= t <= 6.5 for t in desk.pc.turnaround), desk.pc.turnaround


# ---- the board's script and the computer's program -------------------------------

def test_the_board_s_descriptors_ask_windows_to_look():
    """Windows asks for string 0xEE only if the device descriptor says USB
    2.0 or later; and it remembers, by vendor, product and version, a
    device that once had no such string: so the version is not the 1.00 of
    the device before it had one."""
    sys.path.insert(0, str(SW / "board"))
    import usb_demo
    assert usb_demo.DEVICE[2:4] == bytes([0x00, 0x02])
    assert usb_demo.DEVICE[12:14] != bytes([0x00, 0x01])
    assert len(usb_demo.GUID) == 38 and usb_demo.GUID[0] == "{" and usb_demo.GUID[-1] == "}"


def test_the_computer_s_program_follows_the_switches():
    """sw/pc/usb_panel.py with the modelled computer in place of pyusb:
    its `follow` copies the switches to the lights whenever they change."""
    pc = pc_program()
    desk = Desk()
    panel, said = pc.Panel(desk.transfer), []
    moves = iter([0b00001, 0b00001, 0b10100, 0b11111, 0b00000])

    def sleep(seconds):
        desk.board.switches = next(moves, desk.board.switches)
    pc.follow(panel, rounds=6, say=said.append, sleep=sleep)
    assert said == ["switches 00000 -> lights 00000", "switches 00001 -> lights 00001",
                    "switches 10100 -> lights 10100", "switches 11111 -> lights 11111",
                    "switches 00000 -> lights 00000"]
    assert desk.board.lights() == 0


def test_the_computer_s_program_reads_sets_and_counts():
    pc = pc_program()
    desk = Desk()
    panel, said = pc.Panel(desk.transfer), []
    desk.board.switches = 0b01001
    assert pc.main(["set", "0b10101"], panel, said.append) == 0 and desk.board.lights() == 0b10101
    assert pc.main(["read"], panel, said.append) == 0
    assert said == ["lights 10101", "switches 01001  lights 10101"]
    seen = []
    pc.count(panel, rounds=3, say=lambda line: seen.append(desk.board.lights()), sleep=lambda s: None)
    assert seen == [0, 1, 2]
    assert pc.main(["set"], panel, said.append) == 2 and pc.main(["dance"], panel, said.append) == 2


def test_the_program_and_the_device_agree_on_the_requests():
    pc = pc_program()
    assert (pc.READ, pc.WRITE) == (Panel.READ, Panel.WRITE)
    sys.path.insert(0, str(SW / "board"))
    import usb_demo
    assert (pc.VENDOR, pc.PRODUCT) == (int.from_bytes(usb_demo.DEVICE[8:10], "little"),
                                       int.from_bytes(usb_demo.DEVICE[10:12], "little"))
