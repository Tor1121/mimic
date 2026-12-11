"""IEEE 488 (`ieee488.pio`) on the reference model, judged by sigrok's `ieee488` decoder.

Run from the `sw` directory of the repository, with the judge's decoders:

    export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
    cd sw && python3 -m pytest -q ../verif/heldout/runs2/ieee488/test_ieee488.py

The bench: `mimic.sim.Sim` runs the two programs; a GPIB device written
from the same primer (`gpib_peer.py`) is on the sixteen wires and does the
other half of every handshake, with delays drawn from a seed; the wires,
one sample per chip clock, go to sigrok-cli as sixteen channels.
"""
import os
import random
import subprocess
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
SW = os.path.join(HERE, "..", "..", "..", "..", "sw")
sys.path[:0] = [p for p in (SW, os.path.join(SW, "tests"), HERE) if p not in sys.path]

import sigrok                                    # noqa: E402
from mimic.sim import Sim                        # noqa: E402

import driver as D                               # noqa: E402
from driver import Gpib, programs                # noqa: E402
from gpib_peer import Peer                       # noqa: E402

CLK_HZ = 40_000_000                              # the chip's clock: one sample a clock
SEED = 20261211
SOURCE = open(os.path.join(HERE, "ieee488.pio")).read()
CHANNELS = ("dio1=0:dio2=1:dio3=2:dio4=3:dio5=4:dio6=5:dio7=6:dio8=7"
            ":eoi=8:atn=9:ifc=10:ren=11:dav=12:nrfd=13:ndac=14:srq=15")

needs_judge = pytest.mark.skipif(not sigrok.HAVE, reason="sigrok-cli is not installed")

# What the decoder calls each command of the primer's 7.7. Two of its
# names are not the primer's words: the primer has "Group Execute Trigger"
# and "Local Lockout".
NAMES = {D.GTL: "Go To Local", D.SDC: "Selected Device Clear", D.PPC: "Parallel Poll Configure",
         D.GET: "Global Execute Trigger", D.TCT: "Take Control", D.LLO: "Local Lock Out",
         D.DCL: "Device Clear", D.PPU: "Parallel Poll Unconfigure", D.SPE: "Serial Poll Enable",
         D.SPD: "Serial Poll Disable", D.UNL: "Unlisten", D.UNT: "Untalk"}
NAMES.update({D.listen(a): "Listen %d" % a for a in range(31)})
NAMES.update({D.talk(a): "Talk %d" % a for a in range(31)})
NAMES.update({D.secondary(n): "Secondary %d" % n for n in range(32)})


# ---- the judge ---------------------------------------------------------------------------
def _sigrok(samples, *args):
    """sigrok-cli on sixteen channels (two bytes a sample; `sigrok.decode`
    of the repository takes eight)."""
    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as f:
        f.write(b"".join(v.to_bytes(2, "little") for v in samples))
        name = f.name
    cmd = ["sigrok-cli", "-I", "binary:numchannels=16:samplerate=%d" % CLK_HZ, "-i", name,
           "-P", "ieee488:" + CHANNELS, *args]
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    try:
        r = subprocess.run(cmd, capture_output=True, env=env, timeout=300)
    finally:
        os.unlink(name)
    assert r.returncode == 0 and b"Traceback" not in r.stderr, r.stderr[-2000:]
    return r.stdout


def judge(samples, classes="raw:eoi:pp:warning"):
    """The decoder's lines of the given annotation classes. The default is
    what was on the bus: every byte in hex ('/' before it: with ATN), 'EOI'
    after a byte sent with it, parallel polls, and every warning.

    One thing is taken out. A parallel poll is EOI and ATN asserted
    together, and when the last byte before it was sent with EOI the
    decoder prints 'EOI' for the poll's own EOI as well, over the very
    samples of its 'PPOLL' line (found by running it). That line says
    nothing about a byte, so an 'EOI' with a poll's samples is dropped."""
    text = _sigrok(samples, "--protocol-decoder-samplenum", "-A", "ieee488=" + classes).decode()
    found = []
    for line in text.splitlines():
        span, _, rest = line.partition(" ieee488-1: ")
        if rest:
            found.append((span, rest))
    polls = {span for span, what in found if what.startswith("PPOLL")}
    return [what for span, what in found if not (what == "EOI" and span in polls)]


