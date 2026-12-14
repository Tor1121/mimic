"""A TX word as scratch space, including the held-out AUD comparison."""
import copy
import importlib.util
from pathlib import Path
import random

import pytest

import sigrok

from mimic import isa
from mimic.asm import AsmError, assemble_one
from mimic.host import SMConfig
from mimic.sim import Sim


def test_peek_is_contextual_and_blocking_only():
    p = assemble_one(".program check\n.side_set 1\npeek: pull PEEK side 1 [3]\n jmp peek side 0")
    assert p.instructions == [isa.encode_peek(19), 0]
    assert isa.encode_peek() == 0x80A1
    assert isa.disassemble(p.instructions[0], 1) == "pull peek side 1 [3]"
    assert isa.disassemble(0x80A2) == ".word 0x80a2"
    for bad in ("push peek", "pull peek noblock", "pull ifempty peek"):
        with pytest.raises(AsmError):
            assemble_one(".program bad\n" + bad)


@pytest.mark.parametrize("enabled", [True, False])
def test_only_one_reserved_encoding_changes(enabled):
    chip = Sim()
    host = chip.host
    host.sm_init(0, SMConfig().set_tx_peek(enabled))
    host.put(0, 0xBAADF00D)
    for arg in range(256):
        if not arg & 31:             # an ordinary PUSH or PULL
            continue
        host.sm_exec(0, isa.encode_mov(isa.MOVD_OSR, isa.MOV_OP_NONE, isa.SRC_NULL))
        host.sm_exec(0, isa.encode(isa.OP_PUSHPULL, arg))
        chip.run(2)
        sm = chip.model.sm[0]
        assert sm.osr == (0xBAADF00D if enabled and arg == 0xA1 else 0)
        assert host.tx_level(0) == 1
        assert host.rx_empty(0)


def test_peek_reloads_even_when_autopull_has_filled_the_osr():
    chip = Sim()
    host = chip.host
    c = SMConfig().set_tx_peek().set_out_shift(True, True, 32)
    host.sm_init(2, c)
    host.put(2, 10)
    host.put(2, 20)
    host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_Y))  # a non-OUT can refill an empty OSR
    chip.run(2)
    assert chip.model.sm[2].osr == 10 and host.tx_level(2) == 1
    host.sm_exec(2, isa.encode_peek())
    chip.run(2)
    assert chip.model.sm[2].osr == 20 and host.tx_level(2) == 1
    host.sm_exec(2, isa.encode_out(isa.OUT_X, 32))
    host.sm_exec(2, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_Y))
    chip.run(2)
    assert chip.model.sm[2].x == 20 and host.tx_level(2) == 0


def test_two_machines_compress_and_send_aud_at_20_mhz():
    # The original uses a third machine and a second link solely to make
    # three copies. Keep the comparison and transmitter. Of its three
    # pulls, consume only the previous address and peek twice at the new one.
    path = Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs" / "aud" / "driver.py"
    spec = importlib.util.spec_from_file_location("aud", path)
    aud = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(aud)
    cmp = copy.deepcopy(aud.PROGRAMS["aud_cmp"])
    previous, current, resend = [i for i, w in enumerate(cmp.instructions) if w == isa.encode_pull()]
    assert previous == 0
    cmp.instructions[current] = cmp.instructions[resend] = isa.encode_peek()
    tx = aud.PROGRAMS["aud_tx"]

    chip = Sim()
    host = chip.host
    host.load_program(cmp, 0)
    host.sm_init(0, SMConfig.for_program(cmp).set_in_shift(True, False, 32)
                 .set_out_shift(True, False, 32).set_tx_peek())
    host.put(0, 0)
    host.load_program(tx, 1)
    host.sm_init(1, aud._tx_config(tx, 8, 12, 40e6, 20e6).set_tx_link(), initial_pc=tx.public["idle"])
    aud._start_pins(host, 1, 8, 12)
    host.set_enabled(3)
    start = len(chip.out)

    # Expect one header with SYNC high, then 1, 2, 4 or 8 nibbles with
    # SYNC low. The first comparison is with zero, including after reset.
    addresses = [0, 0xF, 0x10, 0xFF, 0x100, 0xFFFF, 0x10000, 0xFFFFFFFF, 0xFFFFFFFF]
    rng = random.Random(424)
    for _ in range(100):
        addresses.append(addresses[-1] ^ rng.getrandbits(rng.choice([4, 8, 16, 32])))
    expected = []
    before = 0
    for addr in addresses:
        host.put_blocking(0, addr, timeout=100)
        chip.run(rng.choice([0, 1, 3, 70]))
        changed = (before ^ addr).bit_length()
        header = (changed > 4) + (changed > 8) + (changed > 16)
        expected.append([0x28 + header] + [(addr >> (4 * i)) & 15 for i in range(1 << header)])
        before = addr
    chip.run(300)

    samples = [(v >> 8) & 63 for v in chip.out[start:]]
    assert all((a ^ b) & 16 for a, b in zip(samples, samples[1:]))  # no AUDCK gaps
    assert all((a & 47) == (b & 47) for a, b in zip(samples, samples[1:]) if b & 16)
    units = [v & 47 for v in samples if v & 16]
    pos = 0
    for frame in expected:
        while units[pos] == 0x23:
            pos += 1
        assert units[pos:pos + len(frame)] == frame
        pos += len(frame)
        assert units[pos] == 0x23
    assert set(units[pos:]) == {0x23}
    assert host.tx_level(0) == host.tx_level(1) == 0
    if sigrok.HAVE:
        packed = sigrok.pack(*(chip.wave(pin) for pin in (12, 13, 11, 10, 9, 8)))
        decoder = "aud:audck=0:naudsync=1:audata3=2:audata2=3:audata1=4:audata0=5"
        assert [int(x, 16) for x in sigrok.decode(packed, 40_000_000, decoder, channels=6)] == addresses
