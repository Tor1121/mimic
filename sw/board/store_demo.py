"""The store on the board: nothing to wire beyond the self-test.

    >>> import pico_fpga, store_demo
    >>> host = pico_fpga.connect()
    >>> store_demo.run(host)

The store is the chip's memory: 2,048 words of 16 bits in two halves of
1,024 (docs/registers.md, "The store"). This script tries each thing it does,
on the chip itself, and prints one line for each that ends in "correct" or
says what was wrong. The result is True if all five were correct.

  memory    every word of both halves is written, and only then read back,
            twice: once with a pattern in which no two neighbours are alike
            and the halves differ, once with every bit the other way round
  streams   60 words go from the store through a machine and back into the
            store at another place, with the host doing nothing in between:
            the store feeds the machine's queue, a three-instruction
            program hands each word on, and the store empties the other
            queue
  look-up   a program asks the store for the word at an address and gets it
            (docs/registers.md, "Looking up"): 24 addresses by the word and
            24 by the byte, the first and the last among them
  pages     a machine is put into a page by the host; the program in that
            page asks for another page by itself; the second page finds X
            as the first left it
  upper half  streams, look-up and pages again, all in the second half

Everything is inside the chip: no pad moves, and the script works with any
wiring that passes the self-test. The first lines printed name the files on
the board by their SHA-256 (witness.py), so that the printout can be kept
as a record.

The first four parts ran on a DE10-Standard on December 11 and 13, 2026, all
correct, when the store had one half (flow/fpga/de10_standard/README.md, "On
the board"). The second half has not been on a board. The script also runs on the
reference model behind its SPI port, with the script as slow as a Pico makes it, and MicroPython reads it
(sw/tests/test_store_demo.py).
"""
from mimic import regs as R
from mimic.host import SMConfig
from mimic.program import Program

import witness

FILES = ("store_demo.py", "pico_fpga.py", "witness.py", "mimic/host.py", "mimic/spi.py", "mimic/regs.py")

WORDS = 1024
PAGE_WORDS = 32
PAGES_BIT = 1 << R.EXTCTRL_PAGES_LSB
RUN, LOOK, BYTES = 1 << 31, 1 << R.STREAM_LOOK_LSB, 1 << R.STREAM_BYTES_LSB

# The programs, as the assembler makes them from the text beside each
# (sw/tests/test_store_demo.py assembles the text and compares).
#
#   .program hand_on        .program ask
#       pull block              pull block      ; an address, from the host
#       mov isr, osr            mov isr, osr
#       push block              push block      ; ask the store
#                               pull block      ; its answer
#                               mov x, osr
#                               irq wait 0      ; until the host has read X
HAND_ON = Program("hand_on", [0x80A0, 0xA0C7, 0x8020], wrap_target=0, wrap=2)
ASK = Program("ask", [0x80A0, 0xA0C7, 0x8020, 0x80A0, 0xA027, 0xC020], wrap_target=0, wrap=5)
#   .program first_page     .program second_page
#       set x, 21               set y, 13
#       set pins, 2             irq wait 1      ; "I am here"
#   stay:                   stay:
#       jmp stay                jmp stay
FIRST_PAGE = Program("first_page", [0xE035, 0xE002, 0x0002], wrap_target=0, wrap=2)
SECOND_PAGE = Program("second_page", [0xE04D, 0xC021, 0x0002], wrap_target=0, wrap=2)
JMP_0 = 0x0000


def pattern(seed):
    """1,024 words in which neighbours differ: a counter stirred up."""
    out, v = [], seed & 0xFFFF
    for a in range(WORDS):
        v = (v * 75 + 74) % 65537
        out.append((v ^ a) & 0xFFFF)
    return out


def store_write(bus, addr, words):
    bus.write(R.STORE_PTR, addr)
    for w in words:
        bus.write(R.STORE_DATA, w)


def store_read(bus, addr, count):
    bus.write(R.STORE_PTR, addr)
    return [bus.read(R.STORE_DATA) & 0xFFFF for _ in range(count)]


def differences(want, got, base=0, most=4):
    bad = [(base + k, w, g) for k, (w, g) in enumerate(zip(want, got)) if w != g]
    return len(bad), ", ".join("word %d: wrote %04x, read %04x" % b for b in bad[:most])


