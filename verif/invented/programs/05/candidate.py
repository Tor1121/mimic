"""Kestrel, sheet 05. The chip is the device and does everything alone: ALONE = True.

Wires A and B are pads 0 and 1. Inside the chip a 1 is a wire pulled low, so the two pins read as the
mask of the sheet. Input pin 26 is "both released", input pin 30 is "A low, B released".

Machine 0  body    follows the frame. It samples both wires at least every 12 clocks for as long as a run
                   must last, 16 samples to a word, and then allows 19 clocks for the change
Machine 1  sync..  compares these words with the masks of the sheet, makes bits and bytes, finds the end,
                   times the turn and sends the leader of the answer
Machine 2  first.. adds up the checks in the store while the request arrives, gives the verdict,
                   puts the answer in order and sends it
Machine 3  pause   finds 50 us of idle, looks at the first half microsecond of the leader, and catches a
                   wire that changes alone while B is low

Machines 1 and 2 change pages of the store. Flags: 1 "the end was right" (machine 1 to 2), 2 "the leader is
out" (1 to 2), 3 "answer" (2 to 1), 4 "a frame begins" (3 to 0 and 1), 5 "damaged" (3 to 1), 6 "a word, please" (2 to 1).

THE ARITHMETIC. The coded request is b[0] ... b[N-1], and r = N // 2 is the place of the check. With
    P0 = sum of b[t] ^ t,  P1 = sum of b[t] ^ (t-1),  P2 = sum of b[t] ^ (t-2)
over the bytes so far (P1 and P2 begin with t = 1), the check of the request is right if
    P0 up to r-1, plus P1 from r+1 to N-1, is b[r]
and the check of the answer, whose bytes have moved by one place, is
    P1 up to r-1, plus P2 from r+1 to N-1, plus b[0] ^ (N-2).
The store keeps all three sums after every byte, so at the end only a few additions are left. They
are kept negative, because the chip can only count down. XOR is a table of 512 words.
The answer is b[1..r-1], b[r+1], the check, b[r+2..N-1], b[0].
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

RECEIVER = """
.program body               ; machine 0: the mask of every run, 16 samples to a word
late:                       ; a run was too long (the watchdog comes here): a word that no mask gives
    in osr, 32
public hold:                ; until flag 4, the start of a frame
    mov x, status
    jmp !x hold
    set y, 2 [15]           ; the leader, but for its last 48 clocks
long:
    set x, 15 [1]
l1: in pins, 2 [5]
    jmp x-- l1
    jmp y-- long
    jmp pin close [2]       ; B is low: this was the seal
.wrap_target                ; A only, 1 unit (or the end of the leader)
    set x, 15
a1: in pins, 2 [1]
    jmp x-- a1
    wait 0 gpio 30          ; no longer "A only". 19 clocks at most
    jmp pin second
    set x, 15               ; the leader ends with a pause of 1 unit
    jmp z1
second:                     ; B, or A and B, 1 unit
    set x, 15 [1]
b1: in pins, 2 [1]
    jmp x-- b1
    wait 1 gpio 26
    set x, 31 [6]           ; idle, 2 units
z1: in pins, 2 [1]
    jmp x-- z1
    wait 0 gpio 26
    jmp pin seal
.wrap
seal:                       ; B only, 12 units
    set y, 4 [1]
    jmp long
close:
    set x, 15
c1: in pins, 2 [1]
    jmp x-- c1
    wait 1 gpio 26
    in null, 32             ; the word END. The word at `late` follows it

.program pause              ; machine 3: 50 us of idle, and changes from one low mask to another
public start:               ; the machines start a little before the wires have power
    set x, 8 [3]
s1: jmp x-- s1 [3]
again:
    wait 1 gpio 26
    wait 0 gpio 26          ; the timeout leaves from here
low:
    mov osr, pins
    out y, 2
.wrap_target
    jmp pin again
    mov osr, pins
    jmp pin again
    out x, 2
    jmp pin again
    jmp x!=y change
.wrap
change:                     ; from A alone to B or both is right. From B or both only idle is
    mov osr, y
    out null, 1
    out y, 1
    jmp !y low
damage:
    irq set 5               ; this frame is damaged
    jmp low
public timeout:
    jmp pin quiet
    jmp again
quiet:
    irq clear 5
q1: jmp pin q1
    nop [3]
    irq set 4 [3]
    irq clear 4
    set x, 1 [11]           ; machine 0 looks from clock 26 on. A gap of 250 ns before that shows here
    mov osr, pins
    out y, 2
    jmp x!=y damage
    jmp low

