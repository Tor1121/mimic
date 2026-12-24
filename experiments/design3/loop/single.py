# SPDX-License-Identifier: Apache-2.0
"""One 48 MHz USB IN → UDP → UDP → USB OUT program, from a fresh reset."""
from binascii import crc32
from copy import deepcopy
from pathlib import Path
from struct import pack

from mimic import isa, regs
from mimic.asm import assemble
from mimic.drivers.usb_device import token_word, SYNC, PID
from mimic.host import SMConfig

from experiments.design3.report.relay import (
    _prefix, _levels, PREAMBLE, DM, DP, TD, PROGRAMS as ORIGINAL,
)

RD = 6
ADDRESS, ENDPOINT = 11, 1
TX_BASE = 832
PROGRAMS = assemble(Path(__file__).with_name("exchange.pio").read_text())


def pair(word):
    return pack("<II", word, word ^ 0xFFFFFFFF)


def request_prefix(marker=b"TX"):
    """Find a constant marker that restores the Ethernet CRC start state.

    A word and its complement have the same UDP sum for all 2**32
    choices. A bit changing at both positions has a fixed effect on
    CRC32. Choose those bits by elimination over the 32 possible effects.
    Neither report nor peer input participates in this configuration.
    """
    start = _prefix(marker + pair(0))[:-8]
    baseline = crc32(start + pair(0))
    basis = {}
    for bit in range(32):
        word = 1 << bit
        effect = baseline ^ crc32(start + pair(word))
        while effect:
            index = effect.bit_length() - 1
            if index not in basis:
                basis[index] = effect, word
                break
            e, w = basis[index]
            effect, word = effect ^ e, word ^ w
    assert len(basis) == 32
    word = 0
    while baseline:
        e, w = basis[baseline.bit_length() - 1]
        baseline, word = baseline ^ e, word ^ w
    prefix = _prefix(marker + pair(word))
    assert crc32(prefix) == 0
    return prefix


def response_prefix():
    """Reverse the MACs, IPv4 addresses and UDP ports. Both sums survive."""
    data = _prefix()
    return (data[6:12] + data[:6] + data[12:26] + data[30:34] + data[26:30] +
            data[36:38] + data[34:36] + data[38:])


REQUEST = request_prefix()
REPLY = response_prefix()
WAVE = _levels(PREAMBLE + REQUEST)
TX_WORDS = len(WAVE) + 40 + 1  # the report, complements, FCS and end pulse
assert TX_WORDS == 165 and len(REPLY) == 44


def symbols(word, bits=32):
    """Pre-encode fixed, unstuffed packets. DM is the low pin of the pair."""
    value, line, ones = 0, 2, 0
    for i in range(bits):
        if (word >> i) & 1:
            ones += 1
            assert ones < 6
        else:
            line ^= 3
            ones = 0
        value |= line << (2*i)
    return [value >> i & 0xFFFFFFFF for i in range(0, bits*2, 32)]


def compare(index, word):
    p = deepcopy(PROGRAMS["compare_header"])
    low = ((word >> 1) & 1) | ((word & 1) << 1)
    for i, value in enumerate([low] + [word >> (2+5*n) & 31 for n in range(6)]):
        assert p.instructions[2*i] == isa.encode_set(isa.SET_X, 0)
        p.instructions[2*i] = isa.encode_set(isa.SET_X, value)
    p.instructions[p.public["advance"]] = isa.encode_set(isa.SET_PINS, index+1)
    return p


def pages():
    schedule = {
        1: "request_tail", 2: "send_out", 3: "take_reply", 4: "check_reply",
        5: "pack_reply", 9: "arm_filter", 21: "compare_tail", 22: "encode_data",
        23: "arm_handshake", 24: "check_handshake",
    }
    image = {n: PROGRAMS[name] for n, name in schedule.items()}
    for offset in range(0, len(REPLY), 4):
        n = 10 + offset // 4
        image[n] = compare(n, int.from_bytes(REPLY[offset:offset+4], "little"))
    assert (max(image)+1)*32 <= TX_BASE and TX_BASE+TX_WORDS <= 1024
    return image


