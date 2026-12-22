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


# ---- December 11: the SPI link, the scripts without wires, the Pico's UART and I2C, the store, four lines ----

DEC11 = ("2026-12-11-spi-link.txt", "2026-12-11-loopback.txt", "2026-12-11-pico-peers.txt",
         "2026-12-11-store.txt", "2026-12-11-four-lines.txt")
DEC11_COMMIT = "fef9b6e0"            # the commit whose files were on the Pico


def on_the_pico(name):
    """Where a file named in a sha256 line is in the repository."""
    return "sw/" + (name if name.startswith("mimic/") else "board/" + name)


def sha_lines(name):
    return re.findall(r"^sha256 ([0-9a-f]{16}) (\S+)$", (WITNESS / name).read_text(), re.M)


def test_december_11_the_records_name_one_set_of_files():
    """Seven files are named in the printouts, some in three of them: a
    file has the same digest wherever it is named, and every one is a file
    this repository has."""
    seen = {}
    for name in DEC11:
        for digest, path in sha_lines(name):
            assert seen.setdefault(path, digest) == digest, path
            assert (SW.parent / on_the_pico(path)).is_file(), path
    assert len(seen) == 9


def test_december_11_the_files_on_the_pico_were_this_repositorys():
    """Each digest printed on the board is the SHA-256 of that file at the
    commit the records name, with the line endings a Windows checkout gives
    it. Needs the repository's history: a checkout without that commit
    (the shallow one of the automatic runs) skips this."""
    import hashlib
    import subprocess

    import pytest
    root = SW.parent
    if subprocess.run(["git", "cat-file", "-e", DEC11_COMMIT + "^{commit}"], cwd=root, capture_output=True).returncode:
        pytest.skip("commit %s is not in this checkout" % DEC11_COMMIT)
    checked = 0
    for name in DEC11:
        for digest, path in sha_lines(name):
            blob = subprocess.run(["git", "show", "%s:%s" % (DEC11_COMMIT, on_the_pico(path))], cwd=root,
                                  capture_output=True, check=True).stdout
            assert b"\r" not in blob
            assert hashlib.sha256(blob.replace(b"\n", b"\r\n")).hexdigest()[:16] == digest, path
            checked += 1
    assert checked == 20
    # and the target's program that the last test of this file keeps is the one of that commit
    then = subprocess.run(["git", "show", DEC11_COMMIT + ":sw/board/programs.py"], cwd=root,
                          capture_output=True, check=True).stdout.decode()
    words = ", ".join("0x%04x" % w for w in SPI_TARGET_OF_DEC11["instructions"])
    assert "spi_target = Program('spi_target', [%s], origin=-1, wrap_target=7, wrap=16," % words in then


def wire_rows(lines):
    """label -> the four counts of wrong values of each of its three rows."""
    out = {}
    for line in lines:
        m = re.fullmatch(r"\| (.+?) \| \d+ (?:kHz|MHz) \| (\d+) of 100 \| (\d+) of 100 \| (\d+) of 100 \| (\d+) of 600 \|", line)
        if m:
            out.setdefault(m.group(1), []).append(tuple(int(x) for x in m.groups()[1:]))
    return out


def test_december_11_moving_two_wires_is_what_cleared_the_link():
    """The record the pages cite for "wrong reads with the wires together,
    none with the clock and the select wire apart": wrong values at each of
    the three speeds before, none after, and the identity register, which
    needs no write, right throughout."""
    lines = printout("2026-12-11-spi-link.txt")
    assert "20 of 50 wrong" in lines
    rows = wire_rows(lines)
    assert list(rows) == ["no filter, again", "clock and select apart, two grounds"]
    before, after = rows.values()
    assert len(before) == len(after) == 3
    assert all(r[0] == 0 and r[3] > 20 for r in before)
    assert [r[3] for r in before] == [34, 31, 24]
    assert all(r == (0, 0, 0, 0) for r in after)
    # a value read back as the one written just before it: a write that was lost
    assert "    many: wrote 0xa5a5a500, read 0x12345600" in lines


