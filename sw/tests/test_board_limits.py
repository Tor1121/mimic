"""First-day board cases. The original programs are exercised in the first commit."""
import os
from pathlib import Path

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
from mimic.drivers.ethernet import DuplexEthernet, BurstEthernet
from mimic.drivers.heldout_formats import start_display, CaliperTx
from mimic.drivers.i2c import I2C40
from mimic.drivers.logic_analyser import PadAnalyser
from util import Bench, EXAMPLES

READOUTS = assemble((EXAMPLES / "readouts.pio").read_text())
DECODERS = Path(os.environ.get("SIGROKDECODE_DIR", "/usr/share/libsigrokdecode/decoders"))
PINNED = sigrok.HAVE and (DECODERS / "caliper").is_dir()


def network(cls, spi=False):
    line = eth.Line()
    sim = Sim(spi=spi, pads=line.sample, mid=line.sample)
    extra = assemble((EXAMPLES / "ethernet_duplex.pio").read_text())
    dev = cls(sim.host, dict(eth.TX, **extra), dict(eth.RX, **extra), eth.TD, eth.RD)
    dev.listen()
    return sim, line, dev


def test_reception_during_transmission():
    sim, line, dev = network(DuplexEthernet)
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
    sim, line, dev = network(BurstEthernet)
    a, b = eth.packet(64), eth.packet(97)
    sim.run(line.send(a, b))
    assert dev.poll_raw() == (a, True)
    assert dev.poll_raw() == (b, True)


def test_search_address_program_verify_and_withdraw():
    b, line, lamp = dali.a_lamp(address=None)
    lamp.enable_search(lambda: int(b.model.cycle / dali.MS), lambda: 0x12abcd)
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


class Discovery(ow.Master):
    def __init__(self, search, phase=0):
        self.low = False
        self.b = Bench(pads=self.pads)
        progs = assemble((EXAMPLES / "onewire_discovery.pio").read_text())
        self.dev = ow.OneWireDevice(self.b.host, 0, progs, ow.PIN, 1e6, ow.ROM.to_bytes(8, "little"),
                                    search=search, fast_recovery=True)
        self.b.run(30 + phase)


def test_conditional_search():
    m = Discovery(True)
    m.start(0xec)
    assert (m.slot(), m.slot()) == (1, 1)
    m.dev.set_alarm(True)
    m.start(0xec)
    for i in range(64):
        bit = (ow.ROM >> i) & 1
        assert (m.slot(), m.slot()) == (bit, 1 - bit)
        m.slot(bit)
    m.dev.set_alarm(False)
    m.start(0xec)
    assert (m.slot(), m.slot()) == (1, 1)
    m.start(0xf0)
    assert (m.slot(), m.slot()) == (1, 0)
    assert m.dev.commands() == [0xec, 0xec, 0xec, 0xf0]


@pytest.mark.parametrize("phase", [0, 1])
def test_one_microsecond_recovery_on_two_machines(phase):
    m = Discovery(False, phase)
    m.pulse(480, 1060)
    for k in range(8):
        m.pulse(1 if 0x33 >> k & 1 else 60, 61)
    starts = [m.pulse(1, 61) for _ in range(64)]
    assert m.dev.commands() == [0x33]
    assert sum((m.b.inp[s + 15] >> ow.PIN) << k for k, s in enumerate(starts)) == ow.ROM


@pytest.mark.parametrize("remote", [True, False])
@pytest.mark.parametrize("dlc", range(16))
def test_can_wire_dlc(remote, dlc):
    bus = can.Bus(can.can.Node(24))
    table = assemble((EXAMPLES / "can_dlc.pio").read_text())
    rx = can.CanRx(bus.sim.host, 1, None, can.TXD, can.RXD, bitrate=1e6, dlc=table)
    bus.sim.run(240)
    peer = can.can
    data = b'' if remote else (b'\xff\x00' * 4)[:dlc]
    ident = [0, 0x7ff, 0x123][dlc % 3]
    bits = peer.fields(ident, data, remote)
    bits[15:19] = peer.msb_first(dlc, 4)
    bus.node.send_levels(peer.stuff(bits + peer.msb_first(peer.crc15(bits), 15)) + [1] * 10)
    bus.node.send(0x555, b'next')
    got = can.hear(bus, rx, 24 * 300)
    assert bus.node.acked == [True, True]
    assert got == [(ident, data, remote, dlc), (0x555, b'next', False, 4)]