.program sync               ; machine 1, page 0: drop old words, then the leader. Y is always 0x55555555, "A only"
drain:                      ; until flag 4
    pull noblock
    mov x, status
    jmp !x drain
    pull
    mov x, osr
    jmp x!=y bad
    pull
    mov x, osr
    jmp x!=y bad
    pull
    mov x, osr
    jmp x!=y bad
    pull
    mov x, osr
    jmp x!=y bad
    pull
    mov x, osr
    jmp x-- bad
    mov isr, null
    in y, 1                 ; a 1 that marks the start of a byte
    set pins, BITS
bad:
    set pins, BAD

.program bits               ; machine 1, page 1: three runs are a bit
bit:
    pull
    mov x, osr
    jmp x!=y other
    pull
    mov x, ~osr
    jmp !x high
    jmp x!=y bad
    in null, 1
    jmp idle
high:
    in y, 1
idle:
    push iffull             ; the eighth bit sends the byte
    mov x, isr
    jmp x-- z2
    in y, 1
z2: pull
    mov x, osr
    jmp x-- bad
    pull
    mov x, osr
    jmp x-- bad
    jmp bit
other:                      ; not A only: the seal, and no byte may be unfinished
    mov x, ~osr
    jmp x!=y bad
    mov x, ::isr
    jmp x-- o1
o1: jmp !x whole
bad:
    set pins, BAD
whole:
    set pins, SEAL

.program seal               ; machine 1, page 2: words 2 and 3 of the seal
    pull
    mov x, ~osr
    jmp x!=y bad
    pull
    mov x, ~osr
    jmp x!=y bad
    set pins, LEAD
bad:
    set pins, BAD

.program lead               ; machine 1, page 3: the rest of the seal, the end, then the turn and the leader of the answer
    pull
    mov x, ~osr
    jmp x!=y bad
    pull
    mov x, ~osr
    jmp x!=y bad
    pull
    mov x, ~osr
    jmp x!=y bad
    pull [15]
    mov x, osr
    jmp x-- bad
    jmp pin bad             ; flag 5
    irq set 1               ; the message ended properly
    set x, 31
d1: jmp x-- d1 [31]
    set x, 8
d2: jmp x-- d2 [31]
    mov isr, null [10]
    in pins, 1              ; flag 3: machine 2 found the check right
    mov x, isr
    jmp !x silent
    irq clear 3
    mov pindirs, y
    set x, 14
d3: jmp x-- d3 [31]
    mov pindirs, null
    irq set 2               ; machine 2 sends the rest
silent:
    set pins, SYNC
bad:
    set pins, BAD

.program bad                ; machine 1, page 4: tell machine 2, when it can take a word
    mov isr, ~null
    wait 1 irq 6
    push
    set pins, SYNC
"""

# ---- machine 2 ----------------------------------------------------------------------------------
# Its programs are longer than 32 words, so they are written as lists and cut into pages below.
# ISR and OSR shift to the right. X counts, Y holds the number of a byte or the sum that counts down.
# The store: words 0 to 511 are the table, 64 words each follow for
RAW, S0, S1, S2 = 8, 9, 10, 11      # the bytes (bits 8 up: not 0 in the last one to send), and the three sums << 8
VAR, G, ID = 12, 13, 14             # number and value of the byte in hand; r-1, r, r+1 for a byte number; where the check goes
labels = iter(range(1000))


def new():
    return "k%d" % next(labels)


def ask(block, index="y"):          # a question to the store. The answer comes to the TX queue
    return ["in %s, 6" % index, "set x, %d" % block, "in x, 26", "push"]


def ask5(block):                    # the same, the index is the next five bits of OSR, which keeps them
    return ["in osr, 5", "in null, 1", "set x, %d" % block, "in x, 26", "push"]


XOR_LOW = ["in osr, 4", "in y, 5", "in null, 23", "push"]       # the low digit of (byte in OSR) ^ Y
XOR_HIGH = ["out null, 4"] + XOR_LOW                            # and the high one


def down():                         # Y - 1
    a = new()
    return [["jmp y-- " + a, a + ":"]]


def up():                           # Y + 1
    a = new()
    return [["mov y, ~y", "jmp y-- " + a, a + ":", "mov y, ~y"]]


def minus_x():                      # Y - X, two clocks for each 1
    a, b = new(), new()
    return [["jmp " + a, b + ":", "jmp y-- " + a, a + ":", "jmp x-- " + b]]


def store(block):                   # after 16 bits of data and 6 of index
    return ["set x, %d" % (16 + block), "in x, 10", "push"]


def add(block, low_first=False):
    """The next sum: answers are the old sum, the low digit, the high digit, the byte's number."""
    old, low = ["pull", "out null, 8", "mov y, osr"], ["pull", "out x, 4"]
    return [*(low + old if low_first else old + low), *minus_x(), "in y, 4", "mov osr, y", "out null, 4", "mov y, osr",
            "pull", "out null, 4", "out x, 4", *minus_x(), "in y, 4", "pull", "in osr, 6", *store(block)]


