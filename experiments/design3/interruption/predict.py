# SPDX-License-Identifier: Apache-2.0
"""Exercise probe stimuli on the independent rule. This command never opens a capture."""
import json
from pathlib import Path
import sys

from rule import Bus, Rule

# Only the stimulus functions are called. Their hand predictions, the
# reference emulator and the measured data play no role in this program.
PICO = Path(__file__).resolve().parents[1] / "pico"
sys.path.insert(0, str(PICO))
from check_force import cases
from check_interactions import branches
from on_pico import CLK0, CMD0, CTRL, EXEC0, NOP, PC0, PC1, program


def restart_pair(rule, before=17, after=23):
    """Two identical two-position PULL NOBLOCK loops, stopped together."""
    b = Bus(rule)
    w, r = b.write, b.read

    def run(mask):
        w(CTRL, 0x30)
        for offset in (0, 24):
            w(CLK0+offset, 1 << 16)
            w(EXEC0+offset, 1 << 12)
        program(b, (0x8080, 0x8080), 0, 0)
        w(CTRL, 0x303)
        b.run(before)
        w(CTRL, 3 | mask)
        b.run(after)
        w(CTRL, 0)
        return int(r(PC0) != r(PC1))

    zero = run(0)
    w(CMD0, int(r(PC1) == 0))
    one = int(r(PC0) != r(PC1))
    return zero, one, run(16), run(32)


def delay_pair(rule):
    """Two pulses. The second can wrap only if the first delay is gone."""
    def trial(action):
        b = Bus(rule)
        w, r = b.write, b.read
        w(CLK0, 60000 << 16)
        w(EXEC0, 1 << 12)
        program(b, (NOP | 31 << 8, NOP))
        for edge in range(2):
            w(CTRL, 0x101)
            w(CTRL, 0)
            if not edge:
                if r(PC0) != 1:
                    raise ValueError("First pulse missed")
                if action is not None:
                    w(*action)
        return int(r(PC0) == 0)

    return tuple(trial(action) for action in [None, (CTRL, 16), (CMD0, NOP)])


def predict(rule=Rule(), gap=3, pause=64):
    out = {}
    for name, stimulus in [("D3X", cases), ("D3P", branches)]:
        bus = Bus(rule, gap, pause)
        rows = []
        stimulus(bus, lambda k, v: rows.append((k, v)))
        if len(rows) != len(dict(rows)):
            raise ValueError("Duplicate probe label")
        out[name] = dict(rows)
    out["timing"] = dict(enumerate(restart_pair(rule) + delay_pair(rule), 1))
    return out


if __name__ == "__main__":
    print(json.dumps(predict(), indent=2))
