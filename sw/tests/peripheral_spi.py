"""Independent controller traffic, chip replies and field judges."""
from dataclasses import replace

from device_pins import Capture, edges, spi_capture, spi_packets
from mimic.drivers import peripheral_frames as dev
from mimic.sim import Sim

# Mode, controller frames. Zero padding clocks data out of the device.
FRAMES = {
    "ADE7758": (1, ["9e 65", "1e 00"]),
    "ADNS-5020": (3, ["8d 01", "0d 00"]),
    "X2444": (0, ["84", "ab 65 93", "ae 00 00"]),
    "RFM12": (0, ["b0 00", "b0 00"]),
}


def target(name):
    mode, frames = FRAMES[name]
    mhz = 48 if name == "ADNS-5020" else 8
    idle, active = mode >> 1, int(name == "X2444")
    wave = []

    def hold(n, cs, clk, bit=0):
        wave.extend([bit | clk << 1 | cs << 2]*n)

    hold(128, 1-active, idle)
    for frame in frames:
        hold(80, active, idle)
        for j, value in enumerate(bytes.fromhex(frame)):
            for k in reversed(range(8)):
                for clock in ([1-idle, idle] if mode else [0, 1]):
                    hold(48, active, clock, (value >> k) & 1)
            if not j:
                hold(5*mhz, active, idle if mode else 1)
        hold(22*mhz, active, idle)
        hold(32*mhz, 1-active, idle)

    stream = iter(())
    rest = wave[0]
    b = Sim(pads=lambda: next(stream, rest))
    slave = dev.SerialRegister(b.host, name, fifo=b"\x43\x9e" if name == "RFM12" else b"")
    start = len(b.out)
    stream = iter(wave)
    while len(b.out)-start < len(wave):
        slave.poll()
    span = slice(start, start+len(wave))
    clk, cs = b.line(1)[span], b.line(2)[span]
    out = 0 if name == "ADNS-5020" else 3
    oe = b.oe[span]
    assert set(oe) == {0, 1 << out}
    bounds = edges(cs)
    for a, z in zip(bounds[::2], bounds[1::2]):
        ticks = [i for i in edges(clk) if a < i < z and clk[i] == (mode != 1)]
        responding = name == "RFM12" or z == bounds[-1]
        assert [bool(oe[t]) for t in ticks] == [False]*8 + [responding]*(len(ticks)-8)
        assert not oe[z+24]
    if name == "ADNS-5020":
        # The controller releases SDIO at the end of the read address.
        release = edges(clk)[47] + 1
        assert not any(oe[:release])
        assert all(oe[t] for t in edges(clk)[48:])
    return Capture(clk, b.line(0)[span], cs, mode, b.line(out)[span]), mhz*1000000


def capture(name):
    if name == "ADF4351":
        p = spi_capture(lambda w: dev.adf4351(w, 237, 21))
        rate = 8000000
    elif name == "AD5626":
        b = Sim()
        dev.ad5626(b.host, 0xb75)
        b.run(200)
        span = slice(b.oe.index(15), None)
        p = Capture(b.line(1)[span], b.line(0)[span], b.line(2)[span], 3, b.line(3)[span])
        rate = 8000000
    else:
        p, rate = target(name)
    signals = [p.clock, p.data, p.select, p.miso]
    stack = p.stack()
    if name == "X2444":
        stack += ":cs_polarity=active-high"
    if name == "AD5626":
        stack = "spi:clk=0:mosi=1:cs=2:cpol=1:cpha=1:wordsize=12"
    if name == "ADNS-5020":
        # The decoder consumes SDIO as MOSI in both directions.
        stack = "spi:clk=0:mosi=1:cs=2:cpol=1:cpha=1"
        signals.pop()
    index = 1 if name in ("ADNS-5020", "AD5626", "ADF4351") else 3
    ticks = edges(p.clock)
    sample = [t for t in ticks if p.clock[t] == (p.mode != 1)][-4 if name == "ADF4351" else -1]
    before = ticks[ticks.index(sample)-1]
    after = next((t for t in ticks if t > sample), edges(p.select)[-1])
    changed = [s.copy() for s in signals]
    for i in range((before+sample)//2, (sample+after)//2):
        changed[index][i] = 1-signals[index][sample]
    return signals, changed, rate, stack


def check(name, signals):
    clk, data, cs, *other = signals
    if name == "AD5626":
        latch, = other
        a,z = edges(cs)
        lo,hi = edges(latch)
        ticks = edges(clk)
        assert len(ticks) == 24 and clk[0] == cs[0] == latch[0] == 1
        assert a < ticks[0] < ticks[-1] < z < lo < hi
        assert all(data[t-1] == data[t] == data[t+1] for t in ticks[1::2])
        assert sum(data[t] << (11-i) for i,t in enumerate(ticks[1::2])) == 2933
        return
    mode = {"ADNS-5020": 3, "ADE7758": 1}.get(name, 0)
    select = [1-x for x in cs] if name == "X2444" else cs
    p = Capture(clk, data, select, mode)
    commands = spi_packets(p, mode)
    if name == "ADF4351":
        word, = commands
        n = int.from_bytes(word, "big")
        assert len(word) == 4 and n & 7 == 0 and n >> 15 == 237 and n >> 3 & 4095 == 21
    elif name == "ADNS-5020":
        write, read = commands
        # Mode 3, wait after write and leave at least 4 us to turn SDIO around.
        ticks = edges(clk)
        assert edges(cs)[1] - ticks[31] >= 20*48 and ticks[48]-ticks[47] >= 4*48
        for falling, rising in zip(ticks[48::2], ticks[49::2]):
            # Valid within 120 ns, then held through the high phase.
            assert len(set(data[falling+5:rising+48])) == 1
        assert write[0] == 0x8d and read[0] == 13 and read[1] == write[1] == 1
    else:
        replies = spi_packets(replace(p, data=other[0]), mode)
        if name == "ADE7758":
            write, read = commands
            assert write[0] == 0x9e and read[0] == 30  # SAGLVL
            assert replies[-1][1] == write[1] == 101
        elif name == "RFM12":
            assert commands == [bytes([176, 0])]*2
            assert [reply[1] for reply in replies] == [67, 158]
        elif name == "X2444":
            enable, write, read = commands
            assert enable == b"\x84" and write[0] & 0x87 == 0x83 and read[0] & 0x86 == 0x86
            assert write[0] >> 3 & 15 == read[0] >> 3 & 15 == 5
            assert replies[-1][1:] == write[1:] == b"\x65\x93"
