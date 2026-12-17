"""First-day board cases. The original programs are exercised in the first commit."""
from pathlib import Path
import importlib.util

import pytest

import sigrok
import test_can as can
import test_dali_rx as dali
import test_ethernet_store_rx as eth
import test_i2c as i2c
import test_i2c_clone as clone
import test_lift_limits as timing
import test_logic_analyser as logic
import test_onewire_search as ow
from mimic.asm import assemble
from mimic.sim import Sim
from util import Bench, EXAMPLES

RUNS = Path(__file__).resolve().parents[2] / "verif/heldout/runs3"


def test_reception_during_transmission():
    sim, line, dev = eth.bench(spi=False)
    tx, rx = eth.packet(80), eth.packet(91)
    mark = len(sim.out)
    length = line.send(rx)
    dev.send(tx[:-4])
    sim.run(length + 300)
    [(at, burst)] = eth.bursts(eth.pair(sim, mark))
    assert at < 256
    assert eth.frame_in(burst) == b'\x55' * 7 + b'\xd5' + tx
    assert dev.poll_raw() == (rx, True)


def test_two_frames_before_host_service():
    sim, line, dev = eth.bench(spi=False)
    a, b = eth.packet(64), eth.packet(97)
    sim.run(line.send(a, b))
    assert dev.poll_raw() == (a, True)
    assert dev.poll_raw() == (b, True)


def test_search_address_program_verify_and_withdraw():
    b, line, lamp = dali.a_lamp(address=None)
    # INITIALISE twice, RANDOMISE twice, then search at 0x12abcd.
    for addr, data in [(0xa5, 0xff)] * 2 + [(0xa7, 0)] * 2:
        dali.command(line, addr, data, rest=12)
    line.quiet(100 * int(dali.MS + 1), bit=1)
    for addr, data in [(0xb1, 0x12), (0xb3, 0xab), (0xb5, 0xcc), (0xa9, 0),
                       (0xb5, 0xcd), (0xa9, 0), (0xb7, 15), (0xb9, 15),
                       (0xbb, 0), (0xab, 0), (0xa9, 0), (0xa1, 0), (15, 0x91)]:
        dali.command(line, addr, data, rest=25)
    dali.serve(b, line, lamp, step=48)
    replies = dali.answers(b, 100)
    assert [int(''.join(map(str, bits)), 2) for _, bits in replies] == [255, 255, 15, 255]
    assert lamp.address == 7


def test_conditional_search():
    m = ow.Master()
    m.start(0xec)
    for i in range(64):
        bit = (ow.ROM >> i) & 1
        assert (m.slot(), m.slot()) == (bit, 1 - bit)
        m.slot(bit)


@pytest.mark.parametrize("phase", [0, 1])
def test_one_microsecond_recovery_on_two_machines(phase):
    m = ow.Master.__new__(ow.Master)
    m.low = False
    m.b = Bench(pads=m.pads)
    progs = assemble((EXAMPLES / "onewire_device.pio").read_text())
    m.dev = ow.OneWireDevice(m.b.host, 0, progs, ow.PIN, 1e6, ow.ROM.to_bytes(8, "little"))
    m.b.run(30 + phase)
    m.pulse(480, 1060)
    for k in range(8):
        m.pulse(1 if 0x33 >> k & 1 else 60, 61)
    starts = [m.pulse(1, 61) for _ in range(64)]
    assert m.dev.commands() == [0x33]
    assert sum((m.b.inp[s + 15] >> ow.PIN) << k for k, s in enumerate(starts)) == ow.ROM


@pytest.mark.parametrize('remote,dlc', [(True, 7), (False, 15)])
def test_can_wire_dlc(remote, dlc):
    bus, rx = can.receiver()
    peer = can.can
    data = b'' if remote else b'\xff\x00' * 4
    bits = peer.fields(0x123, data, remote)
    bits[15:19] = peer.msb_first(dlc, 4)
    bus.node.send_levels(peer.stuff(bits + peer.msb_first(peer.crc15(bits), 15)) + [1] * 10)
    bus.node.send(0x555, b'next')
    got = can.hear(bus, rx, 24 * 300)
    assert bus.node.acked == [True, True]
    assert got == [(0x123, data, remote, dlc), (0x555, b'next', False, 4)]


@pytest.mark.parametrize('standard', [True, False])
def test_i2c_40mhz(standard):
    b = i2c.I2CBench(clkdiv=12.5 if standard else 3.125, standard_mode=standard)
    scl, sda = i2c._three_transfers(b)
    times = i2c.bus_times(scl, sda, 25)
    limits = i2c.STANDARD_MODE if standard else timing.FAST
    assert all(times[k] >= t for k, t in limits.items()), times
    falls = [i for i in range(1, len(scl)) if scl[i - 1] and not scl[i]]
    spans = [j - i for i, j in zip(falls, falls[1:])]
    assert spans.count(400 if standard else 100) == 108


def test_learned_device_registers_wrap_and_change():
    a = clone.ADDR
    script = [('w', a, b'\xff\x44\x55'), ('w', a, b'\xff', True), ('r', a, 3), ('r', a, 1)]
    b, dev, result = clone.clone({b'\x00': b'old'}, script=script, half=100)
    assert result == [3, 1, b'\x44\x55l', b'd']
    assert clone.transfers(b.events())[2].data == [(68, True), (85, True), (108, False)]


def test_masked_trigger_and_sparse_pad_order():
    b = Bench()
    pins = [11, 0, 4]
    b._pads = lambda: 1 << 9
    la = logic.LogicAnalyser(b.host, 0, 12)
    la.arm("high", 9)
    b.run(200)
    assert not la.triggered()
    first = b.model.cycle
    b._pads = lambda: (logic.pattern(b.model.cycle) & ~0x280) | 0x280
    got = logic.capture(la, b)
    assert got == [sum((logic.pattern(first + i + 2) >> p & 1) << k for k, p in enumerate(pins))
                   for i in range(la.samples)]


def archived(name):
    path = RUNS / name
    spec = importlib.util.spec_from_file_location(name, path / "driver.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, assemble((path / (name + ".pio")).read_text())[name]


@pytest.mark.parametrize('anode', [False, True])
def test_display_nine(anode):
    driver, program = archived('seven_segment')
    sim = Sim()
    sim.pads_in = 15 << 11
    driver.start(sim.host, 0, program, common_anode=anode)
    sim.run(20)
    first = len(sim.out)
    for code in [*range(10), 25, 15]:
        sim.pads_in = code << 11
        sim.run(18)
    samples = [x & 255 for x in sim.out[first:]]
    assert (0x6f ^ (255 if anode else 0)) in samples


def test_caliper_sign_and_units():
    driver, program = archived('caliper')
    sim = Sim()
    driver.Caliper(sim.host, 0, program, 1, 0, 20480, -20480, fast=True)
    sim.run(33000)
    wave = sigrok.pack(sim.line(0), sim.line(1))
    falls = [a >> 1 for a, b in zip(wave, wave[1:]) if a & 1 and not b & 1]
    words = [sum(bit << i for i, bit in enumerate(falls[n:n+24])) for n in (0, 24)]
    # Alternate caliper format carries a magnitude in 0.01 mm, sign in bit 20.
    assert words == [2540, 2540 | (1 << 20)]
