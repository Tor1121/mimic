"""December 19 pin judges. Source sections are in the second candidate pool.

Each judge sees a capture, not the PIO program, FIFO contents or PC.
For an input operation also compare the word the host actually got.
"""
import pytest

from device_pins import edges, octet
from mimic.drivers import wire_links as link
from mimic.sim import Sim


def driven(b, mask):
    start = b.oe.index(mask)
    assert all(v == mask for v in b.oe[start:])
    return start


def rises(wave):
    return [i for i in edges(wave) if wave[i]]


def number(bits):
    return int("".join(map(str, bits)), 2)


def check_scale(ctrl):
    # TPS61165 §7.5, figures 11–12. One tick per us.
    marks = edges(ctrl)
    assert ctrl[0] == ctrl[-1] == 1 and len(marks) == 36
    result = []
    for base in (0, 18):
        byte = marks[base:base+18]
        assert byte[0] - (marks[base-1] if base else 0) >= 2
        bits = []
        for i in range(0, 16, 2):
            low, high = byte[i+1]-byte[i], byte[i+2]-byte[i+1]
            assert 2 <= min(low, high) <= 180
            assert 2*min(low, high) <= max(low, high) <= 360
            bits.append(int(high > low))
        assert 2 <= byte[-1]-byte[-2] <= 360
        result.append(octet(bits))
    assert result == [0x72, 21]  # RFA and both address bits clear


def test_easyscale():
    b = Sim()
    link.easyscale(b.host, 21)
    b.run(600)
    ctrl = b.line(0)[driven(b, 1):]
    check_scale(ctrl)
    i = edges(ctrl)[1]
    ctrl[i-7:i] = [1]*7  # make high and low comparable
    with pytest.raises(AssertionError):
        check_scale(ctrl)


def check_easyset(sdi):
    # TLC5973 figures 14–17. Learn the bit time from the two training zeros.
    ticks = rises(sdi)
    assert len(ticks) >= 48 and sdi[0] == sdi[-1] == 0
    cycle = ticks[1]-ticks[0]
    assert 0.33 <= cycle/8 <= 10
    bits = []
    while ticks:
        start = ticks.pop(0)
        extra = bool(ticks and ticks[0]-start <= cycle/2)
        if extra:
            assert (ticks.pop(0)-start)/8 >= 0.060
        bits.append(int(extra))
        if ticks:
            assert cycle*0.9 <= ticks[0]-start <= cycle*2
    assert len(sdi)-start >= 8*cycle
    assert len(bits) == 48
    assert [number(bits[i:i+12]) for i in range(0, 48, 12)] == [0x3aa, 29, 1050, 4093]


def test_easyset():
    b = Sim()
    link.easyset(b.host, 29, 1050, 4093)
    b.run(960)
    sdi = b.line(0)[driven(b, 1):]
    check_easyset(sdi)
    i = rises(sdi)[3]  # omit the second edge of the first one
    end = sdi.index(0, i)
    sdi[i:end] = [0]*(end-i)
    with pytest.raises(AssertionError):
        check_easyset(sdi)


def check_hdq(wave):
    marks = edges(wave)
    assert wave[0] == wave[-1] == 1 and len(marks) == 34
    assert marks[1]-marks[0] >= 190 and marks[2]-marks[1] >= 40
    bits = []
    for i in range(2, len(marks), 2):
        assert (marks+[len(wave)])[i+2]-marks[i] >= 190
        low = marks[i+1]-marks[i]
        assert 0.5 <= low <= 50 or 86 <= low <= 145
        bits.append(int(low <= 50))
    assert bits[7] == 1 and number(bits[6::-1]) == 2  # ARL write
    assert octet(bits[:7:-1]) == 0x65


def test_hdq():
    b = Sim()
    b.pads_in = 1
    link.hdq_write(b.host, 2, 0x65)
    b.run(3700)
    wave = b.line(0)
    assert all(oe == 1-level for oe, level in zip(b.oe, wave))
    check_hdq(wave)
    i = edges(wave)[-2]
    wave[i+32:i+96] = [1]*64  # legal one in place of zero
    with pytest.raises(AssertionError):
        check_hdq(wave)


def check_sonar(trigger, echo, measured):
    assert len(edges(trigger)) == len(edges(echo)) == 2
    start, stop = edges(trigger)
    a, z = edges(echo)
    assert trigger[start] and stop-start >= 20
    assert echo[a] and a > stop
    assert (z-a)/2 == measured == 58*10  # HC-SR04, 10 cm


