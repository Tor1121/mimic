"""Run the board entry point with two simulated chips and a PIO sampler.

With -p recorder the chip and the sampler are also checked against RTL.
These stand-ins check register traffic and samples, not the interpreter's
peripheral bindings or the RP2040 implementation of the instructions.
"""
from copy import deepcopy
import importlib
import sys
import time
from types import SimpleNamespace

import pytest

import prepare
import compare
from mimic import regs as R
from mimic.host import Host, SMConfig, ModelBus
from mimic.model import Mimic
from mimic.spi import SpiBus, SpiModel


class Target(ModelBus):
    """Eight system clocks per tick here, including both synchronizer clocks."""
    def __init__(self):
        super().__init__(Mimic(), self.line)
        self.recording = None

    def line(self):
        oe = self.model.pads_oe
        return 0x100 | (self.model.pads_out & oe) | (3 & ~oe)

    def write(self, addr, value):
        if addr in (R.sm_reg(i, R.SM_CLKDIV) for i in range(4)):
            assert value in (65536, compare.DIV << 16)
            value = min(value, 8 << 16)
        if addr == R.CTRL and value & 15:
            assert value >> 8 == value & 15
            self.recording = []
        super().write(addr, value)

    def _step(self, bus):
        if self.recording is not None:
            self.recording.append(self.line())
        return super()._step(bus)

    def idle(self, n):
        # Compress only host dead time. No SPI accesses during acquisition.
        super().idle(min(n, 4))


