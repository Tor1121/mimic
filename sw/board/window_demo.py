"""The four changes of December 12. Ran on a DE10-Standard on December 13,
2026, every part correct (flow/fpga/de10_standard/README.md, "On the
board").

    >>> import pico_fpga, window_demo
    >>> host = pico_fpga.connect()
    >>> window_demo.run(host)
    >>> window_demo.run(host, parts=("switches",))

Only the last call needs a hand at the board. Use the wiring of the
self-test. The script replaces the programs and some words of the store.
"""
from mimic import regs as R
from mimic.host import SMConfig
from mimic.program import Program

import wire_test
import witness

FILES = ("window_demo.py", "wire_test.py", "pico_fpga.py", "witness.py",
         "mimic/host.py", "mimic/spi.py", "mimic/regs.py", "mimic/program.py", "mimic/isa.py")

# sw/tests/test_window_demo.py assembles these programs and compares.
# Machine 0 asks for page 0 again. Machine 3 never runs its program.
RELOAD = Program("reload", [0xE000])                          # set pins, 0
OTHER = Program("other", [0xE000 + i for i in range(20)], wrap=19)  # set pins, 0 through set pins, 19

#   .program drive          .program watch          .program lamp
#       pull block              wait 1 gpio 26          wait 1 gpio 26
#       out pins, 3             mov isr, pins           set pins, 1
#                               push block              wait 0 gpio 26
#                               wait 0 gpio 26          set pins, 0
DRIVE = Program("drive", [0x80A0, 0x6003], wrap=1)
WATCH = Program("watch", [0x209A, 0xA0C0, 0x8020, 0x201A], wrap=3)
LAMP = Program("lamp", [0x209A, 0xE001, 0x201A, 0xE000], wrap=3)

#   .program write_and_ask
#       pull block
#       mov isr, osr
#       pull block          ; have the question ready before the write
#       push block          ; the write
#       mov isr, osr
#       push block          ; the question
#       pull block
#       mov x, osr          ; the answer
#       irq wait 0          ; until the host has read X
WRITE_AND_ASK = Program("write_and_ask", [0x80A0, 0xA0C7, 0x80A0, 0x8020, 0xA0C7,
                                          0x8020, 0x80A0, 0xA027, 0xC020], wrap=8)


def filter_test(host, log, n):
    bus = host.bus
    log("| Filter | " + " | ".join("%s wrong" % k for k in wire_test.KINDS) + " |")
    log("| --- | --- | --- | --- | --- |")
    wrong = 0
    try:
        for name, setting in (("on", 0), ("off", 1 << R.SYSCFG_HOSTFILT_OFF_LSB)):
            bus.write(R.SYSCFG, setting)
            got = bus.read(R.SYSCFG)
            if got != setting:
                log("filter: asked for %s, SYSCFG read %02x instead of %02x" % (name, got, setting))
                return False
            counts, _ = wire_test.count(host, n)
            log("| %s | %s |" % (name, " | ".join("%d of %d" % counts[k] for k in wire_test.KINDS)))
            wrong += sum(counts[k][0] for k in wire_test.KINDS)
    finally:
        bus.write(R.SYSCFG, 0)
    if wrong:
        log("filter: %d wrong in the two rows" % wrong)
        return False
    log("filter: both rows clear: correct")
    return True


def waits(host, log):
    bus = host.bus
    bus.write(R.STORE_PTR, 0)
    for word in RELOAD.instructions + [0] * 31:
        bus.write(R.STORE_DATA, word)
    host.load_program(RELOAD, 0)
    c = SMConfig.for_program(RELOAD).set_set_pins(27, 5)
    c.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    host.sm_init(0, c)
    # A word left over from a previous run must not look like a good write.
    host.load_program([0] * len(OTHER.instructions), 3)
    host.set_enabled(1)
    reg = R.sm_reg(2, R.SM_CLKDIV)
    lost = 0
    for i in range(1, 201):
        value = i << 16 | i << 8
        bus.write(reg, value)
        lost += bus.read(reg) != value
    host.load_program(OTHER, 3)
    got = host.read_program(3, len(OTHER.instructions))
    wrong = sum(a != b for a, b in zip(got, OTHER.instructions))
    host.set_enabled(1, False)
    ok = lost == wrong == 0
    log("waits: lost %d of 200 divider writes and %d of 20 program words%s"
        % (lost, wrong, ": correct" if ok else ""))
    return ok


