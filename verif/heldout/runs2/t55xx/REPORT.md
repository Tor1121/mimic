# t55xx (what a reader sends to an ATA5577C tag): report of the held-out run

Started: 2026-12-11 22:05:22 UTC (the first `date -u`).
Finished: 2026-12-11 22:54:58 UTC (the last `date -u`). About 50 of the 90 minutes were used, the stop of about a minute not counted.

The process that runs the session stopped at about 22:36 UTC and was
restarted by the organising session; my `date -u` after the restart
showed 22:37:04. One test command was cut off by it and was run again;
the files were as I had left them. The organising session's message is
quoted at the end. Before that, from about 22:20 to 22:30, one of my own
test runs sat in the ten-minute limit of a shell command (the test file
was too slow at the time); those ten minutes are mine.

## Verdict: Speaks it

For the part the decoder covers, which is the reader's side: the commands
a reader sends by making gaps in its field, in the fixed-bit-length
protocol of the data sheet.

sigrok's `t55xx` decoder at the pinned commit, unmodified, reads the pad
from the reference model and reports the bits that were sent and, where
it has fields, the opcode, password, lock bit, data and block address
that were sent: for each of the seven kinds of command in the data sheet,
three contents drawn from a seed (20261211). Six programs made wrong on
purpose are not accepted. 36 tests pass (3 minutes 9 seconds on this computer).

The limits of that sentence, all of which are in the tests:

