# SPDX-License-Identifier: Apache-2.0
"""Play three colour planes and one clock from unmodified SDK instructions."""
from functools import lru_cache
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig


DIGESTS = {
    "scanvideo": "ff074429b95377627cd852ab6dd5e52f9f6702b89576f80c0a29bb8a255ce5a6",
    "timing": "d7d4379f6d7f1ffc954feea4265d0468e5c93dadd49f0602f9d446ac4f61b62b",
}
WIDTH = 13
CLOCK = 14
# (start slot, byte, opaque). Colour and timing use different pins.
PLANES = (
    tuple((i, i + 1, True) for i in range(WIDTH)),
    ((0, 0x82, True), (2, 0x8a, False), (5, 0x85, True), (10, 0x87, False)),
    ((0, 0x59, False), (3, 0x50, True), (6, 0x52, False), (8, 0x51, True), (10, 0x56, False)),
)


@lru_cache(None)
def programs(file):
    """Check the external files, instructions and labels before programming."""
    path = Path(os.environ["PIO_THIRD_PARTY"]) / f"pico-extras__{file}.pio"
    assert sha256(path.read_bytes()).hexdigest() == DIGESTS[file]
    progs = assemble(path.read_text())
    official = json.loads(subprocess.check_output([os.environ["PIOASM"], "-o", "json", path]))
    assert list(progs) == [p["name"] for p in official["programs"]]
    for p in official["programs"]:
        obj = progs[p["name"]]
        assert obj.instructions == [int(i["hex"], 16) for i in p["instructions"]]
        assert (obj.wrap_target, obj.wrap, obj.origin) == (p["wrapTarget"], p["wrap"], p["origin"])
        assert obj.public == p["publicLabels"]
    return progs


def plane_words(labels, plane, alpha, sdk=False):
    """Halfword command stream, using the published entry points at origin 0."""
    if plane == 0:
        words = [labels["raw_run"], 1, WIDTH - 3, *range(2, WIDTH + 1)]
    else:
        words = []
        runs = PLANES[plane]
        for (start, value, visible), (end, _, _) in zip(runs, runs[1:] + ((WIDTH, 0, False),)):
            colour = (value & ~(1 << alpha)) | (int(visible) << alpha)
            length = end - start
            if sdk and length == 2:
                words.extend([labels["raw_2p"], colour, colour])
            else:
                # After OUT PINS come OUT X, count + 1 jumps and a dispatch.
                # The stock xscale 1 image doubles the jump and dispatch time.
                count = length - 3 if sdk else 2 * length - 4
                assert count >= 0
                words.extend([labels["color_run"], colour, count])
    if len(words) % 2:
        words += [labels["end_of_scanline_ALIGN"]]
    else:
        words += [labels["end_of_scanline_skip_ALIGN"], 0]
    return [low | (high << 16) for low, high in zip(words[::2], words[1::2])]


def expected(mode, alpha=5, sdk=False):
    """Compose the input runs by priority without looking at a PIO trace."""
    hold = mode in ("both", "sticky")
    mask = mode in ("both", "inline")
    pixels = []
    for slot in range(WIDTH):
        value = None
        for plane, runs in enumerate(PLANES):
            start, byte, visible = max(r for r in runs if r[0] <= slot)
            end = min((s for s, _, _ in runs if s > start), default=WIDTH)
            written = start == slot or (sdk and end - start == 2)
            if (hold or written) and (not mask or visible):
                if plane and alpha < 8:
                    byte = (byte & ~(1 << alpha)) | (int(visible) << alpha)
                value = byte
        pixels.append(value)
    return bytes(pixels)


def wave(mode, alpha=5, sdk=False):
    """Post-edge values from first timing state through the last normal tick."""
    pixels = expected(mode, alpha, sdk)
    for i in range(71):
        lines = 2 if i < 32 else 7 if i < 58 else 0
        byte = 0 if i < 33 else pixels[min((i - 33) // 2, WIDTH - 1)]
        yield ((i & 1) << CLOCK) | (lines << 8) | byte


def arm(host, variant, mode, alpha=5, sdk=False):
    """Writes only. One CTRL write at the end starts all four machines."""
    assert mode in ("control", "sticky", "inline", "both")
    assert variant in (0, 1) and 0 <= alpha < 16
    video = list(programs("scanvideo").values())[variant]
    words = list(video.instructions)
    if sdk:
        # The published driver sets these delay fields to one at xscale 1.
        # The raw1p_2cycle variant requires xscale >= 2.
        assert variant == 0
        for label in ("delay_a_1", "delay_b_1", "delay_f_1"):
            words[video.public[label]] |= 1 << 8
    timing = programs("timing")
    sync = timing["video_htiming"]
    if mode != "control":
        host.pio_compat()
    # Set the physical bus directions before any machine holds an output.
    for base in (0, 4):
        host.bus.write(R.sm_reg(0, R.SM_PINCTRL), SMConfig().set_set_pins(base, 4).pinctrl)
        host.sm_exec(0, isa.encode_set(isa.SET_PINDIRS, 15))
    host.load_program(words, (0, 1, 2))
    host.load_program(sync, 3)
    for sm in range(3):
        cfg = SMConfig.for_program(video).set_out_pins(0, 8)
        cfg.set_out_shift(True, True, 32).set_fifo_join("tx")
        # Use identical EXECCTRL words in the control and complete trials.
        if mode == "control":
            cfg.execctrl |= (1 << 17) | ((1 << 18) | (alpha << 19) if sm else 0)
        else:
            cfg.set_out_special(mode != "inline", sm != 0 and mode != "sticky", alpha if sm else 0)
        host.sm_init(sm, cfg, video.public["entry_point"])
        data = plane_words(video.public, sm, alpha, sdk)
        assert len(data) == (8, 7, 8)[sm]
        for word in data:
            host.put(sm, word)
    cfg = SMConfig.for_program(sync).set_out_pins(8, 3).set_sideset_pins(CLOCK)
    host.sm_init(3, cfg.set_out_shift(True, True, 32), sync.public["entry_point"])
    # OUT EXEC dispatches IRQ 4, OUT X times a state, OUT PINS marks it.
    states = timing["video_htiming_states"].instructions
    for length, lines, state in ((16, 2, 3), (WIDTH, 7, 2), (8, 0, 3)):
        host.put(3, (lines << 29) | ((length - 3) << 16) | states[state])
    host.enable_in_sync(15)


def check_trace(out, oe, mode, alpha=5, sdk=False):
    """Locate the first timing state and check every level and direction."""
    first = next(i for i, v in enumerate(out) if v & 0x700)
    want = list(wave(mode, alpha, sdk))
    assert out[:first] in ([], [0, 1 << CLOCK] * 2)
    assert out[first:first + len(want)] == want
    # With the timing FIFO empty, the last high side-set holds on a stall.
    tail = out[first + len(want):]
    assert tail and tail == [want[-1] | (1 << CLOCK)] * len(tail)
    assert oe == [0xff] * len(out)
    got = bytes(v & 255 for v in out if v & 0x4700 == 0x4700)
    assert got == expected(mode, alpha, sdk)
    return got