def judge_talker_bytes(samples):
    """The decoder's binary output 'Talker bytes': the data, without commands."""
    return _sigrok(samples, "-B", "ieee488=data")


# ---- the bench ---------------------------------------------------------------------------
def bench(progs=None, peer_seed=None, spi=False, **peer_args):
    peer = Peer(seed=peer_seed, **peer_args)
    sim = Sim(pads=peer.pads, spi=spi)
    peer.sim = sim
    gpib = Gpib(sim.host, progs)
    start = len(sim.out)                         # the recording begins when the pads are set up
    sim.run(16)
    return sim, peer, gpib, start


def contents():
    """Three contents from one seed. Each is a list of things a Controller
    does: ('cmd', codes), ('data', bytes, eoi), ('ppoll', line)."""
    rng = random.Random(SEED)
    universal = [D.GTL, D.SDC, D.PPC, D.GET, D.TCT, D.LLO, D.DCL, D.PPU, D.SPE, D.SPD]
    out = []
    for _ in range(3):
        ops = []
        for _ in range(6):
            codes = [D.UNL, D.listen(rng.randrange(31))]
            if rng.random() < 0.5:
                codes.append(D.secondary(rng.randrange(32)))
            if rng.random() < 0.5:
                codes.append(rng.choice(universal))
            if rng.random() < 0.3:
                codes += [D.UNT, D.talk(rng.randrange(31))]
            ops.append(("cmd", codes))
            ops.append(("data", bytes(rng.randrange(256) for _ in range(rng.randrange(1, 24))),
                        rng.random() < 0.7))
            if rng.random() < 0.4:
                ops.append(("ppoll", rng.randrange(1, 9)))
        ops.append(("cmd", [D.UNT, D.UNL]))      # the Controller ends by sending everybody home
        out.append(ops)
    return out


def expected(ops):
    """(the decoder's lines, the peer's bytes, the talker's data, the command names) for `ops`."""
    lines, heard, data, names = [], [], b"", []
    for op in ops:
        if op[0] == "cmd":
            lines += ["/%02x" % c for c in op[1]]
            heard += [(c, False, True) for c in op[1]]
            names += [NAMES[c] for c in op[1]]
        elif op[0] == "data":
            for k, b in enumerate(op[1]):
                last = op[2] and k == len(op[1]) - 1
                lines += ["%02x" % b] + ["EOI"] * last
                heard.append((b, last, False))
            data += op[1]
        else:
            lines.append("PPOLL DIO%d" % op[1])
    return lines, heard, data, names


def play(ops, sim, peer, gpib):
    """The chip as Controller and Talker does `ops`; the peer listens."""
    peer.listen()
    polls = []
    for op in ops:
        if op[0] == "cmd":
            gpib.command(op[1])
        elif op[0] == "data":
            gpib.send(op[1], eoi=op[2])
        else:
            peer.poll_line = op[1]
            polls.append((op[1], gpib.parallel_poll()))
            peer.poll_line = None
    try:
        gpib.wait_idle(20_000)
    except TimeoutError:                         # (only programs made wrong get here)
        pass
    sim.run(40)
    return polls


