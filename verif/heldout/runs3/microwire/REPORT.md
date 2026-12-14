# MICROWIRE · held-out round 3

**Speaks it.** The unmodified `microwire` decoder at
`71f451443029322d57376214c330b518efd84f88` recovered three seeded
commands, writes and readbacks from the pads of `mimic.sim.Sim`. Changing
one shift count in either role broke the content comparison. The claim
covers the serial link. The second role implements a subset of the
example EEPROM's commands.

The source is [AN-452, January 1992](https://www.ti.com/lit/pdf/snoa743).
Page numbers below are the printed ones. I used the decoder as a judge
and did not read its source.

## What runs

| Role | Machines | Instruction words | Store |
| --- | --- | --- | --- |
| Controller | SM0 | 23/32 | None |
| Peripheral | SM1 | 32/32 | 16 data words and 256 dispatch words |
| Both on one chip in the test | 2/4 | 55 total | 272/1,024 words |

The roles can run separately. Pads 0, 1, 2, 3 are DI, SK, CS, DO in
peripheral notation. The driver can move the group. The tests connect
driven pads back to their inputs with the normal synchronizers and a
pull-up on DO for the memory tests. Neither role uses page swaps,
`PIN_MATCH` or the four host data lines.

**Controller.** Figures 6 and 7 give the edge convention. The machine
asserts CS before the first bit, drives DI while SK is low, samples DO
on the instruction raising SK and changes DI on falling edges. SK and
DI finish low. The host supplies the bits, MSB first, so it can include
a start bit or just send an exact-length stream (p. 4). For 33–64 bits
the program waits for the second data word before selection. A push
and pull take the place of two ticks of loop control at the boundary.
The host never has to hit a deadline inside the frame.

**Memory example.** The controller uses active-high CS per pp. 6–8.
It sends a start one, two opcode bits and six more bits. For addressed
operations the low four select a register. A WRITE adds 16 bits.
A READ needs 17 more clocks. The peripheral drives a dummy zero after
the A0 rising edge, then launches D15 through D0 after successive rises.
The controller samples each on the following rise. It checks the dummy
and returns the low 16 bits. At 250 kHz each half-period lasts 2 µs,
above the 0.4 µs DI setup and hold minima in Table I. The delay loop
keeps CS low for at least 2,500 bit periods after programming commands.
The tests check the 10–30 ms window and the low interval between frames.

**Peripheral.** Without host intervention, `LOOK` maps the nine incoming
bits to a word at 0x100–0x1ff. Its high five bits select a program
address. The rest supply an enable bit, a read address or a write prefix.
EWEN and EWDS update Y. READ looks up the selected data word at 0–15
and drives DO only during the response. An enabled WRITE appends the
16 incoming bits to the prefix. On deselection the machine pushes that
word with bit 26 set, so `WRITES` updates the addressed register.
The driver leaves bus cycles free during the exchange. On the direct
model bus a host polling every clock can starve the store.

## Evidence

The decoder calls DI `si` and DO `so`. Its lines begin with `Start bit`,
then pairs such as `SI bit: 1` and `SO bit: 0`. Below, 1 for the start
is included in the SI column. SO has one annotation per subsequent
clock, showing the newly launched bit. During READ that gives seven
pull-up ones, the dummy, the 16 data bits and the held D0. The test
compares all annotations and separately checks the sampling edges,
pulse widths, selection, direction changes, FIFO result and store.

| Seed 452 | WRITE start + SI | READ start + SI | READ SO |
| --- | --- | --- | --- |
| A ← AB87 | `1010010101010101110000111` | `11000101000000000000000000` | `1111111010101011100001111` |
| 5 ← BE1A | `1010001011011111000011010` | `11000010100000000000000000` | `1111111010111110000110100` |
| F ← 4E0B | `1010011110100111000001011` | `11000111100000000000000000` | `1111111001001110000010111` |

For every row EWEN was `100110000`, EWDS was `100000000` and SO was
all ones outside READ. No warnings. Each negative test changes
`out pins, 1` to `out pins, 2` in one program and repeats the first READ.
Both still decode as 26 clocks. The broken controller sends
`10110000000000000000000000`. The broken target gives
`1111111000010011000100111` on SO. Both fail the same equality check.

## Rates and limits

SK takes eight machine ticks, four low and four high. With a 40 MHz
chip clock the fastest demonstrated rate was **5 MHz** at divider 1.
Sigrok read three 64-bit controller frames at that rate with the host
using modelled SPI. A separate DI-to-DO wire test checked every length
from 1 through 64, including streams without a start bit. These are
digital model results. No Table I device is rated for 5 MHz.

At the Table I maxima the decoder also read the MM545X format
(1 + 35 bits at 500 kHz) and DS8908 format (11 + 20 bits at 625 kHz).
Those tests exercise controller output only. The bidirectional NM93C06A
test ran at **250 kHz**, that device's maximum. The controller also sent
ERASE, ERAL and WRAL with the specified low intervals. WRAL follows
the timing diagram on p. 8, marked as outside the data sheet on p. 6.

The peripheral handles complete commands and assumes selection with
SK and DI low. It has no recovery for a frame abandoned mid-command.
It implements READ, WRITE, EWEN and EWDS. It ignores erase and bulk
commands, has no physical programming latency and cannot guarantee retention across reset
or power loss. Nonvolatile retention would need persistent storage or
host backup. The program fills its machine, but there is no demonstrated
chip barrier to adding other commands with another machine or page.
The controller's 64-bit limit is a driver and program choice. The link
needed no chip changes. Electrical loading and real devices were untested.

## Reproduction

Use Python with pytest, sigrok-cli and the unmodified decoder directory
from libsigrokdecode at the revision above. From the repository root,
with `SIGROKDECODE_DIR` set to that checkout's `decoders` directory, run

```sh
python3 -m pytest -q -s verif/heldout/runs3/microwire/test_microwire.py sw/tests/test_heldout_3.py
```

I used sigrok-cli 0.7.2 with libsigrokdecode 0.5.3 and the pinned
`microwire` module first on its search path. All 11 run tests and 10
registration checks passed in 75 seconds. Pico SDK pioasm and
`mimic.asm` agreed on both instruction arrays, wrap points and public
labels. The task took about 11 minutes including environment startup.
