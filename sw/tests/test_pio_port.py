"""The host port driven from a Raspberry Pi Pico's PIO (sw/board/pio_port.py).

The Pico's PIO and this chip speak the same instructions, so the chip's
reference model can play the Pico's machine. Here it runs the port's program
against a small stand-in for the chip written in this file: something that
watches SCK, takes what is on the lines the host writes at every rising
edge, and puts a new value on the lines the host reads at every falling
edge. Every transaction the port can make is tried at every length up to
nine bytes of data, with a host that is quick and with one that is slow.

The same program against the chip's Verilog, pin to pin, is
`driven_by_a_pico_s_pio` in test/test.py.

What none of this can show is MicroPython's own PIO assembler and the Pico's
pins. `connect()` is run here with stand-ins for both modules it imports;
the stand-in for `rp2.asm_pio` writes every call down as a line of pioasm.
On the Pico, `connect()` compares what MicroPython assembled with the words
tested here and refuses to go on if they differ."""
import json
import os
import random
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim

SW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))
import pio_port                                                         # noqa: E402

PIOASM = os.environ.get("PIOASM")
SCK_PAD, OUT_PAD, IN_PAD = 8, 9, 0


def test_the_words_are_the_program():
    assert tuple(assemble_one(pio_port.SOURCE).instructions) == pio_port.WORDS
    assert len(pio_port.WORDS) <= 32                # the Pico's program memory


@pytest.mark.skipif(not PIOASM, reason="PIOASM not set")
def test_pioasm_makes_the_same_words(tmp_path):
    src = tmp_path / "host_port.pio"
    src.write_text(pio_port.SOURCE)
    out = subprocess.run([PIOASM, "-o", "hex", str(src)], check=True, capture_output=True, text=True).stdout
    assert tuple(int(w, 16) for w in out.split()) == pio_port.WORDS


# --- the program on the model, against a stand-in for the chip -----------------

class Wire:
    """The Pico's machine and what is at the other end of its wires."""

    def __init__(self, answers, lag=0):
        self.sim = Sim()
        prog = assemble_one(pio_port.SOURCE)
        cfg = SMConfig.for_program(prog)
        cfg.set_sideset_pins(SCK_PAD)
        cfg.set_out_pins(OUT_PAD, 4)
        cfg.set_in_pins(IN_PAD)
        cfg.set_out_shift(False, True, 32)
        cfg.set_in_shift(False, True, 8)
        self.sim.host.load_program(prog, 0)
        self.sim.host.sm_init(0, cfg)
        self.sim.host.set_enabled(1)
        self.answers = iter(answers)                # what the far end puts on the four lines, one for each SCK cycle
        self.driven = next(self.answers)
        self.lag = lag
        self.sck = 0
        self.cs = 1
        self.seen = []                              # the four lines the host writes, at every rising edge
        self.given = []                             # what the far end had on its lines at that edge
        self.sck_while_idle = []
        self.port = pio_port.PioPort(self.put, self.get, self.select)

    def clock(self, op=None):
        m = self.sim.model
        got = m.step(self.driven << IN_PAD, op)
        sck = m.pads_out >> SCK_PAD & 1
        if self.cs:
            self.sck_while_idle.append(sck)
        if sck and not self.sck:
            self.seen.append(m.pads_out >> OUT_PAD & 15)
            self.given.append(self.driven)
        if self.sck and not sck:
            self.driven = next(self.answers)
        self.sck = sck
        return got

    def put(self, word):
        for _ in range(self.lag):
            self.clock()
        while self.clock(("r", R.FLEVEL)) & 15 >= 4:
            pass
        self.clock(("w", R.sm_reg(0, R.SM_TXF), word))

    def get(self):
        for _ in range(self.lag):
            self.clock()
        while not self.clock(("r", R.FLEVEL)) >> 4 & 15:
            pass
        return self.clock(("r", R.sm_reg(0, R.SM_RXF))) & 0xFF

    def select(self, level):
        self.clock()
        self.cs = level
        self.clock()


def bits_of(byte):
    return [byte >> i & 1 for i in range(7, -1, -1)]


def halves_of(byte):
    return [byte >> 4, byte & 15]


def as_byte(pieces, width):
    value = 0
    for p in pieces:
        value = value << width | p
    return value