class Controller40(timing.Controller):
    def __init__(self, standard, scl, sda):
        self.clock, self.data = timing.Wire(scl), timing.Wire(sda)
        self.slave = i2c.I2CSlave(i2c.ADDR)
        self.scl, self.sda = [], []
        Bench.__init__(self, pads=self.pads)
        progs = assemble((EXAMPLES / "i2c_48.pio").read_text())
        self.master = I2C40(self.host, 0, progs, i2c.SDA, standard_mode=standard)


@pytest.mark.parametrize("standard", [True, False])
@pytest.mark.parametrize("clock,data", [(False, False), (True, True), (True, False), (False, True)])
def test_i2c_40mhz(standard, clock, data):
    maximum = 1000 if standard else 300
    b = Controller40(standard, maximum * clock, maximum * data)
    scl, sda = i2c._three_transfers(b)
    times = i2c.bus_times(scl, sda, 25)
    limits = i2c.STANDARD_MODE if standard else timing.FAST
    assert times.keys() == limits.keys()
    assert all(times[k] >= t for k, t in limits.items()), times
    assert not any(o & e & 12 for o, e in zip(b.out, b.oe))
    falls = [i for i in range(1, len(scl)) if scl[i - 1] and not scl[i]]
    spans = [j - i for i, j in zip(falls, falls[1:])]
    period = 400 if standard else 100
    assert min(spans) == period and spans.count(period) == 108
    changes = [j - i for i in falls for j in range(i, scl.index(1, i)) if sda[j] != sda[j - 1]]
    assert max(changes) * 25 <= (3450 if standard else 900)


def test_learned_device_registers_wrap_and_change():
    a = clone.ADDR
    script = [('w', a, b'\xff\x44\x55'), ('w', a, b'\xff', True), ('r', a, 3), ('r', a, 1)]
    b = clone.Bus()
    dev = clone.I2CClone(b.host, clone.TARGET, clone.CLONE["i2c_answer_wait"], clone.SDA, a,
                         {bytes([0]): b"old"}, registers=True)
    ctl = b.go(script, 100)
    for _ in range(500):
        dev.service()
        if ctl.done:
            break
    assert ctl.done
    result = ctl.results
    assert result == [3, 1, b'\x44\x55l', b'd']
    assert clone.transfers(b.events())[2].data == [(68, True), (85, True), (108, False)]


def test_masked_trigger_and_sparse_pad_order():
    b = Bench()
    pins = [11, 0, 4]
    b._pads = lambda: 1 << 9
    la = PadAnalyser(b.host, pins)
    la.arm({9: 1, 7: 1})
    b.run(200)
    assert not la.triggered()
    first = b.model.cycle
    b._pads = lambda: (logic.pattern(b.model.cycle) & ~0x280) | 0x280
    got = logic.capture(la, b)
    assert got == [sum((logic.pattern(first + i + 2) >> p & 1) << k for k, p in enumerate(pins))
                   for i in range(la.samples)]


@pytest.mark.parametrize('anode', [False, True])
def test_display_nine(anode):
    program = READOUTS['seven_segment']
    sim = Sim()
    sim.pads_in = 15 << 11
    start_display(sim.host, 0, program, common_anode=anode)
    sim.run(20)
    first = len(sim.out)
    for code in [*range(10), 25, 15]:
        sim.pads_in = code << 11
        sim.run(18)
    samples = [x & 255 for x in sim.out[first:]]
    off = 255 if anode else 0
    assert [v ^ off for i, v in enumerate(samples) if i == 0 or v != samples[i-1]] == [
        0, 63, 6, 91, 79, 102, 109, 125, 7, 127, 111, 239, 0]
    if PINNED:
        polarity = "common-anode" if anode else "common-cathode"
        decoder = "seven_segment:a=0:b=1:c=2:d=3:e=4:f=5:g=6:dp=7:polarity=" + polarity
        assert sigrok.decode(samples, 40_000_000, decoder, channels=8)[-11:] == list("0123456789") + ["9."]


