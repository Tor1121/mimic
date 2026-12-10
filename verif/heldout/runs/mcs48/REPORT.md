# mcs48: report of the held-out run

Started: 2026-12-10 15:00:43 UTC (first command, `date -u`).
Finished: 2026-12-10 15:18:56 UTC.

## Verdict claimed: **Speaks it** (the processor's side, which is what the decoder decodes)

sigrok's `mcs48` decoder ("Intel MCS-48 external memory access protocol":
ALE, /PSEN, D0..D7, A8..A11) reads the pads of the reference model and
reports, fetch for fetch, the addresses the test asked for and the bytes
the memory model on the bus holds at them, for three contents drawn from a
seed, at two timings; six programs made wrong on purpose are not accepted.
`cd sw && python3 -m pytest -q ../verif/heldout/runs/mcs48/test_mcs48.py`:
25 passed (with `SIGROKDECODE_DIR` and `LD_LIBRARY_PATH` set as the
organiser's page says).

The second role (answering as the program memory) was tried. As a memory
it **does not fit**: the chip has no store an address can look into. A
reduced form, bytes queued in fetch order, was built and passes the same
judge; details below. By the page's rule it does not change the verdict.

## What the program does, and from which part of the manual

`mcs48.pio`, program `mcs48_cpu`: the chip is an 8035/8039 fetching from
external program memory. Per machine cycle (28 ticks):

1. ALE rises; port 2's lower half still shows its I/O data (3.1.3: "always
   present on Port 2 lower at the rising edge of ALE").
2. The 12-bit counter goes out: low eight bits on BUS, high four on
   P20..P23 (3.1.1 step 1); ALE falls two ticks later (3.1.1: "the trailing
   edge of ALE is used to latch the address").
3. BUS floats, then /PSEN goes low for seven ticks (3.1.1: "BUS reverts to
   input (floating) mode").
4. /PSEN rises and the byte on BUS just before is taken; port 2 gets its
   data back (3.7: "restored when the fetch is complete"); the byte goes to
   the host.

The counter counts up inside the program (X holds it inverted, `jmp x--`
counts, `mov pins, !x` puts it on twelve pads at once); a run of 1 to 256
consecutive fetches costs the host one word. The driver never lets a run
pass 7FF: the manual's counter goes 7FF -> 000 and leaves bit 11 alone
(3.1.2), and the test has runs across both 7FF and FFF. With no run
queued the machine makes cycles of ALE alone, because the manual has ALE in
"every machine cycle" and /PSEN only in a fetch (3.6); the decoder ignores
them, as it should.

Pads: BUS on 0..7 (bidirectional), P20..P23 on 8..11, ALE on 12, /PSEN on
13 (driven inverted through `PAD_OUT_INV`, so that it is high from the
host's first write and stays high while the host executes set-up
instructions).

## Instructions and machines

| Program | Instructions | Machines | Pads | Extras of the chip used |
| --- | --- | --- | --- | --- |
| `mcs48_cpu` (processor) | 19 of 32 | 1 | 14 (8 bidirectional, 6 outputs) | `PAD_OUT_INV` on one pad; otherwise plain PIO (`mov pindirs`, `mov y, status`) |
| `mcs48_mem` (second role, reduced) | 12 of 32 | 1 | 8 bidirectional, 6 inputs | watchdog, `PAD_IN_INV`, 16-bit host words |

## Rate, for a 40 MHz chip clock

| Divider | Machine cycle | Fetches a second in a run | Which part's limits the test holds it to |
| --- | --- | --- | --- |
| 2 | 56 clocks, 1.4 us | 714,286 | 8049/8039 (shortest cycle in the manual 1.36 us, 11 MHz crystal) |
| 4 | 112 clocks, 2.8 us | 357,143 | 8048/8035 (shortest cycle 2.5 us, 6 MHz crystal) |
| 1 | 28 clocks, 0.7 us | 1,428,571 | none: faster than any part of the manual; shown with a 100 ns memory model only to say where the chip's limit is |

The fastest rate I claim for the protocol is the first row: **1.4 us a
fetch, 714 kbyte/s**. The 8049's 1.36 us itself is 54.5 clocks and was not
shown; nor was the 8048's 2.5 us exactly (the program's 28 ticks give 2.8
us at an integer divider). `test_times_are_the_manuals` measures the
waveform against the A.C. tables as I read them: tLL, tAL, tLA, tAFC, tCC,
tCY of the processor, the 8355/8755A's own set-up, hold, latch-to-strobe
and strobe width, and that the memory is given tRD and tAD plus the two
clocks of the chip's input synchroniser.

These rates are inside a run. The host decides the average: with the host
behind the chip's SPI port at clk/8 (`test_slow_host_over_spi`) the same
content came to about 43,000 fetches a second, the bus making ALE-only
cycles between runs and the machine waiting at `push` (cycle stretched to
184..672 clocks) when the host had not yet taken a byte. Nothing was lost
or fetched twice.

## What the decoder printed

One line a fetch, `address:data`. First lines of the three contents
(divider 2; 52, 62 and 53 fetches, all equal to what was expected):

```
mcs48-1: 018C:23  mcs48-1: 0F6E:EB  mcs48-1: 053C:A3  mcs48-1: 053D:D0  mcs48-1: 053E:AD  mcs48-1: 053F:CF
mcs48-1: 0E9D:3D  mcs48-1: 04E1:F4  mcs48-1: 04E2:E7  mcs48-1: 04E3:F7  mcs48-1: 04E4:83  mcs48-1: 04E5:58
mcs48-1: 02A7:A7  mcs48-1: 02A8:AE  mcs48-1: 02A9:7A  mcs48-1: 02AA:88  mcs48-1: 02AB:1C  mcs48-1: 0967:60
```

The same contents pass at divider 4. For each content the bytes the chip
handed to its host equal the memory's as well, the chip and the memory
never drove BUS in the same clock, and every ALE-to-ALE distance in the
recording is 28 ticks.

Wrong on purpose (content 1; 52 fetches expected):

| What was broken | Decoder | Lines equal to the expected |
| --- | --- | --- |
| BUS driven only when ALE falls (no set-up) | right addresses, wrong bytes (`018C:4F` for `018C:23`) | 0 |
| counter counts down | `0E73:A3 0091:07 0AC3:D4` ... | 0 |
| no /PSEN | prints nothing | 0 |
| /PSEN two ticks long (shorter than the memory's tRD) | right addresses, wrong bytes | 0 |
| BUS never released | right addresses, wrong bytes; 936 clocks of two drivers | 0 |
| port 2 restored before /PSEN | right addresses, wrong bytes | 0 |

## How far the test is the specification's and how far the judge's

The judge checks less than the manual asks, so the test adds its own
checks, and I say here which is which.

- The decoder does not look at times. In the first wrong program the
  address appears on BUS in the very sample in which ALE falls and the
  decoder still reports it right. That program is rejected only because
  the test's memory model (an 8212 latch that follows BUS while ALE is high,
  a memory with tRD and tAD, section 3.1.4) latched noise and answered
  from another address. Four of the six rejections come through that
  model, written by me from the manual, and not from the decoder alone.
- A wire nobody drives carries random levels in the test, the memory puts
  out random levels until its access time has passed and after /PSEN
  rises, and port 2 carries a random nibble outside the fetches. A program
  that took the address or the byte at another moment would show it.
- The timing limits are checked by `test_times_are_the_manuals`, not by
  sigrok.

What I could not check against the manual: I read it through the web
fetch tool, which returns an answer about each 100,000-character part and
not the pages. I asked about the first four of eight parts (the first half
of the document: chapters 1 to 6 and the start of 7) and not the rest. The
timing diagrams came back as unreadable, so the order of events in a cycle
is from the text of 3.1.1, 3.1.3, 3.7 and the pin descriptions, and the
numbers from the A.C. tables as the tool returned them (two columns each;
I took 8048: tLL 400, tAL 150, tLA 80, tCC 700, tRD 500, tAD 950, tDR
0..200, tAFC 0 ns; 8049: 150, 70, 50, 300, 200, 400, 0..100, -10 ns). Where
inside the cycle a real part puts each edge (its five states) I did not
get; the program meets the limits, it does not copy a real part's
proportions. What BUS carries in a cycle without a fetch I did not find;
the program leaves it floating.

I did not read the decoder's source. I ran `sigrok-cli -P mcs48 --show`
(its help text: channel names) and the decoder itself. No other
description of the protocol was used.

## The second role: answering as the program memory

Tried, in two steps.

**As a real memory: does not fit, for want of a mechanism.** A memory
answers an address it learns at ALE's falling edge within tAD: 400 ns
(8049, and the 8355's own figure) or 950 ns (8048). The chip has no
table to look into: per machine 32 instruction words, two 32-bit
registers, two shift registers and a 4-word FIFO, and no instruction
that reads a stored word chosen by a pin pattern (the smallest program
memory in the manual is 1K x 8). The host cannot look it up either: one
status look and one byte over SPI take about 17 us (docs/tutorial.md),
and the processor's longest cycle is 15 us. What the chip would need: a
small memory that a program can index, for instance "`mov pins`/`out`
from a RAM addressed by the ISR", of at least 1K bytes for the smallest
MCS-48 system; or a host port some forty times faster.

**As a stream: built, and passes.** `mcs48_mem` (12 instructions, one
machine) does everything of the memory's side except choosing the byte:
it follows BUS and A8..A11 while ALE is high and keeps them when it falls
(the 8212's job), waits for /PSEN, drives BUS three clocks after /PSEN's
pad fell, lets go three clocks after it rose, and gives the latched
address to the host; a cycle without /PSEN ends through the watchdog. The
byte it drives is the next of those the host queued. That serves a
processor whose fetches the host knows beforehand (code running straight
on), nothing else. `test_stream_answers_a_processor`: against a model of
the processor's bus cycle taken at the manual's hardest limits (8049: 55
clocks a cycle, 1.375 us; 8048: 100 clocks, 2.5 us; jumps, and cycles
without a fetch mixed in), three contents each, the decoder reports the
processor's addresses with the chip's bytes (`mcs48-1: 088F:DC`,
`0890:3D`, `0891:01`, `0892:6F`, ...), the chip's latched addresses equal the
processor's, the data are steady from tRD after /PSEN fell until it
rose, the chip is off the bus within tDR and never on it with the
address. Three wrong variants are rejected by the decoder.
Limits of that demonstration: the host talked to the model directly, one
clock an access. Over SPI the host could not keep even the stream fed at
these cycle times (17 us a byte against 1.4 to 2.8 us a fetch); four
bytes a word and a slow processor (5 us a cycle or more) might, and I did
not build or show that. With the 8049's tLA and tDR the margins against a
clock that is not the chip's are zero to one clock (25 ns); in the model
both sides run on one clock.

## What I could not do, and what the chip would have needed

| Not done | Why | What the chip would need |
| --- | --- | --- |
| A real program memory (second role) | no addressable store; host 17 us away, tAD 0.4 to 0.95 us | a program-indexed RAM of 1K bytes or more |
| /PSEN high from power-on | output pads 8..15 are low from reset until the host writes; /PSEN is active low, so an attached memory is enabled (onto a bus nobody else drives) until the driver's first write to `PAD_OUT_INV` | a reset level per output pad, or a ninth bidirectional pad for a pull-up |
| An unbroken cycle whatever the host does | the fetched byte must go somewhere: at `push` the machine waits, bus at rest, if the RX FIFO is full (4 bytes). A real processor only stops when single-stepped, and then with ALE high and the address out (2.4.1), which I did not imitate | deeper FIFOs or a faster host port; nothing in the instruction set |
| The 8049's 1.36 us and the 8048's 2.5 us cycles exactly | 54.5 and 100 clocks; the program is 28 ticks | nothing: a 25-tick variant of the program would give 2.5 us at divider 4; I did not write it |
| The rest of the MCS-48 bus | external data memory (/RD, /WR, MOVX) and the 8243 expander (PROG) are other cycles on the same wires; the decoder does not decode them and I did not write them. A12 (the decoder's optional channel, a software-driven port pin) is not driven | pads: /RD, /WR and PROG would be three more outputs, 17 wires against 16 pads with ALE and /PSEN kept |
| RTL or gate level | only the reference model (`mimic.sim.Sim`) was run, as the brief asks | - |
| Voltage levels | the manual's bus is 5 V TTL; nothing here says what the pads tolerate | - |

## Files

- `mcs48.pio`: `mcs48_cpu` (the claim) and `mcs48_mem` (second role, reduced).
- `driver.py`: `Mcs48Cpu` (`fetch(addr, count)`), `Mcs48Stream`.
- `test_mcs48.py`: 25 tests: decoder against three contents at two
  timings (6), times against the manual (2), wrong programs (6), slow host
  over SPI (1), past the manual (1), stream role (6), wrong stream
  programs (3).
- No file of the repository outside this directory was edited (running
  the tests leaves Python's and pytest's cache directories under `sw/`);
  `sw/tests/test_heldout.py` (the frozen files' hashes) still passes.

Messages from the organiser: only `ORGANISER.md` as found; none during the run.
