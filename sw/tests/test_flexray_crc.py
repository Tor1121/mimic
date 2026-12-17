"""Run the held-out FlexRay transmitter without its CRC warm-up loop.

The original source and reference frame builder stay in the frozen run.
The two channels are exercised separately, as in the original trial.
"""
import importlib.util
from pathlib import Path

import pytest

from mimic.asm import assemble
from mimic.sim import Sim

HERE = Path(__file__).resolve().parents[2] / "verif" / "heldout" / "runs2" / "flexray"
spec = importlib.util.spec_from_file_location("heldout_flexray", HERE / "driver.py")
fr = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fr)


@pytest.mark.parametrize("channel", ["A", "B"])
def test_no_seed_words_on_the_wire_or_in_the_store(channel):
    # Remove SET X and the 12 turns of OUT, OUT, JMP. Give one of those
    # 37 ticks back to SET and the other 36 to the four-tick idle loop.
    before = fr.SOURCE.index("    set pins, 1")
    after = fr.SOURCE.index("    out x, 8", before)
    prog = assemble(fr.SOURCE[:before] + "    set pins, 1 [1]\n" + fr.SOURCE[after:])["flexray_tx"]
    assert len(fr.PROGRAMS["flexray_tx"].instructions) == 31
    assert len(prog.instructions) == 27

    chip = Sim()
    tx = fr.FlexRayTx(chip.host, 0, 8, channel=channel, program=prog)
    chip.host.crc_config(0, 24, fr.CRC_POLY, init=fr.CRC_INIT[channel])
    words, expected = [], []
    for i, (length, dts, idle) in enumerate([(0, 0, 11), (127, 7, 13), (2, 0, 11)]):
        frame = fr.header(123 + i, length, i) + list(range(2 * length))
        words += [len(frame) - 1, (5 - 2) << 8] + [b << 8 for b in frame] + [dts << 8, (idle - 2) << 8]
        # TxEN low for the whole frame, then TxEN and TxD high for idle.
        expected += [b for b in fr.line_bits(frame, channel, dts=dts) for _ in range(4)]
        expected += [3] * (4 * idle)

    begin = len(chip.out)
    tx.queue(words)
    chip.run(len(expected) + 200)
    pairs = [(pads >> 8) & 3 for pads in chip.out[begin:]]
    first = pairs.index(0)
    assert pairs == [3] * first + expected + [3] * (len(pairs) - first - len(expected))
    assert not tx.busy()