1. **The decoder's options.** Its own least length for a gap is 20 field
   clocks, for the start gap and the write gaps alike. The data sheet
   (tables 5-9 and 5-10) says 8 to 50, typically 15, for the start gap
   and 8 to 20, typically 10, for a write gap. The program makes 15 and
   10, and the judge is run with `start_gap=8:w_gap=8`, the data sheet's
   numbers. With no option set, the decoder reads nothing from gaps of
   15 and 10 (tested). So that the decoder is also shown as it comes, the
   same program assembled with a start gap of 30 and write gaps of 20
   (four numbers at the top of the source; both are inside the data
   sheet's ranges) is read by it with those options untouched
   (`test_decoder_as_it_comes`).
2. **Its guess at an EM4100 number** inside the data of a write
   (`em4100_decode`, on by default) is switched off in the tests, because
   its output (single hex digits) cannot be told from the bit row. Run by
   hand with no option at all on the 30/20 program it printed the same
   fields plus that guess (shown below).
3. **What the decoder has fields for.** It names fields for commands of
   2, 38 and 70 bits. The direct access (6 bits) and the wake-up (34
   bits) it reports as bits only, so for those the bit row is what is
   compared. A direct access with password is 38 bits, the length of a
   write without one; only the tag's password mode tells the two apart
   (table 6-1), and the decoder shows it as a write. The test expects
   exactly that reading of the 38 bits.
4. **The configuration register.** For a write to block 0 the decoder
   adds nine lines that take the data apart. Two are compared with the
   data sheet (master key, bits 1 to 4; sequence terminator, bit 29).
   Where the other fields lie is in a figure whose text my tool for web
   pages did not give me, so the other seven lines are counted and not
   compared.
5. **The judge does not count field clocks.** See "A weakness of the
   judge".

## How the specification was read, and one thing taken from the judge

The data sheet was read at the address given, five times, each time as
an answer of the fetching tool to questions I put (it does not hand over
the text; it marked what it gave as a stored copy retrieved on
2026-12-09). The
numbers of tables 5-9 to 5-13, the bit counts of table 6-1, the label
strings of figures 5-8 to 5-18 and the prose came through. The drawings
did not. What follows from that:

- **Times and content are from the data sheet.** Gaps, the 24 and 56
  field clocks between two gaps (12 and 28 in the fast mode), the order
  of the fields, the three other downlink protocols, the 6 ms of
  programming, the 3 ms before the first gap.
- **A gap after the last bit** is my reading: a bit is the time between
  two gaps, so the last bit needs a gap to end it, and "no gap for more
  than 64 field clocks" then ends the command. The text does not say it
  in words. The judge agrees (the wrong program without that gap loses
  its last bit).
- **Which end of a number is bit 1** is not in the data sheet. It
  numbers a block's bits 1 to 32 and sends bit 1 first. The driver takes
  bit 1 as the most significant bit; the decoder prints the same hex
  numbers, so it has the same habit.
- **The two padding zeros** of the leading-zero-reference and 1-of-4
  protocols are placed between opcode and password. The text says so for
  the protected write; for the direct access and the wake-up only the
  bit counts (40 and 36) are given, and I put the zeros in the same
  place.
- **Taken from the judge, and said plainly: what is on the wire.** The
  data sheet describes a radio field. My first program put the envelope
  of the field on a pad (1 = field on, 0 = gap), with every time already
  as it is now. The decoder made nothing of it. Feeding it waveforms I
  drew in Python showed that it wants the field itself: a square wave of
  the coil's frequency that stands still in a gap. I then added the
  second machine, which makes that square wave from the envelope. No
  time and no bit was changed to suit the judge.

## What was written

| File | What |
| --- | --- |
| `t55xx.pio` | `t55xx` (16 instructions), `t55xx_fast` (16, the fast downlink mode: two numbers differ), `t55xx_carrier` (2), and for the other role `t55xx_gapdet` (3) and `t55xx_rx` (15) |
| `driver.py` | `T55xxReader`: `write`, `read`, `wake_up`, `regular_read`, `reset`, `send_bits`; `T55xxTag.poll()`; `parse()` |
| `test_t55xx.py` | 36 tests |

**Machines and pads, reader:** two machines, 18 instructions. Machine 0
(`t55xx`) makes the envelope on a bidirectional pad; a tick is one field
clock. Machine 1 (`t55xx_carrier`) reads that pad back and makes one
period of the coil for every tick in which the envelope is 1, on a second
pad; a tick is half a field clock. The decoder is given the second pad. A
reader whose coil driver has its own oscillator needs only machine 0.

**How the envelope program works.** A command is a row of intervals
(field between two gaps). The host writes each as a number s of two bits
and the program keeps the field on for 24 + 16 s ticks (fast: 12 + 8 s),
then makes a write gap. That one rule covers all four downlink protocols
of the data sheet: fixed bit length (s = 0 and 2: 24 and 56), long
leading reference (the same after a reference interval of 160, counted by
a second small loop), leading zero reference (s = 0 and 1 after a
reference of the length of a 0), 1 of 4 (s = 0 to 3, two bits to an
interval). The first FIFO word carries the number of intervals and the
length of the long reference. After the last gap the program keeps the
field on for 1,029 ticks (8.2 ms) before it takes the next command, and
514 ticks before the first.

**Chip additions used.** A program memory for each machine (four
programs in the both-roles test, 36 instructions); the joined TX FIFO of
8 words; in the tag role the stall watchdog, twice: as the gap detector
("no field clock for one field clock's time") and as the end of a command
("no gap for 32 ticks more").

**The store, the four data lines, looking up: not used.** A command is
at most 6 FIFO words (16 bits of header and 73 intervals of 2 bits), the
joined FIFO holds 8, and the driver stops the machine while it writes
them (the field stays on) and starts it when all are in. So the host
cannot stretch an interval in the middle of a command, and there is
nothing for a stream from the store to do.

## Rates shown, for a 40 MHz chip clock

| What | Dividers (carrier, envelope) | Result |
| --- | --- | --- |
| 125 kHz coil at 40 MHz, host through the SPI port (`test_chip_clock_40mhz`) | 160, 320 | one write read by the decoder; envelope exactly 15, 10, 24 and 56 field clocks of 320 clocks |
| **Fastest:** dividers at their least (`test_fastest`) | 1, 2 | a "coil" of 20 MHz, 160 times a tag's; all 21 commands read by the decoder. A 0 takes 1.7 us and a 1 takes 3.3 us with their gaps: 300 to 590 kbit/s |
| 100, 150 and 134.2 kHz (`test_coil_frequencies`) | not whole numbers for the last two | read by the decoder; run at a model clock of 0.5 and 0.625 MHz, not at 40 MHz |

At a tag's own 125 kHz a 0 takes 272 us and a 1 takes 528 us with their
gaps, 1.9 to 3.7 kbit/s; that is the protocol's speed, and the chip has
a factor of 160 over it. All other tests run the model at 0.5 MHz (four
clocks to a field clock) to keep them short.

## What the decoder printed

First content of "write" (page 0, block 3, lock 1, data 0xD814E80A),
options `start_gap=8:w_gap=8:em4100_decode=off`, the bit row shortened:

```
Start gap, Write mode exit            (the pad before the reader is set up: no field, no bits)
Start gap, Write gap, 1, Bit, Write gap, 0, Bit, ... (38 bits) ..., Write mode exit,
Opcode: 10, Lock: 1, Data: D814E80A, Addr: 3
```

The three contents of each kind, bits as the decoder gave them:

```
write            10111011000000101001110100000001010011  Opcode: 10, Lock: 1, Data: D814E80A, Addr: 3
                 11011000001110001111011110111011111111  Opcode: 11, Lock: 0, Data: C1C7BDDF, Addr: 7, Password: C1C7BDDF
                 10000100111110110111100010000100100000  Opcode: 10, Lock: 0, Data: 27DBC424, Addr: 0, Safer Key: 2,
                     Data Bit Rate: RF/100, Modulation: Reserved, PSK-CF: RF/4, AOR: 0, Max-Block: 1, PWD: 0,
                     ST-sequence terminator: 0, POR delay: 0
protected write  (70 bits)  Opcode: 11, Password: C3FB0625, Lock: 0, Data: BC2479A3, Addr: 2
                 (70 bits)  Opcode: 10, Password: C2542F51, Lock: 1, Data: 1A4C16DD, Addr: 5
                 (70 bits)  Opcode: 10, Password: 3A01CB4, Lock: 1, Data: 69DFD4C2, Addr: 1     (sent: 0x03A01CB4)
direct access    100110, 110101, 100000                  (no fields)
... with password 10111100011000001110110000001000010100 Opcode: 10, Lock: 1, Data: E3076042, Addr: 4
                     (sent: page 0, password 0xF183B021, block 4; the decoder's "lock" is the password's first bit
                     and its "data" the other 31 and the 0 that follows)
wake-up          1111100111011000010011010110100110 and two more (no fields)
regular read     11, 10, 10                               Opcode: 11, Opcode: 10, Opcode: 10
reset            00, 00, 00                               Opcode: 00 (three times)
```

With no option at all, on the program with gaps of 30 and 20 (by hand,
four commands: a write, a protected write, a direct access, a reset):

```
Start gap, Write mode exit, Start gap, Write mode exit, Opcode: 10, Lock: 0, Data: 12345678, Addr: 3,
Start gap, Write mode exit, Opcode: 11, Password: CAFEF00D, Lock: 1, Data: DEADBEEF, Addr: 1,
EM4100 header, 5, 6, F, E, Partial nibble, Start gap, Write mode exit, Start gap, Write mode exit, Opcode: 00
```

The wrong programs, and what the decoder made of three writes and a
regular read:

| Made wrong | Decoder |
| --- | --- |
| A 1 lasts 44 field clocks (48 to 64 are due) | rows of zeros, cut short; no fields |
| Write gaps of 5 field clocks | nothing |
| No gap after the last bit | 37 bits where 38 were sent; no fields |
| One interval fewer than asked | 37 bits; no fields |
| The carrier does not stop in a gap | nothing |
| Start gap of 7 field clocks | the first bit lost; no fields |

## The tests

| Test | What it shows |
| --- | --- |
| `test_three_contents` (7) | The brief's test: per kind of command, three contents from the seed, decoder against what was sent |
| `test_all_kinds_one_after_another` | Seven commands of different lengths in a row on one machine |
| `test_decoder_as_it_comes` | The decoder's own gap limits, on gaps of 30 and 20; and that it reads nothing at 15 and 10 with them |
| `test_fast_downlink` | The fast mode (12 and 28), the decoder's bit limits set to table 5-10's; normal is not read as fast nor fast as normal |
| `test_coil_frequencies` (3), `test_chip_clock_40mhz`, `test_fastest` | The rates above |
| `test_times_of_the_tables` (8) | Without the judge: all four downlink protocols in both modes, every run of the envelope against tables 5-10 to 5-13 to the field clock, the bit counts of table 6-1, the padding zeros, 3 ms of field before the first gap and 6 ms after each command, and one period of the coil for each field clock |
| `test_wrong_program_is_not_accepted` (6) | The table above |
| `test_the_judge_does_not_count_field_clocks` | Below |
| `test_tag_hears_a_reader` (5), `test_tag_hears_the_chips_own_reader` | The other role |

Only the fixed-bit-length protocol has a judge. The long-leading-
reference, leading-zero-reference and 1-of-4 protocols are in the
program and the driver and are checked against the tables only.

## A weakness of the judge

The data sheet's times are numbers of field clocks, and a tag counts
them. The decoder measures the time between two gaps and divides by the
period of the coil it was told. A carrier made wrong on purpose, at half
the coil's frequency (12 periods where 24 are due), is read by the
decoder without complaint. That was to be one of the wrong programs; it
is kept as a test of its own instead. That the program as written makes
exactly one period for each field clock is checked by
`test_times_of_the_tables`, not by the judge.

## The second role

A T55xx tag has two halves: it hears the reader's commands and it
answers by damping the field. The first half was tried and works on the
model. The second was not written.

**Hearing (tried, works):** two machines, 18 instructions.
`t55xx_gapdet` looks at the field on an input pad and gives its envelope
on a bidirectional pad. `t55xx_rx` reads the envelope: a gap within 36
field clocks of the last is a 0, a later one a 1, none for 32 more is
the end of the command. It gives the host the bits and their number.

- Behind a reader written in the test from table 5-10: all 21 commands
  at the typical times, and all seven kinds at four corners of the table
  (start gap 8 and 50, write gap 8 and 20, a 0 of 16 and 32, a 1 of 48
  and 64 field clocks).
- Behind the chip's own reader, all four machines in one chip: the 21
  commands come out as they went in.
- Its limits. The receiver runs on the chip's clock, not on the field's
  as a tag does, so the coil's frequency has to be told to it; how far
  off it may be was not measured. It takes an interval of up to about 70
  field clocks as a 1 (the table ends at 64) and has no lower limit for
  a 0. The chip's clock must be at least eight times the coil's
  frequency. The field has to rest low in a gap. `poll()` returns
  nothing while a command is coming in and must be called before a third
  long command fills the FIFO. Fixed-bit-length protocol and normal mode
  only; the tag's own modes (password, which command a length means) are
  in `parse()` on the host, not in the chip.

**Answering (not tried):** what the tag sends back (blocks in Manchester,
bi-phase, FSK or PSK at the configured bit rate, the sequence
terminator) has no program here, and the decoder does not read that
direction. I have no demonstration either way. A tag that answers a
direct access by itself would be a use for looking up in the store (the
block's number in, the block out); that is a guess, not a result.

## What I could not do, and what the chip would have needed

Nothing was missing for the reader's side. Smaller things:

- The start gap can be set from 3 to 48 field clocks and a write gap
  from 2 to 32, by the four numbers in the source; the data sheet allows
  a start gap up to 50. They are fixed when the program is assembled,
  not chosen by the host for each command.
- The test-mode opcode "01" has no command of its own in the driver
  (`send_bits` sends any row of bits).
- The envelope's pad has to be one the chip can read while driving it
  (pads 0 to 7). The test arranges that reading in the model, as a
  bidirectional pad does it on the chip; `SYSCFG.LOOPBACK` was not used.
- An output-only pad is low from reset until the driver has set the
  reader up. On the field's pad that is a field that is off and then
  comes on; the decoder calls it a start gap with no bits after it.
- Reading the specification through a tool that answers questions and
  does not show figures cost more than the chip did: see "How the
  specification was read".

## The organising session's message (22:37 UTC), in full

> From the organising session, about the tools and not about the chip:
> the process that runs your session stopped at about 22:36 UTC and has
> been restarted. That was a fault of the tools, not of your work. Carry
> on from where you were. Your files in your copy are as you left them,
> but a command that was running may have been cut off, so check before
> you trust its result. The minutes lost to the stop do not count
> against your 90. Run `date -u` now, and note the stop and the restart
> in your report.

No other message came.
