# SDA 2506-5 on Mimic: report of the held-out run (second round)

Started 2026-12-11 22:05:22 UTC (first command). Finished: see the last line.

The process that runs the session stopped at about 22:36 UTC and was
restarted; the organising session said so, and that it was a fault of the
tools. My first command after it was at 22:37:05 UTC. The files were as I
had left them and the three test runs then in the background had not been
cut off (each finished later with its own summary line). Nothing had to be
redone.

## Verdict claimed

**Speaks it**, in the role of the controller (the side that asks), with one
thing the organiser should read before accepting the word: the paragraph
"The bytes of a read" below.

What was shown, by the letter of the definition:

- sigrok's `sda2506` decoder (commit 71f4514, unmodified, run and not read)
  is given the three pads from the reference model, one sample a chip clock
  at 40 MHz, and reports every command the test sent: the address of every
  read, every erase with its address, every write with its address and
  data, and the write that follows an erase "without entry of the data and
  word address". No warnings. Three contents drawn from seed 20261211.
- Twelve programs made wrong on purpose are not accepted: nine by the
  decoder itself, three only by the memory model and the read-back (they
  are named below).

### The bytes of a read (the caveat)

In a read the chip sends the address and makes eight pulses; the byte on D
is sent by the memory. The memory on this bench is a model I wrote from the
data sheet (`sda2506_peer.py`), and it puts each bit on D after PHI's
trailing edge, tDD later, as the data sheet says.

- The chip's own reading of every byte is right (it takes D two ticks, 5 us,
  after each trailing edge). The tests compare it with the memory's
  content.
- The decoder, at one sample a clock, prints every such byte **one place
  on**: `(byte << 1 | 1) & 0xFF`. It takes D in the very sample in which
  PHI falls, so it sees the level of before the edge: first the pull-up,
  then D0 to D6. The tests assert exactly this (`judge_byte`), not the true
  byte.
- This does not depend on anything the chip does. Given the same wires as
  an 800 kHz instrument records them (every 50th sample, at four different
  phases), the same decoder prints the true bytes
  (`test_a_slower_instrument_reads_the_bytes_right`). In scratch runs that
  are not in the test file, the same samples with a lower rate declared
  were also read right, and the change came between 2.67 and 2.5 MHz. From
  the outside it looks as if the decoder waits about
  `2,500,000 / samplerate` samples after the edge, which is nothing at
  40 MHz. That is a guess from its outputs: I did not read its source.
- A memory that answers at the *leading* edge of the pulse, against the
  data sheet, is read without the shift at one sample a clock
  (`test_a_memory_that_answers_too_early_...`). I did not make anything do
  that to please the judge.

