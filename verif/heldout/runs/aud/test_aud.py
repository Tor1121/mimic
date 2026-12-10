"""AUD branch trace (Renesas SH7058 hardware manual Rev. 3.00, section 20.3)
from the programs in aud.pio, read by sigrok's `aud` decoder.

Run from the repository's `sw` directory:

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs/aud/test_aud.py

Every test that sends reads the pads twice: with sigrok's decoder (the
judge: does it report the addresses that were sent?) and with `frames`
below, a strict reading of section 20.3 written here (is the wire what the
manual says: the right header for the comparison with the address before,
the number of units the header promises, 0011 between, AUDCK never
stopping?). The second is there because the judge alone would also accept
a sender that never shortens an address."""
import pathlib
import random
import sys

import pytest

HERE = pathlib.Path(__file__).resolve().parent
SW = HERE.parents[3] / "sw"
sys.path[:0] = [str(SW), str(SW / "tests"), str(HERE)]

import sigrok                                   # noqa: E402
from mimic.asm import assemble                  # noqa: E402
from mimic.sim import Sim                       # noqa: E402
from sigrok import decode, pack                 # noqa: E402

import driver                                   # noqa: E402
from driver import AudRx, AudTrace, AudTx, bits_to_send     # noqa: E402

pytestmark = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

CLK = 40_000_000
DATA, CK, SYNC = 8, 12, 13                      # AUDATA0..3 on pads 8..11
JUDGE = "aud:audck=0:naudsync=1:audata3=2:audata2=3:audata1=4:audata0=5"
SOURCE = (HERE / "aud.pio").read_text()


# ---- what is sent -------------------------------------------------------------
def contents(seed, n=40):
    """Destination addresses as a program's branches give them: mostly near
    the one before (the same 16, 256 or 64K bytes), sometimes far away,
    sometimes the very same again. All four sizes occur in every draw."""
    rng = random.Random(seed)
    out, a = [], 0
    for _ in range(n):
        kind = rng.choice(["4", "4", "8", "8", "16", "16", "32", "32", "same", "edge"])
        if kind == "same":
            pass
        elif kind == "edge":
            a = rng.choice([0, 0xFFFFFFFF, 0x80000000, 0x0000FFFF, 0xFFFF0000, 0x33333333, 0x00000003])
        elif kind == "32":
            a = rng.getrandbits(32)
        else:
            bits = int(kind)
            a = (a >> bits << bits) | rng.getrandbits(bits)
        out.append(a)
    sizes = {bits for bits, _ in on_the_wire(out)}
    assert sizes == {4, 8, 16, 32}
    return out


def on_the_wire(addresses):
    """Section 20.3.2 for a list of branches: (address bits sent, their value)."""
    out, before = [], 0
    for a in addresses:
        bits = bits_to_send(before, a)
        out.append((bits, a & ((1 << bits) - 1)))
        before = a
    return out


# ---- the bench ----------------------------------------------------------------
def send(addresses, how=AudTrace, audck_hz=20e6, seed=0, spi=False, **kw):
    """The chip with the sender on it; branches arrive at random moments.
    Returns the bench."""
    rng = random.Random(seed)
    sim = Sim(spi=spi)
    aud = how(sim.host, data=DATA, ck=CK, clk_hz=CLK, audck_hz=audck_hz, **kw)
    cycle = round(CLK / audck_hz)
    sim.run(4 * cycle)
    for a in addresses:
        aud.branch(a)
        sim.run(rng.choice([0, 0, 1, 2, 3, 5, 12 * cycle, 30 * cycle]))
    sim.run(60 * cycle * 4 + 200)
    return sim


def wires(sim):
    return {"ck": sim.wave(CK), "sync": sim.wave(SYNC), "d": [sim.wave(DATA + i) for i in range(4)]}


def judge(sim, repeat=1):
    """What sigrok's decoder reports: the destination addresses."""
    w = wires(sim)
    lines = decode(pack(w["ck"], w["sync"], w["d"][3], w["d"][2], w["d"][1], w["d"][0]), CLK, JUDGE,
                   channels=6, repeat=repeat)
    return [int(x, 16) for x in lines]