# ---- the claim: the chip as Controller and Talker ----------------------------------------
@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_what_the_chip_sends_is_what_sigrok_reports(n):
    ops = contents()[n]
    lines, heard, data, names = expected(ops)
    sim, peer, gpib, start = bench(peer_seed=SEED + n)
    polls = play(ops, sim, peer, gpib)
    assert peer.heard == heard                   # the Listener took these bytes, with these EOI and ATN
    assert peer.violations == []                 # and saw the handshake kept
    assert polls == [(line, 1 << (line - 1)) for line, _ in polls]   # the chip read the polls' answers
    wires = peer.bus(start)
    assert judge(wires) == lines                 # the judge: every byte, ATN, EOI, the polls, no warning
    assert judge_talker_bytes(wires) == data
    assert judge(wires, "cmd:laddr:taddr:saddr") == names
    print("\ncontent %d: %d bytes, the decoder's first lines: %s" % (n, len(heard), " ".join(lines[:16])))


BROKEN = {
    # DAV before the byte is on the lines
    "valid too early": ("    out pindirs, 8           ; the byte", "    out pindirs, 8  side 1   ; the byte"),
    # DIO8 never driven
    "seven data lines": ("out pindirs, 8", "out pindirs, 7"),
    # ATN and EOI never reach their pads
    "no management lines": ("out pins, 12", "out pins, 8"),
    # DAV for one tick, whatever the Listener does
    "does not wait for NDAC": ("wait 1 gpio 14  side 1", "nop             side 1"),
}


@needs_judge
@pytest.mark.parametrize("what", sorted(BROKEN))
def test_a_program_made_wrong_is_not_accepted(what):
    old, new = BROKEN[what]
    assert SOURCE.count(old) == 1
    ops = contents()[0]
    lines, heard, data, names = expected(ops)
    sim, peer, gpib, start = bench(programs(SOURCE.replace(old, new)), peer_seed=SEED)
    play(ops, sim, peer, gpib)
    wires = peer.bus(start)
    got = judge(wires)
    print("\n%s: the decoder's first lines: %s" % (what, " ".join(got[:12])))
    if what == "does not wait for NDAC":
        # a pulse of DAV is enough for an analyser, which takes the lines at
        # DAV's edge: the judge is content. The device on the bus is not.
        assert got == lines and (peer.heard != heard or peer.violations)
    else:
        assert got != lines
        assert judge_talker_bytes(wires) != data or judge(wires, "cmd:laddr:taddr:saddr") != names


# ---- the second role: the chip listens ---------------------------------------------------
def talker_contents():
    """Three contents for the other direction: (byte, eoi, atn) triples that
    a Controller and Talker on the bus says to the chip."""
    rng = random.Random(SEED + 100)
    out = []
    for _ in range(3):
        items = []
        for _ in range(5):
            items += [(D.UNL, False, True), (D.listen(rng.randrange(31)), False, True)]
            body = [rng.randrange(256) for _ in range(rng.randrange(1, 20))]
            eoi = rng.random() < 0.7
            items += [(b, eoi and k == len(body) - 1, False) for k, b in enumerate(body)]
        items += [(D.UNT, False, True), (D.UNL, False, True)]
        out.append(items)
    return out


@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_what_the_chip_hears_is_what_was_said_and_what_sigrok_reports(n):
    items = talker_contents()[n]
    sim, peer, gpib, start = bench(peer_seed=SEED + 200 + n)
    gpib.listen()
    sim.run(8)
    peer.talk(items)
    got = [gpib.receive() for _ in items]
    sim.run(40)
    assert got == items
    assert peer.violations == [] and peer.said == len(items)
    wires = peer.bus(start)
    assert judge(wires) == [x for b, eoi, atn in items for x in ["/" * atn + "%02x" % b] + ["EOI"] * eoi]
    assert judge_talker_bytes(wires) == bytes(b for b, _, atn in items if not atn)


def test_a_full_fifo_holds_the_talker_and_nothing_is_lost():
    """The host does not read for a long time. Four bytes go into the RX
    FIFO; the fifth is held on the bus with NDAC asserted, as a slow
    Listener holds it (primer 7.5.3), until the host has made room."""
    items = [(b, b == 39, False) for b in range(40)]
    sim, peer, gpib, start = bench()
    gpib.listen()
    peer.talk(items)
    sim.run(5000)
    assert peer.said == 4 and peer.state == "valid"         # the fifth is on the lines, DAV asserted
    assert not (peer.bus()[-1] >> D.NDAC) & 1               # and the chip holds NDAC
    assert [gpib.receive() for _ in items] == items