def _watch():
    """Both SM0 programs share a watchdog vector."""
    watch = deepcopy(PROGRAMS["watch_runs"])
    vector = PROGRAMS["take_reply"].public["length"]
    assert vector >= len(watch.instructions)
    branch = isa.encode_jmp(isa.JMP_ALWAYS, watch.public["fault"])
    watch.instructions.extend([branch] * (vector + 1 - len(watch.instructions)))
    return watch


def _transmitter():
    """Reuse the ten-half-symbol loop. IRQ2 signals end of transmission."""
    program = deepcopy(ORIGINAL["frame_tx"])
    old = isa.encode_irq(False, False, 7)
    assert program.instructions.count(old) == 1
    program.instructions[program.instructions.index(old)] = isa.encode_irq(False, False, 2)
    return program


def _paged(program):
    cfg = SMConfig.for_program(program)
    cfg.extctrl |= 1 << regs.EXTCTRL_PAGES_LSB
    return cfg


def arm(host, *, variable_ip=False):
    """Start from reset with request low, USB idle J and sliced RD low."""
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(nrzi=True, stuff=6, pair=RD, manchester=True)
    host.crc_config(0, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    host.crc_config(1, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
    host.pin_match({DM: 1, DP: 1})
    host.pin_match({DM: 0, DP: 0}, second=True)

    take = PROGRAMS["take_reply"]
    cfg = _paged(take).set_wrap(0, 31)
    cfg.set_in_pins(28).set_jmp_pin(DP).set_coder().set_crc()
    cfg.set_set_pins(27, 5).set_sideset_pins(24)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 0).set_status_irq(4)
    cfg.set_watchdog_ticks(take.public["length"], 29)
    host.load_program(_watch(), 0)
    host.sm_init(0, cfg)
    data0 = (SYNC | PID["DATA0"] << 8) << 16
    for word in symbols(token_word("OUT", ADDRESS, ENDPOINT)) + [data0]:
        host.put(0, word)

    rx = PROGRAMS["first_data"]
    cfg = _paged(rx).set_tx_link().set_in_pins(DM).set_jmp_pin(30)
    cfg.set_crc().set_coder().set_set_pins(27, 5).set_sideset_pins(24)
    cfg.set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 1).set_status_irq(6)
    assert rx.public["reject"] == PROGRAMS["check_handshake"].public["bad"]
    cfg.set_watchdog_ticks(rx.public["reject"], 64)
    host.load_program(rx, 1)
    host.sm_init(1, cfg)
    host.put(1, data0)
    host.sm_exec(1, isa.encode_pull())
    host.sm_exec(1, isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_OSR))
    host.sm_exec(1, isa.encode_set(isa.SET_X, 14))
    host.put(1, 78)
    host.sm_exec(1, isa.encode_pull())
    host.put(1, 0)  # keep STATUS clear until there is a fault

    cfg = _paged(PROGRAMS["send_out"]).set_tx_link().set_crc()
    cfg.set_out_pins(DM, 2).set_set_pins(24, 3).set_sideset_pins(27).set_jmp_pin(DM)
    cfg.set_in_shift(True, True, 16).set_host_width(32, rx_top=True)
    cfg.set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 1).set_status_irq(7)
    host.load_program(PROGRAMS["first_in"], 2)
    host.sm_init(2, cfg)
    host.sm_set_pins(2, 1 << DP, 3 << DM)
    host.sm_exec(2, isa.encode_set(isa.SET_Y, 8))
    for word in symbols(token_word("IN", ADDRESS, ENDPOINT)) + symbols(SYNC | PID["ACK"] << 8, 16):
        host.put(2, word)

    tx = _transmitter()
    cfg = SMConfig.for_program(tx)
    cfg.set_jmp_pin(26).set_mov_status(False, 0).set_status_irq(7)
    cfg.set_out_pins(TD, 2).set_set_pins(TD, 2).set_fifo_join("tx")
    cfg.set_out_shift(True, True, 16)
    host.load_program(tx, 3)
    host.sm_init(3, cfg)
    host.put(3, TX_WORDS * 4 // 5 - 1)
    image = pages()
    if variable_ip:
        from varying import install
        install(image)
    for index, program in image.items():
        host.store_page(index, program)
    host.store_write(TX_BASE, WAVE)
    host.store_write(TX_BASE+TX_WORDS-1, [0x0555])
    host.stream_rx(2, TX_BASE+len(WAVE), 40)
    host.stream_tx(3, TX_BASE, TX_WORDS)
    host.enable_in_sync(15)
