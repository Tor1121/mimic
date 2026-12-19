"""SPI controller stimuli and independent checks from pin transitions."""
from mimic.drivers.reserve_spi import Peripheral, update_dac
from mimic.sim import Sim
from reserve_i2c_pins import edges

# CPOL/CPHA, frames issued by the outside controller.
CASES = {
    "MFRC522": (0, ["16 27", "96 00"]),
    "LIS3DH": (3, ["20 57", "a0 00"]),
    "LSM6DSL": (3, ["10 48", "90 00"]),
    "ADS1299": (1, ["45 00 50", "25 00 00"]),
    "ADS7846": (0, ["d0 00 00"]),
    "AD7908": (2, ["8f 30", "83 30"]),
    "LTC2422 diagnostic": (0, ["00 00 00"]),
    "DAC8562": (1, []),
}


def capture(name):
    mode, frames = CASES[name]
    idle, phase = mode >> 1, mode & 1
    if not frames:
        b = Sim()
        update_dac(b.host, 1, 0xa37e)
        b.run(400)
        start = b.oe.index(7)
        assert set(b.oe[start:]) == {7}
        pins = [b.line(i)[start:] for i in (1, 0, 2)]
    else:
        wave = []
        def hold(clk, cs, bit, duration=72):
            wave.extend([clk*2 + cs*4 + bit]*duration)
        hold(idle, 1, 0)
        for frame in frames:
            hold(idle, 0, 0)
            for byte in bytes.fromhex(frame):
                for i in reversed(range(8)):
                    bit = byte >> i & 1
                    hold(idle ^ phase, 0, bit)
                    hold(idle ^ phase ^ 1, 0, bit)
            hold(idle, 0, bit, 120)
            hold(idle, 1, 0, 240)
        stream = iter(())
        b = Sim(pads=lambda: next(stream, wave[0]))
        device = Peripheral(b.host, name)
        start = len(b.out)
        stream = iter(wave)
        while len(b.out)-start < len(wave):
            device.poll()
        if len(frames) == 2 and name != "AD7908":
            reg = {"ADS1299": 5, "LIS3DH": 32, "LSM6DSL": 16, "MFRC522": 11}[name]
            assert b.host.store_read(reg, 1) == [bytes.fromhex(frames[0])[-1]]
        span = slice(start, start+len(wave))
        pins = [b.line(i)[span] for i in (1, 0, 2, 3)]
        oe = b.oe[span]
        assert set(oe) == {0, 8} and not oe[-1]
        for i, t in enumerate(edges(pins[2])):
            if i % 2:
                assert not oe[t+9]
        for i, t in enumerate(edges(pins[0])[::2]):
            drive = name in ("ADS7846", "AD7908", "LTC2422 diagnostic") or i >= 16*len(bytes.fromhex(frames[0]))-8
            # Phase 1 launches on this edge, samples half a clock later.
            assert bool(oe[t+phase*72]) == drive
    pos = edges(pins[0])[phase::2]
    t = pos[{"ADS7846": -4, "AD7908": -5}.get(name, -1)]
    wire = 3 if frames else 1
    bad = [line.copy() for line in pins]
    width = 32 if frames else 2
    bad[wire][t-width:t+width] = [1-pins[wire][t]]*(2*width)
    stack = f"spi:clk=0:mosi=1:cs=2:cpol={idle}:cpha={phase}"
    if frames:
        stack += ":miso=3"
    return pins, bad, 48_000_000, stack


def check(name, pins):
    clk, mosi, cs, *other = pins
    idle = int(name in ("LIS3DH", "LSM6DSL", "AD7908"))
    phase = int(name in ("LIS3DH", "LSM6DSL", "ADS1299", "DAC8562"))
    assert cs[0] == cs[-1] == 1 and clk[0] == clk[-1] == idle
    select = edges(cs)
    assert all(not cs[t] for t in edges(clk))
    commands, answers = [], []
    for a, z in zip(select[::2], select[1::2]):
        clocks = [t for t in edges(clk) if a < t < z]
        assert len(clocks) == (48 if name in ("ADS1299", "ADS7846", "DAC8562", "LTC2422 diagnostic") else 32)
        if name == "DAC8562":
            assert clocks[1]-a >= 1 and z-clocks[-1] >= 1
        else:
            assert all(y-x == 72 for x, y in zip(clocks, clocks[1:]))
            if name == "ADS1299":
                assert z-clocks[-1] >= 94  # four periods at 2.048 MHz
        for values, line in ((commands, mosi), (answers, other[0] if other else None)):
            if line is not None:
                ticks = clocks[phase::2]
                assert all(line[t-1] == line[t] == line[t+1] for t in ticks)
                values.append(int("".join(str(line[t]) for t in ticks), 2))
    if name == "DAC8562":
        word, = commands
        assert word >> 19 == 3 and word >> 16 & 7 == 1 and word & 65535 == 41854
    elif name == "AD7908":
        assert all(cmd & 0xe3f0 == 0x8330 for cmd in commands)
        assert commands[0] >> 10 & 7 == answers[1] >> 12 == 3
        assert answers[0] == 50 << 4 and answers[1] & 4095 == 195 << 4
    elif name == "LTC2422 diagnostic":
        # Diagnostic only. Check the related part's channel-zero format.
        assert commands == [0] and answers == [(2 << 20) + 617640]
    elif name == "ADS7846":
        assert commands == [208 << 16]  # X, 12-bit differential, power down
        assert answers == [2643 << 3]  # null, sample, three zeros
    else:
        write, read = commands
        if name == "ADS1299":
            assert write >> 8 == 0x4500 and read == 0x250000  # CH1SET, count minus one
            assert write & 255 == 5 << 4
        elif name == "MFRC522":
            assert write >> 8 == 11 << 1 and read == 0x9600 and write & 255 == 39
        elif name == "LIS3DH":
            assert write >> 8 == 32 and read == 0xa000 and write & 255 == 5 << 4 | 7
        elif name == "LSM6DSL":
            assert write >> 8 == 16 and read == 0x9000 and write & 255 == 4 << 4 | 2 << 2
        assert answers[-1] & 255 == write & 255