@needs_judge
def test_the_host_can_do_an_instruments_addressing():
    """The device's part with the plain acceptor: the peer is the Controller. It addresses the
    chip (address 9) to listen and sends a question; then it addresses it
    to talk and lets ATN go; the chip's host, which has read all of this
    from the acceptor, answers through the source."""
    me, question, answer = 9, b"*IDN?\n", b"MIMIC,0\n"
    said = ([(D.UNL, False, True), (D.listen(me), False, True)]
            + [(b, k == len(question) - 1, False) for k, b in enumerate(question)]
            + [(D.UNL, False, True), (D.talk(me), False, True)])
    sim, peer, gpib, start = bench(peer_seed=7)
    gpib.listen()
    peer.talk(said, then="listen")
    listening = talking = False
    text = b""
    while not talking:
        byte, eoi, atn = gpib.receive()
        if atn:
            listening = byte == D.listen(me) or (listening and byte != D.UNL)
            talking = byte == D.talk(me)
        elif listening:
            text += bytes([byte])
    assert text == question
    while sim.host.bus.read(D.R.PINS) >> D.ATN & 1:          # (read inverted: 1 is asserted)
        pass
    gpib.listen(False)                                        # a Talker does not listen to itself
    gpib.send(answer, eoi=True)
    gpib.wait_idle()
    sim.run(40)
    assert peer.heard == [(b, k == len(answer) - 1, False) for k, b in enumerate(answer)]
    assert peer.violations == []
    wires = peer.bus(start)
    assert judge(wires, "text") == ["*IDN?[LF]", "MIMIC,0[LF]"]
    assert judge_talker_bytes(wires) == question + answer
    assert judge(wires, "cmd:laddr:taddr:saddr") == ["Unlisten", "Listen 9", "Unlisten", "Talk 9"]


@needs_judge
@pytest.mark.parametrize("n", range(3))
def test_an_instrument_with_an_address_keeps_off_the_others_data(n):
    """`gpib_device`: three devices on the wires. The Controller (a peer)
    first sends data to another Listener (a second peer): the chip takes
    the commands and stays off the bus for the data. Then it addresses the
    chip, asks, addresses it to talk, and the chip answers the other
    Listener. Addresses and bytes are drawn from the seed."""
    rng = random.Random(SEED + 300 + n)
    me = rng.randrange(31)
    other = (me + 1 + rng.randrange(30)) % 31
    theirs, question, answer = (bytes(rng.randrange(256) for _ in range(rng.randrange(4, 24))) for _ in range(3))
    theirs += bytes([D.UNL, D.listen(me)])       # as data these mean nothing
    msg = lambda body: [(b, k == len(body) - 1, False) for k, b in enumerate(body)]
    cmd = lambda *codes: [(c, False, True) for c in codes]
    said = (cmd(D.UNL, D.listen(other)) + msg(theirs) + cmd(D.UNL, D.listen(me)) + msg(question)
            + cmd(D.UNL, D.talk(me)))
    sim, peer, gpib, start = bench(peer_seed=SEED + 400 + n)
    listener = Peer(seed=SEED + 500 + n)
    listener.sim = sim
    peer.also.append(listener)
    listener.listen()
    gpib.instrument(me)
    sim.run(8)
    peer.talk(said)
    want = cmd(D.UNL, D.listen(other), D.UNL, D.listen(me)) + msg(question) + cmd(D.UNL, D.talk(me))
    got = [gpib.receive() for _ in want]
    assert got == want                           # every command, and only the data meant for us
    while sim.host.bus.read(D.R.PINS) >> D.ATN & 1:
        pass
    sim.run(30)
    assert sim.host.rx_empty(1)
    gpib.send(answer, eoi=True)
    gpib.wait_idle()
    sim.run(40)
    assert listener.heard == said + msg(answer)
    assert peer.violations == [] and listener.violations == []
    wires = peer.bus(start)
    # while the others' data went by, the chip pulled neither NRFD nor NDAC:
    # in every clock of that message that ATN had been let go for 12 clocks
    dav = [(w >> D.DAV) & 1 for w in wires]
    atn_low = [not (w >> D.ATN) & 1 for w in wires]
    falls = [i for i in range(1, len(dav)) if dav[i - 1] and not dav[i]]
    quiet = [i for i in range(falls[2], falls[2 + len(theirs)]) if not any(atn_low[i - 12:i + 1])]
    assert len(quiet) > 10 * len(theirs)
    assert all(sim.out[start + i] >> D.NRFD & 3 == 3 for i in quiet)
    # and it took part in the commands before, and in its own message after
    on = lambda a, b: any(sim.out[start + i] >> D.NRFD & 3 != 3 for i in range(a, b))
    k = 2 + len(theirs) + 2
    assert on(falls[0], falls[1]) and all(on(falls[j], falls[j + 1]) for j in range(k, k + len(question) - 1))
    assert judge(wires) == [x for b, eoi, atn in said + msg(answer) for x in ["/" * atn + "%02x" % b] + ["EOI"] * eoi]
    assert judge_talker_bytes(wires) == theirs + question + answer


