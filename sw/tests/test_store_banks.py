"""Two frames or programs can now occupy the same addresses in different banks."""
import pytest

from eth_10base_t import frame
from mimic import regs as R
from mimic.asm import assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim
from test_ethernet_store_rx import bench, packet


@pytest.mark.parametrize("spi", [False, True])
def test_bank_switch_refills_at_the_old_pointer(spi):
    chip = Sim(spi=spi)
    h = chip.host
    assert chip.bus.read(R.STORE_BANK) == 0
    for bank in (0, 1):
        assert h.store_banks(host=bank) == bank
        h.store_write(1023, [0x1234 ^ bank, 0xBCDE ^ bank])
    chip.bus.write(R.STORE_PTR, 1023)
    chip.bus.write(R.STORE_BANK, 0)
    assert chip.bus.read(R.STORE_DATA) == 0x1234
    chip.bus.write(R.STORE_BANK, 1)
    assert chip.bus.read(R.STORE_DATA) == 0xBCDF
    chip.bus.write(R.STORE_BANK, 0x8000000E)
    assert chip.bus.read(R.STORE_BANK) == 1
    assert h.store_read(1023, 1, wide=True) == [0xBCDF1235]
    with pytest.raises(ValueError):
        h.store_banks(host=2)


def test_all_2048_words_are_distinct():
    chip = Sim()
    h = chip.host
    words = [[(i * 271 ^ (bank * 0xFFFF)) & 0xFFFF for i in range(1024)] for bank in (0, 1)]
    for bank in (0, 1):
        h.store_banks(host=bank)
        h.store_write(0, words[bank])
    for bank in (0, 1):
        h.store_banks(host=bank)
        assert h.store_read(0, 1024) == words[bank]


def test_a_stalled_pair_keeps_its_bank():
    chip = Sim()
    h = chip.host
    h.store_banks(host=1, tx=1)
    h.store_write(1023, [0x8942BADC], wide=True)
    h.store_banks(tx=1)
    h.store_write(1023, [0xFEED1111], wide=True)
    prog = assemble_one(".program drain\n pull block\n mov x, osr\n")
    h.load_program(prog, 0)
    h.sm_init(0, SMConfig.for_program(prog))
    for i in range(4):
        h.put(0, i)
    h.stream_tx(0, 1023, 1, wide=True)
    assert h.store_banks() == 2
    assert h.store_read(1023, 1, wide=True) == [0xFEED1111]
    h.set_enabled(1)
    chip.run(24)
    assert chip.bus.read(R.sm_reg(0, R.SM_DBG_X)) == 0x8942BADC
    assert h.store_banks() == 0


def test_a_page_in_progress_is_wholly_from_one_bank():
    chip = Sim()
    h = chip.host
    for bank in (0, 1):
        h.store_banks(host=bank, pages=bank)
        h.store_page(31, assemble_one(f".program set_x\n set x, {12 + bank}\n jmp 1\n"))
    h.page_load(2, 31)
    assert h.store_banks() == 8
    chip.run(120)
    h.set_enabled(1 << 2)
    chip.run(8)
    assert chip.bus.read(R.sm_reg(2, R.SM_DBG_X)) == 13
    assert h.store_banks() == 0
    h.page_load(2, 31)
    chip.run(120)
    assert chip.bus.read(R.sm_reg(2, R.SM_DBG_X)) == 12


def test_a_program_looks_up_a_byte_in_the_other_bank():
    chip = Sim()
    h = chip.host
    h.store_write(3, [0x1122])
    h.store_banks(host=1, rx=1)
    h.store_write(3, [0xABCD])
    h.look_up(2, bytes=True)
    assert h.store_banks() == 4
    prog = assemble_one(".program lookup\n set x, 7\n mov isr, x\n push block\n"
                        " pull block\n mov y, osr\n jmp 5\n")
    h.load_program(prog, 2)
    h.sm_init(2, SMConfig.for_program(prog))
    h.set_enabled(1 << 2)
    chip.run(24)
    assert chip.bus.read(R.sm_reg(2, R.SM_DBG_Y)) == 0xAB
    assert h.store_read(3, 1) == [0x1122]


def test_two_maximum_ethernet_frames_without_reading_out_the_first():
    # The shipped receiver samples at 40 MHz. Leave time to rearm it over SPI.
    chip, line, eth = bench(spi=True)
    first = packet(1518)
    second = frame(first[:14] + bytes(x ^ 0xFF for x in first[14:-4]))
    assert len(second) == len(first) == 1518
    chip.run(line.send(first) + 64)
    assert chip.host.stream_left(rx=True) == (0, False)
    eth.stop_listening()
    assert chip.host.store_banks(rx=1) == 4
    eth.listen()
    start = len(chip.out)
    clocks = line.send(second)
    prefix = chip.host.store_read(0, 32)   # SPI reads bank zero during the second frame
    spent = len(chip.out) - start
    assert 1024 < spent < clocks
    chip.run(clocks - spent + 64)
    assert chip.host.store_banks(host=1, rx=1) == 5
    assert eth.poll_raw() == (second, True)
    assert chip.host.store_banks() == 0
    saved = chip.host.store_read(0, eth.WORDS)
    assert saved[:32] == prefix
    assert saved[-1] & (1 << 14)
    assert b"".join(w.to_bytes(2, "little") for w in saved[:-2]) == first
