"""One directed test per numbered rule in docs/isa.md, "Defined behaviour".

These pin down what the model does in the corners the RP2040 datasheet leaves
open. The RTL inherits them through the lockstep test.
"""
from mimic import regs as R
from util import Bench, start


def test_rule1_in_autopush_with_rx_full_runs_again():
    """The IN that finds the RX FIFO full takes nothing and is run again on
    every tick of the wait. When room appears, the word that is pushed holds
    the pins as they are then, not as they were when the IN first ran. This
    is what an RP2040 does (verif/silicon/pio_in_stall.py; test_silicon.py
    has the measurement)."""
    b = Bench()
    b.pads_in = 0x11
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    start(b, """
        .program t
        .wrap_target
            in pins, 8
        .wrap
    """, in_shift=(True, True, 8), in_pins=(0,))
    b.run(20)                                   # four pushed, the fifth is waiting
    assert b.host.rx_level(0) == 4
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_RXSTALL_LSB & 1
    b.pads_in = 0xEE
    b.run(20)
    got = [b.host.get(0) >> 24 for _ in range(5)]
    assert got == [0x11] * 4 + [0xEE]
    b.run(4)
    assert b.host.get(0) >> 24 == 0xEE


def test_rule1_bits_already_shifted_in_are_kept_while_the_in_waits():
    """Only the IN that cannot push is run again: what earlier INs put into
    the ISR stays as it was, however long the wait."""
    b = Bench()
    b.pads_in = 0
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    start(b, """
        .program t
        .wrap_target
            in y, 24
            in pins, 8
        .wrap
    """, in_shift=(False, True, 32), in_pins=(0,))
    b.host.sm_exec(0, 0xE040 | 21)              # set y, 21
    b.run(40)
    assert b.host.rx_level(0) == 4
    b.pads_in = 0xFF
    b.run(200)                                  # a long wait
    got = [b.host.get(0) for _ in range(5)]
    assert got[1:] == [21 << 8] * 3 + [(21 << 8) | 0xFF]       # (the first word was begun before Y was set)


def test_rule2_out_with_empty_osr_waits_for_the_refill():
    """With autopull, the first OUT after the OSR runs dry never sees stale data."""
    b = Bench()
    start(b, """
        .program t
            out x, 32
            out y, 32
        done:
            jmp done
    """, tx=(0xAAAA5555, 0x12345678), out_shift=(True, True, 32))
    b.run(12)
    sm = b.model.sm[0]
    assert (sm.x, sm.y) == (0xAAAA5555, 0x12345678)


def test_rule3_pull_is_a_barrier_after_background_refill():
    """After the OSR is refilled automatically, an explicit PULL must not throw
    the fresh word away."""
    b = Bench()
    prog = start(b, """
        .program t
            out x, 8
            pull
            out y, 8
        public done:
            jmp done
    """, tx=(0xA1, 0xB2), out_shift=(True, True, 8))
    b.run(12)
    sm = b.model.sm[0]
    assert (sm.x, sm.y) == (0xA1, 0xB2)
    assert sm.pc == prog.public["done"]
    assert b.host.tx_empty(0)


def test_rule3_pull_replaces_a_partly_used_osr():
    """A PULL in the middle of a word still discards the rest of it, with or
    without autopull; a second PULL straight after is the barrier again and
    does not block on the empty FIFO."""
    b = Bench()
    prog = start(b, """
        .program t
            out x, 8
            pull
            mov y, osr
            pull
        public done:
            jmp done
    """, tx=(0x11223344, 0x55667788), out_shift=(True, True, 32))
    b.run(12)
    sm = b.model.sm[0]
    assert (sm.x, sm.y) == (0x44, 0x55667788)
    assert sm.pc == prog.public["done"]


