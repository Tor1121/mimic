# SPDX-License-Identifier: Apache-2.0
"""An exact 10 Mbit/s digital sender on one 48 MHz machine."""
from binascii import crc32
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from mimic.host import SMConfig
from mimic.store import WORDS


PROGRAM = assemble(Path(__file__).with_suffix(".pio").read_text())["solo"]


def image(bits):
    """Choose the exit that makes exactly six ticks of positive end pulse.

    The last short group has 3 to 7 data bits. Exit the regular loop
    after the third bit of that group. No patched word depends on any
    frame byte, just the number of bits modulo five.
    """
    q, r = divmod(bits, 5)
    groups = q + (r >= 3)
    words = PROGRAM.instructions.copy()
    labels = PROGRAM.public
    high = isa.encode_set(isa.SET_PINS, 1)
    if r == 3:
        for name in ("one_tail", "zero_tail"):
            words[labels[name]] = high
    if r >= 3:
        words[labels["last"]] = high
    stop = labels["stop_drive"]

    def jump(delay=0):
        return isa.encode_jmp(isa.JMP_ALWAYS, stop, delay)

    if r == 2:
        # The shipping example includes the longest exit.
        return words, groups - 1
    ending = {
        0: [isa.encode_set(isa.SET_PINS, 1, 3), isa.encode_irq(False, False, 7), jump()],
        1: [isa.encode_out(isa.OUT_PINS, 1, 1), isa.encode_set(isa.SET_PINS, 1, 1),
            isa.encode_irq(False, False, 7, 2), jump()],
        3: [jump(1)],
        4: [jump(3)],
    }[r]
    start = labels["tail"]
    words[start:start+len(ending)] = ending
    return words, groups - 1


class Solo:
    """Launch with a pulse on pad 7. Reserve SRAM [first,1024) for TX.

    Controller owns IRQ7 and SM3. For a standalone test, supply the
    body and host. With a receiver, configure the shared coder first
    in Manchester mode and pass alongside=True.
    """

    park = PROGRAM.public["quiet"]

    def __init__(self, host, body, *, alongside=False):
        self.host = host
        body = bytes(body)
        if not 60 <= len(body) <= 1514:
            raise ValueError("expected 60..1514 bytes before the checksum")
        raw = b"\x55" * 7 + b"\xd5" + body + crc32(body).to_bytes(4, "little")
        words = [int.from_bytes(raw[i:i+2], "little") for i in range(0, len(raw), 2)]
        self.words = len(words)
        self.first = WORDS - self.words
        code, self.count = image(len(raw)*8)
        if not alongside:
            host.coder_config(nrzi=False, stuff=0, manchester=True)
        cfg = SMConfig.for_program(PROGRAM)
        cfg.set_wrap(PROGRAM.public["zero_flip"], 0)
        cfg.set_in_pins(23).set_edgesync().set_clkdiv_int_frac(2, 128)
        cfg.set_set_pins(4, 2).set_out_pins(4, 2).set_sideset_pins(4)
        cfg.set_out_shift(True, True, 16).set_fifo_join("tx").set_coder()
        host.load_program(code, 3)
        host.sm_init(3, cfg, initial_pc=self.park)
        host.set_enabled(8)
        host.store_write(self.first, words)
        self.queue()

    def queue(self):
        self.host.put(3, self.count)
        self.host.stream_tx(3, self.first, self.words)
        self.host.bus.idle(24)

    def sent(self):
        host = self.host
        return (host.stream_left() == (0, False) and host.tx_empty(3)
                and host.bus.read(regs.sm_reg(3, regs.SM_ADDR)) == self.park)
