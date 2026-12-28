"""Host.clear() promises that scripts may follow one another in any order.
So nothing a stopped script was in the middle of may reach the next one."""
import pytest

from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.sim import Sim
from mimic.store import StoreHost, STREAM_RX, STREAM_TX

CRC = assemble("""
.program crc
    set pins, 0
    set pins, 1             ; the unit on: it is this machine's now
    pull block
    set x, 7
again:
    out pins, 1
    jmp x-- again
hold:
    jmp hold
""")["crc"]


def one_byte(host, sm):
    host.crc_config(0, 16, 0x8005, init_ones=True)
    cfg = SMConfig.for_program(CRC).set_out_pins(4, 1).set_set_pins(24, 1).set_crc()
    host.load_program(CRC, sm)
    host.sm_init(sm, cfg.set_out_shift(True, False, 32))
    host.put(sm, 0xC3)
    host.set_enabled(1 << sm)


@pytest.mark.parametrize("stop", [6, 14, 21, 200])
def test_a_stopped_machine_does_not_keep_the_crc_unit(stop):
    fresh = Sim()
    one_byte(fresh.host, 1)
    fresh.run(200)
    s = Sim()
    one_byte(s.host, 0)
    s.run(stop)
    s.host.clear()
    assert not s.host.bus.read(R.CRC_CTRL) >> 16 & 7
    one_byte(s.host, 1)
    s.run(200)
    assert s.host.crc_value(16) == fresh.host.crc_value(16) == 0xFF88


def test_a_running_stream_does_not_feed_the_next_script():
    s = Sim()
    h = StoreHost(s.host.bus)
    h.store_banks(host=1, tx=1)
    h.store_write(0, range(100, 200))
    h.stream_tx(2, 0, 100)                  # machine 2 takes nothing: its queue is full, the stream waits
    h.look_up(3)
    s.run(60)
    assert h.bus.read(STREAM_TX) >> 31 and h.bus.read(STREAM_RX) >> 31
    h.clear()
    s.run(60)
    assert not h.bus.read(STREAM_TX) >> 31 and not h.bus.read(STREAM_RX) >> 31
    assert h.bus.read(R.STORE_BANK) == 0
    assert h.bus.read(R.FSTAT) == StoreHost(Sim().host.bus).bus.read(R.FSTAT)     # every queue empty
