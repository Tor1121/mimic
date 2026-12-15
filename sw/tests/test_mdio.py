"""Clause 22 MDIO. LAN8720A/LAN8720Ai datasheet, rev 1.4, figures
3.5 and 3.6 (frames), figure 5.6 and table 5.12 (SMI timing)."""
import pytest

import sigrok
from mimic.drivers.mdio import Mdio
from util import Bench, example

MDC, MDIO = 5, 2
RATE = 20_000_000
NS = 1_000_000_000 // RATE


class Phy:
    """On the first turnaround clock of a read, launch the zero. On
    subsequent rising edges launch D15 through D0, then release MDIO."""

    def __init__(self, delay, value):
        self.delay, self.value = delay, value
        self.bits = ""
        self.edge = 0
        self.b = Bench(pads=self.pads)

    def pads(self):
        b = self.b
        if len(b.out) >= 2 and not b.out[-2] & (1 << MDC) and b.out[-1] & (1 << MDC):
            self.edge = len(b.out) - 1
            self.bits += str((b.out[-1] >> MDIO) & 1)
            if len(self.bits) == 65:            # idle
                self.bits = ""
        if self.value is None or self.bits[32:36] != "0110":
            return 1 << MDIO
        # MDIO may retain its previous value for up to 300 ns after MDC rises.
        n = len(self.bits)
        if len(b.out) - self.edge < self.delay:
            n -= 1
        if 47 <= n <= 63:                       # 47 launches TA=0, 48..63 launch data
            assert not b.oe[-1] & (1 << MDIO), "controller and PHY both driving"
            return ((self.value >> (63 - n)) & 1) << MDIO
        return 1 << MDIO                          # pull-up


def exchange(value, delay):
    b = Phy(delay, value).b
    bus = Mdio(b.host, 1, example("mdio"), MDC, MDIO, RATE)
    bus.write(31, 0, 0xA55A)
    assert bus.read(1, 18) == value
    b.run(20)
    return b


@pytest.mark.parametrize("delay", [1, 300 // NS])
@pytest.mark.parametrize("value", [0, 0xFFFF, 0x5AA5])
def test_clause22(value, delay):
    b = exchange(value, delay)
    clock, data = b.line(MDC), b.line(MDIO)
    driven = [bool(v & (1 << MDIO)) for v in b.oe]
    edges = [i for i in range(1, len(clock)) if clock[i] != clock[i - 1]]
    assert len(edges) == 2 * 65 * 2 and clock[0] == clock[-1] == 0
    for a, z in zip(edges, edges[1:]):
        assert (z - a) * NS >= 160                # high and low
    for a, z in zip(edges, edges[2:]):
        assert (z - a) * NS >= 400                # period

    rises = edges[::2]
    for frame in (rises[:65], rises[65:]):
        assert all((z - a) * NS == 1000 for a, z in zip(frame, frame[1:]))
    pre = "1" * 32
    write = pre + "01" + "01" + "11111" + "00000" + "10" + "1010010101011010"
    read = pre + "01" + "10" + "00001" + "10010" + "10" + f"{value:016b}"
    assert "".join(str(data[i]) for i in rises) == write + "1" + read + "1"
    assert [driven[i] for i in rises] == [True] * 64 + [False] + [True] * 46 + [False] * 19
    for i in rises:
        if driven[i]:
            # At least 10 ns of setup and hold on all controller bits.
            margin = (10 + NS - 1) // NS
            for j in range(i - margin, i + margin + 1):
                assert driven[j] and data[j] == data[i]
    assert not driven[-1]


def test_absent_phy_is_distinct_from_all_ones():
    phy = Phy(1, None)
    bus = Mdio(phy.b.host, 0, example("mdio"), MDC, MDIO, RATE)
    with pytest.raises(OSError, match="turnaround"):
        bus.read(0, 31)
    phy.value = 0xFFFF
    assert bus.read(0, 31) == 0xFFFF


@pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")
def test_mdio_sigrok():
    b = exchange(0x5AA5, 300 // NS)
    out = sigrok.decode(sigrok.pack(b.line(MDC), b.line(MDIO)), RATE,
                        "mdio:mdc=0:mdio=1", "mdio=decode:frame-error", channels=2)
    assert out == ["WRITE: A55A PHYAD: 31 REGAD: 00", "READ:  5AA5 PHYAD: 01 REGAD: 18"]