def minus(shifted=True):            # Y minus the byte in the next answer. Bits 8 up of Y must not be all 0
    return ["pull", *(["out null, 8"] if shifted else []), "out x, 4", *minus_x(), "mov isr, y", "in y, 4", "mov y, isr",
            "out x, 4", *minus_x(), "mov isr, y", "in y, 28", "mov y, isr"]


def word(bad, end, seal):           # wait for a word of machine 1, or for the end
    return [["irq set 6", "w0: jmp pin fin", "mov x, status", "jmp x-- w0", "pull", "irq clear 6", "out x, 1", bad,
             go(end), "fin: irq clear 6", "irq clear 1", go(seal), "good: out null, 23"]]


def go(flow):
    return "set pins, @" + flow


FLOWS = {
    # the first byte. b[0] goes to every place of RAW, marked as the last: the later bytes write over it
    "first": [["again: irq clear 1", "irq set 6", "w0: jmp pin again", "mov x, status", "jmp x-- w0", "pull", "irq clear 6",
               "out x, 1", "jmp x-- again", "out null, 23"],
              "set x, 1", "in x, 5", "in x, 27", "mov y, isr", "mov isr, null",         # 33
              "set x, %d" % (16 + RAW),
              ["fill: in osr, 8", "in y, 8", "in y, 6", "in x, 10", "push", "jmp y-- fill"],
              "mov osr, ~osr", "in null, 8", "in osr, 8", "in null, 6", *store(S0),     # -b[0] - 1
              "in null, 22", *store(S1), "in null, 22", *store(S2), "set y, 1", go("byte")],
    # byte number Y
    "byte": [*word("jmp !x good", "first", "verdict"),
             "in osr, 16", "in y, 6", *store(RAW), "in y, 6", "in osr, 10", "in null, 6", *store(VAR),
             *XOR_LOW, *down(), *ask(S0), *XOR_HIGH, *ask(VAR, "null"), *add(S0, True),     # (high digit: S0 matters up to 15)
             ["out y, 6", "jmp y-- short", go("long"), "short:"],                           # number 64 looks like 0
             *ask(S1), *XOR_LOW, *XOR_HIGH, *ask(VAR, "null"), *add(S1), "out y, 6", *down(),
             *ask(S2), *down(), *XOR_LOW, *XOR_HIGH, *ask(VAR, "null"), *add(S2), "out y, 6", *up(), go("byte")],
    # 65 bytes: wait for the end of the frame
    "long": [["again: irq set 6", "w0: jmp pin fin", "mov x, status", "jmp x-- w0", "pull", "irq clear 6", "out x, 1",
              "jmp !x again", "fin: " + go("first")]],
    # Y = N
    "verdict": [*down(), *ask(G), *ask(S1),
                ["pull", "mov x, osr", "jmp x-- fine", "pull", go("first"), "fine:"],       # 2 to 33 bytes?
                *ask5(S0), "out null, 5", *ask5(S1), *ask5(RAW),
                "pull", "out null, 8", "in osr, 8", "in x, 24", "mov y, ~isr",
                *minus(), "mov y, ~y", *minus(), "mov y, ~y", *minus(False),
                "mov osr, y", "out x, 8", ["jmp !x yes", go("first"), "yes: irq set 3"], go("check")],
    # the bytes in order, then the check of the answer
    "check": [*ask(VAR, "null"), "pull", "out y, 6", *ask(G), *ask(G), "pull", "out null, 10", *ask5(RAW),
              "pull", "out null, 5", "out x, 5", "pull", "in osr, 8", "in null, 8", "in x, 6", *store(RAW),     # RAW[r] = RAW[r+1]
              *ask(RAW, "null"), "pull", *down(), *XOR_LOW, *XOR_HIGH, *up(), *ask(G), *ask(S2),
              "pull", "in osr, 4", "pull", "out null, 4", "in osr, 4", "in x, 24", "mov y, isr",                # b[0] ^ (N-2)
              "pull", *ask5(S1), "out null, 5", *ask5(S2), "out null, 5", "in osr, 6", "set x, %d" % ID, "in x, 26", "push",
              *minus(), *minus(), "mov y, ~y", *minus(), "mov y, ~y",
              "pull", "in y, 8", "in osr, 14", *store(RAW), go("send")],                                        # RAW[r+1] = check
    # a bit takes 60 + 60 clocks and a pause of 106, or 118 between bytes
    "send": [["set y, 1", "mov y, ~y", "wait 1 irq 2 [31]", "nop [11]",
              "byte: mov x, ~y", "in x, 6", "set x, %d" % RAW, "in x, 26", "push", "pull", "jmp y-- bit",
              "bit: set x, 1", "mov pindirs, x [31]", "nop [24]", "out x, 1", "jmp !x low", "mov pindirs, ~null [31]", "jmp c",
              "low: set x, 2", "mov pindirs, x [31]", "c: nop [26]", "mov pindirs, null [31]", "nop [31]", "nop [31]", "nop [7]",
              "jmp !osre bit", "out x, 8", "jmp !x byte", "set x, 2", "mov pindirs, x", go("tail")]],
    "tail": [["set x, 15", "t1: jmp x-- t1 [31]", "nop [26]", "mov pindirs, null", go("first")]],
}


