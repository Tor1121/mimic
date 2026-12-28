"""Replay selected pin findings on the synchronous reference bus.

Clock numbers start just after CTRL. No model state is assigned directly.
Assertions record the observed behaviour, including the counterexamples.
"""
from mimic.model import Mimic
from mimic.store import MimicStore


def program(chip, mask, words):
    chip.write(0x0F, mask << 8)
    for word in words:
        chip.write(0x10, word)


def watchdog(clear):
    chip = Mimic()
    chip.write(0x6A, 64)
    chip.write(6, 1)
    chip.write(0x12, 12)
    chip.write(0x25, (2 << 26) | (2 << 5))
    chip.write(0x20, 4 << 16)
    chip.write(0x2E, 1)
    chip.write(0x28, 0x40090000)
    program(chip, 1, [0xC120, 0x2080, 0xE001, 3, 0xE002, 5])
    program(chip, 2, [0xA042 | ((clear - 2) << 8), 0xC040, 2])
    chip.write(0, 0x133)
    fires = []
    for t in range(1, 32):
        chip.step(int(t >= 14))
        if chip.last[0].wdt_fire:
            fires.append(t)
        if clear == 6 and t == 9:
            sm = chip.sm[0]
            assert (sm.phase, sm.delay, sm.wdt_cnt) == (False, 0, 1)
    print("model IRQ clear", clear, "watchdog clocks", fires, "pad", chip.pad_out >> 2)
    assert fires == ([13] if clear == 6 else [])
    assert chip.pad_out >> 2 == (2 if clear == 6 else 1)


def divider(landing):
    chip = Mimic()
    chip.write(0x6A, 64)
    chip.write(0, 16)
    chip.write(0x20, 0x38000)
    chip.write(0x12, 1)
    program(chip, 1, [0xE001, 0xE000])
    chip.write(0x21, 1 << 12)
    chip.write(0, 0x101)
    ticks = []
    for t in range(1, 341):
        chip.step(bus=("w", 0x20, 0) if t == landing - 1 else None)
        if chip.last[0].evaluated and t >= 332:
            ticks.append(t)
    print("model divider ticks", ticks)
    assert ticks == ([333, 336, 337] if landing == 333 else [333])


def handoff():
    chip = Mimic()
    for base in (0x20, 0x30):
        chip.write(base + 5, (3 << 26) | (24 << 5))
        chip.write(base + 8, 0x1000)
    chip.write(0x61, 1)
    chip.write(0x62, 9)
    chip.write(0x18, 0x404)
    program(chip, 1, [0x2080, 0xE001, 0x4061, 0xE000, 4])
    program(chip, 2, [0x2080, 0xE005, 0xA042, 0xE005, 0x4061, 5])
    chip.write(0, 3)
    for t in range(1, 9):
        chip.step(1, ("w", 0x63, 1) if t == 4 else None)
        if t == 4:
            assert chip.crc_owner == 0 and chip.crc_route == 0
        if t == 6:
            assert chip.crc_owner == 1 and chip.crc == 2
    print("model handoff", chip.crc_reg)
    assert chip.crc_reg == 4


def page():
    chip = MimicStore()
    for addr, word in [(0x1B, 32)] + [(0x1C, w) for w in [0xE021, 0xA001] + [2] * 30]:
        chip.step(bus=("w", addr, word))
        chip.step()
    for addr, word in [(0x22, 0xE0000), (0x26, 0x81234567), (0x1D, 1)]:
        chip.step(bus=("w", addr, word))
        chip.step()
        chip.step()
    for _ in range(110):
        chip.step()
    print("model disabled page load", hex(chip.sm[0].osr))
    assert chip.swaps == 1 and chip.sm_enable == 0
    assert chip.sm[0].osr == 0x81234567 and chip.fifo[0].tx_empty


if __name__ == "__main__":
    for when in (4, 6, 8):
        watchdog(when)
    divider(332)
    divider(333)
    handoff()
    page()
