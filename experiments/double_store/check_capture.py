# SPDX-License-Identifier: Apache-2.0
"""Keep a complete two-way exchange for a diagnostic reader joining later."""
import os
from random import Random

from mimic.peers_eth import Cable
from mimic.sim import Sim
from paced import encode
from pair48 import Pair48
from send import bursts, decode
from util import EXAMPLES


def test_capture():
    wide = bool(int(os.environ["WIDE"]))
    # Locally administered addresses and experimental EtherType.
    a, b = bytes.fromhex("020000000001"), bytes.fromhex("020000000002")
    tx = b + a + b"\x88\xb5" + Random(48).randbytes(1500)
    rx = a + b + b"\x88\xb5" + Random(66).randbytes(1500)
    line = Cable(sample_ns=500 / 48)

    def sample():
        return line.sample() << 6

    chip = Sim(mid=sample, pads=sample)
    host = chip.host
    if wide:
        assert host.store_banks(rx=1) == 4
    pair = Pair48(host, tx, examples=EXAMPLES)
    start = len(chip.out)
    pair.start()
    line.send(rx)
    chip.run(62000)
    (_, wave), = bursts(chip, start)
    assert decode(wave) == tx
    if wide:
        assert host.store_banks(host=1, rx=1) == 5
    assert pair.poll() == (rx, True)
    if wide:
        assert host.store_banks(rx=1) == 4
    _, words = encode(tx)
    saved = host.store_read(1024 - len(words), len(words))
    lost = sum(x != y for x, y in zip(words, saved, strict=True))
    print("TX words changed", lost, "of", len(words))
    assert lost == 0 if wide else 0 < lost <= 500
