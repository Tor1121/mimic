"""The records of runs on the real board (flow/fpga/de10_standard/witness/)
against the repository: what a real computer asked is asked again on the
model, and the two sides of a run are compared with each other."""
import pathlib
import re
import sys

from mimic import peers_usb as usb_ls
from mimic.drivers import usb_device
from mimic.drivers.usb_panel import Panel, WinUsb, requests
from test_usb_device import BIT
from test_usb_panel import Board

SW = pathlib.Path(__file__).resolve().parents[1]
WITNESS = SW.parent / "flow" / "fpga" / "de10_standard" / "witness"
sys.path.insert(0, str(SW / "board"))

import usb_demo      # noqa: E402


def printout(name):
    """A record's lines without the ones added to it."""
    return [line for line in (WITNESS / name).read_text().splitlines() if not line.startswith("#")]


def events(lines):
    """("reset",), ("request", eight bytes, address), ("reads", bits), ("sets", bits) for a Pico's printout."""
    out = []
    for line in lines:
        m = re.fullmatch(r"request ((?:[0-9a-f]{2} ){8})address (\d+)", line)
        if line == "bus reset":
            out.append(("reset",))
        elif m:
            out.append(("request", bytes.fromhex(m.group(1)), int(m.group(2))))
        elif line.startswith("the computer reads the switches: "):
            out.append(("reads", line.split(": ")[1]))
        elif line.startswith("the computer sets the lights: "):
            out.append(("sets", line.split(": ")[1]))
    return out


def test_every_record_is_listed_and_every_line_is_understood():
    listed = set(re.findall(r"`([0-9-]+[a-z-]+\.txt)`", (WITNESS / "README.md").read_text()))
    assert listed == {p.name for p in WITNESS.glob("*.txt")}
    for name in ("2026-12-08-usb-pico.txt", "2026-12-08-usb-first-try.txt"):
        lines = [x for x in printout(name) if x and not x.startswith(">>>")]
        assert lines[0] == "waiting for the computer"
        assert len(events(lines)) == len(lines) - 1, name          # nothing in the printout that the test passes over


def test_the_first_try_shows_the_fault_it_is_cited_for():
    """An address; one request at that address; then, with no answer to
    it, a bus reset, and the same again with the next address."""
    ev = events(printout("2026-12-08-usb-first-try.txt"))
    device_64 = bytes.fromhex("8006000100004000")
    device_18 = bytes.fromhex("8006000100001200")
    rounds = [ev[i:i + 5] for i in range(0, len(ev), 5)]
    assert len(rounds) == 4
    for k, r in enumerate(rounds):
        address = 21 + k
        assert r == [("reset",), ("request", device_64, 0), ("reset",),
                     ("request", bytes([0x00, 5, address, 0, 0, 0, 0, 0]), 0), ("request", device_18, address)]


def the_run_that_worked():
    ev = events(printout("2026-12-08-usb-pico.txt"))
    asked = [e for e in ev if e[0] in ("reset", "request")]
    return ev, asked


def test_in_the_run_that_worked_the_address_took():
    ev, asked = the_run_that_worked()
    assert [e[0] for e in asked[:4]] == ["reset", "request", "reset", "request"]
    set_address = asked[3][1]
    assert set_address[:2] == bytes([0x00, 5]) and asked[3][2] == 0
    address = set_address[2]
    rest = asked[4:]
    assert len(rest) == 17 and all(e[0] == "request" and e[2] == address for e in rest)      # no reset, one address
    assert bytes.fromhex("8006ee0300001200") in [e[1] for e in rest]                           # Windows asks which driver


def test_what_the_real_computer_asked_is_answered_on_the_model():
    """The nineteen requests of the record, in their order, from the
    test's USB host to the board's script on the model. For each, the
    answer the descriptors call for."""
    ev, asked = the_run_that_worked()
    reqs = [e[1] for e in asked if e[0] == "request"]
    address = reqs[1][2]
    winusb = WinUsb(usb_demo.GUID)
    descriptors = dict(usb_demo.DESCRIPTORS)
    descriptors.update(winusb.descriptors)

    def expected(r):
        kind, request, value, index, length = r[0], r[1], r[2] | (r[3] << 8), r[4] | (r[5] << 8), r[6] | (r[7] << 8)
        if (kind, request) == (0x80, 6):
            return descriptors[value >> 8, value & 0xFF][:length]
        if (kind, request) == (0x80, 0):
            return b"\0\0"
        assert (kind, request) in ((0x00, 5), (0x00, 9)), r.hex()
        return b""

    log = []

    def script(h):
        yield from h.idle(8)
        yield from h.reset(100)
        yield from h.idle(200)
        log.append((yield from usb_ls.control(h, 0, list(reqs[0]), give_up_after=1)))      # one packet of it, as computers do
        yield from h.reset(100)
        yield from h.idle(200)
        log.append((yield from usb_ls.control(h, 0, list(reqs[1]))))
        yield from h.idle(200)
        for r in reqs[2:]:
            log.append((yield from usb_ls.control(h, address, list(r))))
        yield from h.idle(20)

    pc = usb_ls.Host(script, BIT * 1.0025)
    board = Board(pc, addr=0)
    ep0 = usb_device.Control(board.dev, descriptors, vendor=requests(winusb, Panel(board.b.host, log=lambda *a: None)))
    while not pc.done and board.i < 3_000_000:
        board.b.run(64)
        ep0.poll()
    assert pc.done and not pc.babble
    assert len(log) == len(reqs) == 19
    assert log[0] == usb_demo.DEVICE[:8]
    for r, got in zip(reqs[1:], log[1:]):
        assert got == expected(r), (r.hex(), got)
    assert board.dev.addr == address and ep0.configuration == 1


def test_the_two_sides_of_the_run_agree():
    """What the program on the computer printed, against the Pico's side:
    the same values set in the same order, and no switch reading on the
    computer that the Pico did not report."""
    ev, _ = the_run_that_worked()
    computer = printout("2026-12-08-usb-computer.txt")
    set_there = []
    for line in computer:
        m = re.fullmatch(r"switches ([01]{5}) -> lights ([01]{5})", line) or re.fullmatch(r"lights ([01]{5})", line)
        if m:
            set_there.append(m.groups()[-1])
    set_here = [e[1] for e in ev if e[0] == "sets"]
    assert set_there == set_here and len(set_here) == 76

    # following: each change of the switches is read, then set
    follow = [m.group(1) for m in (re.fullmatch(r"switches ([01]{5}) -> lights \1", line) for line in computer) if m]
    assert follow == ["00000", "00001", "00011", "00111", "01111", "00111", "00011", "00001", "00000"]
    k = 0
    for i, e in enumerate(ev):
        if e[0] == "sets" and k < len(follow):
            assert e[1] == follow[k] and ev[i - 1] == ("reads", follow[k])
            k += 1
    # counting: every value in turn, twice round and two more
    assert set_here[9:75] == [format(n % 32, "05b") for n in range(66)]
    assert set_here[75] == "10101" and computer[-1] == "switches 00000  lights 10101"
