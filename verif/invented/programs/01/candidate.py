"""Copperleaf, answered by the chip alone. The processor does nothing after setup.

Machine 0  body     measures every low and high after the leader, makes bytes
Machine 1  check    unpacks the bytes, adds them up, gives the verdict
Machine 2  answer   keeps the request in the store, calculates the answer and sends it
Machine 3  start    finds 50 us of idle and measures the leader

Machine 2 has more program than 32 words: it changes pages of the store.
All numbers of clocks are at 48 MHz (20.83 ns). "Low for N" means that N samples of the wire
were low. The limits lie between the sheet's limit and 100 ns outside it.

Words from machine 0 to 1    a byte: low half 0, high half eight pairs (1, bit), first bit lowest
                             END: 0, when no byte was unfinished. Anything else: damaged
Words from machine 1 to 2    a byte: in the top eight bits, 0 below
                             0x00FFFFFF: the request was valid. 0xFFFFFFFF: it was not
"""
from mimic import isa, regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

ALONE = True

SOURCE = """
.program body               ; machine 0. OSR is always 3 and Y always HOLD: the pairs (1, 1) and (1, 0)
seal:
    in null, 16             ; END, with the pairs of an unfinished byte below it
    jmp dead
bit0:
    in y, 2 [2]             ; the eighth pair sends the byte
    jmp high
bit1:
    in osr, 2 [3]
.wrap_target
high:                       ; high for less than 1100 ns falls through, the timeout goes to timed
    wait 0 gpio 0
    jmp bad
public timed:               ; 50 clocks after an edge
    jmp pin longhigh
    set x, W0
w0: jmp pin bit0            ; low for 1100 to 1400 ns
    jmp x-- w0
    set x, H1 [3]
h1: jmp pin bad
    jmp x-- h1 [1]
    set x, W1
w1: jmp pin bit1            ; low for 3300 to 3600 ns
    jmp x-- w1
    mov x, y [6]
h2: jmp pin bad
    jmp x-- h2 [1]
    set x, WS
ws: jmp pin seal            ; low for 13200 to 13500 ns
    jmp x-- ws
    jmp bad
longhigh:
    set x, WH [1]
h3: jmp pin h4
    jmp low [2]             ; high for 1100 to 1400 ns
h4: jmp x-- h3
low:                        ; low for less than 1100 ns falls through. So does a high that was too long
    wait 1 gpio 0
bad:
    in osr, 32
public dead:                ; until machine 3 has seen the next leader
    mov x, status
    jmp !x dead
.wrap

.program start              ; machine 3. OSR is always IDLE, Y always LEADER
public power:
    nop [15]                ; the machines start a little before the wires have power
public busy:
    jmp pin quiet
    jmp busy
quiet:
    mov x, osr [1]
i1: jmp pin i2
    jmp busy
i2: jmp x-- i1
armed:
    jmp pin armed           ; 50000 ns are over: any time from now
    mov x, y [2]
a:  jmp pin busy
    jmp x-- a [1]
    wait 1 gpio 0 [1]       ; low for 8800 to 9100 ns. The timeout goes to busy
    irq set 4 [2]
    irq clear 4
    jmp busy

.program check              ; machine 1. ISR keeps the last byte, Y is the complement of the sum of (byte + 1) before it
.wrap_target
    set y, 0                ; as if a byte 0 had come before the first
    mov isr, null
word:
    pull
    out x, 16
    jmp !x whole
    jmp bad
whole:
    out x, 1
    jmp !x end
    mov x, isr              ; one more byte: so the last one was no check
s1: jmp y-- s2
s2: jmp x-- s1
bit:
    out x, 1
    in x, 1
    out null, 1
    jmp !osre bit
    mov osr, isr
    push
    out null, 24
    mov isr, osr
    jmp word
end:
    mov osr, ~y
    out x, 8
    mov y, isr
    jmp x!=y bad
    mov isr, ~null
    in null, 8
    jmp tell
bad:
    mov isr, ~null
tell:
    push
.wrap

.program take               ; machine 2, page 0
    set x, SEAL [27]        ; the rest of the answer's seal. After a damaged request it does no harm
t:  jmp x-- t [15]
    mov pindirs, null
again:
    mov y, ~null
more:
    pull
    out x, 24
    jmp !x byte
    out x, 8
    jmp !x good
    jmp again
good:
    set pins, CALC
byte:                       ; the first byte goes to address 63, the next to 62, always within 64 words
    set x, 16
    mov isr, x
    in y, 6
    in null, 8
    in osr, 8
    push
    jmp y-- more

.program calc               ; machine 2, page 1: ask for all that the last page needs
    mov y, ~y               ; the number of coded bytes, m
    mov osr, y
    out null, 6
    out x, 26
    jmp !x ask
    set pins, TAKE          ; 64 or more
ask:
    set x, SLOT
    mov isr, x
    in y, 6
    push
    pull
    in osr, 16              ; the address of the check. The other half of OSR would make this a write
    push
    set x, SQUARE
    mov isr, x
    in y, 6
    push
    set x, SLOT
    mov isr, x
    in y, 6
    push
    set x, FIRST
    mov isr, x
    in y, 6
    push
    set pins, FINISH

.program finish             ; machine 2, page 2: put the answer's check less n in the place of the request's
    pull
    mov y, ~osr
    pull
    out x, 8
p:  jmp y-- q
q:  jmp x-- p
    pull
    in osr, 16
    set x, 1                ; the mark of the last byte
    in x, 8
    mov x, ~y
    in x, 8
    push
    pull
    out y, 16               ; for page send, or 0 if m is not 2 to 33
    jmp !y no
    set x, DELAY
d:  jmp x-- d [15]
    mov osr, null
    out null, 16
    mov pindirs, ~null
    set x, LEAD [12]
e:  jmp x-- e [15]
    set pins, SEND
no: set pins, TAKE

.program send               ; machine 2, page 3, 32 words. Y: 1, n - 1 (5 bits), address (10 bits)
    mov pindirs, null [28]
    jmp !osre gap
    out x, 1
    jmp !x byte
    nop [29]
    mov pindirs, ~null      ; the seal starts
    set pins, TAKE
byte:                       ; while the wire is high: the next byte plus n, by two tables
    mov osr, y
    out null, 10
    mov isr, y
    push
    in osr, 6
    pull                    ; the byte, and above it the mark
    out x, 4
    in x, 4
    push
    out x, 5
    pull                    ; low half plus n: carry with the start of the next address, then the bits doubled
    in osr, 5
    in x, 5
    push
    out null, 5
    out x, 8
    pull                    ; high half plus carry, the bits doubled, and the mark
    in osr, 9
    in x, 8
    mov osr, isr
    jmp y-- bit
gap:
    nop [31]
bit:
    mov pindirs, ~null [31]
    out x, 2                ; 0 or 3
l:  jmp x-- l [31]          ; low for 65 or 161
"""
PAGES = "take calc finish send".split()
NAMES = dict(TAKE=0, CALC=1, FINISH=2, SEND=3,
             FIRST=1, SLOT=2, SQUARE=3,             # tables of 64 words, by m, at 64, 128 and 192
             W0=9, H1=27, W1=7, WS=8, WH=8,         # windows and waits of machine 0
             DELAY=28, LEAD=22, SEAL=31)            # of the answer