def choose_half(bus, half):
    """All four users of the store, the host included, go to one half."""
    bus.write(R.STORE_BANK, 15 * half)
    return bus.read(R.STORE_BANK) == 15 * half


def memory(host, log, seed):
    bus = host.bus
    for name, flip in (("a pattern", 0), ("the same with every bit turned round", 0xFFFF)):
        # Both halves are full before either is read. Two halves that share
        # their cells would show here.
        for half in (0, 1):
            if not choose_half(bus, half):
                log("memory: the chip did not accept half %d of the store" % half)
                return False
            store_write(bus, 0, [w ^ flip for w in pattern(seed + 9 * half)])
        for half in (0, 1):
            choose_half(bus, half)
            n, which = differences([w ^ flip for w in pattern(seed + 9 * half)], store_read(bus, 0, WORDS))
            if n:
                log("memory, half %d, %s: %d of %d words came back changed (%s)" % (half, name, n, WORDS, which))
                return False
    log("memory: 2,048 words in two halves written and read back, then again with every bit turned round: correct")
    return True


def wait_until(test, tries):
    for _ in range(tries):
        if test():
            return True
    return False


def streams(host, log, seed, tries, count=60, src=100, dst=700, sm=1):
    bus = host.bus
    words = pattern(seed + 1)[:count]
    store_write(bus, src, words)
    store_write(bus, dst, [0xFFFF ^ w for w in words])          # so that words left as they were would show
    host.load_program(HAND_ON, sm)
    host.sm_init(sm, SMConfig.for_program(HAND_ON))
    host.set_enabled(1 << sm)
    bus.write(R.STREAM_RX, dst | ((dst + count) % WORDS) << 16 | sm << 28 | RUN)
    bus.write(R.STREAM_TX, src | ((src + count) % WORDS) << 16 | sm << 28 | RUN)
    done = wait_until(lambda: not bus.read(R.STREAM_RX) >> 31, tries)
    left = (bus.read(R.STREAM_RX) >> 16) - bus.read(R.STREAM_RX) & 0x3FF
    host.set_enabled(1 << sm, False)
    bus.write(R.STREAM_TX, 0)
    bus.write(R.STREAM_RX, 0)
    if not done:
        log("streams: %d of %d words had not arrived when the script stopped waiting" % (left, count))
        return False
    n, which = differences(words, store_read(bus, dst, count), dst)
    if n:
        log("streams: %d of %d words arrived changed (%s)" % (n, count, which))
        return False
    n, _ = differences(words, store_read(bus, src, count), src)
    if n:
        log("streams: the words arrived, but %d of the words they were copied from have changed" % n)
        return False
    log("streams: %d words went out of the store, through a machine and back into it, the host silent: correct" % count)
    return True


def look_up(host, log, seed, tries, sm=0):
    bus = host.bus
    words = pattern(seed + 2)
    store_write(bus, 0, words)
    host.load_program(ASK, sm)
    asked = 0
    for by_byte in (False, True):
        top = 2 * WORDS - 1 if by_byte else WORDS - 1
        addrs = [0, top] + [(seed * 131 + k * 397) % (top + 1) for k in range(22)]
        host.sm_init(sm, SMConfig.for_program(ASK))
        bus.write(R.IRQ, 1)
        bus.write(R.STREAM_RX, sm << 28 | RUN | LOOK | (BYTES if by_byte else 0))
        host.set_enabled(1 << sm)
        for a in addrs:
            want = words[a >> 1] >> (8 * (a & 1)) & 0xFF if by_byte else words[a]
            host.put(sm, a)
            if not wait_until(lambda: bus.read(R.IRQ) & 1, tries):
                log("look-up by the %s, address %d: no answer came" % ("byte" if by_byte else "word", a))
                return False
            got = bus.read(R.sm_reg(sm, R.SM_DBG_X))
            if got != (want if by_byte else want | want << 16):
                log("look-up by the %s, address %d: the store holds %04x there and the program got %08x"
                    % ("byte" if by_byte else "word", a, want, got))
                return False
            bus.write(R.IRQ, 1)                                 # the program goes on to its next question
            asked += 1
        host.set_enabled(1 << sm, False)
        bus.write(R.STREAM_RX, 0)
    if store_read(bus, 0, WORDS) != words:
        log("look-up: the answers were right, but the store is no longer what was written")
        return False
    log("look-up: a program asked for %d addresses, by the word and by the byte, and got what the store holds: correct"
        % asked)
    return True


