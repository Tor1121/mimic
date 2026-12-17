"""Whole-chip witnesses. See the report for the Verilator recorder command."""
import pytest

from can_ack import load, tick_date
from mimic import peers_can


def receive(bit, phase, late=False):
    ident, payload = 0x123, b"\x01\x02"
    _, m, node = load(late, bit)
    sm = m.sm[1]
    frame = peers_can.frame(ident, payload)
    slot = peers_can.parse(frame)[-1] * bit
    for _ in range(14 * bit + phase):
        m.step(3)
    low = []
    samples = []
    feedback = 1
    for i in range(len(frame) * bit):
        # RXD is the incoming frame AND our own one-clock delayed TXD.
        tx = 1
        if m.pads_oe & 1:
            tx = m.pads_out & 1
            assert tx == 0
            low.append(i - slot)
        if sm.pc == 19 and not sm.delay and not sm.div_cnt:
            assert m.crc_reg == 0 and m.crc_owner == 1 and m.crc_en
            assert sm.cod_rx_run < 4 and sm.sync_prev and m.sync1 & 2
            samples.append((slot - i + 2, sm.div_frac))
        m.step(tx | ((feedback & frame[i // bit]) << 1))
        feedback = tx
    assert node.poll() == [(ident, payload, False)]
    assert len(samples) == 1 and low == list(range(low[0], low[-1] + 1))
    return samples[0] + (low[0], low[-1] + 1)


@pytest.mark.parametrize("bit", [24, 25, 48, 96])
def test_ack(bit):
    starts = set()
    for phase in range((bit+7)//8):
        slot, frac, start, stop = receive(bit, phase)
        d = bit * 32
        edge = slot + start + 3  # feedback delay and synchronizer
        assert slot + start == tick_date(d, frac, 2, edge)
        assert slot + stop == tick_date(d, frac, 10, edge)
        assert -(bit // 8) < start <= 3*bit // 4 <= 7*bit // 8 < stop <= 14*bit // 8
        starts.add(start)
    assert starts == {24: {2, 5}, 25: {1, 5}, 48: {0, 6}, 96: {-3, 9}}[bit]


def test_strict_and_late():
    assert receive(96, 10) == (30, 0, -3, 91)
    assert receive(24, 0) == (4, 0, 5, 29)
    assert receive(24, 0, late=True) == (4, 0, 29, 53)