SHORT = 44                  # ticks of machine 0's timeout
HOLD = 149                  # thirds of the clocks of a seal before its window. The two lowest bits are 01
LEADER = 138                # the same for the leader
WINDOW = 18                 # ticks of machine 3's timeout, for the end of the leader
IDLE = 1197                 # half the clocks of 50 us, less the way around


def double(v):
    """Four bits, each twice."""
    return sum((v >> i & 1) * 3 << 2 * i for i in range(4))


def table():
    """The 1,024 words machine 2 looks things up in."""
    t = [0] * 1024                                  # 0 to 63: the bytes of the request
    for m in range(64):
        n = m - 1
        legal = 1 <= n <= 32
        t[64 + m] = 1 << 15 | n - 1 << 10 | 63 if legal else 0
        slot = 63 - n & 63                          # where the check c is
        t[128 + m] = 1 << 10 | slot                 # also the upper half of a write to it
        # check of the answer = sum(y) + n = c + n * n, and sending adds n to every byte
        t[192 + m] = (n * n - n - 1) % 256
    for carry in range(3):
        for mark in range(2):
            for high in range(16):
                t[256 + (carry << 5 | mark << 4 | high)] = mark << 8 | double(high + carry & 15)
    for n in range(1, 33):
        for low in range(16):
            s = low + n
            t[512 + (n - 1 << 4 | low)] = double(s & 15) << 5 | 0b01000 | s >> 4
    return t


def constant(host, sm, value, *then):
    """Put a constant into a stopped machine's OSR."""
    host.put(sm, value)
    host.sm_exec(sm, isa.encode_pull())
    for word in then:
        host.sm_exec(sm, word)


def setup(desk):
    host = desk.host
    p = assemble("".join(".define %s %d\n" % item for item in NAMES.items()) + SOURCE)
    host.store_write(0, table())
    host.store_banks(host=1, pages=1)
    for page, name in enumerate(PAGES):
        host.store_page(page, p[name])
    host.load_program(p["body"], 0)
    host.load_program(p["check"], 1)
    host.load_program(p["take"], 2)
    host.load_program(p["start"], 3)

    body = SMConfig.for_program(p["body"]).set_jmp_pin(0).set_in_shift(True, True, 16)
    body.set_mov_status(False, 0).set_status_irq(4).set_watchdog_ticks(p["body"].public["timed"], SHORT)
    check = SMConfig.for_program(p["check"]).set_in_shift(True, False, 32).set_out_shift(True, False, 32).set_tx_link()
    answer = SMConfig().set_set_pins(27, 5).set_out_pins(0, 1).set_in_shift(False, False, 32)
    answer.set_out_shift(True, False, 16).set_tx_link()
    answer.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    start = SMConfig.for_program(p["start"]).set_jmp_pin(0).set_watchdog_ticks(p["start"].public["busy"], WINDOW)

    host.sm_init(0, body, p["body"].public["dead"])
    constant(host, 0, HOLD, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    constant(host, 0, 3, isa.encode_jmp(isa.JMP_ALWAYS, p["body"].public["dead"]))
    host.sm_init(1, check)
    host.sm_init(2, answer)
    host.sm_init(3, start, p["start"].public["power"])
    constant(host, 3, LEADER, isa.encode_mov(isa.MOVD_Y, 0, isa.SRC_OSR))
    constant(host, 3, IDLE, isa.encode_jmp(isa.JMP_ALWAYS, p["start"].public["power"]))
    host.look_up(2, writes=True)
    host.enable_in_sync(15)


def serve(desk):
    pass