def test_sonar():
    def sensor():
        nonlocal fired
        if b.model.pads_out & 1:
            fired = len(b.out)
        return 2 if fired and 410 <= len(b.out)-fired < 1570 else 0

    fired = None
    b = Sim(pads=sensor)
    measured = link.echo_us(b.host)
    driven(b, 1)
    trigger, echo = b.line(0), b.line(1)
    check_sonar(trigger, echo, measured)
    i = edges(trigger)[0]
    trigger[i:i+6] = [0]*6
    with pytest.raises(AssertionError):
        check_sonar(trigger, echo, measured)


def check_debug(dc, dd, oe, result):
    # SWRU191F figures 3-1 to 3-3. Sample MSB first on DC falling.
    marks = edges(dc)
    assert dc[0] == dc[-1] == 0 and len(marks) == 48
    falls = marks[1::2]
    assert all(dd[t-1] == dd[t] for t in falls)
    assert octet([dd[t] for t in falls[:8]]) >> 3 == 0b01101
    release = oe.index(2)
    assert falls[7] <= release < marks[16]
    assert set(oe[:release]) == {3} and set(oe[release:]) == {2}
    assert (marks[16]-release)*125 >= 83 and dd[marks[16]-1] == 0
    assert number([dd[t] for t in falls[8:]]) == result == 0xa524


def test_debug():
    def peer():
        nonlocal last, count
        clock = b.model.pads_out & 2
        if clock and not last:
            count += 1
        last = clock
        return (0xa524 >> (24-count)) & 1 if 8 < count <= 24 else 0

    last = count = 0
    b = Sim(pads=peer)
    result = link.debug_id(b.host)
    start = b.oe.index(3)
    dc, dd, oe = b.line(1)[start:], b.line(0)[start:], b.oe[start:]
    check_debug(dc, dd, oe, result)
    a, z = rises(dc)[1:3]
    dd[a:z] = [0]*(z-a)
    with pytest.raises(AssertionError):
        check_debug(dc, dd, oe, result)


def check_fifo(clock, data, space):
    loads = rises(clock)
    assert len(loads) == 3 and len(edges(clock)) == 6
    assert [data[t] for t in loads] == [9, 4, 13]
    for t in loads:
        # At 125 ns per tick, one tick covers 8 ns setup and 5 ns hold.
        assert space[t] and data[t-1] == data[t] == data[t+1]
    assert not all(space[loads[0]:loads[1]])


def test_fifo():
    b = Sim()
    link.fifo_load(b.host, [9, 4, 13])
    b.run(25)  # full
    b.pads_in = 32
    b.run(10)
    b.pads_in = 0
    b.run(30)
    b.pads_in = 32
    b.run(60)
    driven(b, 31)
    clock, data, space = b.wave(4), [o & 15 for o in b.out], b.line(5)
    check_fifo(clock, data, space)
    i = rises(clock)[1]
    data[i-1:i+2] = [5]*3
    with pytest.raises(AssertionError):
        check_fifo(clock, data, space)


def check_adc(address, ale, start, eoc, enable, data, sample):
    # ADC0808 at 640 kHz, host clock 8 MHz.
    assert all(len(edges(w)) == 2 for w in (ale, start, eoc, enable))
    a, z = edges(ale)
    s, t = edges(start)
    busy, done = edges(eoc)
    read, release = edges(enable)
    assert ale[a] and start[s] and not eoc[busy] and enable[read]
    assert set(address[a-1:z+2]) == {5}
    assert z-a >= 2 and t-s >= 2 and s-z >= 20
    assert s <= busy <= s+116 and 90*8 <= done-t <= 116*8
    assert done < read and release-read > 2
    assert set(data[read+3:release]) == {sample} == {0x9b}


def test_adc():
    def converter():
        nonlocal trigger, enable
        out = b.model.pads_out
        if out & 16:
            trigger = len(b.out)
        enable = enable+1 if out & 32 else 0
        busy = trigger and 8 <= len(b.out)-trigger <= 800
        return (0 if busy else 64) | (0x9b00 if enable >= 2 else 0)

    trigger = enable = 0
    b = Sim(pads=converter)
    sample = link.convert(b.host, 5)
    driven(b, 63)
    address = [o & 7 for o in b.out]
    signals = (b.wave(3), b.wave(4), b.line(6), b.wave(5), [v >> 8 for v in b.inp], sample)
    check_adc(address, *signals)
    i = rises(signals[0])[0]
    address[i-1:i+6] = [4]*7
    with pytest.raises(AssertionError):
        check_adc(address, *signals)


def check_printer(strobe, busy, healthy, data):
    assert strobe[0] == strobe[-1] == 1 and len(edges(strobe)) == 4
    a, b, c, d = edges(strobe)
    assert any(busy[:a]) and not all(healthy[:a]) and any(busy[b:c])
    for begin, end, byte in ((a, b, 0x4d), (c, d, 0x0a)):
        assert not busy[begin] and healthy[begin]
        assert end-begin >= 4 and set(data[begin-4:end+4]) == {byte}


