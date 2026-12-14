"""Two native store words per FIFO entry, including full Z80 cycle words."""
import importlib.util
from pathlib import Path

import pytest

from mimic import isa, regs as R
from mimic.sim import Sim


def test_a_pair_stays_live_until_delivered():
    chip = Sim()
    h = chip.host
    h.store_write(1023, [0x89ABCDEF], wide=True)
    assert h.store_read(1023, 2) == [0xCDEF, 0x89AB]
    assert h.store_read(1023, 1, wide=True) == [0x89ABCDEF]
    for i in range(4):
        h.put(3, i)
    h.stream_tx(3, 1023, 1, wide=True)
    assert h.stream_left() == (1, True)
    chip.run(10)
    assert h.stream_left() == (1, True)
    # The FIFO is full. Use the port to overwrite both addresses. The
    # pair already taken by the stream must still come out intact.
    h.store_write(1023, [0, 0])
    h.sm_exec(3, isa.encode_pull())
    chip.run(4)
    assert h.stream_left() == (0, False)
    assert list(chip.model.fifo[3].tx) == [1, 2, 3, 0x89ABCDEF]
    assert h.tx_full(3)
    assert chip.bus.read(R.FDEBUG) == 0


def test_no_half_entry_on_bad_count_or_restart():
    chip = Sim()
    h = chip.host
    h.store_write(2, [0x43211234, 0xFEDCBA98], wide=True)
    for count in [-1, 513]:
        with pytest.raises(ValueError):
            h.stream_tx(1, 0, count, wide=True)
    h.stream_tx(0, 0, 0, wide=True)
    chip.run(5)
    assert h.stream_left() == (0, False) and h.tx_empty(0)
    for count in (1, 3, 1023):
        chip.bus.write(R.STREAM_TX, (1 << 31) | (1 << R.STREAM_WIDE_LSB) | (count << 16))
        assert not h.stream_left()[1]
        chip.run(5)
        assert h.tx_empty(0)
    # Replace the first transfer between halves. Revert to ordinary
    # repetition after the second, while the FIFO still has room.
    h.stream_tx(0, 2, 1, wide=True)
    chip.run(1)
    h.stream_tx(0, 4, 1, wide=True)
    chip.run(3)
    h.stream_tx(0, 2, 1)
    chip.run(2)
    assert list(chip.model.fifo[0].tx) == [0xFEDCBA98, 0x12341234]


def test_a_full_turn_from_an_odd_address_and_a_stop():
    chip = Sim()
    h = chip.host
    words = [((511 - i) << 16) | (i ^ 0xAA55) for i in range(512)]
    h.store_write(1023, words, wide=True)
    h.stream_tx(0, 1023, 512, wide=True)
    assert h.stream_left() == (512, True)
    chip.run(32)
    assert h.stream_left() == (508, True)
    assert list(chip.model.fifo[0].tx) == words[:4]
    h.stream_tx(0, 1023, 0, wide=True)
    assert h.stream_left() == (0, False)
    h.sm_exec(0, isa.encode_pull())
    chip.run(10)
    assert list(chip.model.fifo[0].tx) == words[1:4]


def test_stream_the_held_out_z80_program_at_20_mhz():
    """512 cycles without host accesses. Eight fetches use the sampler's
    whole joined RX queue. The refresh addresses are in the upper word."""
    path = Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs2" / "z80" / "driver.py"
    spec = importlib.util.spec_from_file_location("heldout_z80", path)
    z80 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(z80)
    chip = Sim()
    chip.pads_in = 0xA5
    cpu = z80.Z80Bus(chip.host, div=1)
    cycles = [("fetch", 7 - i // 64) if i % 64 == 0 else
              ("mem_wr" if i % 2 else "io_wr", i % 8, (i * 31) & 255) for i in range(512)]
    words = [cpu.word(c) for c in cycles]
    chip.host.store_write(97, words, wide=True)
    begin = len(chip.out)
    chip.host.stream_tx(z80.CPU, 97, len(words), wide=True)
    chip.run(8 * len(words) + 20)

    # Each sample is half a T state. M1 and the four strobes are active low.
    at = chip.wave(z80.M1).index(0, begin)
    refresh = 0
    for c in cycles:
        op, addr = c[:2]
        if op == "fetch":
            assert [p >> 8 & 15 for p in chip.out[at:at+8]] == [addr] * 4 + [8 | refresh] * 4
            assert chip.oe[at:at+8] == [0] * 8
            refresh += 1
            strobes = [0, 5, 5, 5, 0, 1, 1, 0]
        else:
            strobes = [0, 1, 1, 9, 9, 0] if op == "mem_wr" else [0, 0, 10, 10, 10, 10, 10, 0]
            for t in range(at + 1, at + len(strobes)):
                assert chip.oe[t] == 0xFF
                assert chip.out[t] & 0xFFF == 0x800 | addr << 8 | c[2]
        assert [15 ^ (p >> 12) for p in chip.out[at:at+len(strobes)]] == strobes
        at += len(strobes)
    assert all((p >> 11) == 31 for p in chip.out[at:])
    assert not any(chip.oe[at:])
    assert chip.host.stream_left() == (0, False)
    assert cpu.idle()
    assert [chip.host.get(z80.SAMPLE) for _ in range(8)] == [0xA5] * 8


def test_pdi_long_reply():
    """Use 20 bits for the reply length in the held-out PDI transmitter.
    This turns 35 transfers of at most 15 bytes into one 512-byte reply."""
    from mimic.asm import assemble
    root = Path(__file__).resolve().parents[2] / "verif/heldout/runs2/avr_pdi"

    def load(name):
        spec = importlib.util.spec_from_file_location("wide_" + name, root / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    pdi, peer = load("driver"), load("pdi_peer")
    text = (root / "avr_pdi.pio").read_text().replace("out y, 4 ", "out y, 20 ")
    prog = assemble(text)["avr_pdi"]
    assert len(prog.instructions) == len(pdi.PROGRAM.instructions)
    chip = Sim(pads=lambda: other.pads())
    other = peer.PdiDevice(chip, guard=2, fill=lambda a: a * 31 ^ (a >> 8))
    h = chip.host
    ctl = pdi.Pdi(h, prog=prog, pdi_hz=10_000_000)
    count = 512
    chars, _ = pdi.repeat(count - 1, size=2)
    read, _ = pdi.ld(pdi.PTR_POSTINC, times=count)
    words = [pdi.word(b) for b in chars + read]
    words[-1] |= count << 12
    h.store_write(0, words, wide=True)
    h.stream_rx(0, 512, count)
    h.stream_tx(0, 0, len(words), wide=True)
    chip.run(4 * 13 * (count + 12))
    assert not other.errors and not other.collisions
    assert other.ptr == count and ctl.idle()
    assert h.stream_left(rx=True) == (0, False)
    assert [pdi.answer_char(x) for x in h.store_read(512, count)] == [
        (other.peek(i), True) for i in range(count)]
