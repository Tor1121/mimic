# SPDX-License-Identifier: Apache-2.0
"""Repeated, unassisted Ethernet reports. ACK controls both rearm and PID."""
from copy import deepcopy
from pathlib import Path

from mimic import isa, regs
from mimic.asm import assemble
from reverse import PROGS, Wiring


MORE = assemble(Path(__file__).with_suffix(".pio").read_text())


def programs(format="raw"):
    """Use the same receiver and encoder. Change the two exits of take8."""
    if format == "raw":
        take = PROGS["take8"]
    else:
        from experiments.design3.link.receive_udp import receiver
        take = receiver(format)
    pages = {2: MORE["arm_ack"], 3: PROGS["expand8"], 4: MORE["consume_ack"]}
    for i in (0, 5):
        packet = pages[i] = deepcopy(take)
        code = packet.instructions
        error = packet.public["reject"]
        # Retain the side-set that releases the CRC. Save the error
        # on IRQ7 and collect another frame with the same DATA PID.
        assert code[error] == isa.encode_irq(False, False, 4, 16)
        code[error] = isa.encode_irq(False, False, 7, 16)
        code[error+1] = isa.encode_jmp(isa.JMP_ALWAYS, 0)
        code[packet.public["pack"]] = isa.encode_set(isa.SET_PINS, i+1)
        pages[i+1] = deepcopy(MORE["repeat8"])
    data1 = pages[6]
    for name, new in [("pid_lo", isa.encode_set(isa.SET_X, 23)),
                      ("pid_hi", isa.encode_set(isa.SET_X, 4)),
                      ("toggle", isa.encode_irq(True, False, 1)),
                      ("again", isa.encode_set(isa.SET_PINS, 0))]:
        data1.instructions[data1.public[name]] = new
    return pages


class Repeating(Wiring):
    """Fresh reset. One report at a time, starting with DATA0.

    Supply a new Ethernet frame only after a successful USB ACK and
    the two return page swaps. A damaged frame is skipped. The first
    damaged or absent ACK stops new reports until reset. IN polls still
    get NAK while stopped. There is no hidden retry.
    """
    def __init__(self, host, address=44, endpoint=1, format="raw"):
        pages = programs(format)
        self.install(host, address, endpoint, pages[0], pages, sender=MORE["gated"])

    def status(self):
        flags = self.host.bus.read(regs.IRQ)
        return {
            "pending": bool(flags & 64),
            "data1": bool(flags & 2),
            "bad_frame_seen": bool(flags & 128),
            "stopped": bool(flags & 16),
        }