def pages(host, log, tries, sm=2, first=5, second=2):       # (FIRST_PAGE says `set pins, 2`: the second page is 2)
    bus = host.bus
    for page, prog in ((first, FIRST_PAGE), (second, SECOND_PAGE)):
        words = list(prog.instructions)
        store_write(bus, page * PAGE_WORDS, words + [JMP_0] * (PAGE_WORDS - len(words)))
    c = SMConfig()
    c.set_set_pins(27, 5)                                       # `set pins` names a page
    c.extctrl |= PAGES_BIT
    host.sm_init(sm, c)
    bus.write(R.IRQ, 2)
    host.set_enabled(1 << sm)
    bus.write(R.PAGE_LOAD, sm << 8 | first)                     # the host puts the machine into the first page
    arrived = wait_until(lambda: bus.read(R.IRQ) & 2, tries)
    x = bus.read(R.sm_reg(sm, R.SM_DBG_X))
    y = bus.read(R.sm_reg(sm, R.SM_DBG_Y))
    host.set_enabled(1 << sm, False)
    there = host.read_program(sm, len(SECOND_PAGE.instructions))    # (which wants the machine stopped)
    c.extctrl &= ~PAGES_BIT
    host.sm_init(sm, c)
    bus.write(R.IRQ, 2)
    if not arrived:
        log("pages: the second page never said it was there (X = %d, where the first page sets 21)" % x)
        return False
    if (x, y) != (21, 13) or there != list(SECOND_PAGE.instructions):
        log("pages: in the second page X = %d (the first page left 21) and Y = %d (the second sets 13); "
            "the machine's memory holds %s" % (x, y, " ".join("%04x" % w for w in there)))
        return False
    log("pages: the host put a machine into one page, its program asked for another, "
        "and that one found X as the first left it: correct")
    return True


def upper_half(host, log, seed, tries):
    """The three uses again with every selector on the second half. First the
    lower half gets other contents, which must still be there afterwards."""
    bus = host.bus
    below = [w ^ 0xFFFF for w in pattern(seed + 4)]
    choose_half(bus, 0)
    store_write(bus, 0, below)
    if not choose_half(bus, 1):
        log("upper half: the chip did not accept it")
        return False

    def quiet(line):
        if not line.endswith("correct"):
            log("upper half, " + line)
    for part in (lambda: streams(host, quiet, seed + 3, tries), lambda: look_up(host, quiet, seed + 3, tries),
                 lambda: pages(host, quiet, tries)):
        if not part():
            return False
    choose_half(bus, 0)
    n, which = differences(below, store_read(bus, 0, WORDS))
    if n:
        log("upper half: %d words of the lower half have changed (%s)" % (n, which))
        return False
    log("upper half: streams, look-up and pages work there too, and the lower half kept its words: correct")
    return True


def run(host, log=print, seed=1, tries=2000, parts=("memory", "streams", "look-up", "pages", "upper half")):
    """seed: another number gives other contents and other addresses.
    tries: how many times the script asks the chip before it says that
    something did not happen."""
    log("store_demo: the chip's memory, its streams, looking up and pages")
    witness.files(FILES, log)
    todo = {"memory": lambda: memory(host, log, seed), "streams": lambda: streams(host, log, seed, tries),
            "look-up": lambda: look_up(host, log, seed, tries), "pages": lambda: pages(host, log, tries),
            "upper half": lambda: upper_half(host, log, seed, tries)}
    ok = True
    for part in parts:
        host.clear()
        host.bus.write(R.STREAM_TX, 0)
        host.bus.write(R.STREAM_RX, 0)
        choose_half(host.bus, 0)
        ok = todo[part]() and ok
    host.clear()
    choose_half(host.bus, 0)
    return ok