def test_december_11_what_passed_and_the_one_thing_that_did_not():
    def said(name):
        lines = [x for x in printout(name) if x and not x.startswith(">>>")]
        return lines, [x for x in lines if x in ("True", "False")]
    lines, ends = said("2026-12-11-pico-peers.txt")
    assert ends == ["True", "True"]
    assert sum(x.startswith("UART ") and x.endswith(": correct") for x in lines) == 4
    assert sum(x.startswith("I2C 100 kHz") and x.endswith(": correct") for x in lines) == 6
    assert sum(x.startswith("I2C 400 kHz") and x.endswith(": correct") for x in lines) == 5
    assert not [x for x in lines if ": " in x and not x.endswith(": correct") and not x.startswith("peer_demo")]
    lines, ends = said("2026-12-11-store.txt")
    assert ends == ["True"]
    assert [x.split(":")[0] for x in lines if x.endswith(": correct")] == ["memory", "streams", "look-up", "pages"]
    lines, ends = said("2026-12-11-four-lines.txt")
    assert lines == ["1 line: 0 of 200 words wrong", "4 lines: 0 of 200 words wrong", "True"]
    lines, ends = said("2026-12-11-loopback.txt")
    assert ends == ["True", "True", "False", "False"]
    assert "the recording reads b'Hi Mimic': what was sent" in lines
    assert sum(x.startswith("DMX512") and x.endswith(": correct") for x in lines) == 2
    assert sum(x.startswith("DALI") and x.endswith(": correct") for x in lines) == 2
    assert sum(x.startswith("SPI, transfer 0") for x in lines) == 2


# sw/examples/spi_target.pio as it was on the Pico that evening (commit fef9b6e), assembled.
SPI_TARGET_OF_DEC11 = dict(
    instructions=[0xe080, 0xa0c3, 0xe040, 0x2022, 0xe081, 0xa02b, 0x000d, 0xa017, 0xe041, 0x20a1, 0x4001,
                  0x6061, 0x004f, 0x8080, 0xe027, 0xe042, 0x2021, 0x00c0, 0x0060, 0x0094, 0x0067, 0x000f],
    wrap_target=7, wrap=16, public={"check": 17})


def spi_part_of_talk_demo(late, target=None):
    """The SPI part of talk_demo on the model behind its SPI port, the
    host's writes `late` clocks later than in the ordinary test. `target`:
    another program for the target than today's."""
    import programs
    import talk_demo
    from mimic import regs as R
    from mimic.sim import Sim
    sim = Sim(spi=True)
    sim.host.clear()
    sim.bus.write(R.SYSCFG, 1)
    put = sim.host.put_blocking

    def put_later(sm, word):
        sim.run(4800 + late)
        return put(sm, word)
    sim.host.put_blocking = put_later
    lines = []
    todays = programs.spi_target
    if target:
        programs.spi_target = target
    try:
        return talk_demo.spi(sim.host, lines.append, 10000), lines[-1]
    finally:
        programs.spi_target = todays


def test_december_11_the_spi_fault_of_the_board_is_on_the_model():
    """talk_demo's SPI part came out wrong on the board, twice, with two
    different bytes. On the reference model, with the target's program as
    it was that evening, the host's writes are moved a clock at a time
    through 24 clocks, after which things repeat: the part is wrong at 7 of
    the 24, among them the board's two lines exactly, and right where the
    ordinary test had the writes. The fault was in the example program
    spi_target and in when the controller starts a byte, not in the board.
    (The program has been corrected since: the last line.)"""
    import programs
    from mimic.program import Program
    then = Program("spi_target", SPI_TARGET_OF_DEC11["instructions"], origin=-1,
                   wrap_target=SPI_TARGET_OF_DEC11["wrap_target"], wrap=SPI_TARGET_OF_DEC11["wrap"],
                   sideset_size=0, sideset_opt=False, sideset_pindirs=False,
                   public=SPI_TARGET_OF_DEC11["public"], pio_version=0)
    right = (True, "SPI: a controller and a target exchanged three bytes each way, three times: correct")
    board = [x for x in printout("2026-12-11-loopback.txt") if x.startswith("SPI, transfer")]
    said = [spi_part_of_talk_demo(late, then) for late in range(24)]
    assert said[0] == right
    assert [late for late, (ok, _) in enumerate(said) if not ok] == [5, 6, 7, 8, 9, 10, 11]
    assert [spi_part_of_talk_demo(24 + late, then) for late in (0, 6, 10)] == [said[0], said[6], said[10]]
    assert said[6] == (False, board[0])
    assert said[10] == (False, board[1])
    assert programs.spi_target.instructions != then.instructions
    assert [spi_part_of_talk_demo(late) for late in range(5, 12)] == [right] * 7


# ---- December 13: the chip with the four changes of December 12, and Ethernet on a real cable ----