def cut(first_page):
    """Every flow in pages of 32 words. A list inside a flow stays in one page. Returns names and source."""
    parts = {}
    for flow, code in FLOWS.items():
        code = [[c] if isinstance(c, str) else c for c in code]
        words = [sum(not line.endswith(":") for line in c) for c in code]
        page, used, number = [], 0, 0
        for i, c in enumerate(code):
            if used + words[i] > 31 and used + sum(words[i:]) > 32:
                number += 1
                parts[flow + str(number - 1 or "")] = page + [go(flow + str(number))]
                page, used = [], 0
            page, used = page + c, used + words[i]
        parts[flow + str(number or "")] = page
    source = "".join("\n.program %s\n%s\n" % (name, "\n".join(page)) for name, page in parts.items())
    for i, name in enumerate(parts):
        source = source.replace("@" + name + "\n", "%d\n" % (first_page + i))
    return list(parts), source


def tables():
    words = [0] * 1024
    for j in range(32):
        for digit in range(16):
            words[j << 4 | digit] = (digit ^ j & 15) | (digit ^ j >> 4) << 4
    for last in range(1, 33):                               # N - 1. A word 0 means: not a legal length
        r = (last + 1) // 2
        words[G << 6 | last] = r - 1 | r << 5 | r + 1 << 10 | (last == 1) << 15
    for i in range(64):                                     # bit 5: with two bytes the check is also the last
        words[ID << 6 | i] = i >> 5 | (i & 31) << 8
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    first_pages = ["sync", "bits", "seal", "lead", "bad"]
    names, source = cut(len(first_pages))
    defines = "".join(".define %s %d\n" % (name.upper(), i) for i, name in enumerate(first_pages))
    p = assemble(defines + RECEIVER + source)
    host.store_write(0, tables())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(first_pages + names):
        host.store_page(page, p[name])
    for sm, name in enumerate(("body", "sync", "first", "pause")):
        host.load_program(p[name], sm)

    bus.write(R.PAD_IN_INV, 3)
    host.pin_match({0: 0, 1: 0})
    host.pin_match({0: 1, 1: 0}, second=True)
    body = SMConfig.for_program(p["body"]).set_jmp_pin(1).set_in_pins(0).set_in_shift(False, True, 32)
    body.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(0, 19)
    judge = SMConfig().set_jmp_pin(16 + 5).set_in_pins(16 + 3).set_set_pins(27, 5).set_out_pins(0, 2)
    judge.set_in_shift(True, False, 9).set_out_shift(True, False, 32).set_mov_status(False, 0).set_status_irq(4).set_tx_link()
    adder = SMConfig().set_jmp_pin(16 + 1).set_set_pins(27, 5).set_out_pins(0, 2)
    adder.set_in_shift(True, False, 32).set_out_shift(True, False, 8).set_mov_status(False, 1).set_tx_link()
    for config in (judge, adder):
        config.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    pause = SMConfig.for_program(p["pause"]).set_jmp_pin(26).set_in_pins(0).set_out_shift(True, False, 32)
    pause.set_watchdog_ticks(p["pause"].public["timeout"], 2395)

    host.sm_init(0, body, p["body"].public["hold"])
    host.put(0, 0x12345678)
    host.sm_exec(0, isa.encode_pull())
    host.sm_init(1, judge)
    host.put(1, 0x55555555)
    host.sm_exec(1, isa.encode_pull())
    host.sm_exec(1, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    host.sm_init(2, adder)
    host.sm_init(3, pause, p["pause"].public["start"])
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