def test_printer():
    b = Sim()
    b.pads_in = 2
    link.printer(b.host, b"M\n")
    b.run(15)
    b.pads_in = 0  # not busy, but nFault still low
    b.run(21)
    b.pads_in = 6  # busy again before fault clears
    b.run(18)
    b.pads_in = 4
    b.run(13)
    b.pads_in = 6
    b.run(22)
    b.pads_in = 4
    b.run(40)
    i = driven(b, 1)
    strobe, busy, healthy = [b.line(p)[i:] for p in range(3)]
    data = [v >> 8 for v in b.out[i:]]
    check_printer(strobe, busy, healthy, data)
    strobe[edges(strobe)[0]] = 1
    with pytest.raises(AssertionError):
        check_printer(strobe, busy, healthy, data)


def check_link(tip, ring, oe):
    # MAME TI-8x bit phases. Idle, request, both low, ACK only, idle.
    bus = [a+2*b for a, b in zip(tip, ring)]
    changes = edges(bus)
    assert bus[0] == 3 and len(changes) == 32
    bits = []
    for i in range(0, 32, 4):
        a, b, c, d = changes[i:i+4]
        assert bus[a] in (1, 2) and bus[b] == 0 and bus[c] == 3-bus[a] and bus[d] == 3
        assert set(oe[a:c]) == {bus[c]} and not any(oe[c:d+1])
        bits.append(int(bus[a] == 1))  # ring pulled low first
    assert octet(bits[::-1]) == 0x59


def test_ti_link():
    def calculator():
        nonlocal delay, ack
        request = b.model.pads_oe
        if request:
            delay += 1
            if delay >= 5:
                ack = 3-request
        elif ack:
            delay -= 1
            if not delay:
                ack = 0
        return 3 ^ ack

    ack = delay = 0
    b = Sim(pads=calculator)
    link.ti_link(b.host, 0x59)
    b.run(400)
    assert all((v & oe) == 0 for v, oe in zip(b.out, b.oe))
    tip, ring = b.line(0), b.line(1)
    check_link(tip, ring, b.oe)
    a, z = edges(ring)[:2]
    ring[a:z] = [1]*(z-a)
    with pytest.raises(AssertionError):
        check_link(tip, ring, b.oe)


def units(wave, width):
    assert len(wave) % width == 0
    cells = []
    for i in range(0, len(wave), width):
        assert wave[i] in (0, 1, 2) and len(set(wave[i:i+width])) == 1
        cells.append(wave[i])
    return cells


def check_hdb3(wave):
    # G.703 §11. Half-bit (244 ns) return to zero. Decode violations
    # backwards into four zeros and check alternating violation polarity.
    halves = units(wave, 4)
    assert len(halves) == 32 and not any(halves[1::2])
    marks = halves[::2]
    last = violation = 2
    bits = []
    substitutions = []
    for i, mark in enumerate(marks):
        bits.append(int(bool(mark)))
        if not mark:
            continue
        if mark == last:
            assert mark != violation and i >= 3 and marks[i-2:i] == [0, 0]
            assert marks[i-3] in (0, mark)
            substitutions.append(bool(marks[i-3]))
            violation = mark
            bits[-4:] = [0]*4
        last = mark
    assert substitutions == [False, True, False]
    assert number(bits) == 0x8610


def test_hdb3():
    b = Sim()
    link.hdb3(b.host, 0x8610)
    b.run(160)
    driven(b, 3)
    start = b.out.index(1)
    wave = b.out[start:start+128]
    assert not any(b.out[start+128:])
    check_hdb3(wave)
    wave[32:36] = [2]*4  # turn the first V into an ordinary mark
    with pytest.raises(AssertionError):
        check_hdb3(wave)


def check_codirectional(wave):
    cells = units(wave, 8)  # 256 kBaud at 2.048 MHz
    assert len(cells) == 64
    bits = []
    for i in range(0, 64, 4):
        polarity, second, third, gap = cells[i:i+4]
        assert polarity and not gap
        if i:
            assert (polarity == cells[i-4]) == (i % 32 == 28)
        assert (second, third) in ((0, polarity), (polarity, 0))
        bits.append(int(bool(second)))
    assert number(bits) == 0x5da2


def test_codirectional():
    b = Sim()
    link.codirectional(b.host, bytes([0x5d, 0xa2]))
    b.run(550)
    driven(b, 3)
    start = b.out.index(1)
    wave = b.out[start:start+512]
    assert not any(b.out[start+512:])
    check_codirectional(wave)
    wave[224:256] = [3-v if v else 0 for v in wave[224:256]]
    with pytest.raises(AssertionError):
        check_codirectional(wave)


