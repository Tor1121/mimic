# SPDX-License-Identifier: Apache-2.0
"""The files that go to the board are the ones that were tested."""
import re
import subprocess
import sys

import net_keyboard
import resident
import resident_image as image
import type_over_ethernet as pc
from conftest import HERE, ROOT
from mimic import regs as R
from mimic.host import Host
from mimic.spi import SpiBus

HOME = HERE.parent
DE10 = HOME.parent


def test_the_image_is_what_the_sources_assemble_to():
    subprocess.run([sys.executable, "-B", HOME / "make_image.py", "--check"], check=True)


def test_the_project_has_every_file_and_the_boards_pins():
    qsf = (HOME / "net_keyboard.qsf").read_text()
    for p in (ROOT / "src").glob("*.v"):
        if p.name.startswith(("mimic_", "tt_um_")):
            assert "VERILOG_FILE ../../../../src/%s\n" % p.name in qsf
    pins = [line for line in (DE10 / "de10_mimic.qsf").read_text().splitlines()
            if line.startswith(("set_location", "set_instance"))]
    assert pins == [line for line in qsf.splitlines() if line.startswith(("set_location", "set_instance"))]


def test_the_wiring_table_names_each_pin_once_and_as_the_verilog_does():
    rows = re.findall(r"^\| (\d+) \| `GPIO\[(\d+)\]` \|", (HOME / "README.md").read_text(), re.M)
    assert len(rows) == 9 and len(set(rows)) == 9
    for header, gpio in ((int(a), int(b)) for a, b in rows):
        # Pins 11, 12, 29 and 30 of the header are power and ground.
        assert header == gpio + 1 + 2 * (gpio >= 10) + 2 * (gpio >= 26)


def test_the_two_sides_agree():
    assert pc.MARK == resident.MARK and pc.UP == net_keyboard.NOTHING
    assert pc.INTERVAL * 1000 == net_keyboard.INTERVAL == net_keyboard.CONFIGURATION[-1]
    assert net_keyboard.CONFIGURATION[2] == len(net_keyboard.CONFIGURATION) == 34


def test_every_file_the_readme_copies_is_there():
    text = (HOME / "README.md").read_text()
    copied = {p for line in text.splitlines() if "mpremote cp" in line for p in line.split() if p.endswith(".py")}
    assert len(copied) >= 12
    for p in copied:
        assert (HOME / p).is_file(), p


def writes(tape):
    """The registers a tape writes, and the store's words."""
    store, at, rest, bus = {}, None, [], SpiBus(lambda tx: tx)
    for tx in tape:
        addr, data = tx[0] & 0x7F, tx[1:]
        assert tx[0] & 0x80, "a read"
        n = 2 if addr == R.IMEM_DATA else bus._width(addr)
        words = [int.from_bytes(data[i:i + n], "little") for i in range(0, len(data), n)]
        for w in words:
            bus._note(addr, w)
            if addr == R.STORE_PTR:
                at = w
            elif addr == R.STORE_DATA:
                store[at] = w
                at += 1
            else:
                rest.append((addr, w))
    return store, rest


def test_the_switch_is_short_and_complete():
    """What is sent early and what the switch sends make up all 32 pages. At
    1 MHz the switch has to fit between two of the computer's questions, with
    room for what the Pico needs around each transaction."""
    flow = bytes(range(52))
    early = []
    host = Host(SpiBus(lambda tx: early.append(bytes(tx)) or bytes(len(tx))))
    host._enable = 15
    resident.early(host, flow)
    first, rest = writes(early)
    assert not rest and not any(a < 64 or a >= 992 for a in first)
    del early[:]
    for address in (1, 31, 127):
        tape = resident.switch(host, flow, address)
        second, rest = writes(tape)
        assert set(second) == set(range(64)) | set(range(992, 1024))
        both = {**first, **second}
        assert [both[i] for i in range(1024)] == [w for p in resident.pages(flow) for w in p]
        assert rest[-1] == (R.CTRL, 15)
        ms = sum(map(len, tape)) * 8 / 1000
        assert ms < 12 and len(tape) < 180
        assert ms + 0.08 * len(tape) < net_keyboard.INTERVAL - 4
    assert not early, "preparing it sends nothing"


def test_every_usb_address_has_its_own_question():
    seen = {tuple(resident.request(a, 1)) for a in range(1, 128)}
    assert len(seen) == 127
    assert image.listen.public["listen"] == 1
