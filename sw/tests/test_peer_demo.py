"""sw/board/peer_demo.py on the reference model: the chip against a UART
and an I2C controller that are not the chip's.

On the board those are the Pico's own (`machine.UART`, `machine.I2C`).
Here two small classes stand in for them, with the same methods, written
from the UART frame and from the I2C specification and knowing nothing of
the chip's programs: they put levels on the chip's pads clock by clock and
read what the chip does with its own.

In two of the tests every register access of the script takes `PICO`
clocks, 200 microseconds at 24 MHz, as it does from MicroPython over SPI.
(The USB device taught that on December 8: a script that passes with a
driver that takes no time can fail with a real one.) The others use a
twentieth of that, to keep them short; between the two, the script is
tried both slower and faster than the bytes on the wire."""
import pathlib
import shutil
import subprocess
import sys

import pytest

from mimic.sim import Sim

SW = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SW / "board"))

import peer_demo      # noqa: E402

CLK = 24_000_000
PICO = 4800                                # clocks for one register access from a Pico
QUICK = 240


class Desk:
    """The model behind its SPI port, with wires on four of its pads.
    cut: names of wires that are not there ("tx", "rx", "sda", "scl").
    swapped: the two UART wires are on each other's pin."""

    def __init__(self, pause=QUICK, cut=(), swapped=False):
        self.cut, self.swapped = set(cut), swapped
        self.to_chip = []                  # levels still to come on the chip's receive pad, one per clock
        self.from_chip = []                # what the chip's transmit pad did, one per clock, since the last read
        self.sda = self.scl = 1            # the controller's side of the two wires: 1 lets go, 0 pulls low
        self.i2c_seen = []                 # (SCL, SDA) on the wires, one per clock
        self.sim = Sim(pads=self._pads, spi=True)
        inner = self.sim.bus.xfer

        def xfer(tx):
            rx = inner(tx)
            self.sim.run(pause)
            return rx
        self.sim.bus.xfer = xfer
        self.host = self.sim.host

    def _pulled(self, pad):
        m = self.sim.model
        return (m.pads_oe >> pad) & 1 and not (m.pads_out >> pad) & 1

    def wire(self, name):
        """The level on an I2C wire: high unless somebody pulls it low."""
        pad = peer_demo.SDA + (name == "scl")
        mine = getattr(self, name)
        if name in self.cut:
            return mine                    # the controller sees only itself
        return int(mine and not self._pulled(pad))

    def _pads(self):
        m = self.sim.model
        tx = (m.pads_out >> peer_demo.TX) & 1 if (m.pads_oe >> peer_demo.TX) & 1 else 1
        rx = self.to_chip.pop(0) if self.to_chip else 1
        if self.swapped:
            self.from_chip.append(1)       # each side's output meets the other's output: nobody hears anything
            rx = 1
        else:
            self.from_chip.append(1 if "tx" in self.cut else tx)
            if "rx" in self.cut:
                rx = 1
        sda = 1 if "sda" in self.cut else self.wire("sda")
        scl = 1 if "scl" in self.cut else self.wire("scl")
        self.i2c_seen.append((scl, sda))
        return (rx << peer_demo.RX) | (sda << peer_demo.SDA) | (scl << (peer_demo.SDA + 1))

    def ms(self, n):
        self.sim.run(n * CLK // 1000)


class Uart:
    """A UART as machine.UART shows it: write(), read(), any(). 8N1.
    off: its clock against the nominal rate (0.02: two percent fast)."""

    def __init__(self, desk, baud, off=0.0):
        self.desk, self.cpb = desk, CLK / (baud * (1 + off))

    def write(self, data):
        t, wave = 0.0, []
        for byte in bytes(data):
            for bit in [0] + [(byte >> i) & 1 for i in range(8)] + [1]:
                t += self.cpb
                wave += [bit] * (round(t) - len(wave))
        self.desk.to_chip += wave
        return len(data)

    def _decode(self):
        """Whole frames out of what the chip's pad did; what is left of an
        unfinished one stays for the next call."""
        w, out, i = self.desk.from_chip, bytearray(), 0
        while True:
            while i < len(w) and w[i]:
                i += 1
            if i + round(9.5 * self.cpb) >= len(w):
                break
            bits = [w[i + round((k + 1.5) * self.cpb)] for k in range(9)]
            if bits[8]:                    # a stop bit: a byte
                out.append(sum(b << k for k, b in enumerate(bits[:8])))
            i += round(9.5 * self.cpb)
        del w[:i]
        return bytes(out)

    def any(self):
        self._held = getattr(self, "_held", b"") + self._decode()
        return len(self._held)

    def read(self):
        self.any()
        data, self._held = self._held, b""
        return data or None


class I2C:
    """An I2C controller as machine.I2C shows it: scan(), writeto(),
    readfrom(), readfrom_mem(). It pulls the wires low or lets them go,
    a quarter of a clock period at a time, and reads the wire, not its own
    side of it."""

    def __init__(self, desk, freq):
        self.desk, self.q = desk, max(2, round(CLK / freq / 4))

    def _set(self, sda=None, scl=None):
        if sda is not None:
            self.desk.sda = sda
        if scl is not None:
            self.desk.scl = scl
        self.desk.sim.run(self.q)

    def _start(self):
        self._set(sda=1)
        self._set(scl=1)
        self._set(sda=0)
        self._set(scl=0)

    def _stop(self):
        self._set(sda=0)
        self._set(scl=1)
        self._set(sda=1)

    def _bit(self, level):
        """One clock; returns the wire's level while the clock is high."""
        self._set(sda=level)
        self._set(scl=1)
        seen = self.desk.wire("sda")
        self._set()
        self._set(scl=0)
        return seen

    def _send(self, byte):
        for k in range(7, -1, -1):
            self._bit((byte >> k) & 1)
        return not self._bit(1)            # acknowledged: the other side holds the wire low

    def _take(self, more):
        byte = 0
        for _ in range(8):
            byte = (byte << 1) | self._bit(1)
        self._bit(0 if more else 1)
        return byte

    def _call(self, address, read):
        self._start()
        if not self._send((address << 1) | read):
            self._stop()
            raise OSError(5)               # what MicroPython raises when nobody acknowledges

    def scan(self):
        found = []
        for address in range(0x08, 0x78):
            try:
                self._call(address, 0)
                self._stop()
                found.append(address)
            except OSError:
                pass
        return found

    def writeto(self, address, data):
        self._call(address, 0)
        acks = sum(self._send(b) for b in bytes(data))
        self._stop()
        return acks

    def readfrom(self, address, n):
        self._call(address, 1)
        data = bytes(self._take(k < n - 1) for k in range(n))
        self._stop()
        return data

    def readfrom_mem(self, address, register, n):
        self._call(address, 0)
        self._send(register)
        self._call(address, 1)             # a START without a STOP before it
        data = bytes(self._take(k < n - 1) for k in range(n))
        self._stop()
        return data


def run(desk, off=0.0, **how):
    lines = []
    peer_demo._sleep_ms = desk.ms
    ok = peer_demo.run(desk.host, lines.append, clk_hz=CLK, uart_port=lambda baud: Uart(desk, baud, off),
                       i2c_port=lambda freq: I2C(desk, freq), **how)
    return ok, [line for line in lines if not line.startswith(("sha256", "peer_demo:"))]


def test_the_uart_at_a_pico_s_pace():
    """At 115,200 a byte takes 87 microseconds and a register access 200:
    the four bytes of a burst are all in the chip's FIFO before the script
    has read the first."""
    ok, lines = run(Desk(pause=PICO), parts=("uart",), bauds=(115200,))
    assert ok, lines
    assert len(lines) == 2 and all(line.endswith("correct") for line in lines), lines


def test_the_uart_both_ways_at_both_speeds():
    ok, lines = run(Desk(), parts=("uart",))
    assert ok, lines
    assert lines == [
        "UART 9600: the chip sent 12 bytes, the Pico's UART received them: correct",
        "UART 9600: the Pico's UART sent 16 bytes, the chip received them: correct",
        "UART 115200: the chip sent 12 bytes, the Pico's UART received them: correct",
        "UART 115200: the Pico's UART sent 16 bytes, the chip received them: correct",
    ]


@pytest.mark.parametrize("off", [-0.02, 0.02])
def test_the_uart_with_the_other_side_s_clock_two_percent_off(off):
    """A UART gets in step again at every start bit, so two percent between
    the two clocks is half a bit by the stop bit's end and costs nothing."""
    ok, lines = run(Desk(), off=off, parts=("uart",), bauds=(115200,))
    assert ok, lines


def test_i2c_at_a_pico_s_pace():
    ok, lines = run(Desk(pause=PICO), parts=("i2c",), freqs=(400000,))
    assert ok, lines
    assert len(lines) == 6 and all(line.endswith("correct") for line in lines), lines


def test_i2c_at_both_speeds():
    ok, lines = run(Desk(), parts=("i2c",))
    assert ok, lines
    assert lines == [
        "I2C 100 kHz: the Pico finds one device, at 0x42: correct",
        "I2C 100 kHz: the Pico wrote 4 bytes, the chip has them: correct",
        "I2C 100 kHz: the Pico read 4 bytes that the chip had ready: correct",
        "I2C 100 kHz: the Pico read register 0x10 as from a sensor: correct",
        "I2C 100 kHz: with nothing ready the Pico reads ff: correct",
        "I2C 100 kHz: nobody answers at 0x43: correct",
        "I2C 400 kHz: the Pico wrote 4 bytes, the chip has them: correct",
        "I2C 400 kHz: the Pico read 4 bytes that the chip had ready: correct",
        "I2C 400 kHz: the Pico read register 0x10 as from a sensor: correct",
        "I2C 400 kHz: with nothing ready the Pico reads ff: correct",
        "I2C 400 kHz: nobody answers at 0x43: correct",
    ]


def test_what_the_i2c_wires_carried():
    """The register read, taken off the wires by this repository's I2C
    decoder, which knows neither the chip's programs nor the controller
    above: a write of one byte, a START with no STOP before it, two bytes
    read, the first acknowledged and the last not."""
    from mimic.peers import decode_i2c
    desk = Desk()
    lines = []
    peer_demo._sleep_ms = desk.ms
    port = I2C(desk, 100000)
    desk.i2c_seen.clear()
    assert peer_demo.i2c(desk.host, lines.append, 100000, port, look=False), lines
    scl, sda = zip(*desk.i2c_seen)
    ev = decode_i2c(list(scl), list(sda))
    w, r = peer_demo.ADDRESS << 1, (peer_demo.ADDRESS << 1) | 1
    k = ev.index((0x10, True))
    assert ev[k - 2:k + 6] == ["S", (w, True), (0x10, True), "S", (r, True), (0xC0, True), (0x01, False), "P"], ev


@pytest.mark.parametrize("cut,part,says", [
    (("tx",), "uart", "the Pico's UART received nothing"),
    (("rx",), "uart", "the chip received nothing"),
    (("sda",), "i2c", "the Pico finds devices at no address"),
    (("scl",), "i2c", "the Pico finds devices at no address"),
])
def test_a_missing_wire_is_reported(cut, part, says):
    """The script is only worth running if it can fail, and says where."""
    ok, lines = run(Desk(cut=cut), parts=(part,), bauds=(115200,), freqs=(100000,), timeout=60)
    assert not ok
    assert any(says in line for line in lines), lines
    assert not any("correct" in line for line in lines if part == "i2c" and "nobody answers" not in line), lines


def test_the_uart_wires_on_each_other_s_pins():
    ok, lines = run(Desk(swapped=True), parts=("uart",), bauds=(115200,), timeout=60)
    assert not ok and len(lines) == 2 and not any("correct" in line for line in lines), lines


def test_the_first_lines_name_the_files(tmp_path, monkeypatch):
    """The printout begins with the SHA-256 of the files on the board, as
    witness.py makes them: here, of the files in the repository."""
    import hashlib
    desk, lines = Desk(), []
    peer_demo._sleep_ms = desk.ms
    monkeypatch.chdir(SW / "board")
    for name in ("mimic",):                       # on the Pico the library is beside the scripts
        if not (SW / "board" / name).exists():
            monkeypatch.setattr(peer_demo.witness, "files",
                                lambda names, log, root="": [log("sha256 %s %s" % (
                                    peer_demo.witness.digest(str(SW / "board" / n) if (SW / "board" / n).exists()
                                                             else str(SW / n)), n)) for n in names])
    peer_demo.run(desk.host, lines.append, parts=())
    assert lines[0].startswith("peer_demo: the chip at 24000000 Hz")
    named = dict(line.split()[:0:-1] for line in lines[1:])
    assert set(named) == set(peer_demo.FILES)
    for name, digest in named.items():
        path = SW / "board" / name if (SW / "board" / name).exists() else SW / name
        assert digest == hashlib.sha256(path.read_bytes()).hexdigest()[:16], name


@pytest.mark.skipif(shutil.which("micropython") is None, reason="micropython not installed")
def test_the_script_is_micropython():
    """MicroPython reads the script and its helper (its `machine` module
    is only asked for when a port is made, which this does not do)."""
    code = ("import sys; sys.path.insert(0, %r); sys.path.insert(0, %r); "
            "import peer_demo, witness; print(witness.digest(%r) is not None, peer_demo.hexs(b'\\x01\\xff'))"
            % (str(SW / "board"), str(SW), str(SW / "board" / "witness.py")))
    out = subprocess.run(["micropython", "-c", code], capture_output=True, text=True, timeout=60)
    assert out.stdout.split() == ["True", "01", "ff"], out.stdout + out.stderr