@pytest.mark.parametrize("lag", [0, 29])
@pytest.mark.parametrize("four", [False, True])
@pytest.mark.parametrize("write", [False, True])
def test_every_length_on_the_wire(write, four, lag):
    """Data of 0 to 9 bytes. With a twelve-bit header a four-bit piece of the
    data never lies across two of the 32-bit words the host puts; a PIO
    machine would send such a piece short and fill it with zeros. Lengths 3
    to 9 take two and three words, so a header of another length shows here
    (ten bits was the first try, and it failed against the Verilog)."""
    rng = random.Random(1000 * write + 100 * four + lag)
    for data in range(10):
        answers = [rng.randrange(16) for _ in range(8 + 8 * data + 2)]
        wire = Wire(answers, lag)
        tx = bytes([rng.randrange(128) | (0x80 if write else 0)] + [rng.randrange(256) for _ in range(data)])
        rx = (wire.port.xfer_nibble if four else wire.port.xfer)(tx)
        per_byte = 2 if four else 8
        assert len(wire.seen) == 8 + per_byte * data, "SCK cycles"
        assert not any(wire.sck_while_idle), "SCK moved while the chip was not selected"
        assert [s & 1 for s in wire.seen[:8]] == bits_of(tx[0]), "the command byte, on MOSI"
        assert rx[0] == as_byte([g >> 3 for g in wire.given[:8]], 1), "the status byte, from MISO"
        body_seen, body_given = wire.seen[8:], wire.given[8:]
        for i in range(data):
            seen = body_seen[i * per_byte:(i + 1) * per_byte]
            given = body_given[i * per_byte:(i + 1) * per_byte]
            if write:
                want = halves_of(tx[1 + i]) if four else bits_of(tx[1 + i])
                assert [s & (15 if four else 1) for s in seen] == want, f"byte {i} of {data} written"
            elif four:
                assert rx[1 + i] == as_byte(given, 4), f"byte {i} of {data} read"
            else:
                assert rx[1 + i] == as_byte([g >> 3 for g in given], 1), f"byte {i} of {data} read"


def test_one_transaction_after_another():
    """The machine is left ready: what is over of the last word is thrown
    away, and the byte of zeros has been taken."""
    rng = random.Random(7)
    wire = Wire([rng.randrange(16) for _ in range(400)], lag=3)
    for tx, four in ((b"\x05\0\0\0\0", False), (bytes([0x91, 1, 2, 3, 4, 5, 6, 7, 8]), True), (b"\x7f", False),
                     (bytes([0x11, 0, 0, 0, 0]), True), (bytes([0x85, 0xDE, 0xAD, 0xBE, 0xEF]), False)):
        before = len(wire.seen)
        (wire.port.xfer_nibble if four else wire.port.xfer)(tx)
        seen = wire.seen[before:]
        assert as_byte([s & 1 for s in seen[:8]], 1) == tx[0]
        assert len(seen) == 8 + (2 if four else 8) * (len(tx) - 1)
        assert wire.sim.bus.read(R.FLEVEL) & 0xFF == 0      # both FIFOs of the machine are empty


# --- frame() and line3() ------------------------------------------------------

def test_frames():
    assert pio_port.frame(b"\x05", False) == ([0, 0x05300000], pio_port.NO_DATA)
    assert pio_port.frame(b"\x05\0\0\0\0", False) == ([31, 0x05000000], pio_port.READ)
    assert pio_port.frame(b"\x05\0\0\0\0", True) == ([7, 0x05000000], pio_port.READ)
    assert pio_port.frame(b"\x85\x12\x34\x56\x78", False) == ([31, 0x85212345, 0x67800000], pio_port.WRITE_1)
    assert pio_port.frame(b"\x85\x12\x34\x56\x78", True) == ([7, 0x85112345, 0x67800000], pio_port.WRITE_4)
    # ten bytes: 92 bits and four of padding
    words, _ = pio_port.frame(bytes([0x85] + [0xFF] * 9 + [0xF0]), True)
    assert words == [19, 0x851FFFFF, 0xFFFFFFFF, 0xFFFFFF00]
    for data in range(40):              # always at least one bit of padding: the machine's last `out` never waits
        for four in (False, True):
            words, _ = pio_port.frame(bytes([0x80] + [0xFF] * data), four)
            assert len(words) == 1 + (12 + 8 * data) // 32 + 1 and words[-1] & 1 == 0
            assert len(pio_port.frame(bytes(1 + data), four)[0]) == 2       # a read sends no data


