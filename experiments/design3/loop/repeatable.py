# SPDX-License-Identifier: Apache-2.0
"""Repeated round trips on the same two ports using the store as a lookup."""
from copy import deepcopy
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from mimic.drivers.usb_device import PID, SYNC, token_word
from mimic.program import Program

from single import (ADDRESS, ENDPOINT, DM, DP, TD, RD, REPLY, PROGRAMS, PREAMBLE,
                    _levels, _paged, compare, request_prefix, symbols)

BLOCKS = assemble(Path(__file__).with_name("ongoing.pio").read_text())
PREFIX = request_prefix(b"")


def _constants(name, words, successor):
    instructions = []
    for word in words:
        # The comparator template's first 14 instructions build a word in ISR.
        instructions.extend(compare(0, word).instructions[:14])
        instructions.append(isa.encode_push())
    instructions.append(isa.encode_set(isa.SET_PINS, successor))
    assert len(instructions) <= 32
    return Program(name, instructions, wrap=len(instructions)-1)


def _last(name, destination):
    page = deepcopy(PROGRAMS[name])
    assert page.instructions[-1] >> 5 == isa.encode_set(isa.SET_PINS, 0) >> 5
    page.instructions[-1] = isa.encode_set(isa.SET_PINS, destination)
    return page


def pages(*, timer=False, variable_ip=False):
    names = {
        9: "listen_usb", 11: "interpret_reply", 12: "next_pair", 15: "arm_input",
        16: "read_report", 17: "route_header", 21: "receive_ack", 22: "next_turn",
        23: "start_in", 24: "store_tail", 25: "fcs_and_header", 27: "waveform",
        28: "play", 29: "inspect_route",
    }
    image = {page: deepcopy(BLOCKS[name]) for page, name in names.items()}
    rx = image[10] = _last("take_reply", 11)
    code = rx.instructions
    header = code.index(isa.encode_set(isa.SET_Y, 11, 26))
    code[header] = isa.encode_set(isa.SET_Y, 11, 18)  # bank A instead of B
    guard = image[9]
    branch = isa.encode_jmp(isa.JMP_ALWAYS, guard.public["fault"])
    guard.instructions.extend([branch] * (1+rx.public["length"]-len(guard.instructions)))
    image[13] = _constants("fixed_in", symbols(token_word("IN", ADDRESS, ENDPOINT)), 14)
    image[14] = _constants("ack", symbols(SYNC | PID["ACK"] << 8, 16), 15)
    image[18] = _constants("fixed_out", symbols(token_word("OUT", ADDRESS, ENDPOINT)), 19)
    image[19] = _last("encode_data", 20)
    image[20] = _last("arm_handshake", 21)
    tx = image[26] = deepcopy(PROGRAMS["send_out"])
    park = tx.labels["stop"]
    assert tx.instructions[park] == isa.encode_jmp(isa.JMP_ALWAYS, park)
    tx.instructions[park] = isa.encode_wait(1, isa.WAIT_IRQ, 5)
    tx.instructions[park+1] = isa.encode_set(isa.SET_PINS, 23)
    assert set(image) == set(range(9, 30))
    if timer:
        tx.instructions[park+1] = isa.encode_set(isa.SET_PINS, 25 if variable_ip else 30)
        if not variable_ip:
            image[30] = BLOCKS["holdoff"]
        # The live image still waits for a trigger once after power-up.
        # Only the saved page is unconditionally armed after the delay.
        for level in (0, 1):
            wait = isa.encode_wait(level, isa.WAIT_GPIO, 0)
            assert image[23].instructions[1+level] == wait
            nop = isa.encode_mov(isa.MOVD_Y, isa.MOV_OP_NONE, isa.SRC_Y)
            image[23].instructions[1+level] = nop
    if variable_ip:
        from continuation import install_repeated
        install_repeated(image, BLOCKS["holdoff"] if timer else None)
    return image


def samples():
    pairs = [(word >> k) & 3 for word in _levels(PREAMBLE+PREFIX) for k in range(0, 16, 2)]
    assert len(pairs) == 192*5
    # Each word carries five halves in chronological order, first in bits 1:0.
    return [sum(pairs[i+j] << (j*2) for j in range(5)) for i in range(0, len(pairs), 5)]


def setup(host, *, timer=False, variable_ip=False):
    """Request low during setup, USB idle J and Ethernet idle."""
    image = pages(timer=timer, variable_ip=variable_ip)
    host.manchester_rx_clock(48, follow=True)
    host.coder_config(nrzi=True, stuff=6, pair=RD, manchester=True)
    host.crc_config(0, 32, 0x04C11DB7, residue=0xC704DD7B, init_ones=True, send_inverted=True)
    host.crc_config(1, 16, 0x8005, residue=0x800D, init_ones=True, send_inverted=True)
    host.pin_match({DM: 1, DP: 1})
    host.pin_match({DM: 0, DP: 0}, second=True)

    take = image[10]
    cfg = _paged(take).set_wrap(0, 31)
    cfg.set_in_pins(28).set_jmp_pin(DP).set_coder().set_crc()
    cfg.set_set_pins(27, 5).set_sideset_pins(24)
    cfg.set_in_shift(True, False, 32).set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 0).set_status_irq(4)
    cfg.set_watchdog_ticks(take.public["length"], 29)
    host.load_program(image[9], 0)
    host.sm_init(0, cfg)

    rx = image[16]
    cfg = _paged(rx).set_tx_link().set_in_pins(DM).set_jmp_pin(30)
    cfg.set_crc().set_coder().set_set_pins(27, 5).set_sideset_pins(24)
    cfg.set_in_shift(True, True, 32).set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 1).set_status_irq(6)
    assert rx.public["reject"] == image[21].public["bad"]
    cfg.set_watchdog_ticks(rx.public["reject"], 64)
    host.load_program(image[13], 1)
    host.sm_init(1, cfg)

    cfg = _paged(image[26]).set_tx_link().set_crc()
    cfg.set_out_pins(DM, 2).set_set_pins(27, 5).set_sideset_pins(24).set_jmp_pin(DM)
    cfg.set_in_shift(True, True, 10).set_out_shift(True, False, 32)
    cfg.set_mov_status(False, 1).set_status_irq(7)
    host.load_program(BLOCKS["start_in"], 2)
    host.sm_init(2, cfg)
    host.sm_set_pins(2, 1 << DP, 3 << DM)

    cfg = _paged(image[28]).set_tx_link().set_jmp_pin(26)
    cfg.set_mov_status(False, 0).set_status_irq(7)
    cfg.set_out_pins(TD, 2).set_set_pins(27, 5)
    cfg.set_in_shift(False, False, 32).set_out_shift(True, False, 32)
    host.load_program(image[27], 3)
    host.sm_init(3, cfg)
    for index, program in image.items():
        host.store_page(index, program)
    host.store_write(64, list(reversed(samples())))
    # SM1 checks words 4 and 6 itself when identification can vary.
    checked = REPLY[:16] + REPLY[20:24] + REPLY[28:] if variable_ip else REPLY
    words = [int.from_bytes(checked[i:i+2], "little") for i in range(0, len(checked), 2)]
    host.store_write(256, list(reversed(words)))
    host.look_up(3, writes=True)
    host.enable_in_sync(15)
    host.bus.idle(640)
