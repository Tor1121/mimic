"""Wicker, the device. The chip measures and judges every run, turns runs into bytes and times
every change of the answer. The processor sees whole bytes and two signs, and calculates.

Machine 0  judge    measures every run and looks up whether its length fits the leader
Machine 1  digits   follows the frame, turns the separations into bytes, finds the seal
Machine 2  answer   sends the answer
Machine 3  pause    finds 20 us of idle and a leader on A alone, and watches for a mask that changes

Flags: 3 "answer" (1 to 2), 4 "measure the leader" (3 to 0), 5 "the leader is over" (0 to 1),
6 "no frame is being read" (1 to 0), 7 "the frame is damaged" (0 and 3 to 1).
Inputs: 0 and 1 are 1 while A and B are low, 27 is 1 while A or B is low, 26 is 1 while all of
A, B and C were high one clock ago. All numbers of clocks are at 48 MHz. REPORT.md explains the rest.
"""
from mimic import regs as R
from mimic.asm import assemble
from mimic.host import SMConfig

SOURCE = """
.program judge              ; machine 0. Y is an instruction: "lead" before a frame, then "out null, class"
public dead:
    irq set 7
public start:
    wait 1 irq 4            ; 243 clocks after the fall of the leader
    set y, LEAD
    set x, 31
.wrap_target
low:                        ; how long is A or B low? Four clocks a turn. The two bits that IN takes
    in pins, 2              ; tell where in the turn the end was. X was -1 before the first turn
    jmp pin low2
    jmp low3
low2:
    jmp x-- low [1]
low3:
    in x, 7
    push [11]               ; the store has the rules. It answers in 4 clocks, or a few more
    pull
    out x, 2
l4: jmp x-- l4              ; the next count begins a fixed time after the edge
    mov exec, y
    out x, 1
    jmp x-- dead            ; 1 is illegal
high:                       ; the same for a time without a low pin
    in pins, 2
    jmp pin high2
    jmp x-- high [1]
high2:
    in x, 7
    push [10]
    pull
    out x, 2
h3: jmp x-- h3
    mov exec, y
    out x, 1
    jmp x-- dead
    mov x, status           ; flag 6: nobody reads this frame any more
    jmp x-- dead
.wrap
public lead:                ; the look-up of the leader gives the instruction that selects its class
    mov y, osr
    irq set 5 [1]
    jmp high

.program digits             ; machine 1, page 0. JMP PIN is "B is low". X is 3 - v of the last group
public late:                ; a wait took 29 clocks
    jmp y-- again
idle:
    irq set 6
    set y, 0
    wait 1 irq 5
    irq clear 6
    mov isr, ~null
    push noblock            ; to the processor: a new message
    set x, 3
    out null, 32
.wrap_target
gap:
    wait 1 gpio 27          ; to 61 clocks after the leader, to 48 after an echo
    jmp pin seal [11]
    jmp !osre pulse
    pull peek               ; the bits 0101: which echoes are long
pulse:
    wait 0 gpio 27 [20]     ; the end of A
    set y, 3
step:
    wait 1 gpio 27          ; the timeouts come 51, 83, 115 and 147 clocks after the end of A
    jmp pin echo
    jmp idle                ; A, not B
echo:
    in x, 2                 ; the fourth group sends the byte
    out y, 1
    jmp !y short [11]
    nop [31]
    jmp pin short           ; 50 clocks: too long for one unit
    jmp idle
short:
    set y, 0
    wait 0 gpio 27 [15]     ; the end of B
.wrap
again:
    jmp x-- step
    set x, 3
    jmp step
seal:
    jmp !osre idle [20]     ; a seal in the middle of a byte
    set pins, SEAL

.program seal               ; machine 1, page 1
    jmp y-- wrong           ; Y is 0 the first time, and -1 when the timeout leads here
    set x, 23
s1: jmp x-- s1 [8]
    jmp pin s2 [26]         ; it was low for 352
wrong:
    set y, 0
    set pins, DIGITS
s2: wait 0 gpio 27 [31]     ; to 410 at the most
    mov x, status           ; flag 7, now that the seal is judged as well
    jmp x-- wrong
    irq set 3
    mov isr, ~null
    in null, 8              ; to the processor: the message ended properly
    jmp wrong

.program answer             ; machine 2. X is 3 - v of the last group
.wrap_target
again:
    wait 1 irq 3
    set x, 31
w:  jmp x-- w [10]
    pull block
    out x, 1
    jmp !x again            ; the bytes were wrong: silence
    set pindirs, 1 [31]     ; the leader, 288 clocks or 6000 ns: a unit is 666 ns, or 32 clocks
    set x, 14
l:  jmp x-- l [15]
    set x, 3 [14]
    set pindirs, 0 [31]     ; every run is 1 to 5 clocks longer than its units
half:                       ; a word is two groups and the bit "there is more"
    pull block
group:
    set pindirs, 1 [31]
    out y, 2 [2]
    set pindirs, 0 [31]
turn:                       ; one unit more for every step from the last group to this one
    jmp x!=y more
    set pindirs, 4 [2]
    jmp !osre even [31]     ; the first group of a word has the short echo
    nop [31]
even:
    set pindirs, 0 [31]
    jmp !osre group [1]
    out y, 1
    jmp y-- half
    set pindirs, 4 [31]     ; the seal, 385 clocks
    set x, 21
s:  jmp x-- s [15]
    set pindirs, 0
.wrap
more:
    jmp x-- turn [30]
    set x, 3
    jmp turn

.program pause              ; machine 3. JMP PIN is "all high"
public again:
    wait 1 gpio 26
    wait 0 gpio 26          ; the timeout leaves from here after 20 us
watch:
    mov isr, null           ; which pins are low?
    in pins, 3
    mov x, isr
    set y, 3
    jmp x!=y same
changed:                    ; both A and B, or others than at the beginning
    irq set 7
    jmp again
.wrap_target
same:
    jmp pin again           ; every second clock
    mov isr, null
    jmp pin again
    in pins, 3
    jmp pin again
    mov y, isr
    jmp pin again
    jmp x!=y changed
.wrap
public timeout:
    jmp pin quiet
    jmp again
quiet:
    jmp pin quiet
    mov isr, null
    in pins, 3
    mov x, isr
    set y, 1
    jmp x!=y again          ; not A alone
    set x, 28
q1: jmp pin again           ; too short
    jmp x-- q1 [6]
    irq clear 7
    irq set 4
    jmp watch
"""