So: everything the chip sends is reported as sent. The bytes the memory
sends are reported shifted at the chip's sample rate and right at an
instrument's. If "the content the test sent" is to include the memory's
bytes at one sample a clock, the row is "Speaks part of it" (everything but
the decoder's print of read data).

## The specification, and what I could not see in it

The address was read with the fetch tool (four requests). The tool does
not hand over the page: it answers questions about it, in its own words
with short quotations. It gave the text and the tables that way; the timing
diagrams (figures 1 to 3) are pictures and did not come through. What I took from the text:

- Three wires: D (both ways, the memory's output open drain), PHI (shift
  clock) and CE (high: reset, control word goes in; low: read-out or
  reprogramming).
- Control words, least significant bit first: read = A0..A6, CB = 0;
  erase = A0..A6, CB = 1; write = D0..D7, A0..A6, CB = 1.
- Read: CE falls; the first pulse loads the word, its trailing edge puts D0
  on D, "every further clock pulse shifts another data bit to the output";
  D is let go when CE rises. I made that eight pulses and no ninth.
- Reprogramming: D high (erase) or low (write) while CE falls and until the
  trailing edge of one start pulse; programming runs from that edge until
  CE rises. An erase "can be followed immediately by a write operation
  without entry of the data and word address": CE falls again with D low.
- Times: PHI high 2.5 to 60 us, low 5 us at least; 2.5 us between an edge
  of CE and a change of D; 5 us between an edge of CE and an edge of PHI;
  D steady 2.5 us before and after PHI's falling edge; data delay 2.5 us
  after PHI's falling edge; erase and write 10 and 20 ms.

Three things rest on my reading because the pictures were missing:

1. PHI rests low and pulses high. (The text says "trailing edge", gives the
   high time a maximum and the low time none, and refers the data to the
   falling edge.)
2. The erase and write time: the tool could not say whether "10, 20 ms" is
   minimum and maximum or minimum and typical. The driver's default is
   15 ms and it is a parameter.
3. Whether tDD = 2.5 us is the longest or the shortest delay. The program
   reads D 5 us after the edge, and the memory model answers after exactly
   2.5 us.

Not done at all: total erase (the test pin at VCC). It is one erase command
at address 0 with a fourth wire held high, and I did not try it.

## The program (`sda2506.pio`, program `sda2506`)

| | |
| --- | --- |
| Instructions | 22 of 32 |
| Machines | 1 |
| Pins | 3: D on a bidirectional pad, PHI and CE by side-set |
| Instructions used | `pull`, `out` (pins, x, y), `set` (pindirs, x), `jmp` (always, `!x`, `x--`, `y--`), `in pins`, `push`, `nop`, with side-set and delays |
| Mimic's additions | none: it is a plain PIO program |
| The store | not used in this role |

The host writes one 32-bit word for each time CE goes low: how many control
bits (0, 8 or 16), the bits, D's level while CE falls, and the programming
time (0 means read). A read pushes one word back, the byte in its top eight
bits. The program keeps every time of the data sheet as a count of ticks
(the comments in the file give each count). An erase followed by a write is
two words, the second with no control bits.

Board: D needs a pull-up (the memory's output is open drain), CE a pull-up
and PHI a pull-down for the time before the host has set the pads.

## The fastest rate, for a 40 MHz chip clock

The data sheet sets it, not the chip: PHI high 2.5 us and low 5 us is
7.5 us a bit, **133,333 bits a second**, and the program does exactly that
at divider 100 (a tick of 2.5 us, three ticks a bit, in the control word
and in the read-out alike). `test_the_fastest_clock_of_the_data_sheet`
measures it on the wire: every pulse 100 clocks, the low between two bits
200 clocks, CE low 2,900 clocks (72.5 us) for a read and 600,300 clocks
(15 ms) for an erase. The memory model checks every time of the table on
every edge and found none broken.

Reads queued one after the other follow each other every 62 ticks
(measured, CE's falling edge to the next): 155 us, about 6,450 bytes a
second. An erase and write takes 30 ms,
which is the memory's time.

The margins at this rate are the data sheet's minima with nothing to spare
(the model is ideal: edges have no rise time). A slower tick is one
parameter of the driver. The same program was also run at a chip clock of
4 MHz (divider 10) and through the SPI port.

## What the decoder printed

For the three contents at 40 MHz (the tests assert these lines, in this
order, and no warning):

```
content 0  sent: read 22; erase+write 22 0D; write 6F 70; erase 7F; read 22, 6F, 7F, 48, 01
  memory's bytes at the six reads: BB 0D 10 FF 81 4B
  decoder: addr: 22 | CB: 00 | read: 22 | read | 77 | addr: 22 | CB: 01 | Erase: 22 |
           addr: 22 | CB: 01 | data: 0D | Write to 22: 0D | addr: 6F | CB: 01 | data: 70 |
           Write to 6F: 70 | addr: 7F | CB: 01 | Erase: 7F | addr: 22 | CB: 00 | read: 22 |
           read | 1B | addr: 6F | CB: 00 | read: 6F | read | 21 | addr: 7F | CB: 00 |
           read: 7F | read | FF | addr: 48 | CB: 00 | read: 48 | read | 03 | addr: 01 |
           CB: 00 | read: 01 | read | 97
content 1  sent: read 78; erase+write 78 B9; write 5D 05; erase 21; read 78, 5D, 21, 65, 4D
  memory's bytes: E9 B9 01 FF 81 98      decoder's bytes: D3 73 03 FF 03 31
content 2  sent: read 46; erase+write 46 D1; write 49 75; erase 39; read 46, 49, 39, 67, 50
  memory's bytes: 0E D1 40 FF D4 76      decoder's bytes: 1D A3 81 FF A9 ED
```

(Contents 1 and 2 print the same kinds of line as content 0.) The decoder's
bytes are the memory's one place on, as said above: BB becomes 77, 0D
becomes 1B. The "command bits" the decoder lists are also compared, bit for
bit, with the control words sent.

## Programs made wrong on purpose

Each runs a read, a write, an erase and write, and two reads against the
memory model.

**Not accepted by the decoder** (its lines differ from what was meant):

- one control bit too many; one too few
- no clock in the control word
- CE low while the control word goes in
- always erase, never write (D not set before CE falls)
- no start pulse
- seven pulses in a read
- D not let go in a read
- the bit changes in the clock in which PHI falls (the decoder reads the
  address one bit late; so the decoder wants a control bit steady from
  PHI's rising edge on)

**Accepted by the decoder, caught only by the memory model or the
read-back:**

- nine pulses in a read
- CE falls only as the first pulse of a read rises (breaks the 5 us between
  CE and PHI; the decoder looks at no times)
- the chip takes D in the clock in which PHI falls (the wire is right; the
  chip reads every byte one place on, as the decoder does)

The right program on the same bench is accepted by both.

## The second role: the chip as the memory

Tried, and it works on the model, with the host's help for erase and write.

| Program | Instructions | Machine | What it does |
| --- | --- | --- | --- |
| `sda2506_mem_read` | 30 | 1 | Keeps the shift register, and at chip enable with CB = 0 looks the byte up in the store and puts it on D, a bit after each trailing edge, as an open-drain output (it only switches the pad's direction) |
| `sda2506_mem_prog` | 20 | 1 | Keeps its own copy of the shift register, and at the start pulse of an erase or write hands the host one word: erase or write, the address, the data |

- **The store is used, and looking up**: the 128 bytes are the first 64
  words of the store, and a read is `push` (the address), `pull` (the
  byte) with `STREAM_RX` in the `LOOK` and `BYTES` mode. The chip answers
  reads with no host.
- Shown with two modelled chips on the same three wires, one as the
  controller. At 40 MHz: reads for three contents, D follows the trailing
  edge by 3 clocks (75 ns, against the 2.5 us allowed); one erase and
  write with the data sheet's 15 ms. At 4 MHz (to keep the bench short):
  three contents with every kind of command. The controller read every
  byte right, the store held what the memory should, and the decoder
  reported every command.
- The decoder on the bytes: at one sample a clock, one place on, as with
  the model memory (3 clocks is not the same sample). As a 2 MHz instrument
  records the wires (every 20th sample, six phases), the bytes as they are.
- Four memory programs made wrong on purpose are not accepted (address one
  place off, byte not inverted for the open drain, bits not stepped, erase
  and write swapped).

What this role could not do, and what the chip would need:

1. **Erase and write need the host.** A program can read the store at an
   address of its choosing and cannot write it there (the stream into the
   store only writes one address after the other). The second machine
   therefore tells the host, and the host changes the byte over SPI
   within the programming time (10 ms and more: ample; on this bench the
   clocks of those bus accesses are not on the recording, so that timing is
   argued and not shown). Needed for a memory with no host: a write to the
   store at an address the program names.
2. **Two machines where one would do.** A machine that looks up has both
   its FIFOs taken, so the word for the host must come from another
   machine, and each of the two shifts the control word in for itself.
3. **Watching two wires costs a loop.** A machine can jump on one pin only.
   Waiting for "PHI rises or CE changes" is a five-instruction poll
   (`jmp pin`, `mov osr, pins`, `out null`, `out x`, `jmp !x`), five clocks
   a turn, and it is why the read program has 30 of 32 instructions. No
   harm at these speeds (the shortest pulse is 100 clocks).
4. The memory role does not hold the controller to the programming time
   (the byte is changed as soon as the host gets to it), does not do total
   erase, and after an eighth pulse puts out the byte again turned round,
   where the data sheet says nothing.

## What else I could not do

- **See the timing diagrams**, as said above.
- **Anything past the reference model.** Nothing was run on the Verilog or
  the netlist. The two-chip bench has both chips on one clock, in phase.
- **Real times in the short tests.** The model runs about 25,000 clocks a
  second here, and an erase is 600,000 clocks at 40 MHz. The three contents
  and the timing test run at 40 MHz with the data sheet's 15 ms. The wrong
  programs and the SPI test use a memory model that programs in a tenth of
  the time, at a 4 MHz chip clock; the longer contents run at 4 MHz with the
  real 15 ms.

## Tests

`test_sda2506.py`, 34 tests, from `sw` with the round's decoders:

```
export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
cd sw && python3 -m pytest -q ../verif/heldout/runs2/sda2506/test_sda2506.py
```

The whole file takes longer than ten minutes on this computer, so the final
files were run in pieces:

| Piece | Tests | Result | Time here |
| --- | --- | --- | --- |
| `test_contents_at_40_mhz[0]`, `[1]`, `[2]`, each alone | 3 | pass | 366 s, 370 s, 368 s |
| the fastest clock, the slower instrument, through SPI | 3 | pass | 191 s |
| `test_longer_contents_at_4_mhz` | 3 | pass | 291 s |
| the right program, the twelve wrong ones; memory role: reads at 40 MHz, the too-early memory, four wrong memory programs | 21 | pass | 70 s |
| `test_memory_role_contents` | 3 | pass | 260 s |
| `test_memory_role_reprogram_at_40_mhz` | 1 | pass | 317 s |

34 of 34. The three 40 MHz contents were started a minute before the last
edit of the test file, which added `test_memory_role_reprogram_at_40_mhz`
and touched nothing else; every other piece ran on the files as they are.
The programs, the driver and the memory model were last changed at 22:22
UTC, before any of these runs. (The computer was shared with other
sessions' tests; the times are with a fifth of a processor or so.)

`sw/tests/test_heldout_2.py` (the frozen files) passes: 7 passed.

## On fitting the judge

The controller program was written from the data sheet before the decoder
was run on anything. It passed the decoder and the memory model on its
first run and was not changed afterwards, except for one comment. The two
memory programs were likewise not changed after their first run. What came
from the judge is in the test only: the words of its lines, and the rule
for the bytes of a read, which I found by giving it the same recording with
D moved and with other rates. One change to the bench followed the judge's
first output: the memory model now gives the chip a PHI that is low until
the chip drives it (a pull-down), where it had recorded an undriven PHI as
high and the decoder had counted one bit before the first command.

## Boundaries, and three things to know

- Work stayed inside `/tmp/r2__sda2506/mimic`; only
  `verif/heldout/runs2/sda2506/` was added (`sda2506.pio`, `driver.py`,
  `sda2506_peer.py`, `test_sda2506.py`, `REPORT.md`). Scratch scripts and
  logs are in `/tmp/r2__sda2506/` beside the copy. Nothing in `src/` or
  `sw/mimic/` was changed. The decoder was run and its source not read. No
  memory, past conversations, project documents, git history or other
  agents were used.
- My file tool refused `REPORT.md`; it was written with a shell command, as
  the assignment allows.
- When a test of mine seemed stuck I listed the running processes, and the
  list showed the command lines of other sessions' tests on this computer
  (the names of their test files, nothing more). I did not open any of
  their files.
- My first background run of the 40 MHz tests had no time limit and ran
  for about fourteen minutes, past the ten the brief gives a command. Every
  later run had a limit under ten minutes.

Finished 2026-12-11 22:45:26 UTC, 40 minutes after the first command, about one of them lost to the stop.
