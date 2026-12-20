"""Receive a frame and answer two addresses while recording every strobe."""
import pytest

from addresses import Recorder, Trace
from mimic import regs
from mimic.drivers.ethernet import StoreEthernet
from mimic.host import SMConfig
from test_ethernet_rx import RD as WIRE_PAD
from test_ethernet_store_rx import RD, RX, TD, TX, packet
from test_mrx_track import Wire
from util import Bench, example


def configure(h, joined):
    h.manchester_rx_clock(48, follow=True)
    port = StoreEthernet(h, TX, RX, TD, RD, pulse_log2=None)
    h.set_enabled(14, False)
    for sm, pin in enumerate((regs.VPIN_MATCH, regs.VPIN_MATCH_B), 1):
        h.pin_match({2: sm & 1, 3: sm >> 1, 7: 0}, second=sm == 2)
        program = example("address_match")
        h.load_program(program, sm)
        cfg = SMConfig.for_program(program).set_in_pins(pin).set_set_pins(sm - 1, 1)
        h.sm_init(sm, cfg)
        h.sm_set_pindirs(sm, sm, sm)
    log = Recorder(h, joined=joined)
    log.arm()
    if not joined:
        for k in range(4):
            h.put(3, 0xcafe + k)
    h.enable_in_sync(6)
    port.listen()
    return log, port


def requests(n):
    pattern = (1, 0, 2, 3, 0, 2, 1, 3)
    return tuple(pattern[k % 8] ^ ((k // 8) % 4) for k in range(n))


def check(h, log, port, addresses, frame):
    assert port.poll_raw() == (frame, True)
    assert log.stop() == Trace(addresses[:log.capacity], len(addresses) > log.capacity)
    assert h.rx_empty(3)
    assert h.tx_level(3) == (4 if log.capacity == 80 else 0)
    assert not h.bus.read(regs.FDEBUG) & 0x88888888


@pytest.mark.parametrize("spi", [False, True])
@pytest.mark.parametrize("joined,n", [(False, 8), (False, 80), (False, 81),
                                      (True, 143), (True, 144), (True, 145)])
def test_address_and_frame(spi, joined, n):
    line = Wire()
    pads = 128

    def inputs():
        return pads | ((line.sample() >> WIRE_PAD) << RD)

    b = Bench(spi=spi, pads=inputs, mid=inputs)
    h = b.host
    log, port = configure(h, joined)
    addresses = requests(n)
    frame = packet(128)
    ticks = line.send(frame, phase=4, ppm=100, jitter=12.5, seed=18)
    b.run(512)
    for value in addresses:
        pads = value << 2
        b.run(12)
        assert b.model.pads_oe & 3 == 3
        assert b.model.pads_out & 3 == (value if value in (1, 2) else 0)
        pads = 128
        b.run(12)
        assert b.model.pads_out & 3 == 0
    assert ticks - 512 - 24 * n > 0
    b.run(ticks - 512 - 24 * n)
    check(h, log, port, addresses, frame)