def test_caliper_sign_and_units():
    sim = Sim()
    tx = CaliperTx(sim.host, 0, READOUTS["caliper_word"], 1, 0)
    tx.send(20480)
    tx.send(-20480)
    sim.run(26000)
    wave = sigrok.pack(sim.line(0), sim.line(1))
    rises = [a >> 1 for a, b in zip(wave, wave[1:]) if not a & 1 and b & 1]
    assert len(rises) == 48
    words = [sum(bit << i for i, bit in enumerate(rises[n:n + 24])) for n in (0, 24)]
    assert words == [2540, 2540 | (1 << 20)]
    if PINNED:
        assert sigrok.decode(wave, 40_000_000, "caliper:clk=0:data=1", channels=2) == ["25.4mm", "-25.4mm"]


def test_can_request_sent_and_bad_crc_rejected():
    table = dict(can.PROGS, **assemble((EXAMPLES / "can_dlc.pio").read_text()))
    bus = can.Bus(can.can.Node(24))
    node = can.CanNode(bus.sim.host, table, can.TXD, can.RXD, bitrate=1e6, full_dlc=True)
    bus.sim.run(400)
    node.send(0x123, rtr=True, dlc=8)
    assert can.run(bus, node, 24 * 130) == []
    assert node.tx.acked == [True] and node.rx.own == 1
    assert bus.node.heard == [(0x123, b"", True)]
    bus.node.send_levels(can.can.frame_bad_crc(0x456, bytes(8)))
    bus.node.send(1, b"ok")
    assert can.run(bus, node, 24 * 300) == [(1, b"ok", False, 2)]
    assert bus.node.acked == [False, True] and node.rx.bad == 1
    with pytest.raises(ValueError):
        node.send(1, b"x", dlc=9)


@pytest.mark.parametrize("offset", [0, 96, 768, 2100, 3200])
def test_full_duplex_start_offsets_and_crc(offset):
    sim, line, dev = network(DuplexEthernet)
    tx, raw = eth.packet(104), eth.packet(95)
    if offset == 96:
        raw = raw[:-1] + bytes([raw[-1] ^ 1])
    mark = len(sim.out)
    # Delay the incoming preamble by offset * 25 ns. Offset zero
    # starts during queue loading. The last case starts close to EOP.
    duration = line.send(raw)
    line.t -= offset * 25
    dev.send(tx[:-4])
    while not dev.sent():
        pass
    sim.run(duration + offset)
    [(at, burst)] = eth.bursts(eth.pair(sim, mark))
    assert at < 256
    assert eth.frame_in(burst) == b'\x55' * 7 + b'\xd5' + tx
    assert dev.poll_raw() == (raw, offset != 96)
    with pytest.raises(ValueError):
        dev.send(bytes(101))


def test_spi_send_does_not_cancel_receive():
    sim, line, dev = network(DuplexEthernet, spi=True)
    raw = eth.packet(701)
    mark = len(sim.out)
    duration = line.send(raw)
    tx = dev.send(b"reply")
    sim.run(duration)
    [(at, burst)] = eth.bursts(eth.pair(sim, mark))
    assert 0 < at < duration - len(burst)
    assert eth.frame_in(burst) == b'\x55' * 7 + b'\xd5' + eth.frame(tx)
    assert dev.poll_raw() == (raw, True)


def test_burst_bad_crc_cut_and_overflow():
    sim, line, dev = network(BurstEthernet)
    a = eth.frame(bytes([255]) * 60)
    b = eth.packet(67)
    bad = a[:-1] + bytes([a[-1] ^ 1])
    sim.run(line.send(bad, b))
    assert dev.poll_raw() == (bad, False)
    assert dev.poll_raw() == (b, True)
    sim.run(line.send(b, cut=65 * 8 + 3))
    assert dev.poll_raw() == (b[:65], False)
    sim.run(line.send(eth.packet(900)))
    with pytest.raises(OverflowError):
        dev.poll_raw()
    dev.stop_listening()
    dev.listen()
    sim.run(line.send(a))
    assert dev.poll_raw() == (a, True)


