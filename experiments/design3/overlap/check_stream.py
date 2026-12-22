# SPDX-License-Identifier: Apache-2.0
"""Repeated live reports over two one-way links, one setup and no servicing."""
import json
from random import Random

import pytest

from mimic import peers_usb as usb, regs
from reverse_bench import Bench
from reverse_stream import Repeating
from reverse_trial import BAD_FRAME, DEFAULT, ReverseTrial


def stream(sequence, *, format="raw", addr=44, ep=1, bad_symbol=None):
    """Each entry is a report, control type, and spacing before ACK in bits."""
    bench = Bench(Repeating, addr, ep, format)
    sim = bench.sim
    publish = []
    results = []
    toggle, swaps = 0, 0
    stopped = rejected = False
    for i, (payload, mode, gap) in enumerate(sequence):
        if stopped:
            assert mode == "blocked"
        trial = ReverseTrial(payload, mode=mode, addr=addr, ep=ep, toggle=toggle, phase=i % 24,
                             ppm=100*(-1)**i, ack_gap=gap,
                             bad_symbol=bad_symbol if mode == "ack" else None, format=format)
        count = len(bench.published)
        start = bench.clocks
        bench.run(trial)
        results.append(trial.check_wire())
        assert len(bench.published) == count + int(trial.valid)
        if trial.valid:
            publish.append(bench.published[-1][0]+1-start)
        rejected |= mode in BAD_FRAME
        if mode == "good":
            toggle ^= 1
            swaps += 5
        elif mode in ("ack", "missing"):
            stopped = True
            swaps += 3
        assert sim.model.swaps == swaps, (i, mode, sim.model.swaps, swaps,
                                          sim.pc[-1], sim.model.core.irq)
        assert sim.model.core.irq == ((toggle << 1) | (stopped << 4) | (rejected << 7))
    status = bench.finish().status()
    assert status == dict(pending=False, data1=bool(toggle),
                           bad_frame_seen=rejected, stopped=stopped)
    assert not sim.bus.read(regs.FDEBUG) & 0x0fff0fff
    assert sim.host.tx_empty(1) and sim.host.tx_empty(2)
    assert sim.host.rx_empty(0) and sim.host.rx_empty(1)
    return dict(format=format, setup=bench.setup, swaps=swaps, status=status, publish=publish,
                reports=[(r["USB_PID"], r["USB_report_hex"]) for r in results])


@pytest.mark.parametrize("format", ["raw", "udp", "udp_repeat"])
def test_three(format):
    result = stream([(DEFAULT, "good", 3), (bytes(8), "good", 3),
                     (b"\xff"*8, "good", 3)], format=format)
    print(json.dumps(result, sort_keys=True))


@pytest.mark.parametrize("format", ["raw", "udp", "udp_repeat"])
def test_damage(format):
    frames = [(bytes([i])*8, mode, 3) for i, mode in enumerate(BAD_FRAME)]
    frames.insert(0, (DEFAULT, "good", 2))
    frames.append((b"\xff"*8, "good", 4))
    result = stream(frames, format=format)
    assert result["status"]["bad_frame_seen"]


@pytest.mark.parametrize("mode", ["ack", "missing"])
def test_stop(mode):
    result = stream([(DEFAULT, "good", 3), (b"\xbb"*8, mode, 3), (bytes(8), "blocked", 3)])
    assert result["status"]["stopped"] and result["status"]["data1"]


def test_phases_and_ack_delay():
    rng = Random(141)
    result = stream(((rng.randbytes(8), "good", 1+i%6) for i in range(24)),
                    format="udp_repeat", addr=125, ep=15)
    assert len(result["publish"]) == 24


@pytest.mark.parametrize("position", range(19))
def test_each_ack_symbol(position):
    pairs = usb.symbols(usb.handshake("ACK"))
    for other in ((0, 0), (0, 1), (1, 0), (1, 1)):
        if other != pairs[position]:
            result = stream([(DEFAULT, "ack", 3)], bad_symbol=(position, other))
            assert result["status"]["stopped"]