NS = 125 / 6                # a clock
CLASSES = 13                # classes of leaders, one bit each in a word of the table
FIRST = 26                  # clocks from an edge to the first look at the pins for the next one, at least
LEADER = 246                # the same for the end of the leader


def seen(shortest, longest):
    """The numbers of clocks at which a chip can see a run of these times, in ns."""
    return range(int((shortest - 1) / NS), -int(-(longest + 1) // NS) + 1)


def exit_of(clocks, first):
    """Turn of the counting loop and clocks since the edge when the end of a run is noticed."""
    turn = max(0, -((first - clocks) // 4))
    return turn, min(first + 4 * turn - clocks, 3)


def table():
    """The rules, 1024 words. Address: 9 after a time without a low pin, 8 to 7 the last two samples,
    6 to 0 the counter. Word: 1 to 0 the wait before the next count, 2 always 1, then for each class
    of leaders a 0 if a run of this length is legal. After the leader it is an instruction."""
    words = [0xFFFF] * 1024
    samples = ((2, 0, 1, 1), (1, 3, 2, 2))              # of the inputs 26 and 27, after a low and a high run
    units, ends = [set() for _ in range(CLASSES)], {}
    for clocks in seen(5200, 5527):
        turn, late = exit_of(clocks, LEADER)
        ends.setdefault(samples[0][late] << 7 | 31 - turn, []).append((clocks, min(late, 2)))
    # 14 different ends can be seen, for 13 classes: the last two, 265 and 266 clocks, share one.
    # After the leader the first count begins as late as the end was seen, and so do all others of the frame.
    delays = [min(late for _, late in end) for end in ends.values()]
    delays[CLASSES - 1:] = [min(delays[CLASSES - 1:])]
    for i, (address, end) in enumerate(ends.items()):
        c = min(i, CLASSES - 1)
        instruction = 0x6061 + c | delays[c] << 8       # out null, c + 1 [delay]
        words[address] = instruction << 2 & 0xFFFF | instruction >> 14
        for clocks, _ in end:
            units[c] |= {length // 8 for length in range(5200, 5528) if clocks in seen(length, length)}
    for c in range(CLASSES):
        for high, k in ((0, 1), (0, 2), (0, 12), (1, 1), (1, 2), (1, 3), (1, 4)):
            for clocks in seen(k * min(units[c]), k * max(units[c]) + 150):
                for shift in (0, 1):                    # an end that was seen 2 or 3 clocks late looks the same
                    turn, late = exit_of(clocks, FIRST + delays[c] + shift)
                    address = high << 9 | samples[high][late] << 7 | 127 - turn
                    if words[address] == 0xFFFF:
                        words[address] = 0xFFFC | max(3 - late, 1)
                    words[address] &= ~(8 << c)
    return words


def setup(desk):
    host, bus = desk.host, desk.host.bus
    p = assemble(".define SEAL 1\n.define DIGITS 0\n.define LEAD 29\n" + SOURCE)
    assert p["judge"].public["lead"] == 29
    host.store_banks(host=1, pages=1)
    host.store_page(0, p["digits"])
    host.store_page(1, p["seal"])
    host.store_banks(pages=1)
    host.store_write(0, table())
    for sm, name in enumerate(("judge", "digits", "answer", "pause")):
        host.load_program(p[name], sm)
    bus.write(R.PAD_IN_INV, 7)                          # 1 is a wire pulled low
    host.pin_match({0: 0, 1: 0, 2: 0})
    host.coder_config(nrzi=False, stuff=0, pair=0)      # only for input 27

    judge = SMConfig.for_program(p["judge"]).set_in_pins(26).set_jmp_pin(27)
    judge.set_in_shift(False, False, 32).set_out_shift(True, False, 32).set_status_irq(6)
    digits = SMConfig.for_program(p["digits"]).set_jmp_pin(1).set_set_pins(27, 5)
    digits.set_in_shift(True, True, 8).set_out_shift(True, False, 4).set_status_irq(7)
    digits.set_host_width(16, rx_top=True).set_tx_peek().set_watchdog_ticks(0, 29)
    digits.extctrl |= 1 << R.EXTCTRL_PAGES_LSB
    answer = SMConfig.for_program(p["answer"]).set_set_pins(0, 3).set_host_width(8)
    answer.set_out_shift(True, False, 4).set_fifo_join("tx")
    pause = SMConfig.for_program(p["pause"]).set_in_pins(0).set_jmp_pin(26).set_in_shift(False, False, 32)
    pause.set_watchdog_ticks(p["pause"].public["timeout"], 955)
    host.sm_init(0, judge, p["judge"].public["start"])
    host.sm_init(1, digits)
    host.sm_init(2, answer)
    host.sm_init(3, pause)
    host.sm_set_pins(2, 0, 0xF)
    host.look_up(0)
    host.put(1, 0b1010)
    bus.write(R.INTE, 1 << 1)                           # the interrupt pin: a word from machine 1
    bus.write(R.SYSCFG, 1 << R.SYSCFG_IRQ_PIN_EN_LSB | 1 << R.SYSCFG_HOSTNIB_W_LSB | 1 << R.SYSCFG_HOSTNIB_R_LSB)
    host.enable_in_sync(15)


def check(x):
    return (sum(a * x[j - 1] for j, a in enumerate(x)) + len(x) + x[-1]) % 256


def payload(coded):
    """The payload of a message that ended properly, or None."""
    if not 2 <= len(coded) <= 33:
        return None
    x = coded[-2::-1]
    return x if check(x) == coded[-1] else None


def operate(s, x):
    y = []
    for j, a in enumerate(x):
        h = (x[0] + j) % 8
        s[h] ^= a
        y.append(s[h])
    return y


def halves(coded):
    """Two words for each byte: two inverted groups, the lower one first, and "there is more"."""
    words = [w for b in coded for w in (~b & 15 | 16, ~b >> 4 & 15 | 16)]
    words[-1] &= 15
    return words


def serve(desk):
    host, bus = desk.host, desk.host.bus
    state, coded = [1, 2, 4, 8, 16, 32, 64, 128], []
    queue = R.sm_reg(2, R.SM_TXF)
    while True:
        if not desk.interrupt():
            desk.run(1)
            continue
        word = host.get(1)
        if word == 0xFFFF:                              # a new message
            coded = []
        elif not word & 255:                            # a byte, inverted
            coded.append(~word >> 8 & 255)
        else:                                           # the message ended properly
            x, coded = payload(coded), []
            if x is None:
                host.put(2, 0)
                continue
            y = operate(state, x)
            words = [1] + halves(y[::-1] + [check(y)])
            bus.write_stream(queue, words[:8])          # the queue holds eight
            for w in words[8:]:
                while not bus.poll() >> 6 & 1:          # full
                    pass
                host.put(2, w)
