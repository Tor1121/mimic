# z80: the bus of a Z80 processor

Started: Fri Dec 11 22:05:22 UTC 2026 (first command, `date -u`).

## Verdict claimed: **Speaks part of it**

The part: the chip plays the bus pins of the processor for the five machine
cycles of the manual's timing chapter (op code fetch with its refresh half,
memory read, memory write, input, output), with the eight data lines, all
five strobes (/M1, /MREQ, /IORQ, /RD, /WR) and **three of the sixteen
address lines**. sigrok's `z80` decoder reads every cycle's kind and byte
from the pads for three contents drawn from a seed, at ticks of 1, 2 and 5
clocks, and disassembles three small programs that were drawn and run. Six
programs made wrong on purpose are refused by the decoder itself.

What is missing, and why this is not "speaks it":

- **The whole bus does not fit: too many wires.** A Z80 drives A0..A15,
  D0..D7 and five strobes, 29 lines (32 with /RFSH, /HALT and /BUSACK). The
  chip has 16 pads that can drive (0..7 bidirectional, 8..15 outputs). With
  eight for the data bus and five for the strobes, three are left: A0..A2.
  No program can supply pads. For the full bus this is the "does not fit"
  reason; a reader who holds that a Z80 bus with an 8-byte address space is
  not a Z80 bus should read this row as **does not fit**, with the part
  below shown working.
- **The decoder reports no address from the pads alone.** It prints an
  address only when it is given all sixteen address channels (found by
  running it, not by reading it). So from the sixteen pads sigrok judges the
  kind of every cycle and its byte, and not where it went. One test gives
  the decoder thirteen more channels that are always low as A3..A15; it then
  reports the address of every cycle correctly. Those thirteen channels are
  not pads and the test says so. The address is otherwise checked by the
  test's own board (a memory and ports that answer by address).
- **The chip is the bus, not the processor.** What a fetched byte means is
  decided by the host. When the next cycle depends on the byte just read,
  the bus rests (no strobe active) while the host works; a real Z80 never
  rests. Cycles the host knows beforehand are queued up to eight at a time
  and then follow each other without a gap.
- Not made: the interrupt acknowledge cycle, wait states (/WAIT is not
  read), bus request and acknowledge, /INT, /NMI, /RESET, /HALT, /RFSH.

## How the specification was read

The address could be read. The tool does not return the document: it
returns a small model's answers about it, 100,000 characters at a time, and
it declined to reproduce the text verbatim. I asked it five times (three on
pins and timing, two on op codes for the program test, the second of those
at offset 100,000). It gave the text of the timing chapter in paraphrase
with short quotes, and the labels inside Figures 4 to 9, but **not the
drawings**. So the edges split in two groups:

| In the text I was given | Where the program has it |
| --- | --- |
| Fetch: PC on the address bus at the beginning of M1 | tick 0 |
| /MREQ active "one half clock cycle later", /RD too | tick 1 (T1 falls) |
| Data sampled "with the rising edge of the clock of state T3"; the same edge turns /RD and /MREQ off | tick 4 |
| T3 and T4: refresh address on the lower lines, no /RD, /MREQ used for the refresh | ticks 4..7 |
| Memory read and write are three T states; /MREQ and /RD "the same as in the fetch cycle" | tick 1 |
| Write: /MREQ active when the address is stable, /WR when the data are stable, /WR off "one-half T state before the address and data bus contents are changed" | /WR off at tick 5 of 6 |
| I/O: one wait state put in automatically (T1 T2 TW* T3) | 8 ticks |

| Not in the text I was given (it is in the figures) | What I did |
| --- | --- |
| When /M1 falls and rises | with the address at T1; off at T3's rising edge |
| The edges of the refresh /MREQ | T3's falling edge to T4's falling edge |
| Where a plain memory read ends and its data are taken | T3's falling edge |
| Where /WR falls in a memory write | T2's falling edge |
| The edges of /IORQ, /RD and /WR in I/O cycles, and where input data are taken | T2's rising edge to T3's falling edge; data taken at T3's falling edge |

The second table is from my memory of the manual's figures, not from
anything I could read in this session. It is consistent with the text, but
it is not verified against the source and should be checked against
Figures 5 to 7 by somebody who can see them. The decoder does not check
these edges (it has no clock), so sigrok is no witness for them either.

