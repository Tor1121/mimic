"""A 48 MHz Ethernet frame and independent address replies occupy the same clocks."""
import pytest

from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet
from test_ethernet_rx import RD, TD, TX
from test_ethernet_store_rx import RX, packet
from test_mrx_track import Wire
from util import Bench, example, start


@pytest.mark.parametrize("spi,bad", [(False, False), (True, True)])
def test_match_while_receiving(spi, bad):
    line = Wire()
    request = 1 << 7

    def sample():
        return request | line.sample()

    b = Bench(spi=spi, pads=sample, mid=sample)
    h = b.host
    h.manchester_rx_clock(48, follow=True)
    port = StoreEthernet(h, TX, RX, TD, RD, pulse_log2=None)
    # The store receives directly from machine 0. The two relay machines
    # are available for address decoding while the transmitter is idle.
    h.set_enabled(0b1110, False)
    for k, address in enumerate((1, 2)):
        levels = {2: address & 1, 3: address >> 1, 7: 0}
        h.pin_match(levels, second=bool(k))
        start(b, example("address_match"), sm=k + 1, enable=False,
              in_pins=((R.VPIN_MATCH, R.VPIN_MATCH_B)[k],), set_pins=(k, 1))
        h.sm_set_pindirs(k + 1, 1 << k, 1 << k)
    h.enable_in_sync(6)
    port.listen()
    raw = packet(1518 if not spi else 65)
    if bad:
        raw = raw[:-1] + bytes([raw[-1] ^ 1])
    count = line.send(raw, phase=4, ppm=-100, jitter=12.5, seed=73)
    seen = set()
    for i in range(count // 12):
        address, inactive = i % 4, i // 4 % 2
        request = address << 2 | inactive << 7
        b.run(12)
        assert b.model.pads_oe & 3 == 3
        reply = b.model.pads_out & 3
        assert reply == (address if not inactive and address in (1, 2) else 0)
        if 500 < 12 * i < count - 300:
            seen.add((address, inactive))
    assert len(seen) == 8
    assert port.poll_raw() == (raw, not bad)
    # Leave the bus at the second selected address when clearing the script.
    request = 2 << 2
    b.run(12)
    assert b.model.pads_out & 3 == 2
    h.clear()
    for reg in (R.MRX_CLOCK, R.PIN_MATCH, R.PIN_MATCH_B):
        assert h.bus.read(reg) == 0
    assert b.model.pads_oe == 0
