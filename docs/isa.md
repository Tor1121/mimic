# Instruction set

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

> **In short.** A state machine understands nine instructions. Each is one
> 16-bit word. For ordinary instructions count one tick, plus delay and
> ticks spent retrying a stalled instruction. A blocking pull can wait
> indefinitely. MOV and OUT to EXEC take a separate tick for the supplied
> instruction. Only its delay applies. Supported PIO encodings are unchanged. The table below
> lists missing settings and later operations. This page covers two things
> that catch people out, where Mimic differs from the Pico, and what Mimic
> does in the corners the Pico's datasheet leaves open.

Assemble with the unmodified `pioasm` or with `mimic-asm`
(`sw/mimic/asm.py`), which is checked word for word against `pioasm`. To
see the instructions at work first, read
[start-here.md](start-here.md): it walks through a four-instruction
program line by line.

## Settings that change how instructions run

[PIO_COMPAT](registers.md#pio_compat) changes execution for the whole
block. It is zero after reset, and the rest of this page describes that
setting. With bit 6 set, IRQ WAIT applies side-set once and retires before
polling. A cleared flag frees the next tick. A force preserves the interrupted
delay. A delay on MOV EXEC or OUT EXEC is spent before the child runs, and a
fractional divider applies its carry one tick later. An OUT that goes past
the pull threshold gets its next word one tick later. Bit 7 disables MOV
PINDIRS and WAIT JMPPIN separately. Bit 4 adds one input clock for IN, MOV
from pins and WAIT PIN. Use the reset setting for the timing examples below.

## The nine instructions

Every instruction has three parts:

```
 15 14 13 | 12 11 10  9  8 |  7  6  5  4  3  2  1  0
  opcode  | delay/side-set |        argument
```

- The **opcode** says which of the instructions it is.
- The **argument** says what to act on: a pin, a register, a count, an
  address.
- The **delay/side-set** field does two small jobs that would otherwise
  cost extra instructions. *Delay* is a number of ticks to wait
  after the instruction, which is how `out pins, 1 [6]` holds a bit for
  seven ticks. *Side-set* writes up to five pins at the same time as the
  instruction runs, which is how a program moves a clock line while it
  shifts data. The five bits are shared: `PINCTRL.SIDESET_COUNT` says how
  many are side-set data (the first of them an enable bit if
  `EXECCTRL.SIDE_EN`), and the rest is the delay.

Example: `jmp x-- bitloop [6]` at address 3, with `bitloop` at address 2,
is opcode 000, delay 6, condition `x--` (010) and address 2:
`000 00110 010 00010` = 0x0642.

| Opcode | Instruction | Argument | What it does |
| --- | --- | --- | --- |
| 000 | `jmp cond, addr` | cond[7:5] addr[4:0] | Jump if: always, `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre`. The `--` forms decrement whether or not they jump. |
| 001 | `wait pol src idx` | pol[7] src[6:5] idx[4:0] | Stall until a pin or IRQ flag equals `pol`. Sources: `gpio` (absolute pin), `pin` (relative to IN base), `irq`, `jmppin` (JMP pin + 0..3). `wait 1 irq` clears the flag when it sees it. |
| 010 | `in src, n` | src[7:5] n[4:0] | Shift n bits (1..32) from `pins`, `x`, `y`, `null`, `status`, `isr` or `osr` into the ISR. |
| 011 | `out dst, n` | dst[7:5] n[4:0] | Shift n bits out of the OSR to `pins`, `x`, `y`, `null`, `pindirs`, `pc`, `isr` or `exec`. |
| 100 | `push [iffull] [block\|noblock]` | 0, iffull[6], block[5] | ISR to RX FIFO, clear ISR. |
| 100 | `pull [ifempty] [block\|noblock]` | 1, ifempty[6], block[5] | TX FIFO to OSR. |
| 101 | `mov dst, [!\|::]src` | dst[7:5] op[4:3] src[2:0] | Copy, optionally inverted or bit-reversed. Destinations: `pins`, `x`, `y`, `pindirs`, `exec`, `pc`, `isr`, `osr`. |
| 110 | `irq [set\|wait\|clear] n [rel]` | clr[6] wait[5] idx[4:0] | Set or clear a flag; `wait` stalls until it is cleared again. `rel` adds the machine number to the two low bits. |
| 111 | `set dst, value` | dst[7:5] value[4:0] | Write a 5-bit constant to `pins`, `x`, `y` or `pindirs`. |

`nop` is `mov y, y`.

## What a tick does

1. On a delay tick count down without starting a program instruction.
   Background refill still runs (step 4).
2. Otherwise evaluate the instruction at the program counter (or a pending
   EXEC'd instruction). Mimic applies side-set on every evaluation,
   including stalled ticks. For `irq wait` this differs from the RP2040
   even with the host idle. See IRQ-WAIT-SIDE below.
3. If it stalls, the program counter does not move and it is evaluated again
   on the next tick. When it completes, load its delay except for
   `mov exec` and `out exec`. Those schedule another instruction with its
   own delay. On Mimic a host force bypasses the divider, discards any
   remaining program delay and keeps its own delay. See INJECT-DELAY in
   [the differences table](#differences-from-the-rp2040).
   For an ordinary instruction the program counter advances (to the jump target, to `WRAP_BOTTOM` if it was at
   `WRAP_TOP`, else by one).
4. [Background autopull](../src/mimic_sm.v#L658-L664) can refill the OSR
   at the end of a tick, including delay and stalled ticks, when the
   threshold is reached and a word is available. See [the timing checks](../sw/tests/test_defined_behaviour.py).

## Two things that catch people out

Both were found in the [held-out round](held-out.md), by sessions that
had only these pages to go by. Neither was written down here before.

### Some words cannot be names

A label, a `.define` name or a program name must not be one of the
assembler's own words.
Capitals make no difference: `Next` is `next`.

Example: a label `next:` is refused with `'next' cannot be used as a
label: it is one of the assembler's own words`. Call it `again:` and the
program assembles.

This is not Mimic's rule. The official `pioasm` (pico-sdk 2.3.1) refuses
every one of these words as a label, as a `.define` name and as a program
name, and `mimic-asm` does the same. `sw/tests/test_asm_vs_pioasm.py`
tries every word in all three places on both tools.

The 55 words:

`auto`, `block`, `clear`, `exec`, `gpio`, `ifempty`, `iffull`, `in`, `irq`,
`isr`, `jmp`, `jmppin`, `left`, `manual`, `mov`, `next`, `noblock`, `nop`,
`nowait`, `null`, `one`, `opt`, `optional`, `osr`, `osre`, `out`, `pc`, `pin`,
`pindirs`, `pins`, `prev`, `public`, `pull`, `push`, `putget`, `rel`, `right`,
`rp2040`, `rp2350`, `rx`, `rxfifo`, `set`, `side`, `side_set`, `sideset`,
`status`, `tx`, `txfifo`, `txget`, `txput`, `txrx`, `wait`, `x`, `y`, `zero`

### An `out` never reaches into the next FIFO word

The OSR holds one word from the TX FIFO at a time, and an `out` takes its
bits from that one word only. If it asks for more bits than the word has
left, it gets the bits that are left and zeros for the rest. The next word
is not touched: the OSR then counts as empty, autopull refills it, and the
following `out` starts at the first bit of the new word.

Example: shift left, autopull at 32 bits, the FIFO holding 0x12345678 and
then 0x9ABCDEF0.

| Instruction | Result | Why |
| --- | --- | --- |
| `out x, 24` | X = 0x123456 | the first 24 bits; 8 are left |
| `out y, 16` | Y = 0x7800 | the 8 bits left, then 8 zeros. Not 0x789A |
| `out isr, 8` | ISR = 0x9A | the first 8 bits of the second word |

Shifting right, the same program gives 0x345678, 0x0012 and 0xF0.

So a field must lie inside one word. A driver that sends fields of mixed
lengths should start a new word wherever the next field would not fit.

Two details:

- **A threshold below 32.** The OSR still holds all 32 bits of the word.
  An `out` that runs past the threshold takes the word's own bits beyond
  it, not zeros, and the refill comes after that `out`.
- **Without autopull** the zeros are the same, and nothing is refilled
  until a `pull`.

This is what the Pico's datasheet describes (the OSR shifts zeros in, and
its counter stops at the threshold). `sw/tests/test_defined_behaviour.py`
has the example above as a test on the reference model.

**When the next word arrives.** After reset, every `out` that uses the word up
has the next one ready in its own tick. On a Pico that holds only for an `out`
that ends exactly on the threshold. One that goes past it gets the word a tick
later, so an `out` in that next tick waits. We
[measured](../verif/silicon/public/README.md#the-case-that-differs) it on
December 26, and PIO_COMPAT bit 6 does the same.

## Differences from the RP2040

| | RP2040 PIO | Mimic |
| --- | --- | --- |
| Instruction memory | 32 words shared by four machines | 32 words for each machine; a load can go to several machines at once |
| Pins | 30 GPIOs | 0..7 bidirectional, 8..15 input/output pairs, 16..23 read the IRQ flags, 24 and 25 read CRC status, 26 reads pad match. Pin 27 reads zero unless `PAIR_EN` is set. It then reports an arriving frame with `MANCH` or pair activity without it. Pins 28 and 29 read the second CRC unit's status. Pin 30 reads the second match. Pin 31 reads zero. Written with `set pins` or side-set from base 27, pins 27..31 name a page of the store for a machine with `EXTCTRL.PAGES` (`docs/registers.md`, "The store") |
| `mov pindirs, src`, `wait pol jmppin` | RP2350 only | supported unless PIO_COMPAT bit 7 is set |
| Stall watchdog | none | `EXTCTRL.WDT_*` |
| Staying in step with a transmitter that has its own clock | resynchronise in the program (`wait` on an edge, then count), per bit or per byte | `EXTCTRL.EDGESYNC`: an external edge on the first IN pin realigns the divider. Self-driven edges are ignored and a simultaneous host divider restart wins. [A two-instruction loop](../sw/tests/test_edgesync.py) tracks a sender over hundreds of bits at the tested offsets |
| NRZI and bit stuffing | in the program (Pico-PIO-USB: 15 instructions to decode) or on the CPU before sending | `EXTCTRL.CODER`: done on the machine's one-bit shifts; a stuff bit is one uncounted turn of the bit loop |
| CRC of what a program shifts | the DMA sniffer can compute CRC-32 or CRC-16-CCITT on transferred bytes. Other polynomials or non-byte fields need a different method. [PIO and DMA comparison](pico-dma.md) | `EXTCTRL.CRC`: two bit-serial units the machines share, any width to 32, controlled through outputs 24..26 and read through inputs 24 and 25 (`docs/registers.md`) |
| Moving words from one machine to another | DMA when one pacing signal suffices, buffered DMA or software otherwise | `EXTCTRL.TXLINK`: the TX FIFO is fed by the RX FIFO of the machine before |
| Reading X, Y, ISR, OSR | by injecting instructions | `SMx_DBG_*` registers |
| `OUT_STICKY`, `INLINE_OUT_EN`, `OUT_EN_SEL` | supported | enabled by PIO_COMPAT bit 0, otherwise read zero |
| `irq prev/next`, `mov rxfifo[]` (RP2350) | n/a | not implemented. Mimic is one block and has no previous or next one. The words of `irq prev n` and `irq next n` are not no-ops, though: they act on this block's own flags by the RP2040's rule for the index (bit 4 adds the machine's number to the two low bits; bit 3 is not looked at), so `prev` reaches flag `n` itself and `next` the flag `rel` would, and `wait 1 irq prev/next n` waits on the same flags. The words of `mov rxfifo[]` (a PUSH or PULL with a non-zero index) execute as no-ops by default. MEASURED with TX_PEEK clear performs ordinary FIFO transfers |
| Instruction written to `SMx_INSTR` (HOST-LATENCY, HOST-DELAY) | The datasheet specifies immediate execution and ignores the forced word's own delay. | The word runs on the next clock regardless of enable or divider. Its own delay counts in ticks unless PIO_COMPAT bit 2 or bit 6 is set. |
| Side-set during `irq wait` (IRQ-WAIT-SIDE) | In [D3Y](proved-for-every-program.md#irq-wait-side-with-the-host-idle) the first issue writes once. A lower-priority write during the wait takes effect. Ordinary `wait` repeats side-set. | With MEASURED clear both instructions repeat side-set, including the release evaluation. A higher-numbered machine can overwrite a lower one on [levels](../verif/formal/program/irq-wait-levels.vcd) or [directions](../verif/formal/program/irq-wait-dirs.vcd). |
| SM restart on an enabled tick (RESTART-EDGE) | Restarting either machine in two synchronized PULL loops [left their PCs different](../verif/silicon/pio_restart_edge-2026-12-22.txt). The reference cancels the issue on that clock. | The instruction still runs before the selective restart. The [trace](../verif/formal/program/restart-edge.vcd) shows the PC advancing through wrap. |
| Forced NOP during a program delay (INJECT-DELAY) | After a NOP forced while stopped, [the next pulse still spent a tick waiting](../verif/silicon/pio_inject_delay-2026-12-22.txt). | With MEASURED clear, loading the host word clears the old delay. The [trace](../verif/formal/program/inject-delay.vcd) shows the next pulse executing the program's second NOP. |

IRQ-WAIT-SIDE changes the request exactly when an `irq wait` already
waiting for acknowledgement is evaluated with at least one enabled
side-set data bit. A zero still counts as a write. The pad latches
are unaffected exactly when removing the repeated writes leaves each
winning value unchanged, counting a held bit when nobody writes.
See [the per-bit test](proved-for-every-program.md#when-is-a-program-unaffected).
Ordinary `wait 1 irq` repeats side-set on both Mimic and the RP2040.

The [two timing probes](proved-for-every-program.md#what-the-traces-taught-us)
used a Pico W with RP2040, `CHIP_ID 20002927`, at 125 MHz on 2026-12-22. These host operations are separate from
`mov exec` and `out exec` issued by the program. Restarting only the divider remains
within the uninterrupted-program proof.

Reserved encodings are meant to execute as no-ops and take one tick (and
then any delay their delay field asks for).
Not all of them do. Where a reserved value sits in one field of an
instruction that is otherwise a real one, the model and the Verilog (they
agree with each other) run the instruction around it. Three such words
were put to a real RP2040 on December 13 (`verif/silicon/pio_reserved.py`;
its printout is kept and held against the model by
`sw/tests/test_silicon_reserved.py`):

| Word | Mimic | A real RP2040 |
| --- | --- | --- |
| `IN` with source 4 (`0x4081` is one bit of it) | shifts zeros in and counts the bits | the same |
| `MOV` with source 4 (`0xa024`; `0xa02c` inverted) | moves zero; inverted, all ones | the same |
| `MOV` with operation 3 (`0xa0fb` from NULL, `0xa0f9` from X) | moves the source unchanged | inverts the source **and** reverses its bits: from X = 21 the OSR became `0x57ffffff` |

So for the first two Mimic is the RP2040, and for the third it is not:
on the RP2040 the two bits of the operation field each do their own
thing (invert, reverse), and both set do both. No assembler produces any
of these words, and the datasheets call all three fields reserved and say
no more. PIO_COMPAT bit 1 selects the combined operation. `verif/lockstep/test_isa_encodings.py` holds the model and the
Verilog to each other on these words and on the `irq prev/next` ones.

These cases come from an audit of this page by a second AI tool, which
changed the model in 192 small ways to see which test would notice
([sw/tests/isa_claims.md](../sw/tests/isa_claims.md); 31 changes that no
test noticed now have one in `sw/tests/test_isa_claims.py`). Its last
section lists more places where a short sentence of this page needs the
context given elsewhere on it.

## Defined behaviour

The RP2040 datasheet leaves a few corners open. This is what Mimic does; the
reference model (`sw/mimic/model.py`) is the precise statement.

1. **IN with autopush, RX FIFO full.** An IN that would complete a word
   for which there is no room takes nothing: the ISR and its count stay as
   they were, and the IN is run again on every tick until there is room.
   The word that is then pushed holds the source as it is at that moment,
   so pins that changed during the wait show their new level. This is not
   our reading of the datasheet but a measurement on an RP2040
   ([December 7 measurement](../verif/silicon/pio_in_stall.py),
   [model check](../sw/tests/test_silicon.py)). The model and RTL changed
   on December 8. Previously they sampled once when the IN first ran. The rp2040js emulator made the same mistake
   until release 1.4.4.
2. **OUT with autopull, OSR empty.** The OUT stalls for at least one tick while
   the refill happens, as in the datasheet's pseudocode.
3. **PULL with autopull enabled** is a no-op while the OSR is full (nothing
   shifted out since it was loaded), so a `pull` after the automatic refill
   does not throw the fresh word away. This is the datasheet's "barrier", and
   it is why pico-sdk drains a FIFO with `out null, 32` instead of `pull` when
   autopull is on. A partly used OSR is replaced, as without autopull.
4. **Non-blocking PUSH to a full FIFO** drops the data, clears the ISR and
   sets `FDEBUG.RXSTALL`. **Non-blocking PULL from an empty FIFO** copies X to
   the OSR and sets `FDEBUG.TXSTALL` even though the instruction completes.
   The [December 22 measurement](../verif/silicon/pio_txstall-2026-12-22.txt)
   establishes this flag behaviour. The datasheet table omits the case.
5. **IRQ flags:** a set and a clear of the same flag in the same cycle leave it
   set.
6. **Delay** applies after the instruction completes, including after a stall,
   and whether or not a JMP is taken. It is ignored on `out exec` / `mov exec`
   (the executed instruction's own delay applies). An instruction written by
   the host keeps its delay: the official Manchester receiver relies on it.
7. **Counts above the limits** (`OUT_COUNT` > 32, `SET_COUNT` or
   `SIDESET_COUNT` > 5) are clamped.
8. **Both FIFO join bits set:** both FIFOs have depth zero.
9. **Watchdog timing:** the vector is taken on the tick after 2^N consecutive
   stalled ticks, if the instruction would stall again on that tick.