def test_line3():
    # eight samples of four lines in four bytes; bit 3 of each sample is MISO
    assert pio_port.line3([0x80, 0x08, 0x88, 0x00]) == 0b10011100
    assert pio_port.line3([0x77, 0x77, 0x77, 0x77]) == 0
    assert pio_port.line3([0xFF] * 4) == 0xFF


UPY = r"""
import sys, json
sys.path.insert(0, sys.argv[1]); sys.path.insert(0, sys.argv[1] + "/board")
import pio_port
out = []
with open(sys.argv[2]) as f:           # a file: this MicroPython stops on an argument of over 255 characters
    cases = json.load(f)
for tx, four in cases:
    words, mode = pio_port.frame(bytes(tx), four)
    put = []
    answers = [(7 * i + 3) & 255 for i in range(5 + 4 * len(tx))]
    port = pio_port.PioPort(put.append, lambda: answers.pop(0), lambda level: put.append(-1 - level))
    rx = (port.xfer_nibble if four else port.xfer)(bytes(tx))
    out.append([words, mode, put, list(rx)])
print(json.dumps(out))
"""


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_the_same_under_micropython(tmp_path):
    """frame(), line3() and PioPort give the same under MicroPython as here:
    the same words put, chip select moved at the same places, the same
    bytes made of what was got."""
    rng = random.Random(3)
    cases = [[[rng.randrange(256) for _ in range(1 + n)], bool(four)] for n in range(10) for four in (0, 1)]
    script = tmp_path / "upy.py"
    script.write_text(UPY)
    (tmp_path / "cases.json").write_text(json.dumps(cases))
    r = subprocess.run(["micropython", str(script), str(SW), str(tmp_path / "cases.json")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    there = json.loads(r.stdout)
    for (tx, four), got in zip(cases, there):
        words, mode = pio_port.frame(bytes(tx), four)
        put = []
        answers = [(7 * i + 3) & 255 for i in range(5 + 4 * len(tx))]
        port = pio_port.PioPort(put.append, lambda: answers.pop(0), lambda level: put.append(-1 - level))
        rx = (port.xfer_nibble if four else port.xfer)(bytes(tx))
        assert got == [words, mode, put, list(rx)]


# --- connect(), with stand-ins for MicroPython's rp2 and machine ---------------

class _Line:
    def __init__(self, text):
        self.text = text

    def side(self, value):
        self.text += f" side {value}"
        return self

    def __getitem__(self, delay):
        self.text += f" [{delay}]"
        return self


def _stand_ins(record):
    rp2 = types.ModuleType("rp2")

    class PIO:
        OUT_LOW, SHIFT_LEFT, SHIFT_RIGHT = "low", "left", "right"

    def asm_pio(**settings):
        record["settings"] = settings

        def decorate(fn):
            lines = []

            def ins(name):
                def call(*args):
                    line = _Line(f"{name} " + ", ".join(str(a) for a in args))
                    lines.append(line)
                    return line
                return call

            def jmp(*args):
                line = _Line("jmp " + " ".join(str(a) for a in args))
                lines.append(line)
                return line
            words = dict(out=ins("out"), in_=ins("in"), set=ins("set"), nop=ins("nop"), jmp=jmp,
                         label=lambda name: lines.append(_Line(name + ":")),
                         wrap_target=lambda: lines.append(_Line(".wrap_target")),
                         wrap=lambda: lines.append(_Line(".wrap")),
                         pins="pins", x="x", y="y", null="null", x_dec="x--", y_dec="y--", not_x="!x")
            types.FunctionType(fn.__code__, {**fn.__globals__, **words})()
            text = ".program host_port\n.side_set 1\n" + "\n".join(line.text for line in lines)
            record["text"] = text
            return [list(assemble_one(text).instructions)]
        return decorate

    class StateMachine:
        def __init__(self, number, program, **how):
            record["machine"] = (number, how)

        def active(self, on):
            record["active"] = on

        def put(self, word):
            raise AssertionError("no transaction is made by connect()")
        get = put

    class Pin:
        OUT, IN, PULL_DOWN = "out", "in", "down"

        def __init__(self, number, mode=None, pull=None, value=None):
            self.number = number
            record.setdefault("pins", []).append((number, mode, pull, value))

        def value(self, level):
            pass
    rp2.PIO, rp2.asm_pio, rp2.StateMachine = PIO, asm_pio, StateMachine
    machine = types.ModuleType("machine")
    machine.Pin = Pin
    return rp2, machine


def test_connect(monkeypatch):
    record = {}
    rp2, machine = _stand_ins(record)
    monkeypatch.setitem(sys.modules, "rp2", rp2)
    monkeypatch.setitem(sys.modules, "machine", machine)
    host = pio_port.connect(spi_hz=2000000, clk_hz=24000000)
    assert host.bus.xfer_nibble is not None
    # the program in MicroPython's words is the program that was simulated (connect() itself checks the words)
    assert tuple(assemble_one(record["text"]).instructions) == pio_port.WORDS
    assert record["settings"] == dict(sideset_init="low", out_init=("low",) * 4, out_shiftdir="left",
                                      in_shiftdir="left", autopull=True, pull_thresh=32,
                                      autopush=True, push_thresh=8)
    number, how = record["machine"]
    assert number == 0 and how["freq"] == pio_port.SM_CLOCKS_PER_SCK * 2000000
    assert (how["sideset_base"].number, how["out_base"].number, how["in_base"].number) == (18, 19, 13)
    assert record["active"] == 1
    assert (17, "out", None, 1) in record["pins"]                       # chip select starts high
    assert [p for p in record["pins"] if p[1] == "in"] == [(n, "in", "down", None) for n in (13, 14, 15, 16)]
    with pytest.raises(ValueError):
        pio_port.connect(spi_hz=4000000, clk_hz=24000000)               # faster than clk / 8


def test_connect_refuses_another_program(monkeypatch):
    record = {}
    rp2, machine = _stand_ins(record)
    monkeypatch.setitem(sys.modules, "rp2", rp2)
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setattr(pio_port, "WORDS", pio_port.WORDS[:5] + (0x6022,) + pio_port.WORDS[6:])
    with pytest.raises(RuntimeError):
        pio_port.connect()


# --- check(): the wires counted, on one line and on four -----------------------

def test_the_echo_program():
    echo = assemble_one(".program echo\nagain:\n pull block\n mov isr, osr\n push block\n jmp again")
    assert echo.instructions == pio_port.ECHO.instructions
    assert (echo.wrap_target, echo.wrap) == (pio_port.ECHO.wrap_target, pio_port.ECHO.wrap)


def test_check_on_the_model():
    sim = Sim(spi=True)
    sim.bus.write(R.SYSCFG, 1 << R.SYSCFG_HOSTNIB_W_LSB)        # as the caller had it
    lines = []
    assert pio_port.check(sim.host, rounds=10, say=lines.append)
    assert lines == ["1 line: 0 of 40 words wrong", "4 lines: 0 of 40 words wrong"]
    assert sim.bus.read(R.SYSCFG) == 1 << R.SYSCFG_HOSTNIB_W_LSB
    assert sim.bus.read(R.CTRL) & 15 == 0


def test_check_tells_a_fault_on_the_extra_wires():
    """One of the three lines that only a four-line read uses is stuck low:
    one line passes, four do not, and the first wrong word is shown."""
    sim = Sim(spi=True)
    whole = sim.bus.xfer_nibble

    def stuck(tx):
        rx = bytearray(whole(tx))
        if not tx[0] & 0x80:
            for i in range(1, len(rx)):
                rx[i] &= 0xDD                                   # bit 1 of every half byte
        return rx
    sim.bus.xfer_nibble = stuck
    lines = []
    assert not pio_port.check(sim.host, rounds=10, say=lines.append)
    assert lines[0] == "1 line: 0 of 40 words wrong"
    assert lines[1].startswith("4 lines: ") and "; the first: sent " in lines[1]
    wrong = int(lines[1].split()[2])
    assert 30 <= wrong <= 40                                    # a random word has one of those eight bits set, nearly always