DEC13 = ("2026-12-13-loopback.txt", "2026-12-13-store.txt", "2026-12-13-pico-peers.txt", "2026-12-13-window.txt")
DEC13_COMMIT = "c68c0fcd"            # the commit whose files were on the Pico
DEC13_WINDOW_COMMIT = "cc75675c"     # ... and window_demo.py, which came later that afternoon


def said(name):
    lines = [x for x in printout(name) if x and not x.startswith((">>>", "..."))]
    return lines, [x for x in lines if x in ("True", "False")]


def test_december_13_the_records_name_one_set_of_files():
    seen = {}
    for name in DEC13:
        for digest, path in sha_lines(name):
            assert seen.setdefault(path, digest) == digest, path
            assert (SW.parent / on_the_pico(path)).is_file(), path
    assert len(seen) == 13


def test_december_13_the_files_on_the_pico_were_this_repositorys():
    """As for December 11. Needs the repository's history; the shallow
    checkout of the automatic runs skips it."""
    import hashlib
    import subprocess

    import pytest
    root = SW.parent
    for commit in (DEC13_COMMIT, DEC13_WINDOW_COMMIT):
        if subprocess.run(["git", "cat-file", "-e", commit + "^{commit}"], cwd=root, capture_output=True).returncode:
            pytest.skip("commit %s is not in this checkout" % commit)
    checked = 0
    for name in DEC13:
        for digest, path in sha_lines(name):
            commit = DEC13_WINDOW_COMMIT if path == "window_demo.py" else DEC13_COMMIT
            blob = subprocess.run(["git", "show", "%s:%s" % (commit, on_the_pico(path))], cwd=root,
                                  capture_output=True, check=True).stdout
            assert b"\r" not in blob
            assert hashlib.sha256(blob.replace(b"\n", b"\r\n")).hexdigest()[:16] == digest, path
            checked += 1
    assert checked == 6 + 7 + 7 + 9 + 9


def test_december_13_the_link_was_too_quiet_to_show_the_filter():
    """What the pages say of the spike filter on the board: with it on, no
    wrong value in any table; with it off, four wrong in the first table
    and none in the two after. So the day shows a clean link, not what the
    filter is for."""
    tables, label = [], None
    for line in printout("2026-12-13-spi-link.txt"):
        m = re.fullmatch(r"\| (.+?) \| \d+ (?:kHz|MHz) \| (\d+) of (\d+) \| (\d+) of \d+ \| (\d+) of \d+ \| (\d+) of (\d+) \|", line)
        if m:
            if m.group(1) != label or len(tables[-1][1]) == 3:
                label = m.group(1)
                tables.append((label, []))
            tables[-1][1].append((sum(int(m.group(i)) for i in (2, 4, 5, 6)), int(m.group(7))))
    assert [(t[0].split(", ")[-1], sum(w for w, _ in t[1]), sum(n for _, n in t[1])) for t in tables] == [
        ("filter on", 0, 1800), ("filter off", 4, 1800), ("filter on", 0, 9000), ("filter off", 0, 9000),
        ("filter on", 0, 9000), ("filter off", 0, 9000), ("filter on", 0, 9000)]
    assert [t[0].split(",")[0] for t in tables] == ["wires together"] * 5 + ["wires twisted"] * 2
    # the totals the pages give: after the first two tables none wrong in 18,000 with the filter off, and
    # none in 28,800 with it on over the whole day
    assert sum(sum(n for _, n in t[1]) for t in tables[2:] if t[0].endswith("off")) == 18000
    assert sum(sum(n for _, n in t[1]) for t in tables if t[0].endswith("on")) == 28800


