"""The chip as an MCS-48 processor fetching from an external program memory,
judged by sigrok's `mcs48` decoder.

What runs: `mcs48.pio` on the reference model (`mimic.sim.Sim`), with the
host driver of `driver.py`. Outside the chip stands a model of what section
3.1.4 of the manual draws: an 8212 latch for the low address bits, strobed
by ALE, and a memory enabled by /PSEN, with the access times the manual
allows a memory (tRD, tAD) and the bus let go within tDR. A wire nobody
drives carries noise drawn from the seed, so that a byte or an address
taken at the wrong moment is a wrong one.

The waveform of the fourteen wires (ALE, /PSEN, BUS, P20..P23), one sample
a clock, goes to sigrok-cli. What the decoder reports (address and
instruction byte of every fetch) is compared with the addresses the test
asked for and the memory's content at them; what the chip handed to the host
is compared with the same.

Run from the `sw` directory:  python3 -m pytest -q ../verif/heldout/runs/mcs48/test_mcs48.py
"""
import os
import random
import shutil
import subprocess
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.normpath(os.path.join(HERE, "..", "..", "..", "..", "sw"))
for p in (SW, os.path.join(SW, "tests"), HERE):
    if p not in sys.path:
        sys.path.insert(0, p)

from mimic.sim import Sim                                   # noqa: E402
import driver                                               # noqa: E402
from driver import ALE, BUS, P2, PSEN, Mcs48Cpu, Mcs48Stream  # noqa: E402

HAVE = shutil.which("sigrok-cli") is not None
pytestmark = pytest.mark.skipif(not HAVE, reason="sigrok-cli is not installed")

CLK_HZ = 40_000_000
SEED = 0x4D435348                                           # "MCSH"

