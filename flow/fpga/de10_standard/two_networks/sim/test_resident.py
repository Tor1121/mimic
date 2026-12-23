# SPDX-License-Identifier: Apache-2.0
"""The board's copy of the program against the desktop one it comes from."""
import pytest

import resident
from mimic import regs as R
from mimic.host import Host
from checked_udp import HEADER
from live48 import match_image, token_pairs
from turnaround import TimedUDP
from udp_trial import datagram


class Log:
    """Every register write. A read gives back the last one."""
    def __init__(self):
        self.seen, self.now = [], {}

    def write(self, a, v):
        self.seen.append((a, v))
        self.now[a] = v

    def read(self, a):
        return self.now.get(a, 0)

    def idle(self, n=1):
        pass


class Desk(Host):
    def store_page(self, page, prog):
        self.bus.write(R.STORE_PTR, page * 32)
        for w in list(prog.instructions) + [0] * (32 - len(prog.instructions)):
            self.bus.write(R.STORE_DATA, w)


def writes(install):
    log = Log()
    install(Desk(log))
    pages, rest, at = {}, [], None
    for a, v in log.seen:
        if a == R.STORE_PTR:
            at = v
        elif a == R.STORE_DATA:
            pages[at] = v
            at += 1
        else:
            rest.append((a, v))
    return pages, rest


@pytest.mark.parametrize("address, endpoint", [(1, 1), (31, 1), (44, 1), (126, 1), (127, 15)])
def test_the_board_loads_what_the_desktop_program_loads(address, endpoint):
    mine, a = writes(lambda h: resident.install(h, HEADER, address, endpoint))
    theirs, b = writes(lambda h: TimedUDP(h, address, endpoint))
    assert a == b and len(mine) == len(theirs) == 1024
    assert {i // 32 for i in mine if mine[i] != theirs[i]} == {17}       # the page that compares any sender


def test_every_address_gives_the_same_listener():
    for address in range(1, 128):
        target = token_pairs(address, 1)
        assert resident.request(address, 1) == target
        log = Log()
        resident.install(Host(log), HEADER, address, 1)
        want = match_image(target, prefetch=True)
        imem, on = [], False
        for a, v in log.seen:
            if a == R.IMEM_PTR:
                on = v == 1 << 11                      # machine 3, from its first word
            elif a == R.IMEM_DATA and on:
                imem.append(v)
        assert imem == want


def test_learning_takes_only_whole_packets_of_this_flow():
    good = datagram(b"01234567", 0x1234)
    assert resident.learn(good) == HEADER
    for k in range(60):
        bad = good[:k] + bytes([good[k] ^ 1]) + good[k + 1:]
        # the addresses may be anyone's, but only with checksums that agree
        assert resident.learn(bad) is None or k < 12, k
    assert resident.learn(good + b"\0") is None and resident.learn(good[:-1]) is None