def test_rule4_nonblocking_pull_from_empty_fifo_copies_x():
    b = Bench()
    start(b, """
        .program t
            set x, 21
            pull noblock
            mov y, osr
        done:
            jmp done
    """)
    b.run(8)
    assert b.model.sm[0].y == 21
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_TXSTALL_LSB & 1


def test_rule4_nonblocking_push_to_full_fifo_drops_and_flags():
    b = Bench()
    start(b, """
        .program t
            set x, 5
        again:
            mov isr, x
            push noblock
            jmp x-- again
        done:
            jmp done
    """)
    b.run(40)
    assert [b.host.get(0) for _ in range(4)] == [5, 4, 3, 2]     # 1 and 0 were dropped
    assert b.host.rx_empty(0)
    assert b.model.sm[0].isr == 0
    assert b.bus.read(R.FDEBUG) >> R.FDEBUG_RXSTALL_LSB & 1


def test_rule5_irq_set_wins_over_clear_in_the_same_cycle():
    b = Bench()
    setter = """
        .program s
            irq nowait 0
        done:
            jmp done
    """
    clearer = """
        .program c
            irq clear 0
        done:
            jmp done
    """
    start(b, setter, sm=0, enable=False)
    start(b, clearer, sm=1, enable=False)
    b.host.enable_in_sync(0b11)                 # both execute on the same clock
    b.run(4)
    assert b.bus.read(R.IRQ) & 1


def test_rule6_delay_runs_after_a_stalled_instruction_completes():
    """`wait` with a delay: the delay starts when the wait is satisfied."""
    b = Bench()
    b.bus.write(R.INPUT_SYNC_BYPASS, 0xFFFF)
    start(b, """
        .program t
            set pindirs, 1
            wait 1 gpio 1 [5]
            set pins, 1
        done:
            jmp done
    """, set_pins=(0, 1))
    b.run(10)
    assert b.model.pad_out & 1 == 0
    mark = len(b.out)
    b.pads_in = 0b10
    b.run(12)
    rise = b.wave(0).index(1, mark)
    # wait completes on the first cycle it sees the pin, 5 delay cycles, then
    # the SET executes and the pad changes at the end of that cycle
    assert rise - mark == 6


def test_rule7_set_count_above_five_is_clamped():
    b = Bench()
    b.host.sm_set_pins(0, 0xFF, 0xFF)           # all eight low pads high
    start(b, """
        .program t
            set pins, 0
        done:
            jmp done
    """, enable=False)
    b.bus.write(R.sm_reg(0, R.SM_PINCTRL), 7 << R.PINCTRL_SET_COUNT_LSB)
    b.host.set_enabled(1)
    b.run(6)
    assert b.model.pad_out & 0xFF == 0xE0       # five pins cleared, not seven


def test_configuration_writes_go_through_the_sequencer():
    """Configuration registers are latches behind a write sequencer: a write
    is visible two clocks after the bus write, and one arriving in the two
    clocks after another is ignored. Ordinary registers act on the next clock."""
    b = Bench()
    m = b.model
    pinctrl = R.sm_reg(0, R.SM_PINCTRL)
    m.step(0, ("w", pinctrl, 0x1234))
    assert m.step(0, ("r", pinctrl)) == R.PINCTRL_RESET        # one clock later: not yet
    assert m.step(0, ("r", pinctrl)) == 0x1234                 # two clocks later
    m.step(0, ("w", pinctrl, 0x1111))
    m.step(0, ("w", R.sm_reg(1, R.SM_PINCTRL), 0x2222))        # too soon: ignored
    m.step(0, ("w", R.INTE, 0x00FF))                           # too soon: ignored
    m.step(0, ("w", R.SYSCFG, 1))                              # taken
    m.step(0, ("w", R.IRQ_FORCE, 0x80))                        # not sequenced: next clock
    assert m.irq == 0x80
    m.step(0)
    assert m.sm[0].pinctrl == 0x1111 and m.sm[1].pinctrl == R.PINCTRL_RESET
    assert m.inte == 0 and m.syscfg == 1