def check_genesis(select, lines):
    assert len(edges(select)) == 2
    hi, lo = edges(select)
    assert select[hi] and not select[lo]
    assert len(set(lines[hi+10:lo])) == len(set(lines[lo+10:])) == 1
    normal, alternate = lines[lo-1] ^ 63, lines[-1] ^ 63
    assert normal & 15 == 8 and alternate & 15 == 12  # Right, then ID lows
    assert normal >> 4 == 2 and alternate >> 4 == 1  # C and A


def test_genesis():
    b = Sim()
    link.genesis(b.host, 8, 5)
    b.run(16)
    b.pads_in = 64
    b.run(22)
    b.pads_in = 0
    b.run(22)
    start = driven(b, 63)
    sel, lines = b.line(6)[start:], b.out[start:]
    check_genesis(sel, lines)
    i = edges(sel)[1]
    lines[i:] = [v ^ 16 for v in lines[i:]]
    with pytest.raises(AssertionError):
        check_genesis(sel, lines)


def check_cobra(lines):
    changes = edges(lines)
    assert len(changes) == 36 and all(b-a <= 45 for a, b in zip(changes, changes[1:]))
    bits = []
    for t in changes:
        changed = lines[t] ^ lines[t-1]
        assert changed in (1, 2)
        bits.append(int(changed == 2))
    assert bits[:6] == [0]*6 and bits[6::6] == [1]*5
    controls = [b for i, b in enumerate(bits) if i > 6 and i % 6]
    assert controls[:5] == [0, 1, 0, 0, 1]  # no extension, up and right
    assert [i for i, v in enumerate(controls[5:]) if v] == [0, 7]  # Start and A


def test_cobra():
    b = Sim()
    link.cobra(b.host, 0x1032)
    b.run(450)
    lines = b.out[driven(b, 3):]
    check_cobra(lines)
    i = edges(lines)[6]
    lines[i:] = [v ^ 3 for v in lines[i:]]  # toggle opposite wire at sync
    with pytest.raises(AssertionError):
        check_cobra(lines)


def check_grip(clock, data):
    falls = [i for i in edges(clock) if not clock[i]]
    assert len(falls) == 24 and all(b-a <= 200 for a, b in zip(falls, falls[1:]))
    assert all(data[i-1] == data[i] == data[i+1] for i in falls)
    bits = [data[i] for i in falls]
    assert bits[17:] == [0, 1, 1, 1, 1, 1, 0]
    assert [bits[i] for i in (4, 9, 14)] == [0]*3
    assert bits[15]-bits[16] == 1 and bits[13]-bits[12] == -1
    assert [i for i, v in enumerate(bits[:12]) if v] == [0, 6]  # Start and A


def test_grip():
    b = Sim()
    link.grip(b.host, 0x9041)
    b.run(400)
    i = driven(b, 3)
    clock, data = b.line(0)[i:], b.line(1)[i:]
    check_grip(clock, data)
    t = edges(clock)[36]
    data[t-3:t+4] = [0]*7
    with pytest.raises(AssertionError):
        check_grip(clock, data)


def check_interact(trigger, clock, lanes):
    ticks = rises(clock)
    assert len(ticks) == 32 and len(edges(clock)) == 64
    assert 0 < ticks[0]-trigger.index(1) <= 600
    assert all(b-a <= 60 for a, b in zip(ticks, ticks[1:]))
    assert all(lanes[t-1] == lanes[t] == lanes[t+1] for t in ticks)
    a, b, c = [number([lanes[t] >> pin & 1 for t in ticks]) for pin in range(3)]
    assert a >> 24 == 12 and b >> 24 == 2 and c >> 16 == 0x6202
    assert (a & 255, b & 255, a >> 8 & 255, b >> 8 & 255) == (37, 93, 117, 221)
    assert a >> 16 & 255 == 0x21 and b >> 16 & 255 == 0


def test_interact():
    b = Sim()
    link.interact(b.host, (37, 93, 117, 221), 0x21)
    b.run(50)
    b.pads_in = 16
    b.run(520)
    i = driven(b, 15)
    trigger, clock = b.line(4)[i:], b.line(3)[i:]
    lanes = [v & 7 for v in b.out[i:]]
    check_interact(trigger, clock, lanes)
    t = rises(clock)[7]
    lanes[t-4:t+5] = [v ^ 4 for v in lanes[t-4:t+5]]
    with pytest.raises(AssertionError):
        check_interact(trigger, clock, lanes)
