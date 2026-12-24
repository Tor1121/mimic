# SPDX-License-Identifier: Apache-2.0
"""Run the overlap demonstration on the model or with the Verilog recorder."""
import json

import pytest

from experiments.design2.ethernet48.line48 import sample_frame
from mimic import isa
from mimic.sim import Sim
from audit import BusAudit
from fast_spi import Streams, accelerate
from mimic import regs
from traffic import Case, DP, GO, HALF, MODES, RD, Traffic, compare


def capture(traffic, *, spi=False, unsafe=False):
    if unsafe:
        traffic.cycles += 24000
    events = iter(traffic.events)
    event = next(events, None)
    now, level = 0, 0
    running = False

    def line():
        nonlocal event, now, level
        if not running:
            return 0
        while event and event[0] <= now:
            _, level = event
            event = next(events, None)
        now += HALF
        return level << RD

    def pads():
        if not running:
            return 1 << DP
        n = len(traffic.usb_wire)
        pins = traffic.pads(sim.model.pads_out, sim.model.pads_oe) | line()
        if unsafe:
            pins = (pins & ~(1 << GO)) | ((24012 <= n < 24020) << GO)
        return pins

    fast = spi == "fast"
    sim = Sim(pads=pads, mid=line, spi=bool(spi), write_clk_per_bit=4 if fast else None)
    bus = BusAudit(sim)
    if fast:
        sim.host = Streams(sim.bus)
        write, sim.bus.xfer_write = sim.bus.xfer_write, None
        accelerate(sim.host)
        sim.bus.xfer_write = lambda tx: (sim.bus.xfer if tx[0] & 0x7f == regs.CTRL else write)(tx)
    links = traffic.load(sim.host)
    if unsafe:
        # Bypass the receiver's start interlock and launch TX too late.
        assert links.shared
        sim.host.sm_exec(0, isa.encode_jmp(isa.JMP_ALWAYS, 0))
    sim.run(24)
    start = len(sim.out)
    running = True
    sim.run(traffic.cycles)
    running = False
    assert not event
    gaps = []
    if traffic.have_net:
        gaps = bus.check(start, traffic.cycles, links.tx_words, len(traffic.rx))
        assert len(gaps) == max(0, links.tx_words + len(traffic.rx)//2 + 2 - 1024)
    return links, gaps


def run(mode, case=Case(), spi=False):
    traffic = Traffic(mode, case)
    links, gaps = capture(traffic, spi=spi)
    if gaps:
        print("Shared words, minimum separation in clocks and address", len(gaps), min(gaps))
        assert min(gaps)[0] > 0
    if links.shared:
        with pytest.raises(RuntimeError, match="overwritten"):
            links.rearm(case.payload, case.toggle)
    return traffic.check(links)


def test_one_pair():
    obs = run("both")
    print(json.dumps(obs.record(), sort_keys=True))


@pytest.mark.parametrize("phase", range(24))
def test_independent(phase):
    addr, ep = [(44, 1), (127, 1), (125, 15)][phase % 3]
    payload = [bytes(8), b"\x02\x00\x04" + bytes(5), b"\xff"*8][phase // 8]
    case = Case(phase, addr, ep, payload, phase % 2, receive_size=64 + phase % 2,
                send_size=60 + phase, usb_ppm=[-500, 0, 500][phase // 8],
                ethernet_ppm=100*(-1)**phase, usb_phase=(phase-11.5)/24, usb_jitter=0.1)
    group = {mode: run(mode, case) for mode in MODES}
    compare(group)


def test_short_reference():
    run("both", Case(short=True))


def test_full_frame():
    run("both", Case(addr=63, ep=15, payload=b"\xff"*8, receive_size=1518, send_size=1514,
                     usb_ppm=500, ethernet_ppm=-100))


def test_overwrite_control():
    traffic = Traffic("both", Case(receive_size=1518, send_size=1514))
    links, gaps = capture(traffic, unsafe=True)
    assert links.read() == (traffic.rx, True)
    assert links.usb.acknowledged()
    print("Unsafe reuse, minimum separation in clocks and address", min(gaps))
    assert min(gaps)[0] < 0
    levels = [v & 3 for v in traffic.eth_wire if v & 4]
    with pytest.raises(AssertionError):
        sample_frame(levels[6:])


@pytest.mark.parametrize("spi", [True, "fast"])
def test_spi(spi):
    run("both", spi=spi)