def test_december_13_what_passed_and_the_two_loose_wires():
    lines, ends = said("2026-12-13-loopback.txt")
    assert ends == ["True"] * 4
    assert "the recording reads b'Hi Mimic': what was sent" in lines
    # the SPI part that was wrong twice on December 11, with the corrected program
    assert lines.count("SPI: a controller and a target exchanged three bytes each way, three times: correct") == 2
    assert sum(x.startswith("DMX512") and x.endswith(": correct") for x in lines) == 2
    assert sum(x.startswith("DALI") and x.endswith(": correct") for x in lines) == 2
    lines, ends = said("2026-12-13-store.txt")
    assert ends == ["True"]
    assert [x.split(":")[0] for x in lines if x.endswith(": correct")] == ["memory", "streams", "look-up", "pages"]
    # the Pico's own UART and I2C: the first run fails in the UART half only, where the two wires were wrong
    lines, ends = said("2026-12-13-pico-peers.txt")
    assert ends == ["False", "True"]
    assert sum(x.startswith("UART ") and x.endswith("received nothing") for x in lines) == 4
    assert sum(x.startswith("UART ") and x.endswith(": correct") for x in lines) == 4
    assert sum(x.startswith("I2C 100 kHz") and x.endswith(": correct") for x in lines) == 6
    assert sum(x.startswith("I2C 400 kHz") and x.endswith(": correct") for x in lines) == 5
    # four lines: with the wire of the top bit written off, every half byte comes back with that bit set
    lines, ends = said("2026-12-13-four-lines.txt")
    assert ends == ["False", "True"]
    sent, back = re.search(r"sent ([0-9a-f]{8}), came back ([0-9a-f]{8})", "\n".join(lines)).groups()
    assert int(back, 16) == int(sent, 16) | 0x88888888
    assert lines[-3:] == ["1 line: 0 of 200 words wrong", "4 lines: 0 of 200 words wrong", "True"]
    assert lines.count("1 line: 0 of 200 words wrong") == 2
    # the four changes of December 12
    lines, ends = said("2026-12-13-window.txt")
    assert ends == ["True", "True"]
    assert [x.split(":")[0] for x in lines if x.endswith(": correct")] == ["filter", "waits", "match", "writes", "switches"]
    assert "waits: lost 0 of 200 divider writes and 0 of 20 program words: correct" in lines


def test_december_13_the_two_sides_of_the_usb_run_agree():
    pico = printout("2026-12-13-usb-pico.txt")
    assert "MemoryError: memory allocation failed, allocating 4096 bytes" in pico       # the try with the plug out
    run = pico[len(pico) - pico[::-1].index("waiting for the computer"):]
    ev = events(run)
    assert len(ev) == len(run)                                   # nothing in the printout that the test passes over
    addresses = [e[2] for e in ev if e[0] == "request"]
    assert addresses[:2] == [0, 0] and set(addresses[2:]) == {24}      # one address, and no starting over
    assert [e for e in ev if e[0] == "reset"] == [("reset",)] * 2
    assert ev.index(("reset",), 1) < [i for i, e in enumerate(ev) if e[0] == "request" and e[2] == 24][0]
    computer = [re.fullmatch(r"switches ([01]{5}) -> lights ([01]{5})", x).groups()
                for x in printout("2026-12-13-usb-computer.txt") if x.startswith("switches")]
    assert len(computer) == 12 and all(a == b for a, b in computer)
    assert [e[1] for e in ev if e[0] == "sets"] == [b for _, b in computer]
    assert "11111" in [a for a, _ in computer]                   # all five switches were up at one time


def test_december_13_ethernet_on_a_real_cable():
    send = printout("2026-12-13-ethernet-send.txt")
    assert any(re.search(r"Ethernet Adapter\s+Up\s+10 Mbps$", x) for x in send)
    counts = [int(x.split(":")[1]) for x in send if x.startswith("ReceivedBroadcastPackets")]
    assert counts == [217, 232]
    assert [x.split(":")[1].strip() for x in send if x.startswith(("ReceivedPacketErrors", "ReceivedDiscardedPackets"))] == ["0"] * 4
    hello = re.findall(r"\(b'Hello from Mimic, packet (\d+)\\n', \('169\.254\.77\.77', 4660\)\)", "\n".join(send))
    assert [int(n) for n in hello] == [265, 266, 267, 268, 269]
    # received: every frame that fits the queue has a good CRC; the others are each cut off at its length
    got = [re.fullmatch(r"(\d+) bytes (good|DAMAGED) ((?:[0-9a-fx]{2} ?){14})", x) for x in printout("2026-12-13-ethernet-receive.txt")]
    got = [(int(m.group(1)), m.group(2), m.group(3).split()) for m in got if m]
    assert len(got) == 15 and "receive pin read high 0 times of 2000" in printout("2026-12-13-ethernet-receive.txt")
    assert sum(g[1] == "good" for g in got) == 10
    assert all((size == 100) == (verdict == "DAMAGED") for size, verdict, _ in got)
    arp = [g for g in got if g[2][12:] == ["08", "06"]]
    assert len(arp) == 4 and all(g[0] == 60 and g[1] == "good" and g[2][:6] == ["ff"] * 6 for g in arp)
    # the ping
    ping = printout("2026-12-13-ethernet-ping.txt")
    times = [int(t) for t in re.findall(r"^Ответ от 169\.254\.77\.77: число байт=32 время=(\d+)мс TTL=128$", "\n".join(ping), re.M)]
    assert len(times) == 39 and min(times) == 63 and max(times) == 76
    assert "    Пакетов: отправлено = 70, получено = 69, потеряно = 1" in ping
    assert "    Пакетов: отправлено = 300, получено = 299, потеряно = 1" in ping      # the longer run after it
    assert ping.count("    Минимальное = 63мсек, Максимальное = 76 мсек, Среднее = 65 мсек") == 2
    assert ping.count("answered ARP from 169.254.41.37") == 2 and ping.count("answered ping from 169.254.41.37") == 39