# The manual's limits for a memory, in ns (chapter 6, A.C. characteristics):
# tRD /PSEN to data in, tAD address to data in, tDR data hold (bus float)
# after /PSEN. As clocks of 25 ns.
PARTS = {
    "8049": dict(div=2, t_rd=200 // 25, t_ad=400 // 25, t_dr=100 // 25),    # cycle 1.4 us
    "8048": dict(div=4, t_rd=500 // 25, t_ad=950 // 25, t_dr=200 // 25),    # cycle 2.8 us
}
# Not a part of the manual: the same program at one clock a tick, a cycle of
# 0.7 us, with a memory twice as fast as the 8049 asks for. It is here to
# show where the chip's own limit is, not as an MCS-48 rate.
BEYOND = dict(div=1, t_rd=100 // 25, t_ad=200 // 25, t_dr=50 // 25)


class Memory:
    """An 8212 latch and a program memory on the wires (manual, 3.1.4). The
    latch follows BUS while ALE is high and keeps it when ALE falls; the
    memory's upper four address lines come straight from P20..P23; /PSEN low
    enables its outputs. Its data are good `t_rd` clocks after /PSEN fell
    and `t_ad` after its address last changed, and are noise before; after
    /PSEN rises it drives noise for `t_dr` clocks more and then lets go.
    It sees the chip's pads one clock late."""

    def __init__(self, content, t_rd, t_ad, t_dr, rng):
        self.content, self.t_rd, self.t_ad, self.t_dr, self.rng = content, t_rd, t_ad, t_dr, rng
        self.sim = None
        self.now = 0
        self.latch = 0
        self.addr = None
        self.addr_at = 0
        self.psen = 1
        self.psen_fell = 0
        self.psen_rose = -10 ** 9
        self.clash = 0                   # clocks in which chip and memory both drove BUS
        self.driving = []                # per clock: the memory drives BUS

    def pads(self):
        m = self.sim.model
        out, oe = m.pads_out, m.pads_oe
        self.now += 1
        noise = self.rng.getrandbits(8)
        bus = (out & oe | noise & ~oe) & 0xFF                # BUS as the chip leaves it
        if (out >> ALE) & 1:
            self.latch = bus
        addr = self.latch | ((out >> P2) & 0xF) << 8
        if addr != self.addr:
            self.addr, self.addr_at = addr, self.now
        psen = (out >> PSEN) & 1
        if psen != self.psen:
            self.psen = psen
            if psen:
                self.psen_rose = self.now
            else:
                self.psen_fell = self.now
        drive = not psen or self.now - self.psen_rose < self.t_dr
        self.driving.append(drive)
        if not drive:
            return bus                                       # the chip's level, or a floating bus
        if oe & 0xFF:
            self.clash += 1                                  # two drivers: no telling what is read
            return noise
        good = (not psen and self.now - self.psen_fell >= self.t_rd
                and self.now - self.addr_at >= self.t_ad)
        return self.content[addr] if good else self.rng.getrandbits(8)


def wires(sim, start=0, mem=None):
    """The fourteen wires, one number a clock: bit 0 ALE, bit 1 /PSEN, bits
    2..9 BUS (the chip's level where it drives, else what was given to its
    pads), bits 10..13 P20..P23."""
    out = []
    for o, e, i in list(zip(sim.out, sim.oe, sim.inp))[start:]:
        bus = (o & e | i & ~e) & 0xFF if not (e & 0xFF and mem and mem.driving[len(out) + start]) else i & 0xFF
        out.append(((o >> ALE) & 1) | ((o >> PSEN) & 1) << 1 | bus << 2 | ((o >> P2) & 0xF) << 10)
    return out


CHANNELS = "ale=0:psen=1:" + ":".join("d%d=%d" % (k, 2 + k) for k in range(8)) \
    + ":" + ":".join("a%d=%d" % (8 + k, 10 + k) for k in range(4))


def sigrok(samples, rate=CLK_HZ):
    """sigrok-cli's `mcs48` decoder over `samples`; its output lines."""
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(b"".join(v.to_bytes(2, "little") for v in samples))
        name = f.name
    cmd = ["sigrok-cli", "-I", "binary:numchannels=14:samplerate=%d" % rate, "-i", name,
           "-P", "mcs48:" + CHANNELS]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=300)
    finally:
        os.unlink(name)
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr[-2000:]
    return r.stdout.splitlines()


def bench(part, content, rng, prog=None, port2=0xF, spi=False):
    p = PARTS.get(part) or BEYOND
    mem = Memory(content, p["t_rd"], p["t_ad"], p["t_dr"], rng)
    sim = Sim(pads=mem.pads, spi=spi)
    mem.sim = sim
    cpu = Mcs48Cpu(sim.host, 0, prog, div=p["div"], port2=port2)
    return sim, mem, cpu



def draw(seed):
    """One content from a seed: what the memory holds, what port 2 holds
    between fetches, and where the processor fetches: runs of consecutive
    addresses with jumps between them, one of them across 7FF -> 000 and
    one across FFF -> 800 (the counter leaves bit 11 alone)."""
    rng = random.Random(seed)
    content = [rng.getrandbits(8) for _ in range(4096)]
    port2 = rng.getrandbits(4)
    runs = [(rng.randrange(4096), rng.randint(1, 12)) for _ in range(6)]
    runs.append((0x800 - rng.randint(1, 4), rng.randint(6, 9)))
    runs.append((0x1000 - rng.randint(1, 4), rng.randint(6, 9)))
    runs += [(rng.randrange(4096), 1) for _ in range(4)]         # single fetches: a jump every cycle
    rng.shuffle(runs)
    return content, port2, runs, rng


def addresses(runs):
    out = []
    for addr, n in runs:
        out += [(addr & 0x800) | ((addr + k) & 0x7FF) for k in range(n)]
    return out


def play(part, seed, prog=None, spi=False, timeout=200_000):
    """Run one content. Returns (expected decoder lines, decoder lines,
    expected bytes, bytes the host got, bench, first recorded clock)."""
    content, port2, runs, rng = draw(seed)
    sim, mem, cpu = bench(part, content, rng, prog, port2, spi)
    start = len(sim.out)                     # the decoder gets the bus from here: set-up is over
    sim.run(40)
    got = []
    for addr, n in runs:
        try:
            got += cpu.fetch(addr, n)
        except TimeoutError:                 # a broken program may never answer
            break
        if len(sim.out) > timeout:
            break
    sim.run(200)
    want = addresses(runs)
    lines = sigrok(wires(sim, start, mem))
    expect = ["mcs48-1: %04X:%02X" % (a, content[a]) for a in want]
    return expect, lines, [content[a] for a in want], got, (sim, mem, cpu), start


SEEDS = [SEED, SEED + 1, SEED + 2]


@pytest.mark.parametrize("part", sorted(PARTS))
@pytest.mark.parametrize("seed", SEEDS)
def test_decoder_reads_what_was_fetched(part, seed):
    expect, lines, data, got, (sim, mem, cpu), start = play(part, seed)
    assert len(expect) >= 40
    assert lines == expect                   # sigrok: every address and the byte at it, in order
    assert got == data                       # and the chip took the same bytes
    assert mem.clash == 0                    # chip and memory never drove BUS together
    ale = edges(sim.wave(ALE)[start:], 1)    # ALE in every machine cycle, fetch or not, all the same length
    assert len(ale) > len(expect)
    assert {b - a for a, b in zip(ale, ale[1:])} == {driver.TICKS_PER_CYCLE * PARTS[part]["div"]}


def edges(wave, level):
    """Clock numbers at which `wave` becomes `level`."""
    return [k for k in range(1, len(wave)) if wave[k] == level and wave[k - 1] != level]


@pytest.mark.parametrize("part", sorted(PARTS))
def test_times_are_the_manuals(part):
    """The waveform against the A.C. characteristics of chapter 6, in ns."""
    limits = {"8049": dict(tLL=150, tAL=70, tLA=50, tCC=300, tAFC=-10, tCY=1360),
              "8048": dict(tLL=400, tAL=150, tLA=80, tCC=700, tAFC=0, tCY=2500)}[part]
    content, port2, runs, rng = draw(SEED)
    sim, mem, cpu = bench(part, content, rng, port2=port2)
    start = len(sim.out)
    sim.run(40)
    got = cpu.fetch(0x345, 20)
    sim.run(40 * 28)
    ns = 1e9 / CLK_HZ
    div = PARTS[part]["div"]
    ale = sim.wave(ALE)[start:]
    psen = sim.wave(PSEN)[start:]
    oe = [e & 0xFF for e in sim.oe[start:]]
    p2 = [(o >> P2) & 0xF for o in sim.out[start:]]
    up, down = edges(ale, 1), edges(ale, 0)
    low, high = edges(psen, 0), edges(psen, 1)
    if down[0] < up[0]:
        down.pop(0)
    assert len(low) == len(high) == 20 and len(up) > 30
    assert all(e in (0, 0xFF) for e in oe)
    # ALE: once in every machine cycle, fetch or not, and every cycle the same length
    period = {b - a for a, b in zip(up, up[1:])}
    assert period == {driver.TICKS_PER_CYCLE * div}
    assert period.pop() * ns >= limits["tCY"]
    assert all((d - u) * ns >= limits["tLL"] for u, d in zip(up, down))         # ALE pulse width
    for n, (l, h) in enumerate(zip(low, high)):
        addr = 0x345 + n
        u = max(k for k in up if k < l)
        d = max(k for k in down if k < l)
        assert u < d < l < h < u + driver.TICKS_PER_CYCLE * div
        drive = max(k for k in range(u, d) if not oe[k - 1] and oe[k])
        assert (d - drive) * ns >= limits["tAL"]                     # address set-up to ALE
        assert all(sim.out[start + k] & 0xFF == addr & 0xFF for k in range(drive, d + 1))
        release = min(k for k in range(d, l + 1) if not oe[k])
        assert (release - d) * ns >= limits["tLA"]                   # address hold from ALE
        assert (l - release) * ns >= limits["tAFC"]                  # address float to /PSEN
        assert (h - l) * ns >= limits["tCC"]                         # /PSEN pulse width
        # and what the manual's own memory for this bus, the 8355/8755A, asks of
        # a processor (its A.C. table): address set-up 50 and hold 80 around the
        # latching edge, 100 from that edge to the read strobe, a strobe of 250
        assert (d - drive) * ns >= 50 and (release - d) * ns >= 80
        assert (l - d) * ns >= 100 and (h - l) * ns >= 250
        assert not any(oe[release:u + driver.TICKS_PER_CYCLE * div])  # BUS is the memory's, then nobody's
        # port 2: its own data at the rising edge of ALE (3.1.3), the address
        # from before ALE falls until /PSEN is high again, its data afterwards
        assert p2[u] == port2
        assert all(p2[k] == addr >> 8 for k in range(drive, h + 1))
        assert p2[h + 2 * div] == port2
        # the memory gets its time (and the chip's input synchroniser its two clocks)
        assert (h - l) >= PARTS[part]["t_rd"] + 2 and (h - drive) >= PARTS[part]["t_ad"] + 2
    # cycles without a fetch: ALE alone, BUS not driven, port 2 at its data
    idle = [u for u in up if not any(u < l < u + driver.TICKS_PER_CYCLE * div for l in low)][:-1]
    assert len(idle) >= 10
    for u in idle:
        span = range(u, u + driver.TICKS_PER_CYCLE * div)
        assert not any(oe[k] for k in span) and all(p2[k] == port2 and psen[k] for k in span)
    assert got == content[0x345:0x345 + 20]


def test_past_the_manual():
    """One clock a tick: a machine cycle of 28 clocks, 0.7 us at 40 MHz. No
    part of the manual runs this fast (the 8049's shortest cycle is 1.36
    us); with a memory that answers in 100 ns the program still fetches
    right and the decoder still reads it."""
    expect, lines, data, got, (sim, mem, cpu), start = play("beyond", SEED + 4)
    assert lines == expect and got == data and mem.clash == 0


# Programs made wrong on purpose: {what is wrong: [(instruction, what replaces it), ...]}
WRONG = {
    "address after ALE": [("mov pindirs, !null side 0b01 [1]", ["nop side 0b01 [1]"]),
                          ("jmp x-- hold side 0b00 [1]", ["mov pindirs, !null side 0b00",
                                                          "jmp x-- hold side 0b00"])],
    "counter counts down": [("mov pins, !x side 0b01", ["mov pins, x side 0b01"])],
    "no /PSEN": [("nop side 0b10 [6]", ["nop side 0b00 [6]"])],
    "/PSEN too short for the memory": [("nop side 0b10 [6]", ["nop side 0b10 [1]"])],
    "BUS never released": [("mov pindirs, null side 0b00", ["nop side 0b00"])],
    "port 2 restored before the fetch": [("mov pindirs, null side 0b00", ["mov pindirs, null side 0b00",
                                                                           "mov pins, osr side 0b00"]),
                                         ("mov pins, osr side 0b00 [6]", ["nop side 0b00 [5]"])],
}


def broken(name):
    """mcs48.pio with some instructions replaced, assembled."""
    lines = open(os.path.join(HERE, "mcs48.pio")).read().splitlines()
    for old, new in WRONG[name]:
        hits = [k for k, line in enumerate(lines) if " ".join(line.split(";")[0].split()) == old]
        assert len(hits) == 1, old
        lines[hits[0]:hits[0] + 1] = ["    " + n for n in new]
    return driver.program("\n".join(lines) + "\n")


@pytest.mark.parametrize("name", sorted(WRONG))
def test_a_wrong_program_is_not_accepted(name):
    expect, lines, data, got, bench_, start = play("8049", SEED, prog=broken(name))
    assert lines != expect
    right = sum(1 for a, b in zip(lines, expect) if a == b)
    assert right <= len(expect) // 4, (right, len(expect))           # not nearly right either


def test_slow_host_over_spi():
    """The host behind the chip's SPI port, at the real clock ratio: it is
    slower than the bus, so runs are further apart and a byte may wait in
    the FIFO. The bus waits at rest and nothing is fetched twice or lost."""
    expect, lines, data, got, (sim, mem, cpu), start = play("8049", SEED + 3, spi=True, timeout=10 ** 9)
    assert lines == expect and got == data and mem.clash == 0


# ---------------------------------------------------------------------------
# The second role: the chip answers the fetches (`mcs48_mem`), as far as that
# goes: bytes queued beforehand, handed out in order.

# A processor's bus cycle in clocks of 25 ns, from the manual's limits, each
# taken at the end that is hardest for a memory: the shortest cycle, ALE
# pulse, address set-up and hold and /PSEN pulse; data wanted tRD after
# /PSEN falls; the bus wanted back tDR after it rises.
BUS_CYCLE = {
    "8049": dict(cy=55, ll=6, al=3, la=2, cc=12, rd=8, dr=4, wdt=5),
    "8048": dict(cy=100, ll=16, al=6, la=4, cc=28, rd=20, dr=8, wdt=6),
}


class Processor:
    """An 8039 or 8035 on the wires, one machine cycle after another once
    `go` is set. `plan`: for each cycle an address to fetch from, or None
    for a cycle without a fetch (ALE alone). It notes what it finds on BUS
    from tRD after /PSEN fell until /PSEN rises."""

    def __init__(self, part, plan, port2, rng):
        self.t = BUS_CYCLE[part]
        self.plan, self.port2, self.rng = list(plan), port2, rng
        self.sim = None
        self.go = False
        self.cycle, self.k = 0, 0
        self.wires = []                  # as `wires` above: ALE, /PSEN, BUS, P2
        self.seen = []                   # per fetch: the set of values on BUS while the data must be good
        self.clash = 0                   # clocks in which both drove BUS
        self.kept = 0                    # most clocks the chip went on driving after /PSEN rose

    @property
    def done(self):
        return self.cycle >= len(self.plan)

    def pads(self):
        m = self.sim.model
        chip_out, chip_oe = m.pads_out & 0xFF, m.pads_oe & 0xFF
        t, k = self.t, self.k
        noise = self.rng.getrandbits(8)
        ale, psen, p2, mine = 0, 1, self.port2, None
        if self.go and not self.done:
            addr = self.plan[self.cycle]
            fall = t["ll"] + t["la"]                         # /PSEN falls as the address goes (tAFC = 0)
            ale = int(k < t["ll"])
            if addr is not None:
                if t["ll"] - t["al"] <= k < t["ll"] + t["la"]:
                    mine = addr & 0xFF
                if t["ll"] - t["al"] <= k <= fall + t["cc"]:
                    p2 = addr >> 8
                if fall <= k < fall + t["cc"]:
                    psen = 0
                if k > fall + t["cc"] and chip_oe:
                    self.kept = max(self.kept, k - fall - t["cc"])
        if mine is not None and chip_oe:
            self.clash += 1
            bus = noise
        elif mine is not None:
            bus = mine
        else:
            bus = (chip_out & chip_oe) | (noise & ~chip_oe & 0xFF)
        if psen == 0:
            if k == fall:
                self.seen.append(set())
            if k >= fall + t["rd"]:
                self.seen[-1].add(bus if chip_oe == 0xFF else None)
        self.wires.append(ale | psen << 1 | bus << 2 | p2 << 10)
        if self.go and not self.done:
            self.k += 1
            if self.k == t["cy"]:
                self.k, self.cycle = 0, self.cycle + 1
        return bus | p2 << 8 | ale << ALE | psen << PSEN


def draw_stream(seed):
    """A processor's fetches for the stream: runs of consecutive addresses
    with jumps, and here and there a machine cycle without a fetch; and the
    bytes the host queues for them."""
    rng = random.Random(seed)
    plan = []
    for _ in range(8):
        a = rng.randrange(4096)
        for k in range(rng.randint(1, 8)):
            plan.append((a & 0x800) | ((a + k) & 0x7FF))
            if rng.random() < 0.2:
                plan.append(None)
    fetched = [a for a in plan if a is not None]
    return plan, fetched, [rng.getrandbits(8) for _ in fetched], rng.getrandbits(4), rng


def play_stream(part, seed, prog=None):
    plan, fetched, data, port2, rng = draw_stream(seed)
    cpu = Processor(part, plan, port2, rng)
    sim = Sim(pads=cpu.pads)
    cpu.sim = sim
    mem = Mcs48Stream(sim.host, 0, prog, wdt_log2=BUS_CYCLE[part]["wdt"])
    queue, told = list(data), []
    for _ in range(3):                       # the first bytes are there before the processor starts
        mem.queue(queue.pop(0))
    sim.run(20)
    start = len(cpu.wires)
    cpu.go = True
    while not cpu.done:
        if queue and mem.room():
            mem.queue(queue.pop(0))
        told += mem.addresses()
    sim.run(50)
    told += mem.addresses()
    lines = sigrok(cpu.wires[start:])
    expect = ["mcs48-1: %04X:%02X" % (a, d) for a, d in zip(fetched, data)]
    return expect, lines, fetched, data, told, cpu


@pytest.mark.parametrize("part", sorted(BUS_CYCLE))
@pytest.mark.parametrize("seed", SEEDS)
def test_stream_answers_a_processor(part, seed):
    expect, lines, fetched, data, told, cpu = play_stream(part, seed)
    assert len(expect) >= 20
    assert lines == expect                           # sigrok: the processor's addresses, the chip's bytes
    assert told == fetched                           # the chip latched every address of a fetch, and no other
    assert cpu.seen == [{d} for d in data]           # good from tRD after /PSEN fell until it rose
    assert cpu.clash == 0                            # never on BUS while the processor's address was
    assert cpu.kept <= cpu.t["dr"]                   # and off it within tDR


STREAM_WRONG = {
    "the byte is never put on the latches": [("mov pins, osr", ["nop"])],
    "lets go before the processor has taken the byte": [("wait 0 gpio 13", ["nop"])],
    "answers at ALE, not at /PSEN": [("wait 1 gpio 13", ["nop"]), ("wait 0 gpio 13", ["wait 1 gpio 12"])],
}


@pytest.mark.parametrize("name", sorted(STREAM_WRONG))
def test_a_wrong_stream_program_is_not_accepted(name):
    lines = open(os.path.join(HERE, "mcs48.pio")).read().splitlines()
    for old, new in STREAM_WRONG[name]:
        hits = [k for k, line in enumerate(lines) if " ".join(line.split(";")[0].split()) == old]
        assert len(hits) == 1, old
        lines[hits[0]:hits[0] + 1] = ["    " + n for n in new]
    prog = driver.program("\n".join(lines) + "\n", "mcs48_mem")
    expect, lines, fetched, data, told, cpu = play_stream("8049", SEED, prog)
    assert lines != expect
    assert sum(1 for a, b in zip(lines, expect) if a == b) <= len(expect) // 4