def match(host, log):
    bus = host.bus
    bus.write(R.SYSCFG, 1 << R.SYSCFG_LOOPBACK_LSB)
    host.load_program(DRIVE, 0)
    host.load_program(WATCH, 1)
    host.sm_init(0, SMConfig.for_program(DRIVE).set_out_pins(12, 3))
    host.sm_init(1, SMConfig.for_program(WATCH).set_in_pins(12))
    host.set_enabled(3)
    for target in (1, 5, 7):
        host.pin_match({12: target & 1, 13: (target >> 1) & 1, 14: (target >> 2) & 1})
        # Hold each value until the host has looked in the queue. Finish
        # on zero so changing the comparison cannot itself give a hit.
        for value in (1, 2, 3, 4, 5, 6, 7, 0) * 2:
            host.put(0, value)
            pads = bus.read(R.PINS) >> 12 & 7
            if pads != value:
                log("match: sent %d, pads 14..12 read %d" % (value, pads))
                return False
            if host.rx_empty(1):
                if value == target:
                    log("match: missed %d on pads 14..12" % target)
                    return False
            else:
                seen = host.get(1) & 7
                if value != target or seen != target:
                    log("match: wanted %d, recorded %d with %d on pads 14..12" % (target, seen, value))
                    return False
                if not host.rx_empty(1):
                    log("match: recorded more than once with %d on pads 14..12" % value)
                    return False
    log("match: each of three combinations seen twice and only then: correct")
    return True


def switches(host, log, tries):
    host.load_program(LAMP, 0)
    host.sm_init(0, SMConfig.for_program(LAMP).set_set_pins(15, 1))
    host.pin_match({11: 1, 12: 0, 13: 1, 14: 0, 15: 1})
    host.set_enabled(1)
    log("Put SW9 up. Set SW4..SW0 to 10101 (1 is up). When LEDR9 lights, move one switch.")
    for level in (1, 0):
        for _ in range(tries):
            if host.bus.read(R.DBG_PADOUT) >> 15 & 1 == level:
                break
        else:
            log("switches: " + ("never saw 10101" if level else "saw 10101 but it never went away"))
            return False
    log("switches: LEDR9 went on and off: correct")
    return True


def writes(host, log, tries):
    bus = host.bus
    mode = (1 << 31) | (1 << R.STREAM_LOOK_LSB) | (1 << R.STREAM_WRITES_LSB)
    for sm in (0, 3):
        host.load_program(WRITE_AND_ASK, sm)
        host.sm_init(sm, SMConfig.for_program(WRITE_AND_ASK))
        bus.write(R.STREAM_RX, mode | sm << 28)
        host.set_enabled(1 << sm)
        for i in range(24):
            addr = i * 1023 // 23
            word = (0xA531 + i * 7919 + sm) & 0xFFFF
            bus.write(R.STORE_PTR, addr)
            bus.write(R.STORE_DATA, word ^ 0xFFFF)
            bus.write(R.STORE_PTR, addr)       # the host has the old word read ahead
            host.put(sm, (1 << R.LOOK_WRITE_LSB) | addr << 16 | word)
            host.put(sm, addr)
            where = "writes: machine %d, address %d" % (sm, addr)
            for _ in range(tries):
                if bus.read(R.IRQ) & 1:
                    break
            else:
                log(where + ": no answer came")
                return False
            got = bus.read(R.STORE_DATA)
            answer = bus.read(R.sm_reg(sm, R.SM_DBG_X))
            if got != word:
                log(where + ": wrote %04x, host read %04x" % (word, got))
                return False
            if answer != word | word << 16:
                log(where + ": wrote %04x, program got %08x" % (word, answer))
                return False
            bus.write(R.IRQ, 1)
        host.set_enabled(1 << sm, False)
        bus.write(R.STREAM_RX, 0)
    log("writes: 24 addresses on each of two machines, host and program read the new word: correct")
    return True


def clear(host):
    host.bus.write(R.STREAM_TX, 0)
    host.bus.write(R.STREAM_RX, 0)
    host.clear()


def run(host, log=print, tries=100000, parts=("filter", "waits", "match", "writes"), n=600):
    """tries limits each wait. n is the number of random words per filter row."""
    log("window_demo: the four changes of December 12")
    witness.files(FILES, log)
    todo = {"filter": lambda: filter_test(host, log, n), "waits": lambda: waits(host, log),
            "match": lambda: match(host, log), "switches": lambda: switches(host, log, tries),
            "writes": lambda: writes(host, log, tries)}
    ok = True
    clear(host)
    for part in parts:
        try:
            ok = todo[part]() and ok
        finally:
            clear(host)
    return ok