# ---- December 21: 48 MHz, a full-speed keyboard, ping through the store, and a trial version of the chip ----

DEC21 = ("2026-12-21-selftest-fast-clock.txt", "2026-12-21-usb-keyboard-pico.txt", "2026-12-21-ethernet-ping-store.txt")
DEC21_COMMIT = "c4a25626"            # the commit whose files were on the Pico
DEC21_TRIAL = "2026-12-21-trial-ethernet-fast-clock.txt"      # not the chip of main


def test_december_21_the_files_on_the_pico_were_this_repositorys():
    """As for December 13, for the three runs of main. The trial's files
    come from a branch of its own, so for those only the eight that main
    has unchanged are compared."""
    import hashlib
    import subprocess

    import pytest
    root = SW.parent
    if subprocess.run(["git", "cat-file", "-e", DEC21_COMMIT + "^{commit}"], cwd=root, capture_output=True).returncode:
        pytest.skip("commit %s is not in this checkout" % DEC21_COMMIT)
    seen, checked = {}, 0
    for name in DEC21:
        for digest, path in sha_lines(name):
            blob = subprocess.run(["git", "show", "%s:%s" % (DEC21_COMMIT, on_the_pico(path))], cwd=root,
                                  capture_output=True, check=True).stdout
            assert b"\r" not in blob
            assert hashlib.sha256(blob.replace(b"\n", b"\r\n")).hexdigest()[:16] == digest, path
            assert seen.setdefault(path, digest) == digest, path
            checked += 1
    assert checked == 9 + 12 + 3 and len(seen) == 16
    trial = {path: digest for digest, path in sha_lines(DEC21_TRIAL)}
    assert len(trial) == 13
    assert {path for path in trial if seen.get(path) != trial[path]} == {
        "board48.py", "ping48.py", "pace48.py", "mimic/host.py", "mimic/regs.py"}


def test_december_21_the_self_test_at_48_mhz():
    lines, ends = said("2026-12-21-selftest-fast-clock.txt")
    assert ends == ["True"] * 2
    assert lines[0] == "({'random': (0, 600), 'few': (0, 100), 'many': (0, 100), 'identity': (0, 100)}, [])"     # none of 900
    assert [x.split(":")[0] for x in lines if x.endswith(": correct")] == ["history", "watchdog", "peek", "wide TX", "CRC-24"]


def keyboard_run():
    """The requests of the record, the switch settings with their reports, and the number of bus resets."""
    lines = printout("2026-12-21-usb-keyboard-pico.txt")
    run = lines[lines.index("waiting for the computer") + 1:]
    reqs, reports, resets = [], [], 0
    for line in run:
        if line == "bus reset":
            resets += 1
        elif line.startswith("request "):
            m = re.fullmatch(r"request ((?:[0-9a-f]{2} ){8})address (\d+)", line)
            reqs.append((bytes.fromhex(m.group(1)), int(m.group(2))))
        elif line.startswith("switches "):
            m = re.fullmatch(r"switches ([0-9a-f]{2}) report ((?:[0-9a-f]{2} ?){8})", line)
            reports.append((int(m.group(1), 16), bytes.fromhex(m.group(2))))
        else:
            assert line == "configuration 1 address 31", line
    return run, reqs, reports, resets


def test_december_21_a_full_speed_keyboard_on_a_real_computer():
    from mimic.drivers.usb_keyboard import report
    run, reqs, reports, resets = keyboard_run()
    assert resets == 2 and "bus reset" not in run[4:]              # two at the start, none after the address
    assert [a for _, a in reqs[:2]] == [0, 0] and {a for _, a in reqs[2:]} == {31}
    assert all(data == report(level) for level, data in reports)
    levels = [level for level, _ in reports]
    assert levels == [0, 1, 0, 2, 0, 4, 0, 2, 0, 4, 0, 1, 0] + [1, 5, 0x15, 5, 1, 0] * 2
    # What reached the editor. A computer repeats the key that went down last and stops when it goes up, so
    # each first press is one run of a letter: in the order the Pico reported them.
    computer = printout("2026-12-21-usb-keyboard-computer.txt")
    assert computer.count("Status       : OK") == 2
    assert [x.split("\\")[0].split(": ")[1] for x in computer if x.startswith("InstanceId")] == ["USB", "HID"]
    pressed = ["abcde"[(now & ~before).bit_length() - 1] for before, now in zip(levels, levels[1:]) if now & ~before]
    typed = [x.split(": ")[1].split() for x in computer if x.startswith("editor: ")]
    assert typed[0] == pressed[:6] and typed[1] == pressed[6:9] == pressed[9:]


