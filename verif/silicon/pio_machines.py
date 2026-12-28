# Bare Pico W only. PIO0 and GPIO2/3 must be unused.
# Stream readings to stdout. No model or predictions on the board.
from machine import mem32, freq
from time import sleep_us

B = 0x50200000
SM = B + 0xc8
COUNT = 2048
NOP = 0xa042
DIVS = (256, 384, 512, 576, 768, 1024, 1280)
# Optional one-bit side-set. Bits 10:8 remain for delay.
LOW, HIGH = 0x1000, 0x1800


def case(k):
    # Each tuple holds start, pin, side_pindir, divider in 256ths,
    # shiftctrl, EXEC child, TX words and program (excluding halt).
    if k == -1:
        return [(start, pin, 0, 256, 0, NOP, (), [0xe001])
                for start, pin in ((1, 2), (16, 3))]
    state = k + 1

    def pick(n):
        nonlocal state
        state = (1664525 * state + 1013904223) & 0xffffffff
        return (state * n) >> 32

    pick(1)  # mix adjacent case numbers before selecting the flag
    flag = pick(8)
    shared = pick(2)
    pair = []
    for i in range(2):
        pin = 2 if shared else 2 + i
        dirs = not shared and pick(2)
        div = DIVS[pick(len(DIVS))]
        rel = pick(2)
        idx = (16 | (flag & 4) | ((flag - i) & 3)) if rel else flag
        auto_in, auto_out = pick(2), pick(2)
        shift = (auto_in << 16 | auto_out << 17 | pick(2) << 18 |
                 1 << 19 | 4 << 20 | 1 << 25)
        tx = (pick(65536), pick(65536), pick(65536))
        child = (0xe000 | pick(2)) if pick(2) else (0xe040 | pick(32))
        child |= pick(3) << 8
        # Disable output only while driving zero. Re-enable before data.
        words = [NOP | LOW, NOP | HIGH] if dirs else []
        if not i:
            words += [0xc020 | idx | HIGH | pick(3) << 8, 0xe001]
        else:
            words += [NOP | pick(3) << 8, 0xe000, 0x20c0 | idx]
        # WAIT 1 IRQ consumes the request. Each machine also uses a
        # private flag away from the handshake, in either addressing mode.
        other = (flag + 1 + i) & 7
        if pick(2):
            other = 16 | (other & 4) | ((other - i) & 3)
        blocks = [[0xc000 | other, 0xc040 | other],
                  [0xa081],                         # mov exec, x
                  [0xe040 | pick(32), 0xa002],       # set y / mov pins,y
                  [0x4044] + ([] if auto_in else [0x8020]),
                  ([] if auto_out else [0x80a0]) + [0x6001]]
        while blocks:
            for op in blocks.pop(pick(len(blocks))):
                side = 0 if dirs else (0, 0, LOW, HIGH)[pick(4)]
                words.append(op | side | pick(3) << 8)
        if dirs and len(words) <= 12 and pick(2):
            words += [0xe000, NOP | LOW]
        pair.append((1 + 15*i, pin, dirs, div, shift, child, tx, words))
    return pair


def setup(i, config):
    start, pin, dirs, div, shift, child, tx, words = config
    r = SM + 24*i
    ins = r + 16
    # Wrap from last word back to a self-jump just below entry.
    assert len(words) <= 14
    for j, word in enumerate([start] + words):
        mem32[B + 0x48 + 4*(start+j)] = word
    mem32[r] = div << 8
    mem32[r + 4] = 1 << 30 | dirs << 29 | (start + len(words)) << 12 | start << 7
    mem32[r + 8] = 1 << 31
    mem32[r + 8] = 0
    mem32[r + 20] = 2 << 29 | 1 << 26 | 1 << 20 | pin << 10 | pin << 5 | pin
    mem32[B] = 16 << i
    mem32[ins] = 0xe000
    mem32[ins] = 0xe081
    mem32[B + 16 + 4*i] = child
    mem32[ins] = 0x80a0
    mem32[ins] = 0xa027                    # mov x, osr
    mem32[ins] = 0xe040
    mem32[ins] = 0xa0e3
    mem32[B] = 16 << i                    # clear ISR and mark OSR empty
    mem32[ins] = start + 1
    mem32[r + 8] = shift
    for w in tx:
        mem32[B + 16 + 4*i] = w


def read_sm(i, levels):
    r = SM + 24*i
    rx = B + 32 + 4*i
    out = [mem32[r + 12]]
    for _ in range((levels >> (4 + 8*i)) & 15):
        out.append(mem32[rx] & 0xffffffff)
    mem32[r + 8] = 0                       # turn off automatic transfers
    for op in (None, 0xa0c1, 0xa0c2, 0xa0c7):
        if op is not None:
            mem32[r + 16] = op
        mem32[r + 16] = 0x8000
        out.append(mem32[rx] & 0xffffffff)
    for _ in range((levels >> (8*i)) & 15):
        mem32[r + 16] = 0x80a0
        mem32[r + 16] = 0xa0c7
        mem32[r + 16] = 0x8000
        out.append(mem32[rx] & 0xffffffff)
    return out


def one(pair):
    mem32[B + 48] = 255
    # Clear both latches even when both writers use GPIO2.
    mem32[SM + 20] = 2 << 26 | 2 << 5
    mem32[SM + 16] = 0xe000
    mem32[SM + 16] = 0xe083
    setup(0, pair[0])
    setup(1, pair[1])
    # SM2 wraps at 0. Eight joined RX words hold 128 consecutive samples.
    r = SM + 48
    mem32[B + 0x48] = 0x4002
    mem32[r] = 1 << 16
    mem32[r + 4] = 0
    mem32[r + 8] = 0
    mem32[r + 8] = 0x80010000
    mem32[r + 20] = 2 << 15
    mem32[B] = 64
    mem32[r + 16] = 0
    mem32[B] = 0x707
    sleep_us(20)
    mem32[B] = 0
    levels = mem32[B + 12] & 0xffffff
    out = [levels, mem32[B + 48], mem32[B + 60] & 12, mem32[B + 64] & 12, mem32[r + 12]]
    for _ in range(levels >> 20):
        out.append(mem32[B + 40] & 0xffffffff)
    return out + read_sm(0, levels) + read_sm(1, levels)


def main(ids):
    assert not mem32[B] & 15, "PIO0 busy"
    assert freq() >= 48000000
    pins = [0x40014004 + 8*p for p in (2, 3)]
    keep = [mem32[p] for p in pins]
    try:
        for p in pins:
            mem32[p] = 6
        print("# clock", freq())
        for k in ids:
            pair = case(k)
            for trial in range(2):
                print(k, trial, *one(pair))
        print("# done")
    finally:
        mem32[B] = 0
        mem32[B + 48] = 255
        for p, old in zip(pins, keep):
            mem32[p] = old


if __name__ == "__main__":
    main(range(-1, COUNT))
