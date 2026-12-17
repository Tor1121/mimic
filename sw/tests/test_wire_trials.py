"""Pin judges for the December 17 wire review. No external decoder."""
import pytest

from device_pins import edges, octet
from mimic.drivers import wire_trials as wire
from mimic.sim import Sim
from util import example


def rises(wave):
    return [i for i in edges(wave) if wave[i]]


def integer(bits):
    return int("".join(map(str, bits)), 2)


def pulse_judge(name, wave):
    if name == "DShot":
        starts = rises(wave)
        assert len(starts) == 16 and wave[-1] == 0
        assert all(b-a == 80 for a, b in zip(starts, starts[1:]))  # 300 kbit/s
        widths = [wave.index(0, i)-i for i in starts]
        assert set(widths) == {30, 60}  # 1.25 or 2.5 us
        bits = [int(w == 60) for w in widths]
        assert integer(bits[:11]) == 1046 and bits[11] == 1
        assert all(sum(bits[k::4]) % 2 == 0 for k in range(4))
    else:
        # S-9.1 table 1, S-9.2 speed table. A trailing bit closes the
        # packet end bit and continues the digital signal for >26 us.
        marks = edges(wave)
        assert len(marks) == 86 and wave[marks[0]] == 0
        halves = [b-a for a, b in zip(marks, marks[1:])]
        bits = []
        for a, b in zip(halves[::2], halves[1::2]):
            assert abs(a-b) <= 3
            assert 55 <= min(a,b) <= max(a,b) <= 61 or (min(a,b) >= 95 and a+b <= 12000)
            bits.append(int(a < 95))
        assert halves[-1] >= 26 and bits[:14] == [1]*14
        assert bits[14::9] == [0, 0, 0, 1]
        addr, cmd, xor = [octet(bits[i:i+8]) for i in (15, 24, 33)]
        assert addr == 55 and cmd >> 5 == 3
        assert (cmd & 15)*2 + ((cmd >> 4) & 1) - 3 == 6
        assert addr ^ cmd ^ xor == 0


@pytest.mark.parametrize("name", ["DShot", "NMRA DCC"])
def test_pulses(name):
    b = Sim()
    if name == "DShot":
        wire.dshot(b.host, 1046, True)
        b.run(1600)
        wave = b.line(0)
        bad = wave.copy()
        i = rises(wave)[-1]  # toggle a checksum bit with a legal pulse width
        bad[i+30:i+60] = [1-wave[i+30]] * 30
    else:
        b.pads_in = 1
        wire.dcc(b.host, example("pulse_pair"), 55, 6)
        b.run(9000)
        wave = b.line(0)
        bad = wave.copy()
        i = edges(wave)[1]
        bad[i:i+7] = [0]*7
    assert all(v == 1 for v in b.oe[edges(wave)[0]:])
    pulse_judge(name, wave)
    with pytest.raises(AssertionError):
        pulse_judge(name, bad)


def check_gray(data, clock, latch, blank, gs):
    ticks = rises(clock)
    assert len(ticks) == 192 and len(edges(clock)) == 384
    assert all(blank[t] and not latch[t] and data[t-1] == data[t] for t in ticks)
    words = [integer([data[t] for t in ticks[k:k+12]]) for k in range(0, 192, 12)]
    assert words[::-1] == [i*273 for i in range(16)]
    load, release = edges(latch)
    begin, end = edges(blank)
    assert ticks[-1] < load < release < begin < end and blank[load] and not blank[begin]
    assert len(rises(gs)) == 4096 and len(edges(gs)) == 8192
    assert begin < edges(gs)[0] < edges(gs)[-1] < end
    # Each whole tick is 125 ns, exceeding 16 ns pulse and 30 ns setup minima.
    assert all(b-a >= 1 for a,b in zip(edges(gs), edges(gs)[1:]))


def test_grayscale():
    b = Sim()
    wire.grayscale(b.host, [i*0x111 for i in range(16)])
    b.run(14000)
    start = b.oe.index(31)
    assert set(b.oe[start:]) == {31}
    pins = [b.line(i)[start:] for i in range(5)]
    check_gray(*pins)
    pins[-1][rises(pins[-1])[-1]] = 0
    with pytest.raises(AssertionError):
        check_gray(*pins)


def check_pdm(clk, data, word):
    ticks = edges(clk)
    assert len(ticks) == 64
    samples = []
    for i, (rise, fall) in enumerate(zip(ticks[::2], ticks[1::2])):
        # MP34DT06J L/R high, valid by 105 ns after CLK rises.
        assert 0.45 <= (fall-rise)/16 <= 0.55
        assert rise == ticks[0]+16*i  # 500 ns, 2 MHz
        assert len(set(data[rise+4:fall])) == 1
        samples.append(data[fall-1])
    assert integer(samples) == word == 0xd3a91657


def test_microphone():
    def mic():
        if b.model.pads_out & 1:
            if not high[0]:
                bits.append((0xd3a91657 >> (31-len(bits))) & 1)
            high[0] += 1
            return 2 * bits[-1] if high[0] >= 3 else 0
        high[0] = 0
        return 0

    bits, high = [], [0]
    b = Sim(pads=mic)
    word = wire.microphone(b.host)
    clk, data = b.line(0), b.line(1)
    assert set(b.oe) == {0, 1} and all(b.oe[t] for t in edges(clk))
    check_pdm(clk, data, word)
    clk[rises(clk)[6]] = 0
    with pytest.raises(AssertionError):
        check_pdm(clk, data, word)


