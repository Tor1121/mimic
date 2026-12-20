"""Run the fifth-machine trials' two byte patterns and check the other machines."""
import pytest

from lanes import ParallelTx
from mimic.sim import Sim
from mimic.host import SMConfig
from mimic import regs
from util import example, decode_uart


@pytest.mark.parametrize("spi", [False, True])
@pytest.mark.parametrize("short", [True, False])
def test_five(short, spi):
    if short:
        payloads = [bytes([0x55 ^ (1 << i), 0xF0 + i]) for i in range(5)]
    else:
        payloads = [bytes([0x80 | (1 << i), 0x93 ^ i, 0x14 + i, i]) for i in range(5)]
    sim = Sim(spi=spi)
    port = ParallelTx(sim.host, first=0, count=5, cycles=16)
    start = len(sim.out)
    port.send(payloads, address=None if short else 0)
    sim.run(724)
    assert sim.host.bus.read(regs.CTRL) == 1
    waves = [sim.line(i)[start:] for i in range(5)]
    assert len({wave.index(0) for wave in waves}) == 1
    for data, wave in zip(payloads, waves):
        assert decode_uart(wave, 16) == list(data)
    assert port.done()


def test_three_more_at_their_own_rates():
    sim = Sim()
    host = sim.host
    port = ParallelTx(host, count=5, cycles=53)
    sent = [bytes([pin + 1, pin ^ 255]) for pin in range(8)]
    uart = example("uart_tx")
    other = [(1, 5, 3), (2, 6, 5), (3, 7, 7)]
    for sm, pin, div in other:
        host.load_program(uart, sm)
        cfg = SMConfig.for_program(uart)
        cfg.set_out_shift(True, False, 32).set_clkdiv(div)
        cfg.set_out_pins(pin, 1).set_sideset_pins(pin)
        host.sm_init(sm, cfg)
        host.sm_set_pins(sm, 1 << pin, 1 << pin)
        host.sm_set_pindirs(sm, 1 << pin, 1 << pin)
        for byte in sent[pin]:
            host.put(sm, byte)
    start = len(sim.out)
    host.enable_in_sync(14)
    port.send(sent[:5])
    sim.run(1400)
    assert sim.host.bus.read(regs.CTRL) == 15
    assert all(v == 255 for v in sim.oe[start:])
    starts = []
    for pin, bit in enumerate([53] * 5 + [24, 40, 56]):
        wave = sim.line(pin)[start:]
        assert decode_uart(wave, bit) == list(sent[pin])
        starts.append(wave.index(0))
    assert len(set(starts[:5])) == 1
    assert max(starts) - min(starts) < 48
