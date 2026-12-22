"""Reuse one 48 MHz chip, both windows and the same store from start to finish."""
import os
from pathlib import Path
import sys

from mimic import regs as R
from mimic.drivers.ethernet import StoreEthernet
from mimic.sim import Sim
from test_ethernet_store_rx import RX, TX, TD, RD
from lengths import Wire, bad_frame, frame, encode
from live_store import order

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "startup"))
from last_read import SavedEthernet


def run(cases, driver):
    # The replay plugin records every clock. We do not need a second
    # in-memory copy of the pin and program-counter history.
    class Streaming(Sim):
        def _trace(self, cycle, out, oe):
            pass

    line = Wire(RD)
    line.mhz = 48
    b = Streaming(pads=line.sample, mid=line.sample)
    h, link = b.host, None
    assert b.bus.read(R.MRX_CLOCK) == 0
    with open(os.environ["RECEIVE_OUTPUT"], "xb") as stream:
        for size, code in cases:
            h.manchester_rx_clock(48, follow=code == 2)
            assert b.bus.read(R.MRX_CLOCK) == code
            if link is None:
                link = driver(h, TX, RX, TD, RD, pulse_log2=None)
            else:
                h.coder_config(nrzi=False, stuff=0, pair=RD, manchester=True)
            raw = frame(size)
            for sent, good in ((bad_frame(raw), False), (raw, True)):
                link.listen()
                assert link.poll_raw() is None
                b.run(line.send(sent))
                result = link.poll_raw()
                assert result == (sent, good)
                stream.write(encode(*result))
                b.run(4)
                assert link.poll_raw() is None
                assert h.rx_empty(0) and not h.stream_left(rx=True)[1]
                assert not b.bus.read(R.FDEBUG) & (1 << R.FDEBUG_RXSTALL_LSB)
                assert b.bus.read(R.MRX_CLOCK) == code
            h.coder_config(nrzi=False, stuff=0)
            h.manchester_rx_clock(40)
            assert b.bus.read(R.MRX_CLOCK) == 0
            stream.flush()


def test_old():
    # A negative control for the bound monitor, run in a separate process.
    run([(65, 2)], StoreEthernet)


def test_probe():
    run([(n, c) for n in (65, 1518, 64, 1517) for c in (1, 2)], SavedEthernet)


def test_sweep():
    run(order(), SavedEthernet)
