# SPDX-License-Identifier: Apache-2.0
"""Exercise D3Y IRQ and side-set timing with a separate small model. No board."""
import json

from check import require
from measured import followup as d3y  # check imports the existing Pico stimuli
from rule import Bus, CTRL, Rule

MODES = ("hold", "retire", "retire-repeat", "retire-release")


class SideBus(Bus):
    """Add the D3Y instructions, one optional side bit and independent IRQ replay."""
    def __init__(self, mode, gap, pause):
        super().__init__(Rule(retire_before_wait=mode != "hold"), gap, pause)
        self.mode = mode
        self.traces = []
        self.capture = None

    def write(self, addr, value):
        # Autonomous program starts with NOP[4]. The first enabled edge
        # belongs to the clocks after CTRL, including any gap clocks.
        if addr == CTRL and value == 0x303 and self.mem[0] == 0xa442:
            require(not self.enable, "autonomous launch was already running")
            self.capture = []
            self.traces.append(self.capture)
        super().write(addr, value)

    def step(self, *args):
        was_running = self.enable == 3
        super().step(*args)
        if self.capture is not None and was_running:
            self.capture.append((self.sm[0].pc, self.sm[1].pc, self.irq, self.out, self.oe))
            if len(self.capture) == 8:
                self.capture = None

    def side(self, sm):
        require(sm is self.sm[1] and sm.mapping >> 29 == 2
                and sm.mapping >> 10 & 31 == 0 and sm.execctrl & (1 << 30), "wrong mapping")
        if sm.execctrl & (1 << 29):
            self.oe |= 1
        else:
            self.out |= 1

    def _execute(self, sm, word, via_slot, forced):
        if sm.mapping >> 29:
            if word & 0x1000:
                require(word & 0x800, "only side 1 is used")
                self.side(sm)
            word &= ~0x1800
        if word == 0xc044:             # IRQ CLEAR 4
            self.clear |= 16
            word = d3y.NOP
        elif word == 0xe080:           # SET PINDIRS, 0
            require(sm.mapping >> 26 & 7 == 1 and sm.mapping >> 5 & 31 == 0, "wrong SET")
            self.oe &= ~1
            word = d3y.NOP
        super()._execute(sm, word, via_slot, forced)

    def _issue(self, sm, enabled, tick, command):
        # SM0 evaluates first in the base model. SM1 then wins if it
        # writes this bit. A stalled WAIT 1 IRQ already retries its word.
        if enabled and tick and sm.waiting and command is None:
            require(sm.waiting == 16, "unexpected phase")
            if (self.mode in ("hold", "retire-repeat") or
                    self.mode == "retire-release" and not (self.irq & 16)):
                self.side(sm)
        super()._issue(sm, enabled, tick, command)


def evaluate(mode, gap, pause):
    b = SideBus(mode, gap, pause)
    pairs = []
    d3y.irq_side(b, lambda k,v: pairs.append((k,v)))
    require(len(pairs) == len(dict(pairs)) == 24 and len(b.traces) == 6, "unexpected D3Y body")
    checks = []
    for i, trace in enumerate(b.traces):
        plane, kind = divmod(i, 3)
        wait, irqwait = kind == 0, kind == 2
        a, c, irq, level, oe = map(list, zip(*trace, strict=True))
        require(a == [1]*5 + [2,3,3], "SM0 delay or issue moved")
        stays = wait or (irqwait and mode == "hold")
        require(c == ([4]*7 + [5] if stays else [5]*8), "SM1 PC timing")
        expected = [0]*6 + [16,0] if wait else [16]*6 + [0,0]
        require(irq == expected, "IRQ raised or cleared on wrong edge")
        repeat = wait or (irqwait and mode in ("hold", "retire-repeat"))
        at_release = repeat or (irqwait and mode == "retire-release")
        waveform = [1]*5 + [int(repeat)]*2 + [int(at_release)]
        require((oe if plane else level) == waveform and not any(level if plane else oe),
                "side-set or priority timing")
        if irqwait and not plane:
            checks = ["".join(map(str, series)) for series in [c, level]]
    return dict(pairs), checks


def audit():
    results = {}
    traces = {}
    for mode in MODES:
        rows, traces[mode] = evaluate(mode, 0, 12)
        for gap, pause in ((3, 64), (17, 93)):
            require(evaluate(mode, gap, pause) == (rows, traces[mode]), "gap affected snapshot")
        results[mode] = rows
    require(len({tuple(rows.values()) for rows in results.values()}) == 4,
            "the observations cannot separate the four models")
    for mode, reference in (("hold", "C2"), ("retire", "E1")):
        hand = d3y.predicted(mode=reference)
        require(list(results[mode].items()) == list(hand.items())[:24], "closed-form disagreement")
    return dict(mode="synthetic", rows_per_mode=24, spacings=3,
                autonomous_sm1_pc_and_level_ticks_0_to_7=traces,
                delta_from_retire={mode:sum(v != results["retire"][k] for k,v in rows.items())
                                   for mode,rows in results.items()})


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