def units(sim):
    """(AUDSYNC, AUDATA) at every rising edge of AUDCK."""
    w = wires(sim)
    return [(w["sync"][k], sum(w["d"][i][k] << i for i in range(4)))
            for k in range(1, len(w["ck"])) if w["ck"][k] and not w["ck"][k - 1]]


def frames(seen):
    """Section 20.3 read strictly: with AUDSYNC high only 0011 or a header
    10xx; after a header exactly 1, 2, 4 or 8 units with AUDSYNC low, and
    none without a header. Returns (bits, value) per address, or raises."""
    out, k = [], 0
    while k < len(seen):
        sync, u = seen[k]
        k += 1
        if not sync:
            raise ValueError("AUDSYNC low without a header before it (unit %d)" % k)
        if u == driver.IDLE:
            continue
        if u >> 2 != 0b10:
            raise ValueError("AUDATA %s with AUDSYNC high" % bin(u))
        n = 1 << (u & 3)
        body = seen[k:k + n]
        if len(body) < n or any(s for s, _ in body):
            raise ValueError("header for %d units, AUDSYNC not low for all of them" % n)
        k += n
        if k < len(seen) and not seen[k][0]:
            raise ValueError("AUDSYNC still low after %d units" % n)
        out.append((4 * n, sum(v << (4 * i) for i, (_, v) in enumerate(body))))
    return out