def check_chain(load, inhibit, clk, qh, word):
    begin, end = edges(load)
    assert not load[begin] and end-begin >= 2
    assert len(edges(inhibit)) == 2
    enable, disable = edges(inhibit)
    assert not inhibit[enable] and clk[enable] and clk[disable]
    ticks = rises(clk)
    assert len(ticks) == 8 and end < enable < ticks[0] < ticks[-1] < disable
    assert all(b-a >= 2 for a,b in zip(edges(clk), edges(clk)[1:]))
    assert all(load[i] and not inhibit[i] for i in ticks)
    assert octet([qh[i-1] for i in ticks]) == word == 0x9d


def test_parallel():
    def chip():
        nonlocal shift, last
        level = b.model.pads_out
        if not level & 1:
            shift = 0x9d  # H..A
        elif not level & 2 and level & 4 and not last & 4:
            shift <<= 1
        last = level
        return (shift >> 7 & 1) << 3

    shift = last = 0
    b = Sim(pads=chip)
    word = wire.parallel_load(b.host)
    start = b.oe.index(7)
    assert set(b.oe[start:]) == {7}
    pins = [b.line(i)[start:] for i in range(4)]
    check_chain(*pins, word)
    pins[1][rises(pins[2])[4]] = 1
    with pytest.raises(AssertionError):
        check_chain(*pins, word)


def check_ccc(clk, data, oe, ack):
    # Pure bus, S followed by 7E/W, target ACK, RSTDAA + odd parity and P.
    start, stop = [i for i in edges(data) if clk[i-1] and clk[i]]
    ticks = [i for i in rises(clk) if start < i < stop]
    assert len(ticks) == 19 and not data[start] and data[stop]
    assert all(oe[i] & 2 for i in range(start, stop))
    assert all(not (oe[i] & 1 and data[i]) for i in range(start, ticks[8]+1))
    assert octet([data[t] for t in ticks[:8]]) == 0xfc
    assert not (oe[ticks[8]] & 1) and ack[ticks[8]] and not data[ticks[8]]
    assert all(oe[t] == 3 and not ack[t] for t in ticks[9:])
    bits = [data[t] for t in ticks[9:-1]]
    assert octet(bits[:8]) == 6 and sum(bits) % 2 == 1
    # 62.5 ns/tick. Initial OD low/high >=200 ns, push-pull >=32 ns.
    changes = [t for t in edges(clk) if start < t < stop]
    assert all(b-a >= (4 if a < ticks[8] else 1) for a,b in zip(changes,changes[1:]))
    assert all(data[t-1] == data[t] == data[t+1] for t in ticks)


def test_i3c():
    def pads():
        nonlocal falls, last
        clk = (b.model.pads_out | ~b.model.pads_oe) >> 1 & 1
        falls += int(last and not clk)
        last = clk
        ack.append(falls == 9)
        return (clk << 1) | int(not ack[-1] and (b.model.pads_out | ~b.model.pads_oe) & 1)

    falls, last, ack = 0, 1, []
    b = Sim(pads=pads)
    assert wire.broadcast_reset(b.host) == 0
    b.run(220)
    clk, data = b.line(1), b.line(0)
    check_ccc(clk, data, b.oe, ack)
    tick = rises(clk)[-2]
    data[tick-2:tick+8] = [0]*10
    with pytest.raises(AssertionError):
        check_ccc(clk, data, b.oe, ack)


def check_biss(ma, slo):
    clocks = rises(ma)
    assert len(clocks) == 37 and all(b-a == 40 for a,b in zip(clocks, clocks[1:]))
    assert all(ma[t-20:t] == [0]*20 for t in clocks)
    bits = [slo[t+15] for t in clocks]
    assert bits[:10] == [1]+[0]*7+[1, 0]  # ACK from second rising edge
    assert integer(bits[10:28]) == 0x29631 and bits[28:30] == [1, 1]
    remainder = integer(bits[10:36]) ^ 63
    while remainder >= 64:
        remainder ^= 0x43 << (remainder.bit_length()-7)
    assert remainder == 0
    assert not bits[-1] and ma[-1] and slo[-1]
    assert edges(slo)[-1] - clocks[0] >= 1600  # 40 us request cycle


def test_biss():
    b = Sim()
    b.pads_in = 2
    wire.biss_encoder(b.host, 0x29631)
    b.run(40)
    start = len(b.oe)
    b.run(40)
    for _ in range(37):
        b.pads_in = 0
        b.run(20)
        b.pads_in = 2
        b.run(20)
    b.run(200)
    ma, slo = b.line(1)[start:], b.line(0)[start:]
    assert set(b.oe[start:]) == {1}
    check_biss(ma, slo)
    i = rises(ma)[32]
    slo[i+4:i+44] = [1-slo[i+15]]*40
    with pytest.raises(AssertionError):
        check_biss(ma, slo)