@needs_judge
def test_an_instrument_answers_a_parallel_poll_by_itself():
    """`gpib_ppoll` on a third machine: the Controller (the peer) holds EOI
    and ATN; the chip pulls its line within a few clocks and lets it go
    when the poll ends. Before and after, the chip talks over the same
    pads, and the answer does not disturb that."""
    sim, peer, gpib, start = bench(peer_seed=11)
    gpib.instrument(5)
    gpib.poll_answer(6)
    sim.run(20)
    answers = []
    for _ in range(2):
        peer.drive &= ~(1 << D.EOI | 1 << D.ATN)
        s = len(sim.out)
        sim.run(40)
        answers.append(~peer.bus()[-1] & 0xFF)
        pulled = next(i for i, w in enumerate(peer.bus(s)) if not w >> 5 & 1)
        peer.drive |= 1 << D.EOI | 1 << D.ATN
        sim.run(40)
        assert peer.bus()[-1] & 0xFF == 0xFF
        peer.listen()                            # between the polls the chip talks
        gpib.send(b"\xff\x20\x00", eoi=True)
        gpib.wait_idle()
        peer.off()
        sim.run(20)
    assert answers == [1 << 5, 1 << 5] and pulled <= 10
    assert peer.heard == [(0xFF, False, False), (0x20, False, False), (0x00, True, False)] * 2
    gpib.poll_answer(None)
    peer.drive &= ~(1 << D.EOI | 1 << D.ATN)
    sim.run(40)
    assert peer.bus()[-1] & 0xFF == 0xFF         # no service wanted: no answer
    peer.drive |= 1 << D.EOI | 1 << D.ATN
    sim.run(40)
    # ("PPOLL -" is the decoder's line for a poll nobody answers: found by running it)
    assert judge(peer.bus(start), "pp") == ["PPOLL DIO6", "PPOLL DIO6", "PPOLL -"]
    print("\nthe line is pulled %d clocks after EOI and ATN" % pulled)


def test_service_request():
    """SRQ either way: the chip sees a device's, and asserts its own."""
    sim, peer, gpib, start = bench()
    assert not gpib.srq()
    peer._pull(D.SRQ, True)
    sim.run(4)
    assert gpib.srq()
    peer._pull(D.SRQ, False)
    sim.run(4)
    gpib.request_service()
    sim.run(4)
    assert not peer.bus()[-1] >> D.SRQ & 1 and gpib.srq()
    gpib.request_service(False)
    sim.run(4)
    assert peer.bus()[-1] >> D.SRQ & 1 and not gpib.srq()