def test_december_21_what_the_computer_asked_the_keyboard_is_answered_on_the_model():
    """The 24 requests of the record in their order, at full speed, from
    the test's USB host to the same driver on the model."""
    from mimic.drivers.usb_keyboard import Keyboard, descriptors
    from test_usb_full_speed import Pair
    _, reqs, _, _ = keyboard_run()
    address, log = reqs[2][1], []
    table = descriptors(0x1209, 0x0001)

    def expected(r):
        kind, value, index, length = r[0], r[2] | (r[3] << 8), r[4] | (r[5] << 8), r[6] | (r[7] << 8)
        if r[1] == 6:
            key = (value >> 8, value & 0xFF) + ((index,) if kind == 0x81 else ())
            return table[key][:length]
        assert (kind, r[1]) in ((0x00, 5), (0x00, 9), (0x21, 10)), r.hex()
        return b""

    def script(h):
        yield from h.idle(8)
        for n, (r, addr) in enumerate(reqs):
            if n < 2:
                yield from h.reset(200)
            yield from h.idle(200)
            log.append((yield from usb_ls.control(h, addr, list(r), give_up_after=None if n else 1)))
        yield from h.idle(100)

    wire = Pair(script, interrupt_in=1)
    keyboard = Keyboard(wire.device, 0x1209, 0x0001)

    class Service:
        def poll(self):
            keyboard.poll(0, 0)

    wire.run(Service(), every=48, limit=400_000)
    assert len(log) == len(reqs) == 24
    assert log[0] == table[1, 0][:8]
    for (r, _), got in zip(reqs[1:], log[1:]):
        assert got == expected(r), (r.hex(), got)
    assert wire.device.addr == address and keyboard.control.configuration == 1


def ping_runs(name):
    """(sent, received, lost), (least, most, average) of each run, and the times of the replies printed."""
    text = "\n".join(printout(name))
    counts = [tuple(map(int, m)) for m in re.findall(r"отправлено = (\d+), получено = (\d+), потеряно = (\d+)", text)]
    times = [tuple(map(int, m)) for m in re.findall(r"Минимальное = (\d+)мсек, Максимальное = (\d+) мсек, Среднее = (\d+) мсек", text)]
    each = [int(t) for t in re.findall(r"^Ответ от 169\.254\.77\.77: число байт=56 время=(\d+)мс TTL=128$", text, re.M)]
    return counts, times, each


def test_december_21_ping_through_the_store_on_a_real_cable():
    name = "2026-12-21-ethernet-ping-store.txt"
    lines = printout(name)
    assert lines[lines.index(">>> print(sum((h.bus.read(R.PINS) >> 6) & 1 for i in range(200)))") + 1] == "0"
    assert any(re.search(r"Ethernet Adapter\s+Up\s+10 Mbps$", x) for x in lines)
    counts, times, each = ping_runs(name)
    assert counts == [(5, 5, 0), (300, 299, 1)]
    assert times == [(99, 174, 118), (99, 114, 106)]
    assert len(each) == 5 and (min(each), max(each), sum(each) // 5) == times[0]


def test_december_21_the_trial_chip_receives_ethernet_at_48_mhz():
    lines = printout(DEC21_TRIAL)
    assert lines.count("4D494D43") == 3 and lines.count("True") == 1 and "idle 0" in lines
    assert "MRX_CLOCK 2" in lines and "store listening, MRX_CLOCK 2" in lines       # a register main's chip lacks
    counts, times, each = ping_runs(DEC21_TRIAL)
    assert counts == [(5, 5, 0), (300, 300, 0)]
    assert times == [(104, 180, 124), (102, 150, 110)]
    assert len(each) == 5 and (min(each), max(each), sum(each) // 5) == times[0]
    assert "NOT THE CHIP OF main" in (WITNESS / DEC21_TRIAL).read_text()
