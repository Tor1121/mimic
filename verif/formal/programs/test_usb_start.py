"""Real packets reach only states from which usb.v starts.

The USB reply proof does not run a packet. It starts two samples into the
end of one, in any state of a list written in usb.v (its `initial assume`
lines). Here the model receives whole packets, at 16 starting phases, with the
host's clock slow, exact and fast, and random data, and every state it is in
at that moment must be on the list. A sample, not a proof.

    python3 -m pytest -q verif/formal/programs/test_usb_start.py
"""
import random

import pytest

from usb_replay import SOURCE  # noqa: F401  (sets the path to sw/)
from mimic import peers_usb as peer
from mimic.asm import assemble
from mimic.drivers.usb_device import UsbDevice
from mimic.host import Host, ModelBus
from mimic.model import Mimic

PROGRAMS = assemble(SOURCE)
IDLE = (0, 1)


def at_the_end(full, kind, error, phase, payload):
    """The model two samples into SE0, and the values Y and ISR of the handshake machine had."""
    m = Mimic()
    device = UsbDevice(Host(ModelBus(m, pads=lambda: 2)), PROGRAMS, int(full),
                       48_000_000 if full else 24_000_000, full_speed=full)
    if kind == "DATA":
        device.queue("DATA0")
    before = m.sm[3].y, m.sm[3].isr
    if kind == "ACK":
        line = ([IDLE] * 10 + peer.symbols(peer.token("SETUP", 0, 0)) + [IDLE] * 4
                + peer.symbols(peer.data("DATA0", payload)))
    else:
        line = [IDLE] * 10 + peer.symbols(peer.token("IN", 0, 0))
    bit = (4 if full else 16) * (1 + error)
    edges = [round(phase + bit * i) for i in range(len(line))]
    for (a, b), start, stop in zip(line[:-3], edges, edges[1:]):
        for _ in range(stop - start):
            m.step(a | b << 1)
    m.step(0)
    m.step(0)
    return m, before


@pytest.mark.parametrize("kind", ["ACK", "DATA", "NAK"])
@pytest.mark.parametrize("full", [False, True])
def test_start(full, kind):
    rng = random.Random(f"{full} {kind}")
    limit = 0.0025 if full else 0.015           # USB 2.0, 7.1.11: a host's or device's data rate
    for error in (-limit, 0, limit):
        for phase in range(16):
            m, before = at_the_end(full, kind, error, phase * (0.25 if full else 1), rng.randbytes(8))
            rx, reply, token = m.sm[1 if kind == "ACK" else 2], m.sm[3], m.sm[0]
            used = [rx, reply] + [token] * (full and kind == "ACK")
            assert not m.pads_oe & 3 and not m.irq & 3
            assert all(s.div_cnt < s.div_int and not s.exec_valid and not s.forced and not s.cod_tx_flip for s in used)
            assert (reply.pc, reply.delay) == (0, 0) and (reply.y, reply.isr) == before
            if kind == "ACK":
                assert m.crc_ok and rx.delay == 0 and rx.wdt_cnt == 0
                assert rx.pc in (range(19, 24) if full else (19, 20))
                assert not full or (rx.x and rx.y and (token.pc, token.delay) == (19, 0))
            else:
                assert (23 if full else 25) <= rx.pc <= 26 and rx.delay <= int(full) and rx.isr == rx.y
                assert kind == "NAK" or (rx.osr_cnt == 0 and not rx.osr >> 17 & 1)