def test_capture_releases_match_and_checks_ownership():
    b = Bench()
    la = PadAnalyser(b.host, [15, 0])
    b.host.pin_match({1: 1})
    with pytest.raises(RuntimeError):
        la.arm({1: 0})
    assert b.bus.read(logic.R.PIN_MATCH) == 0x20002
    b.host.pin_match()
    la.arm({1: 0, 0: 1})
    la.stop()
    assert not b.bus.read(logic.R.PIN_MATCH)
    with pytest.raises(ValueError):
        PadAnalyser(b.host, [7, 7])


def test_dali_controller_finds_unaddressed_lamp():
    b = Bench()

    def pads():
        return 10 if not b.out or b.out[-1] & 5 == 5 else 0

    b._pads = pads
    lamp = dali.DaliLamp(b.host, dali.PROGS, 3, 2, dali.DIV, address=None, rx_sm=2, tx_sm=3)
    lamp.enable_search(lambda: int(b.model.cycle / dali.MS), lambda: 0xa01f25)
    controller = dali.DaliController(b.host, dali.PROGS, 1, 0, dali.DIV)
    b.run(400)

    def wait():
        b.run(48)
        lamp.poll()

    def delay(ms):
        end = b.model.cycle + ms * dali.MS
        while b.model.cycle < end:
            wait()

    assert controller.commission_one(56, delay, wait) == 0xa01f25
    assert controller.query(56, dali.QUERY_GEAR_PRESENT, wait) == 255
    assert controller.garbled == 0
    assert controller.commission_one(7, delay, wait) is None
    assert lamp.address == 56


def test_minimum_gap_burst_capacity():
    # 15 frames cost 15 * (64 + 4) = 1020 words. No host accesses
    # between the first preamble and the last FCS.
    sim, line, dev = network(BurstEthernet)
    frames = [eth.frame(bytes([k]) * 60) for k in range(15)]
    start = line.t + 503.7
    events = []
    for raw in frames:
        events.extend(eth.edges(raw, start=start))
        start += (64 + len(raw) * 8 + 96) * 100
    line.events = iter(events)
    line.next = next(line.events)
    sim.run(int((start - line.t) / 25))
    assert sim.host.stream_left(rx=True) == (3, True)
    assert [dev.poll_raw() for _ in frames] == [(raw, True) for raw in frames]
    assert dev.poll_raw() is None


def test_conditional_search_loses_selection_and_recovers():
    m = Discovery(True)
    m.dev.set_alarm(True)
    m.start(0xec)
    assert (m.slot(), m.slot()) == (1, 0)
    m.slot(0)  # choose a different device
    assert (m.slot(), m.slot()) == (1, 1)
    m.start(0x33)
    assert sum(m.slot() << k for k in range(64)) == ow.ROM


def test_caliper_third_round_positions_in_inches():
    # The same signed input counts as the three archived pairs. Each
    # alternate word represents the nearest half-thousandth of an inch.
    counts = [-86354, -82426, -44928, 77255, 12226, 20883]
    sim = Sim()
    tx = CaliperTx(sim.host, 0, READOUTS["caliper_word"], 1, 0)
    for n in counts:
        tx.send(n, inches=True)
    sim.run(70000)
    wave = sigrok.pack(sim.line(0), sim.line(1))
    rises = [a >> 1 for a, b in zip(wave, wave[1:]) if not a & 1 and b & 1]
    assert len(rises) == 24 * len(counts)
    for j, n in enumerate(counts):
        word = sum(v << i for i, v in enumerate(rises[j * 24:j * 24 + 24]))
        assert word >> 16 == (0x90 if n < 0 else 0x80)
        assert abs((word & 65535) / 2000 - abs(n) / 20480) <= 0.00025
    if PINNED:
        values = sigrok.decode(wave, 40_000_000, "caliper:clk=0:data=1", channels=2)
        assert len(values) == len(counts)
        for n, value in zip(counts, values):
            assert value.endswith("in") and abs(float(value[:-2]) - n / 20480) <= 0.00025
    with pytest.raises(ValueError):
        tx.send(20480 * 33, inches=True)