def clock_is_steady(sim, cycle):
    """From its first fall AUDCK never stops: `cycle` clocks a period, half
    high; and AUDATA and AUDSYNC change only where it falls."""
    w = wires(sim)
    ck = w["ck"]
    first = ck.index(1)
    first += ck[first:].index(0)                         # the first fall under the program
    for k in range(first, len(ck) - cycle):
        assert ck[k] == (0 if (k - first) % cycle < cycle // 2 else 1), k
        if ck[k - 1] == ck[k] or ck[k]:                  # not a fall
            assert w["sync"][k] == w["sync"][k - 1] and all(d[k] == d[k - 1] for d in w["d"]), k


def check(sim, addresses, cycle=2):
    assert judge(sim) == addresses                       # the judge
    assert frames(units(sim)) == on_the_wire(addresses)  # the manual
    clock_is_steady(sim, cycle)


# ---- sending ------------------------------------------------------------------
@pytest.mark.parametrize("seed", [1, 2, 3])
def test_three_contents_the_chip_compares(seed):
    """Three machines: the host writes 32-bit addresses, nothing else.
    AUDCK is 20 MHz from the 40 MHz clock: a unit every two clocks."""
    addresses = contents(seed)
    check(send(addresses, AudTrace, seed=seed), addresses)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_three_contents_the_host_compares(seed):
    """One machine, aud_tx alone."""
    addresses = contents(seed)
    check(send(addresses, AudTx, seed=seed), addresses)


@pytest.mark.parametrize("hz", [10e6, 1e6])
def test_a_slower_clock(hz):
    addresses = contents(4, n=12)
    sim = send(addresses, AudTrace, audck_hz=hz, seed=4)
    check(sim, addresses, cycle=round(CLK / hz))


def test_through_the_spi_port():
    """The same driver with the chip's SPI port between host and chip, at
    the real ratio of the clocks: the host only ever writes addresses, so
    its slowness shows as 0011 between branches and nowhere else."""
    addresses = contents(5, n=10)
    check(send(addresses, AudTrace, seed=5, spi=True), addresses)


def test_what_the_first_branches_look_like():
    """Figure 20.2 and the size table by hand, so that the check above is
    not only a comparison of two things written here."""
    sim = send([0x00000005, 0x000000A5, 0x0000B1A5, 0xC0DEB1A5, 0xC0DEB1A5], AudTx, seed=6)
    seen = [u for u in units(sim) if u != (1, 3)]
    assert seen == [(1, 0b1000), (0, 5),                                     # A31-A4 match H'00000000
                    (1, 0b1001), (0, 5), (0, 0xA),
                    (1, 0b1010), (0, 5), (0, 0xA), (0, 1), (0, 0xB),
                    (1, 0b1011), (0, 5), (0, 0xA), (0, 1), (0, 0xB), (0, 0xE), (0, 0xD), (0, 0), (0, 0xC),
                    (1, 0b1000), (0, 5)]


# ---- programs made wrong on purpose ----------------------------------------------
WRONG = {
    "AUDSYNC stays high during the address": [
        ("out pins, 4        side 0 ", "out pins, 4        side 2 "),
        ("jmp x-- unit       side 1 ", "jmp x-- unit       side 3 ")],
    "AUDSYNC is high again by the time AUDCK rises": [
        ("jmp x-- unit       side 1 ", "jmp x-- unit       side 3 ")],
    "one unit too few in a 32-bit address": [
        ("set x, 7           side 3", "set x, 6           side 3")],
    "the header for 16 bits says 8": [
        ("set pins, 10       side 2", "set pins, 9        side 2")],
    "AUDCK does not toggle during the address": [
        ("jmp x-- unit       side 1 ", "jmp x-- unit       side 0 ")],
    "the comparison for 4 bits looks at A31-A8": [
        ("out null, 4                     ; A31-A4 of both\n    in null, 4",
         "out null, 8                     ; A31-A4 of both\n    in null, 8")],
}

# Wrong by the manual, and the judge cannot know: an address sent longer
# than the comparison asks for still reads as the same address.
LONGER = [("jmp x!=y not4\n    set x, 0", "jmp x!=y not4\n    set x, 3")]      # 8 bits where 4 would do


def wrong(what):
    text = SOURCE
    for old, new in WRONG[what]:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    programs = assemble(text)
    assert programs != assemble(SOURCE)
    return programs


@pytest.mark.parametrize("what", sorted(WRONG))
def test_a_wrong_program_is_not_accepted(what):
    """Neither by the judge nor by the strict reading of the manual."""
    addresses = contents(1)
    sim = send(addresses, AudTrace, seed=1, progs=wrong(what))
    assert judge(sim) != addresses, "sigrok's decoder read the right addresses from a wrong program"
    try:
        assert frames(units(sim)) != on_the_wire(addresses)
    except ValueError:
        pass


def test_what_the_judge_cannot_see():
    """A sender that does not shorten an address as far as section 20.3.2
    says is read correctly by sigrok's decoder. That is why every sending
    test above also compares the units on the wire with the manual's rule:
    here that second check is the one that refuses the program."""
    WRONG["longer"] = LONGER
    try:
        programs = wrong("longer")
    finally:
        del WRONG["longer"]
    addresses = contents(1)
    sim = send(addresses, AudTrace, seed=1, progs=programs)
    assert judge(sim) == addresses
    assert frames(units(sim)) != on_the_wire(addresses)
    assert [bits for bits, _ in frames(units(sim))].count(4) == 0


def test_units_in_the_wrong_order_are_not_accepted():
    """The right program with the wrong setting: the OSR shifting left
    sends A31-A28 first."""
    class Backwards(AudTx):
        def __init__(self, host, **kw):
            super().__init__(host, **kw)
            from mimic import regs as R
            host.set_enabled(1, False)
            addr = R.sm_reg(0, R.SM_SHIFTCTRL)
            host.bus.write(addr, host.bus.read(addr) & ~(1 << R.SHIFTCTRL_OUT_SHIFTDIR_LSB))
            host.set_enabled(1)
    addresses = contents(2)
    assert judge(send(addresses, Backwards, seed=2)) != addresses


# ---- the other role: listening -----------------------------------------------------
def listen(pads, sm=3):
    """A second chip with aud_rx on it, its pads 8..13 given `pads` clock by
    clock; the host reads the RX FIFO as it goes."""
    sim = Sim(pads=lambda: pads[min(len(sim.out), len(pads) - 1)])
    rx = AudRx(sim.host, sm=sm, data=DATA)
    got = []
    while len(sim.out) < len(pads):
        got += rx.addresses()
    return got


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_one_chip_sends_another_listens(seed):
    """AUDCK at 5 MHz: eight clocks of the listening chip to a unit."""
    addresses = contents(seed)
    sender = send(addresses, AudTrace, audck_hz=5e6, seed=seed)
    assert judge(sender) == addresses
    assert listen(sender.out) == addresses


def manual_wave(addresses, clocks=8, seed=0, gaps=(2, 5), cuts=0.0):
    """Section 20.3 drawn by hand, not by aud_tx: pads 8..13, `clocks`
    samples an AUDCK cycle, units changing where AUDCK falls. `gaps`: the
    least and most cycles of 0011 between two addresses. `cuts`: how often
    an output is cut short by the next branch, as in figure 20.3 (such an
    address is not one the listener should report, and the next is
    compared with the last one that was output in full). Returns the pads
    and the addresses output in full."""
    rng = random.Random(seed)
    cycles, whole, before = [(1, 3)] * 60, [], 0             # (the listener is being set up)
    for k, a in enumerate(addresses):
        bits = bits_to_send(before, a)
        body = [(0, (a >> s) & 15) for s in range(0, bits, 4)]
        cycles.append((1, 0b1000 | {4: 0, 8: 1, 16: 2, 32: 3}[bits]))
        if bits > 4 and k + 1 < len(addresses) and rng.random() < cuts:
            cycles += body[:rng.randrange(1, len(body))]
            continue
        cycles += body + [(1, 3)] * rng.randint(*gaps)
        whole.append(a)
        before = a
    cycles += [(1, 3)] * 8
    return [(u << DATA) | (sync << SYNC) | ((k >= clocks // 2) << CK) for sync, u in cycles for k in range(clocks)], whole


JUDGE_LOW = "aud:audck=4:naudsync=5:audata3=3:audata2=2:audata1=1:audata0=0"      # pads 8.. as channels 0..


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_listening_to_the_manual(seed):
    """5 MHz, at least two cycles of 0011 between two addresses."""
    addresses = contents(seed)
    pads, whole = manual_wave(addresses, seed=seed)
    assert whole == addresses
    assert [int(x, 16) for x in decode([v >> DATA for v in pads], CLK, JUDGE_LOW, channels=6)] == addresses     # the judge agrees that this is AUD
    assert listen(pads) == addresses


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_listening_to_outputs_cut_short_and_back_to_back(seed):
    """Figure 20.3, and headers that follow the last unit of the address
    before with no 0011 between: at 2.5 MHz the listener reports what
    sigrok's decoder reports, the addresses that were output in full."""
    addresses = contents(seed, n=80)
    pads, whole = manual_wave(addresses, clocks=16, seed=seed, gaps=(0, 2), cuts=0.3)
    assert len(whole) < len(addresses)
    assert [int(x, 16) for x in decode([v >> DATA for v in pads], CLK, JUDGE_LOW, channels=6)] == whole
    assert listen(pads) == whole


def test_listening_figure_20_3():
    """The figure itself at 5 MHz: 32 bits begun, cut after two units by a
    branch that needs 16."""
    cycles = [(1, 3)] * 60 + [(1, 0xB)] + [(0, u) for u in (8, 7, 6, 5, 4, 3, 2, 1)] + [(1, 3)] * 2
    cycles += [(1, 0xB), (0, 1), (0, 2), (1, 0xA), (0, 0xD), (0, 0xC), (0, 0xB), (0, 0xA)] + [(1, 3)] * 8
    pads = [(u << DATA) | (sync << SYNC) | ((k >= 4) << CK) for sync, u in cycles for k in range(8)]
    assert decode([v >> DATA for v in pads], CLK, JUDGE_LOW, channels=6) == ["0x12345678", "0x1234ABCD"]
    assert listen(pads) == [0x12345678, 0x1234ABCD]


# ---- RAM monitor mode: no judge ---------------------------------------------------
# sigrok's decoder reads branch trace mode only, so these tests have no
# judge. They show that the two sides written here from section 20.4
# understand each other, and that the wires look like figures 20.5 to 20.7
# as read here. Whether an SH7058 would agree is not shown.
from driver import BUS_ERROR, READY, AudMonitor, AudRam       # noqa: E402


class Pair:
    """Two chips on six wires (pads 0..5), stepped together: the tool and
    the one that answers. An AUDATA wire nobody drives is pulled up."""

    def __init__(self, audck_hz=2.5e6, progs=None):
        self.tool, self.mcu = Sim(pads=self.wire), Sim(pads=self.wire)
        self.fights, self.seen = 0, []
        for me, other in ((self.tool, self.mcu), (self.mcu, self.tool)):
            me.model_bus._alone = me.model_bus._step
        for me, other in ((self.tool, self.mcu), (self.mcu, self.tool)):
            me.model_bus._step = lambda bus, me=me, other=other: self.both(me, other, bus)
        progs = progs or driver.PROGRAMS
        self.ram = AudRam(self.mcu.host, progs=progs)
        self.mon = AudMonitor(self.tool.host, audck_hz=audck_hz, prog=progs["aud_mon"])

    def wire(self):
        a, b = self.tool.model, self.mcu.model
        both = a.pads_oe & b.pads_oe & 0xFF
        if both & (a.pads_out ^ b.pads_out):
            self.fights += 1
        driven = (a.pads_out & a.pads_oe) | (b.pads_out & b.pads_oe)
        value = (driven | ~(a.pads_oe | b.pads_oe)) & 0xFF
        self.seen.append((value, a.pads_oe & 15, b.pads_oe & 15))
        return value

    def both(self, me, other, bus):
        r = me.model_bus._alone(bus)
        other.model_bus._alone(None)
        return r

    def access(self, fn, *args):
        """Start an access on the tool, with the memory's host answering
        after `self.think` clocks."""
        log, host = [], self.tool.host
        get = host.get_blocking

        def patient(sm, timeout=100000):
            for _ in range(timeout):
                if not host.rx_empty(sm):
                    return host.get(sm)
                if self.mcu.host.rx_level(0):               # (reading this steps both chips too)
                    log.append(self.ram.serve(lambda: self.mcu.run(self.think)))
            raise TimeoutError
        host.get_blocking = patient
        try:
            return fn(*args), log
        finally:
            host.get_blocking = get

    think = 0


def exchanges(seen):
    """The wires read as figures 20.5 to 20.7: per access (units the tool
    sent with AUDSYNC low, units the AUD sent with AUDSYNC low, units the
    AUD sent after AUDSYNC went high)."""
    out, was = [], 1
    for (v, tool, mcu), (before, _, _) in zip(seen[1:], seen):
        ck, sync, unit = (v >> 4) & 1, (v >> 5) & 1, v & 15
        if ck and not (before >> 4) & 1:                    # AUDCK rises
            if not sync and tool == 15:
                if was and (not out or out[-1][1]):
                    out.append(([], [], []))
                out[-1][0].append(unit)
            elif not sync and mcu == 15:
                out[-1][1].append(unit)
            elif sync and mcu == 15:
                out[-1][2].append(unit)
            was = sync
    return out


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_ram_monitor_both_sides(seed):
    rng = random.Random(seed)
    pair = Pair()
    model, sent = {}, []
    for _ in range(12):
        bits = rng.choice([8, 16, 32])
        address = rng.getrandbits(32) & ~(bits // 8 - 1) if rng.random() < 0.8 else rng.getrandbits(32) | 1
        aligned = address % (bits // 8) == 0
        pair.think = rng.choice([0, 0, 40, 300])
        if rng.random() < 0.5:
            value = rng.getrandbits(bits)
            flag, log = pair.access(pair.mon.write, address, value, bits)
            if aligned:
                for k in range(bits // 8):
                    model[address + k] = (value >> (bits - 8 - 8 * k)) & 0xFF
            sent.append((0b1100 | driver.SIZE[bits], address, value, bits, None))
        else:
            if model and rng.random() < 0.7:               # somewhere that was written
                address = rng.choice(sorted(model)) & ~(bits // 8 - 1)
                aligned = True
            (flag, value), log = pair.access(pair.mon.read, address, bits)
            want = sum(model.get(address + k, 0xFF) << (bits - 8 - 8 * k) for k in range(bits // 8))
            if aligned:
                assert value == want
            sent.append((0b1000 | driver.SIZE[bits], address, None, bits, want if aligned else None))
        assert flag == (READY if aligned else READY | BUS_ERROR)
        assert len(log) == 1 and log[0][:2] == (sent[-1][0], address)
        pair.tool.run(40)
    assert pair.fights == 0                                  # never two drivers against each other
    assert pair.ram.memory == model
    # the wires, against the figures
    seen = exchanges(pair.seen)
    assert len(seen) == len(sent)
    for (tool, flags, data), (dir_, address, value, bits, back) in zip(seen, sent):
        want = [0, dir_] + [(address >> s) & 15 for s in range(0, 32, 4)]
        if value is not None:
            want += [(value >> s) & 15 for s in range(0, bits, 4)]
        assert tool == want
        ok = address % (bits // 8) == 0
        assert flags[0] == 0 and set(flags) <= {0, 1 if ok else 5} and flags[-1] != 0     # Not ready, then Ready
        assert flags == sorted(flags)
        assert data == ([(back >> s) & 15 for s in range(0, bits, 4)] if back is not None else [])


def test_ram_monitor_figure_20_5():
    """A byte read, unit by unit."""
    pair = Pair()
    pair.ram.memory[0xFFFF8123] = 0xA7
    (flag, value), _ = pair.access(pair.mon.read, 0xFFFF8123, 8)
    assert (flag, value) == (READY, 0xA7)
    pair.tool.run(40)
    (tool, flags, data), = exchanges(pair.seen)
    assert tool == [0b0000, 0b1000, 3, 2, 1, 8, 0xF, 0xF, 0xF, 0xF]
    assert flags[0] == 0 and flags[-1] == 1
    assert data == [7, 0xA]


def test_ram_monitor_not_ready_for_as_long_as_the_memory_takes():
    pair = Pair()
    pair.think = 400                                         # 25 AUDCK cycles at 2.5 MHz
    flag, _ = pair.access(pair.mon.write, 0x1000, 0x1234, 16)
    pair.tool.run(40)
    (tool, flags, data), = exchanges(pair.seen)
    assert flag == READY and flags.count(0) >= 25 and flags[-1] == 1 and data == []
    assert pair.ram.memory == {0x1000: 0x12, 0x1001: 0x34}


@pytest.mark.parametrize("old,new", [
    ("set y, 7                ; the address: eight units", "set y, 6                ; the address: eight units"),
    ("out pins, 4         side 0 [3] ; a unit, AUDCK low", "out pins, 3         side 0 [3] ; a unit, AUDCK low"),
    ("set pins, 0             ; Not ready ...", "set pins, 1             ; Not ready ..."),
])
def test_ram_monitor_wrong_programs_do_not_pass(old, new):
    assert SOURCE.count(old) == 1
    pair = Pair(progs=assemble(SOURCE.replace(old, new)))
    pair.ram.memory[0x2000] = 0x5A
    try:
        (flag, value), log = pair.access(pair.mon.read, 0x2000, 8)
        pair.tool.run(40)
        (tool, flags, data), = exchanges(pair.seen)
        good = ((flag, value) == (READY, 0x5A) and tool == [0, 8, 0, 0, 0, 2, 0, 0, 0, 0]
                and flags[0] == 0 and flags[-1] == 1 and data == [0xA, 5] and log[0][1] == 0x2000)
    except (TimeoutError, ValueError, IndexError):
        good = False
    assert not good
