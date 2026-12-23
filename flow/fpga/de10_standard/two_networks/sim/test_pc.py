# SPDX-License-Identifier: Apache-2.0
"""pc/two_networks.py against pretended cables."""
import importlib.util
from pathlib import Path
import queue

import pytest

import resident

SPEC = importlib.util.spec_from_file_location("pc_two_networks", Path(__file__).parents[1] / "pc/two_networks.py")
pc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pc)


class Cables:
    """What is sent on one side comes out of the other, as told."""
    def __init__(self, passes=lambda n, report: [report], strict=True):
        self.out, self.n, self.passes, self.strict, self.gone = queue.Queue(), 0, passes, strict, []

    def send(self, report, mark=pc.MARK, port=pc.PORT):
        assert len(report) == 8
        if self.strict and (mark, port) != (pc.MARK, pc.PORT):
            return
        self.n += 1
        for r in self.passes(self.n, report):
            self.out.put(r)

    def read(self):
        r = self.out.get()
        if isinstance(r, Exception):
            raise r
        return r

    def go(self):
        self.gone.append(self.n)


def loop(cables, **more):
    return pc.Loop(cables, cables, **{"timeout": 0.02, **more})


def test_both_ends_agree_on_the_mark_and_the_product():
    import two_networks
    assert pc.MARK == resident.MARK and (pc.VENDOR, pc.PRODUCT, pc.GO) == \
        (two_networks.VENDOR, two_networks.PRODUCT, two_networks.GO)


def test_every_message_comes_back_and_the_summary_says_so():
    said = []
    assert pc.count(loop(Cables()), 300, said.append)
    assert "300 messages: 300 came back on USB with the same bytes, 0 never did" in said
    assert "sent again: 0. Wrong bytes: 0" in said


def test_a_lost_packet_is_sent_again_and_counted():
    said = []
    assert pc.count(loop(Cables(lambda n, r: [] if n % 3 == 0 else [r])), 60, said.append)
    assert any(s.startswith("sent again: ") and not s.startswith("sent again: 0") for s in said)


def test_a_late_copy_is_not_taken_for_the_next_message():
    held = []

    def late(n, r):
        held.append(r)
        return [held[-2], r] if n > 1 else [r]
    said = []
    assert pc.count(loop(Cables(late)), 40, said.append)


def test_wrong_letters_fail_the_run():
    said = []
    assert not pc.count(loop(Cables(lambda n, r: [r[:7] + bytes([r[7] ^ 1])]), tries=2), 3, said.append)
    assert "3 messages: 0 came back on USB with the same bytes, 3 never did" in said


def test_nothing_comes_back_when_nothing_runs():
    said = []
    pc.talk(loop(Cables(lambda n, r: []), tries=2), ["hello, here\n", "/3\n"], said.append)
    assert sum("nothing came back" in s for s in said) == 2
    assert "3 messages: 0 came back on USB with the same bytes, 3 never did" in said


def test_the_refusal_check_sees_a_chip_that_passes_everything():
    assert loop(Cables()).refused()
    assert not loop(Cables(strict=False)).refused()
    assert not loop(Cables(lambda n, r: []), tries=2).refused()


def test_a_pulled_usb_plug_ends_the_program():
    with pytest.raises(SystemExit, match="USB side stopped"):
        loop(Cables(lambda n, r: [OSError("gone")])).message(b"1234567")


def test_greetings_go_on_until_the_device_is_there():
    cables, tries = Cables(lambda n, r: []), []

    def connect():
        tries.append(1)
        if len(tries) < 4:
            raise LookupError
        return cables
    slept = []
    assert pc.prepare(cables, connect, say=lambda s: None, sleep=slept.append) is cables
    assert cables.n == 4 and cables.gone == [4] and slept[-1] == pc.LOAD


def test_typed_lines_are_cut_and_shown():
    said = []
    pc.talk(loop(Cables()), ["the quick brown fox\n", "\n", "/20\n"], said.append)
    assert "Ethernet > the qui   USB < the qui" in said[0] and len(said) == 4 + 3
    assert said[4] == "20 messages: 20 came back on USB with the same bytes, 0 never did"


def test_a_device_without_its_driver_is_asked_again(monkeypatch):
    """Windows takes a while to give a new device its driver."""
    import types
    core, util = types.ModuleType("usb.core"), types.ModuleType("usb.util")
    core.USBError = type("USBError", (OSError,), {})
    answers = [NotImplementedError("no driver"), core.USBError("denied"), None]

    class Device:
        def get_active_configuration(self):
            answer = answers.pop(0)
            if answer:
                raise answer
    util.claim_interface = lambda dev, n: None
    package = types.ModuleType("usb")
    package.core, package.util = core, util
    for name, module in (("usb", package), ("usb.core", core), ("usb.util", util)):
        monkeypatch.setitem(__import__("sys").modules, name, module)
    monkeypatch.setattr(pc, "find", Device)
    for _ in range(2):
        with pytest.raises(LookupError):
            pc.Usb()
    pc.Usb()
    assert not answers