class Memory:
    """RP2040 byte addresses, shared instruction memory and GPIO overrides."""
    def __init__(self, target):
        self.target = target
        self.gpio = [5] * 8
        self.regs = {0: R.CTRL, 4: R.FSTAT, 8: R.FDEBUG, 48: R.IRQ,
                     52: R.IRQ_FORCE, 56: R.INPUT_SYNC_BYPASS}
        for i in range(4):
            self.regs[16 + 4*i] = R.sm_reg(i, R.SM_TXF)
            self.regs[32 + 4*i] = R.sm_reg(i, R.SM_RXF)
            for j in range(6):
                self.regs[200 + 24*i + 4*j] = R.sm_reg(i, j)

    def __getitem__(self, addr):
        if addr < 0x50200000:
            return self.gpio[(addr - 0x40014004) // 8]
        return self.target.read(self.regs[addr - 0x50200000])

    def __setitem__(self, addr, value):
        if addr < 0x50200000:
            self.gpio[(addr - 0x40014004) // 8] = value
            for reg, shift in ((R.PAD_OUT_INV, 8), (R.PAD_OE_INV, 12)):
                self.target.write(reg, sum(((v >> shift) & 1) << i for i, v in enumerate(self.gpio)))
            return
        offset = addr - 0x50200000
        if 72 <= offset < 200:
            self.target.write(R.IMEM_PTR, 0xf00 | ((offset - 72) // 4))
            self.target.write(R.IMEM_DATA, value)
        else:
            self.target.write(self.regs[offset], value)


def sample(lines, buf):
    """Execute the sampler words, pulling each packed word through RXF."""
    bus = ModelBus(Mimic())
    host = Host(bus)
    host.load_program([0x2287, 0x4708], 0)
    host.sm_init(0, SMConfig().set_wrap(1, 1).set_in_shift(True, True, 32).set_fifo_join("rx"))
    host.set_enabled(1)
    pos = 0
    for levels in lines:
        pop = not bus.model.fifo[0].rx_empty
        word = bus.model.step(levels, ("r", R.sm_reg(0, R.SM_RXF)) if pop else None)
        if pop:
            buf[pos:pos+4] = word.to_bytes(4, "little")
            pos += 4
            if pos == len(buf):
                return
    pytest.fail("sampler did not fill DMA buffer")


@pytest.fixture
def lab(monkeypatch):
    pico, fpga = Target(), Target()
    ram = Memory(pico)
    spi = SpiModel(fpga)
    clock = [125000000]
    cs = [1]

    def freq(value=None):
        if value:
            clock[0] = value
        return clock[0]

    class Pin:
        IN, OUT, PULL_DOWN = range(3)

        def __init__(self, n, *args, **kw):
            self.n = n

        def value(self, level=None):
            if self.n == 17:
                cs[0] = level
            else:
                assert self.n == 7
                return (pico.line() | fpga.line()) >> 7 & 1

    class SPI:
        def __init__(self, number, **kw):
            assert number == 0 and [kw[n].n for n in ("sck", "mosi", "miso")] == [18, 19, 16]

        def write_readinto(self, tx, rx):
            assert not cs[0]
            rx[:] = spi.xfer(tx)

    class DMA:
        def pack_ctrl(self, **kw):
            assert kw == dict(size=2, inc_read=False, inc_write=True, treq_sel=12)

        def config(self, read, write, count, ctrl, trigger):
            assert count * 4 == len(write) and trigger
            self.buf = write
            self.target = pico if read == 800000 else fpga
            assert ram.gpio[7] & 31 == (6 if self.target is pico else 5)
            assert not (fpga if self.target is pico else pico).model.pads_oe

        def active(self, state=None):
            if state is None:
                t = self.target
                ModelBus.idle(t, (len(self.buf) + 16) * 8)
                sample(t.recording, self.buf)
                t.recording = None
                # An arbitrarily slow stop must not change the RX result.
                ModelBus.idle(t, 400 * 8)
                return False

        def close(self):
            pass

    def state_machine(i, program, freq):
        assert i == 4 and freq in (800000, 160000)
        class SM(int):
            def active(self, on):
                pass
        return SM(freq)

    machine = SimpleNamespace(Pin=Pin, SPI=SPI, freq=freq, mem32=ram)
    rp2 = SimpleNamespace(PIO=SimpleNamespace(SHIFT_RIGHT=1, JOIN_RX=2), DMA=DMA,
                          StateMachine=state_machine, asm_pio=lambda **kw: lambda f: [[0x2287, 0x4708]])
    monkeypatch.setitem(sys.modules, "machine", machine)
    monkeypatch.setitem(sys.modules, "rp2", rp2)
    monkeypatch.setattr(time, "ticks_ms", lambda: 0, raising=False)
    monkeypatch.syspath_prepend(str(prepare.SW / "board"))
    for name in ("bench", "pico_fpga"):
        monkeypatch.delitem(sys.modules, name, raising=False)
    yield importlib.import_module("bench")
    sys.modules.pop("bench", None)
    sys.modules.pop("pico_fpga", None)
    assert ram.gpio == [5] * 8 and clock == [125000000] and cs == [1]
    assert not (pico.model.pads_oe | fpga.model.pads_oe | fpga.model.vpin_out)


ROWS = list(prepare.rows())


@pytest.mark.parametrize("row", ROWS, ids=lambda r: r["name"])
def test_recording(lab, row, tmp_path, capsys):
    batch = tmp_path / "cases.jsonl"
    batch.write_text(prepare.encoded(row) + "\n")
    lab.main(batch, 1)
    assert capsys.readouterr().out.splitlines() == [row["name"] + " same", "1 program, 0 different"]


def test_wrong_program(lab, tmp_path, monkeypatch, capsys):
    # Corrupt a real SET on the SPI path only. Leave both recordings untouched.
    batch = tmp_path / "wrong.jsonl"
    row = next(r for r in ROWS if r["name"] == "squarewave_fast")
    batch.write_text(prepare.encoded(row) + "\n")
    original = compare.collect

    def wrong(host, row, capture):
        if isinstance(host.bus, SpiBus):
            row = deepcopy(row)
            words = row["machines"][0][0]
            assert words[1] == 0xe001
            words[1] = 0xe000
        return original(host, row, capture)

    monkeypatch.setattr(compare, "collect", wrong)
    with pytest.raises(ValueError, match="comparison failed"):
        lab.main(batch, 1)
    assert "squarewave_fast Pico/FPGA tick 1 pins 03 vs 02 (xor 01)" in capsys.readouterr().out


def test_comparison():
    def diff(a, b):
        return compare.difference((a, [], 0), (b, [], 0))
    assert diff(b"\x80\x81\x80", b"\x80\x80\x81").startswith("tick 1")
    assert diff(b"\x81\x80", b"\x81").startswith("tick 1")
    assert diff(b"\x80", b"\x80\x80").startswith("tick 1")
    assert diff(b"\x00", b"\x00").startswith("lost sync")
    assert compare.difference((b"\x80", [0], 0), (b"\x80", [1], 0)).startswith("RX[0]")
    assert compare.difference((b"\x80", [], 0), (b"\x80", [], 1)).startswith("IRQ")


def test_reuse(lab, tmp_path, capsys):
    # Change pad overrides, FIFOs, CRC, pin groups and helpers without reset.
    names = ["i2c", "quadrature_encoder_substep", "library/usb_data", "library/store_ram",
             "library/usb_data", "library/hdlc_tx",
             "library/can_tx", "library/uart_rx", "library/address_match", "hello"]
    chosen = [next(row for row in ROWS if row["name"] == name) for name in names]
    batch = tmp_path / "mixed.jsonl"
    batch.write_text("".join(prepare.encoded(row) + "\n" for row in chosen))
    lab.main(batch, len(chosen))
    assert capsys.readouterr().out.splitlines()[:-1] == [n + " same" for n in names]


def test_inventory():
    text = (prepare.HERE / "README.md").read_text()
    names = [r["name"] for r in ROWS if not r["local"]]
    assert len(names) == len(set(names)) == 56
    assert all(text.count("| `" + name + "` | Yes") == 1 for name in names)
    assert len(ROWS) == 145
    for row in ROWS:
        if row["local"]:
            continue
        image = {}
        for words, offset, pc, *_ in row["machines"]:
            assert offset <= pc < offset + len(words) <= 32
            for addr, word in enumerate(words, offset):
                assert image.setdefault(addr, word) == word, row["name"]
