"""Look at the CRC after releasing the unit. Count the memory reads, too."""

import pytest

from check_prefetch import drain, setup
from mimic import isa, regs as R
from mimic.drivers.ethernet import StoreEthernet
from test_ethernet_store_rx import RX, packet


@pytest.mark.parametrize("clock", [40, 48])
@pytest.mark.parametrize("mode", ["stored", "residue", "saved"])
def test_crc_used_again(clock, mode):
    from last_read import ResidueEthernet, SavedEthernet

    driver = dict(stored=StoreEthernet, residue=ResidueEthernet, saved=SavedEthernet)[mode]
    b, wire, mem, port = setup(clock, False, driver, False)
    raw = packet(65)
    b.run(wire.send(raw) + 48)
    assert b.host.crc_value() == 0xc704dd7b
    # Start another accumulation and leave it at its initial value.
    # Use only real host writes. No change to the packet in the store.
    for active in (1, 0):
        b.host.sm_exec(0, isa.encode_set(isa.SET_PINS, active))
        b.run(8)
    assert b.host.crc_value() == 0xffffffff
    # The residue reader should lose this control. The saved bit must survive.
    assert port.poll_raw() == (raw, mode != "residue")


@pytest.mark.parametrize("clock,spi", [(40, False), (48, False), (48, True)])
@pytest.mark.parametrize("observe", [True, False], ids=["observe", "replay"])
@pytest.mark.parametrize("mode", ["residue", "saved"])
def test_whole_bytes_and_prefetch(clock, spi, observe, mode):
    from last_read import ResidueEthernet, SavedEthernet

    driver = SavedEthernet if mode == "saved" else ResidueEthernet
    b, wire, mem, port = setup(clock, spi, driver, observe)
    assert port.WORDS == 761
    for case in ("even", "bad", "runt", "cut", "max", "over", "odd"):
        if spi and case in ("runt", "max", "over"):
            continue
        raw = packet(dict(even=64, runt=63, cut=82, max=1518, over=1519).get(case, 65))
        if case == "bad":
            raw = raw[:-1] + bytes([raw[-1] ^ 1])
        cut = 77 * 8 + 3 if case == "cut" else None
        bits = min(cut or len(raw) * 8, port.ROOM)
        valid = case in ("even", "max", "odd")
        ptr = b.model.ptr
        assert drain(b, wire, port, raw, cut) == (raw[:bits // 8], valid)
        b.run(4)
        if observe:
            stored = bits // 16 + 2
            read = (bits // 8 + 1) // 2
            assert not mem.early
            assert [a for a, _ in mem.writes] == list(range(stored))
            if mode == "saved":
                assert mem.writes[-1][1] == 0
            refresh = [ptr] if ptr < stored else []
            assert mem.reads == refresh + list(range(read + 1))
            mem.begin()
        assert b.host.rx_empty(0) and not b.host.stream_left(rx=True)[1]
        if case != "odd":
            port.listen()


def test_one_replacement_no_extra_slot():
    from last_read import saved

    rx = RX["ethernet_store_rx"]
    before = list(rx.instructions)
    trial = saved(rx)
    assert rx.instructions == before
    assert len(before) == len(trial.instructions) == 21
    assert trial.public == rx.public and (trial.wrap, trial.wrap_target) == (rx.wrap, rx.wrap_target)
    assert [(i, x, y) for i, (x, y) in enumerate(zip(before, trial.instructions)) if x != y] == [
        (18, 0x4002, 0xa0e0)]
    with pytest.raises(ValueError):
        saved(trial)


def test_every_tail_and_last_written_address():
    from last_read import SavedEthernet

    # The stored final word is available for read-ahead only. Refuse a
    # read of that word or a stop before its write, even for a runt.
    class Host:
        def idle(self, n):
            assert n == 1

        def read(self, reg):
            if reg == R.sm_reg(0, R.SM_DBG_OSR):
                assert not self.short
                return self.ok
            if reg == R.sm_reg(0, R.SM_DBG_X):
                return (port.ROOM - bits) & 0xffffffff
            if reg in (R.IRQ, R.sm_reg(0, R.SM_ADDR)):
                return 0
            raise AssertionError(reg)

        def stream_left(self, rx):
            assert rx
            left = port.WORDS - (bits // 16 + 2) + self.short
            return left, left > 0

        def write(self, reg, value):
            assert not self.short and (reg, value) == (R.STREAM_RX, 0)

        def store_read(self, addr, count):
            assert not self.short and addr == 0
            assert count == (bits // 8 + 1) // 2
            assert count < bits // 16 + 2 <= port.WORDS
            return [0x1234] * (bits // 16) + ([0xab << (16 - bits % 16)] if bits % 16 >= 8 else [])

    port = SavedEthernet.__new__(SavedEthernet)
    host = port.host = Host()
    host.bus = host
    port._idle = RX[port.RX_PROGRAM].public["idle"]
    for bits in range(port.ROOM + 2):
        expected = b"\x34\x12" * (bits // 16) + (b"\xab" if bits % 16 >= 8 else b"")
        for host.ok in (0xfffffffe, 1):
            port.listening = True
            host.short = True
            assert port.poll_raw() is None and port.listening
            host.short = False
            valid = host.ok == 1 and bits % 8 == 0 and 512 <= bits <= port.ROOM
            assert port.poll_raw() == (expected, valid)
            assert not port.listening