def test_into_the_store_at_the_bus_pace():
    """Over SPI the host takes a byte heard out of the FIFO in some hundreds
    of clocks, and the Talker waits for it. With the stream into the store
    the chip takes a message at the Talker's pace and the host reads it
    afterwards."""
    items = [((11 * k + 5) & 0xFF, k == 99, False) for k in range(100)]
    spans = {}
    for how in ("host", "store"):
        sim, peer, gpib, start = bench(spi=True, settle=1)
        gpib.listen()
        if how == "store":
            gpib.receive_to_store(len(items))
        peer.talk(items)
        if how == "host":
            got = [gpib.receive() for _ in items]
        else:
            while peer.said < len(items):
                sim.run(10)
            got = gpib.received_in_store(len(items))
        assert got == items
        dav = [(w >> D.DAV) & 1 for w in peer.bus(start)]
        falls = [i for i in range(1, len(dav)) if dav[i - 1] and not dav[i]]
        spans[how] = (falls[-1] - falls[0]) / (len(falls) - 1)
    print("\nclocks a byte heard over SPI: taken by the host %.0f, into the store %.0f" % (spans["host"], spans["store"]))
    assert spans["store"] <= 24 and spans["host"] > 10 * spans["store"]


# ---- the Controller's other duties -------------------------------------------------------
@needs_judge
def test_interface_clear_remote_and_a_serial_poll():
    """IFC and REN are levels the host sets through the source machine. A
    serial poll (primer 7.8.1) is commands, one byte heard, commands: the
    chip talks, listens and talks again."""
    sim, peer, gpib, start = bench(peer_seed=3)
    peer.listen()
    gpib.interface_clear(400)
    gpib.remote(True)
    gpib.command([D.UNL, D.SPE, D.talk(17)])
    gpib.wait_idle()
    gpib.release()                               # ATN and the data lines let go ...
    gpib.wait_idle()
    gpib.listen()                                # ... and the chip is a Listener
    peer.talk([(0x40 | 0x05, False, False)])     # the status byte: bit 7 (value 64) says "it was me"
    status, _, _ = gpib.receive()
    sim.run(20)
    gpib.listen(False)
    peer.listen()
    gpib.command([D.SPD, D.UNT])
    gpib.wait_idle()
    sim.run(40)
    assert status == 0x45 and peer.violations == []
    wires = peer.bus(start)
    assert judge(wires) == ["/3f", "/18", "/51", "45", "/19", "/5f"]
    ifc = [not (w >> D.IFC) & 1 for w in wires]
    ren = [not (w >> D.REN) & 1 for w in wires]
    assert 400 <= sum(ifc) <= 420                # one pulse, as long as asked (and the host's own clocks)
    assert ren.index(True) > ifc.index(True) and all(ren[ren.index(True):])   # REN stays


# ---- how fast ----------------------------------------------------------------------------
def test_rate_with_the_fastest_listener():
    """A Listener that answers every edge in the next clock. The handshake
    is asynchronous, so the rate is what the two ends' delays add up to;
    this is the chip's share."""
    sim, peer, gpib, start = bench(delays=(1, 1, 1, 1))
    peer.listen()
    gpib.send_from_store(bytes(range(200)), eoi=True)
    while not gpib.stream_done():
        sim.run(20)
    gpib.wait_idle()
    dav = [(w >> D.DAV) & 1 for w in peer.bus(start)]
    falls = [i for i in range(1, len(dav)) if dav[i - 1] and not dav[i]]
    assert len(falls) == 200 and peer.heard == [(b, b == 199, False) for b in range(200)]
    periods = set(b - a for a, b in zip(falls, falls[1:]))
    assert len(periods) == 1
    period = periods.pop()
    print("\na byte every %d clocks: %.2f million bytes a second at 40 MHz" % (period, CLK_HZ / period / 1e6))
    assert period <= 24