The op codes of the program test (LD r,r'; LD r,n; INC r; LD A,(nn);
LD (nn),A; IN A,(n); OUT (n),A; NOP; HALT, the register codes, low address
byte first) and the machine cycles of the LD forms are as the tool reported
them from the manual. It reported no cycle counts for IN and OUT; I used a
fetch, a read of n and one I/O cycle.

## The program

`z80.pio`, three programs on three machines, 32 instructions together:

| Machine | Program | Instructions | Does |
| --- | --- | --- | --- |
| 0 | `z80_cpu` | 28 of 32 | address, /M1, the four other strobes, data bus out in a write |
| 1 | `z80_sample` | 2 | takes D0..D7 at the edge that ends a read, pushes the byte |
| 2 | `z80_release` | 2 | lets the data bus go at the end of a write cycle |

Instructions used: `out pins`, `out pc`, `pull noblock`, `pull block`,
`mov pindirs`, `irq set`, `nop`, `wait irq`, `in pins`, with 4-bit side-set
and the one delay bit that leaves. A tick is half a T state. One word from
the host is one cycle: five bits say where in the program the cycle is
(`out pc`), twelve are the data, A0..A2 and /M1, and a fetch has twelve
more for the refresh half. Mimic's additions used: `PAD_OUT_INV` (so that
`side 0` is a bus at rest), a program memory for each machine, reading
`SMx_ADDR`.

Why three machines: an instruction does one thing a tick, and twice the
bus wants two things on one edge. The fetch's data are taken on the edge
that puts out the refresh address, and a write's data bus is let go on the
edge that puts out the next address. `z80_cpu` raises an IRQ flag two ticks
earlier and another machine does the second thing. The three tick together
(`enable_in_sync`, the same divider; the dividers run on while machine 0 is
held to be loaded).

The store is not used in this role. A stream out of the store could have
fed cycles without the host, but its words are 16 bits and a cycle is 17
(29 for a fetch). The four data lines of the host port are not used: on
reads they take pads 8..10, which are A0..A2 here.

## What was shown (`test_z80.py`, 35 tests, all pass)

Run: `cd sw && python3 -m pytest -q ../verif/heldout/runs2/z80/test_z80.py`
with the judge's two environment variables set.

- **Three contents from a seed, at ticks of 1, 2 and 5 clocks.** Each is
  60 cycles of all five kinds at random addresses with random bytes,
  against a board (memory, ports, noise on a floating bus). The decoder's
  `memrd`, `memwr`, `iord`, `iowr` rows, merged in order of sample number,
  equal what was sent; the host got the bytes read; the board was written
  what was sent, where; chip and board never drove the bus together.
- **Three programs from a seed, run**, with the host as the rest of the
  processor, at ticks of 2 and 5 clocks. The decoder's instruction row is
  the program that was drawn, its operand rows are the bytes loaded, input
  and output, and it prints no warning.
- **Every pad in every clock** of five back-to-back cycles against a table
  of the edges above, at ticks of 1, 2 and 5 clocks. This checks the
  program against my reading, not against an independent source.
- **The byte is taken at the edge**: a memory one clock slower than a
  fetch allows gives the chip noise.
- **Six wrong programs** (no /RD in a read, /IORQ for /MREQ in a fetch, a
  fetch without strobes, a write that does not drive the bus, /WR for /RD
  in an input, an output without /IORQ): the decoder's rows differ from
  what was sent in every one.
- **One wrong program the decoder cannot see**: the byte taken a T state
  late. The pads are right, the decoder is content, the chip took noise.
  Only the comparison of the host's bytes catches it. sigrok judges the
  wires, not what the chip read.
- The host behind the SPI port at the real clock ratio: same result.

What the decoder printed, first eight cycles of the first content at one
clock a tick (sent: reads of the memory at 3, 3, 1, a fetch at 7, a read at
5, outputs of D5 and 91, a read at 6):

```
memrd 38, memrd 38, memrd DD, memrd 6E, memrd AA, iowr D5, iowr 91, memrd 40
with A3..A15 tied low:  0003 0003 0001 0007 0005 0004 0002 0006
```

and for the drawn programs, for example
`LD A,(0003h)` `NOP` `OUT (04h),A` `INC H` `HALT`.

Two things about the judge that the tests work around, both found by
running it: it prints a cycle only when the next one begins, so each run
ends with one more cycle that is not compared; and it writes `0ACh` where
the test writes `ACh`, so instruction text is compared with numbers as
numbers.

## The fastest rate shown, for a 40 MHz chip clock

