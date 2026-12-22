"""Audit the word exceptions against the formats in RP2040 sections 3.4.2–10.

This finite partition says nothing about state transitions. In particular
0x9fc0 passes both ways of recognising an ordinary PULL.
"""
from collections import Counter


def exceptions(word):
    """Name every matching field, including overlapping MOV exceptions."""
    op, operand, low = word >> 13, (word >> 5) & 7, word & 31
    if op == 1 and operand % 4 == 3:
        yield "WAIT-JMPPIN"
    if op == 2 and operand == 4:
        yield "IN-4"
    if op == 2 and operand == 5:
        yield "IN-STATUS"
    if op == 4 and low:
        yield "INDEXED-FIFO"
    if op == 5:
        if operand == 3:
            yield "MOV-DIRS"
        if low % 8 == 4:
            yield "MOV-4"
        if low // 8 == 3:
            yield "MOV-3"
    if op == 6 and operand >= 4:
        yield "IRQ-7"
    if op == 7 and operand not in (0, 1, 2, 4):
        yield "SET-DEST"


def ordinary_words():
    """Construct the positive grammar by instruction, independently of the tags."""
    for timing in range(32):
        prefix = timing << 8
        for arg in range(256):
            yield prefix + arg           # JMP
            yield 0x6000 + prefix + arg  # OUT
        for value in range(32):
            for source in (0, 1, 2):
                for polarity in (0, 128):
                    yield 0x2000 + prefix + polarity + 32 * source + value
            for source in (0, 1, 2, 3, 6, 7):
                yield 0x4000 + prefix + 32 * source + value
            for action in (0, 32, 64, 96):
                yield 0xc000 + prefix + action + value
            for dest in (0, 1, 2, 4):
                yield 0xe000 + prefix + 32 * dest + value
        for mode in range(8):
            yield 0x8000 + prefix + 32 * mode
        for dest in (0, 1, 2, 4, 5, 6, 7):
            for transform in (0, 8, 16):
                for source in (0, 1, 2, 3, 5, 6, 7):
                    yield 0xa000 + prefix + 32 * dest + transform + source


if __name__ == "__main__":
    grammar = set(ordinary_words())
    tagged = {word: tuple(exceptions(word)) for word in range(65536)}
    regular = {word for word, tags in tagged.items() if not tags}
    if regular != grammar:
        raise SystemExit(f"Word partition differs at {min(regular ^ grammar):#06x}")
    if 0x9fc0 not in regular:
        raise SystemExit("The measured PULL word was incorrectly excluded")
    print(f"{len(regular)} ordinary, {65536 - len(regular)} exceptional, 0x9fc0 ordinary")
    for name, count in sorted(Counter(t for tags in tagged.values() for t in tags).items()):
        print(name, count)