def edges(wave):
    return [i for i in range(1, len(wave)) if wave[i] != wave[i - 1]]


@pytest.mark.parametrize("div", [1, 16])
def test_the_times_of_the_source_are_ticks(div):
    """The primer gives the order of the handshake and no times. The
    program's times are counts of ticks, and a tick is `div` clocks: the
    byte is on the lines at least 4 ticks before DAV, and stays until DAV
    is let go. With div = 16 that is 1.6 us before DAV at 40 MHz."""
    peer = Peer(delays=(3, 5, 3, 5))
    sim = Sim(pads=peer.pads)
    peer.sim = sim
    gpib = Gpib(sim.host, div=div)
    peer.listen()
    start = len(sim.out)
    data = [0x55, 0xAA, 0x0F, 0xF0, 0x33]
    gpib.send(data, eoi=False)
    gpib.wait_idle(40_000)
    sim.run(100)
    wires = peer.bus(start)
    dav = [(w >> D.DAV) & 1 for w in wires]
    dio = [w & 0xFF for w in wires]
    falls = [i for i in edges(dav) if not dav[i]]
    rises = [i for i in edges(dav) if dav[i]]
    changes = edges(dio)
    assert len(falls) == len(data) and peer.violations == []
    before = [f - max(c for c in changes if c <= f) for f in falls]          # byte to DAV
    after = [min(c for c in changes if c >= r) - r for r in rises]           # DAV let go to the next change
    assert min(before) == 4 * div and min(after) >= 4 * div   # (longer where the Listener was not ready yet)
    ndac = [(w >> D.NDAC) & 1 for w in wires]
    answer = [r - max(i for i in edges(ndac) if ndac[i] and i <= r) for r in rises]
    print("\ndiv %d: byte to DAV %d clocks; NDAC let go to DAV let go %s clocks; DAV let go to the next byte's lines %d"
          % (div, min(before), sorted(set(answer)), min(after)))


def test_rate_chip_to_chip():
    """No peer: the chip's source talks to the chip's own acceptor over the
    wires (the bench connects what the chip drives to what it reads)."""
    sim, peer, gpib, start = bench()
    gpib.listen()
    sim.run(8)
    data = bytes(range(100, 104))
    gpib.send(data, eoi=True)
    assert [gpib.receive() for _ in data] == [(b, b == 103, False) for b in data]
    dav = [(w >> D.DAV) & 1 for w in peer.bus(start)]
    falls = [i for i in range(1, len(dav)) if dav[i - 1] and not dav[i]]
    print("\nchip to chip, DAV falls %s clocks apart" % [b - a for a, b in zip(falls, falls[1:])])


def test_over_spi_the_store_keeps_the_bus_at_its_own_pace():
    """With the chip's SPI port between driver and chip, the host needs some
    hundreds of clocks for each FIFO word. The handshake waits for it
    (nothing breaks: the bus has no clock), but a message then goes at the
    host's pace. From the store it goes at the bus's."""
    data = bytes((7 * k + 3) & 0xFF for k in range(64))
    want = [(b, k == len(data) - 1, False) for k, b in enumerate(data)]
    spans = {}
    for how in ("host", "store"):
        sim, peer, gpib, start = bench(spi=True, delays=(1, 1, 1, 1))
        peer.listen()
        (gpib.send if how == "host" else gpib.send_from_store)(data, eoi=True)
        while len(peer.heard) < len(data):
            sim.run(10)
        assert peer.heard == want and peer.violations == []
        dav = [(w >> D.DAV) & 1 for w in peer.bus(start)]
        falls = [i for i in range(1, len(dav)) if dav[i - 1] and not dav[i]]
        spans[how] = (falls[-1] - falls[0]) / (len(falls) - 1)
    print("\nclocks a byte over SPI: fed by the host %.0f, from the store %.0f" % (spans["host"], spans["store"]))
    assert spans["store"] <= 24 and spans["host"] > 10 * spans["store"]
