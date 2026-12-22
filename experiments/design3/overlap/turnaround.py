# SPDX-License-Identifier: Apache-2.0
"""Optional short-gap token matching and extended ACK window on CheckedUDP."""
from pathlib import Path

from checked_udp import CheckedUDP, pages
from mimic.asm import assemble


GATE = assemble(Path(__file__).with_suffix(".pio").read_text())["timed_gate"]
ACK_TIMEOUT = 67


class TimedUDP(CheckedUDP):
    """Same checksum, payload and retry logic. Use on a freshly reset chip.

    Load the next token's constants while the previous reply is
    still on the bus. A longer ACK window accommodates propagation.
    """
    def __init__(self, host, address=44, endpoint=1, format="linux"):
        if format != "linux":
            raise ValueError("expected the application reply format")
        image = pages()
        self.install(host, address, endpoint, image[0], image, sender=GATE,
                     encoder=image[9], prefetch=True, ack_timeout=ACK_TIMEOUT)