One clock a tick: a T state of 50 ns, which is a 20 MHz processor clock.
A fetch takes 200 ns, a memory cycle 150 ns, an I/O cycle 200 ns, eight
cycles without a gap. Qualifications:

- At that speed the board's memory must answer within one clock (25 ns)
  of /RD. The sampler reads the pads through the synchroniser, which shows
  them two clocks back, so at any speed a memory has 50 ns less than the
  strobe's length; my board model sees the pads a clock late and takes one
  more. With that board a fetch leaves the memory 75 ns at 10 MHz (2 clocks
  a tick) and 300 ns at 4 MHz.
- The sustained rate is the host's, not the bus's. Over SPI, 60 cycles in
  groups of eight took 62,260 clocks at two clocks a tick (about 38,000
  cycles a second), most of it the host asking whether the bus is at rest
  and whether a byte has come. A real 4 MHz Z80 makes about a million
  cycles a second.

## The second role: answering

Tried, as a memory that is only read. `z80_rom` (11 instructions, one
machine, on a second chip) waits for /RD with /MREQ, pushes A0..A4, and
the store looks the byte up (`STREAM_RX` with `LOOK` and `BYTES`); the
program drives it onto the data bus until /RD rises. So here the store and
looking up are used: the store is the ROM's content, 32 bytes of it.

The test puts two models on one set of wires, one as the processor's bus
and one as the ROM, with noise where neither drives. For three contents at
4 MHz the decoder reports the store's bytes at the addresses read, the
processor's chip took the same bytes, the ROM stays off the bus in inputs,
outputs and writes, and the two never drive together. A ROM that takes its
address from the wrong lines is refused.

Its limits:

- **Speed.** The byte is on the wire eleven clocks (275 ns) after /RD,
  measured. That serves a 4 MHz processor. At 5 MHz every op code fetch got
  the wrong byte (plain reads still worked); the test pins this.
- **32 bytes.** Eight input pads, three of them strobes, leave five
  address lines. In the test only eight bytes are reached, because the
  processor's side has three.
- **Not a RAM.** A program cannot write the store at an address: looking
  up only reads, and the stream into the store writes one word after the
  other. A write could only be handed to the host, which is hundreds of
  clocks away. I did not build that.
- An I/O port that answers was not tried.

## What the chip would have needed

1. **Pads.** 29 that drive for the processor's side (16 exist); 19 inputs
   and 8 bidirectional for a memory of the whole address space (8 and 8
   exist). This is the one that decides the verdict.
2. **Output pads that rest high, or rest undriven.** Pads 8..15 are low
   from reset until the host's first write. Here they are A0..A2 and /M1,
   /MREQ, /IORQ, /RD and /WR, the five of them low-active: from power-up
   until `PAD_OUT_INV` is written, a board sees every strobe active at
   once, and a RAM on it could be written. No program can prevent it; the
   board needs a buffer that is enabled later. (The test's board ignores
   the wires until the host's set-up is over.)
3. **Two pin actions in one tick**, or taking pins without spending the
   tick: the sampler and the releaser are whole machines that exist for one
   instruction each. It worked because there were machines to spare.
4. **A store a program can write at an address**, for a RAM.
5. **A way from a byte read to the next cycle without the host**, for a
   processor and not only its bus. Possibly a table in the store from op
   code to cycle words could do some of it with looking up; I did not try,
   and a cycle word does not fit the store's 16 bits.
6. Four instructions are free in machine 0. The interrupt acknowledge
   cycle (twelve ticks, with one delay bit) needs about six, and I had no
   text for its edges. /WAIT was left out: a `wait` on a pin resumes on any
   tick, which would lose the phase of the T state, and I did not look for
   another way.

## Not verified, and other caveats

- Everything ran on the reference model only. Nothing ran on the Verilog.
- The edges of the second table above rest on my memory of the figures.
- The board and the two-chip bench are my own models: a memory that sees
  the pads one clock late, answers after a fixed access time and lets go
  one clock after /RD. Real parts have set-up and hold times I did not
  model.
- I opened `sw/mimic/model.py` and `sw/mimic/store.py` to read how the
  divider and the synchroniser behave, and searched `store.py` for the
  names of the host's calls; I changed nothing in the frozen files
  (`sw/tests/test_heldout_2.py` passes, `git status` shows only this
  directory).
- I did not read the decoder's source. I ran it, with `--show` and on
  waveforms.
- No message came from the organising session.
- The tool for writing files refused `REPORT.md`; it was written with a
  shell command.

Finished: Fri Dec 11 22:26:18 UTC 2026
