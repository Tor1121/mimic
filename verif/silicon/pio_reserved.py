# Questions for a real RP2040: three instruction words the datasheet calls
# "reserved". Run on a Raspberry Pi Pico (or any RP2040 board) with
# MicroPython:
#
#     mpremote run verif/silicon/pio_reserved.py
#
# Nothing needs to be wired and no pin is used.
#
# Why. Mimic's page of instructions says a reserved word does nothing and
# takes one tick. An audit found three kinds of word where the model and the
# Verilog do something instead (they agree with each other):
#
#     IN  with source 4        shifts zeros in and counts the bits
#     MOV with source 4        moves zero (or, inverted, all ones)
#     MOV with operation 3     moves the source unchanged
#
# The datasheets of the RP2040 and the RP2350 say "reserved" and nothing
# more. Before the page or the chip is changed, this asks what the silicon
# does. Each line prints what the Pico did, what Mimic's model does, and
# what a word that does nothing would have given.
#
# STATUS: run by the project's owner on a Raspberry Pi Pico W on December 13,
# 2026 (the printout: pio_reserved-2026-12-13.txt beside this file). G, G',
# H and H' came out as Mimic's model has them: IN and MOV with source 4 take
# zeros, on the RP2040 as here. I and I' came out as neither column: an
# RP2040's MOV with operation 3 inverts the source AND reverses its bits
# (0xffffffff from NULL; 0x57ffffff from X = 21), where Mimic moves it
# unchanged. docs/isa.md states the difference; the chip is not changed.
# The "mimic" column below is checked by sw/tests/test_silicon_reserved.py,
# which runs the same words on the model and reads the printout.

import time
import rp2

same = []


def report(name, got, mimic, nothing, meaning):
    same.append(got == mimic)
    verdict = "as mimic" if got == mimic else "as a no-op" if got == nothing else "NEITHER"
    print("%-3s got %-12s mimic %-12s no-op %-12s %-10s %s" % (
        name, hex(got), hex(mimic), hex(nothing), verdict, meaning))


NO_WORD = 0xDEADDEAD        # printed when the program pushed nothing


def run(prog, words=()):
    sm = rp2.StateMachine(0, prog, freq=1_000_000)
    for w in words:
        sm.put(w)
    sm.active(1)
    time.sleep_ms(20)
    got = sm.get() if sm.rx_fifo() else NO_WORD
    sm.active(0)
    rp2.PIO(0).remove_program(prog)     # room for the next question's program
    return got


# G. IN with source 4, one bit, into an ISR of all ones (shifting right).
#    Mimic shifts a zero in at the top: 0x7fffffff. A no-op leaves all ones.
@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_g():
    mov(isr, invert(null))
    word(0x4081)
    push()
    label("done")
    jmp("done")


# G'. The same word with autopush after one bit and nothing else. If the
#    word counts a bit, the ISR is pushed (a word of 0 arrives). A no-op
#    pushes nothing.
@rp2.asm_pio(in_shiftdir=rp2.PIO.SHIFT_RIGHT, autopush=True, push_thresh=1)
def test_g2():
    word(0x4081)
    label("done")
    jmp("done")


# H. MOV X from source 4, with X at 21 before. Mimic: X becomes 0.
@rp2.asm_pio()
def test_h():
    set(x, 21)
    word(0xA024)
    mov(isr, x)
    push()
    label("done")
    jmp("done")


# H'. The same, inverted. Mimic: X becomes 0xffffffff.
@rp2.asm_pio()
def test_h2():
    set(x, 21)
    word(0xA02C)
    mov(isr, x)
    push()
    label("done")
    jmp("done")


# I. MOV OSR from NULL with operation 3, after a word was pulled and eight
#    bits of it used. Mimic: the OSR becomes 0. A no-op leaves what was
#    left of the word, 0x00123456.
@rp2.asm_pio(out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_i():
    pull()
    out(y, 8)
    word(0xA0FB)
    mov(isr, osr)
    push()
    label("done")
    jmp("done")


# I'. MOV OSR from X with operation 3, X at 21. Mimic: the OSR becomes 21,
#    as if the operation were "none". A no-op leaves the pulled word.
@rp2.asm_pio(out_shiftdir=rp2.PIO.SHIFT_RIGHT)
def test_i2():
    set(x, 21)
    pull()
    word(0xA0F9)
    mov(isr, osr)
    push()
    label("done")
    jmp("done")


report("G", run(test_g), 0x7FFFFFFF, 0xFFFFFFFF, "in <source 4>, 1 into an ISR of ones")
report("G'", run(test_g2), 0x0, NO_WORD, "the same with autopush at 1 bit: is a bit counted?")
report("H", run(test_h), 0x0, 0x15, "mov x, <source 4>")
report("H'", run(test_h2), 0xFFFFFFFF, 0x15, "mov x, ~<source 4>")
report("I", run(test_i, [0x12345678]), 0x0, 0x00123456, "mov osr, <operation 3> null")
report("I'", run(test_i2, [0x12345678]), 0x15, 0x12345678, "mov osr, <operation 3> x")

print("all as mimic" if all(same) else "not all as mimic: see above")
