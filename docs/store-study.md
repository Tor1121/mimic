# A memory macro for Mimic: the store

**What this page is.** It began on December 9 as a plan and grew into the
record of what was built from it: the store's model, its Verilog, its
proofs and tests, and complete builds of the chip with the macro in it.
The project owner decided on December 10 that the store goes into the
chip, in the form of the section "A trimmed outline" and, since the same
evening, with Tiny Tapeout's own step laying the power stripes over the
macro. The study below preserves the proposal and branch comparisons
as history. For the current build see [the memory waiver](memory-waiver.md).
The layout check runs globally. Its automatic stop is disabled globally.
A separate check rejects any box outside SRAM or naming Metal4.

*New here? [start-here.md](start-here.md) explains the chip, and the
[glossary](glossary.md) defines the terms.*

> **In short.** This is the original proposal, now implemented. Each
> machine has room for 32 resident instructions. The shared store has
> 1,024 words of 16 bits. It holds up to 32 pages of 32 instructions.
> An uncontended page change takes 100 clocks, or 2.5 microseconds
> at 40 MHz. Simultaneous requests take turns. The same memory also
> holds **streams**: up to 2,048 bytes that the chip feeds to a machine, or
> collects from one, at the machine's own pace: a whole Ethernet frame, or
> 1,024 samples of all sixteen pads. The earlier linked queues held
> 156 raw bytes, including space needed for framing. The FIFO analyser
> holds 38 words, or 1,216 single-pin samples.
> A machine still issues one instruction per tick unless delayed or stalled.

## Why

These were the three limits before the store was added.

| Earlier limit | Example | With the store |
| --- | --- | --- |
| A program is at most 32 instructions | The USB device is four programs on four machines, and the one that answers the computer fills its 32 instructions exactly; deciding what to answer is left to the host | A program made of several pages: the machine goes from one to the next by itself |
| A queue holds 4 words (8 if both directions are joined) | To send an Ethernet frame, all four machines' queues are chained into one of 39 words (156 bytes), and three machines do nothing but pass words along. A full-size frame is 1,518 bytes | The frame waits in the store and one machine sends it; the other three are free |
| A capture has to fit in the queues | The logic analyser records 1,216 samples of one pin, and uses every queue in the chip for it | 1,024 samples of all 16 pads, one a clock, read afterwards |

There is also a plain reason of size. A latch (the cell a program word is
kept in today) takes 27.2 um^2 a bit, before the logic that selects a word.
The macro takes 79,674 um^2 for 16,384 bits: 4.9 um^2 a bit. The four
program memories together are 2,048 bits; the macro holds eight times that
in about 1.4 times the area of their latches alone. The competition's own
brief says the same in general terms.

## What stays as it is

- The four machines, their latch memories, and the path an instruction
  takes. No instruction is added and none changes. This is the part of the
  chip that is checked against a real RP2040, proved, and measured at
  40 MHz; the plan does not touch it.
- With the new settings left at 0 the chip behaves as the chip in `main`
  does. Every test there is today has to pass unchanged.

## The store

One macro from the process's own library: `RM_IHPSG13_1P_1024x16_c2_bm_bist`,
236.8 um by 336.46 um, 6.5% of the chip's area. It has one port: in one
clock it either reads one word or writes one. What is read appears after
the next clock edge (in the worst case 7.3 ns after it, so it goes straight
into flip-flops and is not on any long path).

The host reaches it through two registers, in the same way as it reaches
the program memories today:

| Register | Contents |
| --- | --- |
| `STORE_PTR` | [9:0] the word address the next access goes to |
| `STORE_DATA` | Write: the word goes to that address. Read: the word at that address. Either way the address then goes up by one |

Nothing divides the store into regions. Page *p* is the 32 words from
address 32 x *p*. A stream is wherever its two addresses say. If a stream is
laid over a page, that is the user's mistake, as writing a program over
another is today.

## One mechanism for both jobs

Everything the store does, the host can already do by hand: write 32
words to `IMEM_DATA` to load a program, write words to a machine's `TXF`
to feed it, read `RXF` to collect what it received. So the store gets no
new way of changing a machine. It gets **a small engine that makes those
same four kinds of access**, taking the data from the store instead of
from SPI, in a clock in which the host makes none. The host goes first
whenever both want to.

This is the main decision of the study, and the reason for it is checking.
A page swap is then "what the host does, done by the chip": the write
sequencer that keeps the latches safe, the queues and their flags all do
the work they do now, and what is proved about them stays proved. In the
model the engine's access is literally handed to the unchanged model as a
bus access.

In the Verilog the engine does the same, as a second master of the
register bus: this is the wiring the branch has. Its first build had a
fifth more wire than the trial with the bare macro, since every access
of the host passes a multiplexer and a second address decode. A second
wiring was therefore written and tried, which left the bus to the host
and handed each of the engine's four kinds of access to the core at the
place where the host's of that kind arrives. It did the same, access for
access, and passed the same checks. It was also the worse chip: with
1,024 words it missed its timing or did not route, where the first
wiring with a larger hold margin kept 1.76 ns ("The builds with the
store in the chip", below). The branch went back to the first on
December 9; the second is in its history (commit dbf2eaf).

### Pages

A swap of machine *m* to page *p*, step by step:

1. Machine *m* is held, exactly as if its enable bit were 0.
2. The 32 words of page *p* are written to its program memory, through the
   write sequencer. That takes 3 clocks a word, the same as for the host.
3. The machine is made to run `jmp 0`, as the host does by writing
   `SM_INSTR`.
4. The hold is released.

In the model it is 100 clocks from the instruction that asks to the first
instruction of the new page: **2.5 microseconds at 40 MHz**. X, Y, both shift
registers and the queues keep their contents, so pages can hand values to
each other. The machine's settings (pins, speed, wrap) belong to the
machine and stay; a page that needs a different wrap ends with a `jmp`.

Who asks for a swap:

- **The host**, with one register write (`PAGE_LOAD`: machine and page).
- **The program itself**, by writing a page number to pins 27 to 31.
  These are not pads. Mimic already has pins above 15 that lead to a unit
  instead of the outside world (24 to 26 steer the CRC unit), and this
  follows the same rule: *new things are reached through settings and pin
  numbers, never through new instructions.* With SET mapped to pins 27 to
  31, `set pins, 7` means "continue in page 7"; side-set reaches them as
  well. These are the two ways the CRC unit's pins are reached today, and
  like those, the page pins exist only for a machine that has the
  feature switched on (one new bit in `EXTCTRL`).

What an uncontended swap at 40 MHz (2.5 microseconds) means in practice: at 115,200 baud a bit lasts 8.7
microseconds, so a UART program can change page between two bits. At 1 MHz
or above it cannot, and a swap belongs between frames or phases (after the
address of an I2C transfer, between a USB packet and its answer when the
standard allows the time). Every program that uses pages will say where
its swaps are and why there is time for them.

### Streams

A stream is the engine doing a host's job on one queue.

- **Out of the store:** while the stream runs and machine *m*'s TX queue
  has room, the engine takes the next store word and writes it to `TXF`,
  exactly as a host write of that value. It stops at the end address. To
  the program nothing is different: it sees an empty queue when the data
  has run out, as it does today.
- **Into the store:** while machine *m*'s RX queue holds a word and the
  stream has room, the engine reads `RXF` and writes the low 16 bits to
  the store.

One stream of each kind, each with a start address, an end address and a
machine number (`STREAM_TX`, `STREAM_RX`). A store word is 16 bits and a
queue word 32. On the way to a machine the store word is written twice
into the queue word, which is what the SPI port does with a two-byte word
today, so a program that takes 16 bits at a time gets them whichever way
it shifts. On the way back the low half is kept, or the top half for a
program that shifts right (the setting `HOSTRX_TOP`, which exists). 2,048
bytes are enough for the longest Ethernet frame (1,518 bytes) or for 1,024
samples of all 16 pads.

How fast, in the model: into the store one word a clock while nothing else
wants the macro, so a capture of every clock loses nothing; out of the
store one word in two clocks. The host always goes first, and the engine
waits for it.

## Where it stands

| Part | State on December 9 |
| --- | --- |
| The plan | This page |
| The reference model | `sw/mimic/store.py`: the store as a wrapper around the unchanged model, which hands the model one bus access a clock, the host's or the engine's. 16 tests in `sw/tests/test_store.py`: a program that goes on in another page by itself, in exactly 100 clocks; other machines undisturbed, to the clock; two machines asking at once; a UART sending 40 bytes out of the store; 300 samples of 16 pads, one a clock, into it; and a chip whose store is left alone behaving as the chip, clock by clock |
| The first thing the chip in `main` cannot do | **An Ethernet frame of full size**: 1,514 bytes and the CRC the chip adds, sent in one burst at 10 Mbit a second by one machine, with the sending program of `main` unchanged (it takes its words 16 bits at a time, which is a setting). In `main` a frame is at most 144 bytes and takes all four machines. Checked by the same decoder as the frames of `main` |
| The Verilog | Written on the branch `hw/store-rtl` (`src/mimic_store.v`, 275 lines, and about 30 changed lines in the core and the machine), not in `main`. It follows the model step by step, and the lockstep test compares the two after every clock, the store's registers included: 20 seeds of 5,000 clocks of random accesses, and a test with pages asked for by programs (with SET and with side-set) and by the host, both streams, and the host reading and writing the store all at once, which ends by reading the whole memory back through both. All 23 of the whole-chip tests of that day pass with the store inside the chip and left alone. Two faults were found by setting the Verilog beside the model: a machine asked for a page in the very clock its last swap ended was not held, and the model cleared the store on a reset, which a memory does not do |
| Through the pins | `test/test_store_chip.py`: the whole chip with its SPI port, driven by the library's own bus class. Words written and read back, a UART sending twelve bytes out of the store, a program going on in another page exactly 100 clocks after it asked. **It failed at its first line**: the SPI port looks at the read data one clock before it says "read", and the store answered only once a read was announced; in a clock in which the engine had the bus the host would even have been shown the engine's register. The store's registers now answer by the address alone, as the core's do. Neither the comparison with the model nor the proofs could have found this: both begin behind the SPI port |
| Proofs | `verif/formal/store.sby`, by induction, with the host, the machines and the rest of the core left free to do anything: a machine is held exactly while a swap of it is asked for or under way; the engine writes program words only to a held machine, only into that machine's memory, only its 32, and then jumps; an access of the host to the core goes first; the engine never writes a full queue or reads an empty one; the memory does one thing a clock; a stream runs only while it has something left to move. **The first of these did not hold when it was written down**: a machine asked for a second time during its swap was let go when the swap ended, if the engine turned to another machine next. Model and Verilog had the fault alike, so comparing them could not show it; the proof did. Fixed in both, with a test |
| The first thing `main` cannot do, through the pins | `full_size_ethernet_frame_from_the_store` in the same file (December 9): a frame of 1,514 bytes, the longest there is, goes into the store over SPI and out of **one** state machine on the pair of pins, Manchester from the line coder and the CRC-32 from the unit. The test reads the pins on every clock: no gap in the burst, an edge in the middle of every bit, the preamble, every byte, the right CRC, the pulse that ends a frame. `main` sends at most 144 bytes and needs all four machines. It passes on the Verilog with the process's own model of the macro, whose content is unknown at the start, and on the placed and routed chip of the 1,024-word trial build, cell by cell (gate-level run 48398449425: all 23 tests, this one among them) |
| Faults planted in it | All 299 small faults the mutation tool can make of `src/mimic_store.v` (December 9): 285 make a check fail and 14 change nothing the chip does. One was a hole and has a test now; [verification.md](verification.md), layer 8, has each kind |
| With the macro's own model | The two tests through the pins also run with the process's Verilog model of the macro in the array's place, on every push (`store_macro_model` in the `test` workflow). The model's memory starts unknown, as the real one does. It needs Icarus Verilog 13: version 12 does not drive the signals the model delays, and everything read is then unknown |
| On an FPGA | Not built with Quartus yet. An open synthesis tool for the board's FPGA family (Yosys, `synth_intel_alm`, Cyclone V) maps the array to two block memories and the engine to 194 flip-flops, so the memory is written in a form such tools recognise |
| Cells | By a quick synthesis of the engine alone: about 19,500 um^2 and 194 flip-flops, beside the macro's 79,674 um^2. The chip in `main` has 554,898 um^2 of cells |
| The layout | A trial with the macro beside the unchanged chip (below) |

## What it costs, as far as it is known

| Question | Answer on December 9 |
| --- | --- |
| Area | Macro 79,674 um^2. The engine is not written; a guess is 10,000 to 20,000 um^2 of cells. The chip has 554,898 um^2 of cells in 1,225,000 um^2 today |
| Does the chip route with the macro in it? | **Yes.** The trial build (branch `exp/sram-spike`: the macro and a test pattern generator beside the unchanged chip; explore run 48235423394) placed and routed with no routing error left after 15 rounds, as `main` does, no antenna violation and no slew or load violation. Wire used: 54% of what the layers offer, against 50% without the macro |
| Does it keep its timing? | **Yes, with less to spare.** After routing, worst case: 1.67 ns of the 25 ns left over (`main`: 2.81 ns); hold margin in the fast corner 142 ps (`main`: 163 ps); no violation in any corner |
| Does it pass every check? | **Tiny Tapeout's precheck passes, and so do the whole-chip tests of that day, 23 of them, and the store's own on the routed netlist, for the 512-word store and for the 1,024-word one (the last tables of "Two checks the macro fails").** Of the flow's own checks two fail, both inside or over the macro. The second trial ran every check after the power-grid one: routing rules, antennas and layout against circuit pass; Magic's design-rule check and the overlap check fail. See "Two checks the macro fails" below. Tiny Tapeout's precheck, which has the process's own design-rule check, has not run yet: it runs only on a build that passed |
| Speed | The macro's own timing is easy (7.3 ns out, under 1 ns in). The risk is wire: the macro blocks three routing layers over its area |
| New registers | Five, at 0x1B to 0x1F, the five addresses that are free |
| FPGA board | The macro becomes an ordinary block RAM there; the rest is the same Verilog |

## The power grid over the macro

The chip's supply runs in vertical stripes on the fourth metal layer:
supply (`VPWR`) and ground (`VGND`) in turn, each 2.1 um wide and as tall
as the block. The macro takes its supply on the same layer, on 56 columns
that run its whole height. So the plan is simple: let the stripes that
cross the macro run on the macro's own columns.

### Our own step in the build

*Since December 11 the stripes are laid by Tiny Tapeout's step, not by the
step this section describes: see "Tiny Tapeout's step in place of ours"
further down. The section is left as it was written, because the numbers
and the comparisons in it are how the branch got there. The two files it
names, `macro_stripes.py` in the flow's directory and its tests, are no
longer in the repository; their last version is in commit 6b5bfe4c3c.*

The flow does not do that by itself. Its power-grid step reads the macro's
*abstract* (the simplified outline the tools place and route with), sees
the layer occupied, and **cuts every stripe that would cross the macro**,
leaving the piece above it. Twelve stripes are cut, and the macro is then
connected to nothing. The flow's answer for macros is a second grid layer
above them, which a Tiny Tapeout block does not have: left as it comes,
the flow stops with two errors (PDN-0232, PDN-0233; explore run
48406759052).

Two files of ours deal with it:

- `src/pdn_cfg.tcl` is the flow's own power-grid configuration without
  the ten lines at its end that ask for the second layer.
- `macro_stripes.py` (then under `flow/`) is a step that runs straight after the flow's.
  **It moves each cut stripe onto the nearest free supply column of its
  own net**, gives it the column's width (2.81 um) and the full height of
  the block's other stripes, and moves every connection the cut piece had
  to a row of cells along with it. It refuses to go on, and changes
  nothing, if a supply pin of the macro would be left without a stripe, if
  two stripes of different nets would come closer than the layer allows,
  or if a moved connection would miss its row.

The idea of laying a cut stripe on the macro's nearest column is not
ours: another entry to the competition does it in its public flow, and
our first trial builds ran that entry's script, copied unchanged and
credited on the trial branch. The step here was then written from the
idea and from the layout database's interface, with none of that code,
and is tested apart from the flow (20 tests in
`test_macro_stripes.py`, among the software tests then, on stripes and columns given as plain
numbers). The stripe spacing, the macro's place on the grid and its power
connections follow the same entry and Tiny Tapeout's own example project
for these memories.

**Does it do what the copied script did?** Both were run on the same
database, the one the flow's power-grid step leaves (explore runs
48403735478, 48406151670 and 48442286196), and their results compared shape by shape:
the same cut pieces are removed, every connection to a row of cells is
identical, and the stripes differ only at their very ends (ours end where
the block's other stripes end, 3.56 and 707.08 um; the script's 0.22 um
short of that).

**Twelve stripes or twenty-two.** The copied script, as it was set up,
put ten more stripes on free columns beside the twelve it moved. A
complete build with only the twelve (`gds` run 48406712847) passes
everything that reads the layout (the flow, Tiny Tapeout's precheck, the
latch check, the tests on the routed netlist, layout against circuit, and
the three questions below), but it keeps less in hand:

| Stripes over the macro | To spare at 25 ns, worst case | Hold margin, fast corner | Signals too slow / too loaded |
| --- | --- | --- | --- |
| 22, laid by the copied script (the first passing build, explore run 48336460043) | 1.76 ns | 168 ps | 3 / 1 |
| 12, laid by our step | 1.41 ns | 25 ps | 15 / 5 |
| **22, laid by our step** (`gds` runs 48442253966 on the experiment branch and 48461741495 on this branch) | **1.76 ns** | **167 ps** | 3 / 1 |

One build each cannot tell cause from the scatter between builds, so the
choice was made the careful way round: the step takes more stripes by
name (`MACRO_STRIPES_MORE` in `src/config.json`: a net and the centre of
a free column of that net) and the ten are asked for. Two more trials,
with the flow's repair step after global routing switched on, did no
better with either number of stripes (explore runs 48436190077 and
48442730995: 1.26 ns and 33 ps with 12, 1.46 ns and 138 ps with 22), so
that step stays off, as in `main`.

**The build of this branch as it stands (December 10, `gds` run
48461741495):** every job passes: the flow, Tiny Tapeout's precheck, the
latch check, the three questions about the supply (22 stripes on the
macro's columns; all 115,231 of Magic's boxes inside the macro's outline;
the 13 overlap entries on the nine stretches of stripe over the band) and
the whole-chip tests on the routed netlist with the process's model of
the memory. Its figures are those of the experiment branch's build to the
last digit (1.760 ns to spare in the worst case, 6.23 typical; hold
margin 167 ps in the fast corner), as they should be for the same
settings: the flow gives the same layout for the same input. The one slow
net and the one overloaded buffer of the first passing build are still
there.

### The nine crossings

Most of the macro's positive columns are in two pieces: one for its logic
(`VDD!`) and one for its memory cells (`VDDARRAY!`), with a gap of 6.6 um
between them. Both are meant to be joined to the chip's supply, and a
stripe that runs straight over a column joins them by crossing the gap.
Nine stripes do.

The power-grid analysis (OpenROAD's PSM) stops the build there: "shorted
shape", nine times, one for each crossing, and nothing else. The reason is
the macro's *abstract*, the simplified outline the tools place and route
with. It marks the whole of that layer as occupied except the supply
columns themselves, the gap included.

What is really in the gap was looked up in the macro's layout file (the
GDS file of the process's public library): **no metal of that layer at
all, in any of the sixteen gaps.** The nearest other shape is the
neighbouring ground column, 2.81 um to the side, as far from the stripe as
it is from the column under it. So the stripe touches nothing there.

The three other chips we know of that use these macros in this process
(the entry whose flow the trial borrows from, and two more) all set the
flow not to stop on power-grid violations, and two further checks with it.

**The owner's decision (December 9): go on past these nine reports, with
an exact check of our own in their place.** Two settings of the flow are
changed for it (in `src/config.json`, where each is explained), and two
more further down this page, and nothing else:

- `ERROR_ON_PDN_VIOLATIONS` off. The flow describes this check itself as
  "power grid violations (as reported by OpenROAD PSM - you may ignore
  these if LVS passes)". LVS, the comparison of the layout with the
  circuit, stays on.
- `RUN_IRDROP_REPORT` off. The voltage-drop report is the step that stops:
  the tool will not analyse a grid in which it sees a short. It is a
  report, not a pass/fail check, and the build with the macro has none.

The check in their place is `verif/layout/macro_supply.py`. It reads the
routed layout and a map of the macro made from the process's own two
files, and asks the question on real shapes: every supply shape over a
macro lies on a column of its own net or over empty space, keeps the
layer's spacing from everything else, and every supply pin of the macro
has a stripe on it. Two things it found on the way:

- The macro has **nothing on that layer but its 56 supply columns**: each
  of the 56 shapes in its layout is one of the 56 supply rectangles of its
  abstract. Whatever a stripe touches there is a supply column.
- The trial's 22 stripes pass, with nine stretches over empty space: the
  same nine places. This is the routed layout of the first trial itself
  (gds run 48235398407), read by the check in a workflow run
  (48246265228), not a copy of it.

Seven faults planted in a layout are found by it
(`sw/tests/test_macro_supply.py`): a stripe on the other net's column, one
too close to it, a wire and a via on another layer over the macro, a
supply pin left without a stripe, a macro moved half a column, and a macro
for which there is no map.

What the checks after this one say about the macro (design rules, overlaps,
layout against circuit, Tiny Tapeout's precheck) is what the second trial
is for. If one of them fails because of the macro, that goes to the owner
as this one did.

## The builds with the store in the chip (December 9)

Until here the macro stood beside an unchanged chip. These are the first
builds of the chip with the store wired in: the Verilog of `hw/store-rtl`
with the macro in place of the simulation's array, by the complete flow,
at three sizes of macro and with both versions of the engine's wiring
("first" has the engine as a second user of the register bus; "second"
gives it four narrow ways into the core).

| Build | Words | Wiring | Overflow after global routing | Detailed routing | To spare at 25 ns, worst case | Hold margin, fast corner | Signals too slow or too loaded |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `main` (no store) | | | 0 | clean | 2.81 ns | 163 ps | 0 |
| macro beside the unchanged chip | 1,024 | | 0 | clean | 1.67 ns | 142 ps | 0 |
| `store1` | 1,024 | first | 9,078 | clean after 15 rounds | 0.45 ns | **-26 ps, 7 paths fail** | 7 |
| `lean1024` | 1,024 | second | 7,658 | **the router gave up** (two nets with no route planned) | | | |
| `store512` | 512 | first | 615 | clean after 12 rounds | 0.98 ns | 115 ps | 3 |
| `lean512` | 512 | second | 1,279 | clean after 13 rounds | 1.30 ns | 44 ps | 0 |
| `store256` | 256 | first | 9,071 | clean after 21 rounds | 0.77 ns | 108 ps | 0 |
| `k1024-first-hold2` (the hold margin asked of the tools raised from 0.15/0.1 to 0.25/0.2 ns) | 1,024 | first | 589 | clean after 16 rounds | **1.76 ns** | **168 ps** | 3 |
| `k1024-d50` (placement density 50) | 1,024 | second | 8,110 | clean after 14 rounds | **-2.02 ns, fails** | 42 ps | 8 |
| `k1024-hold2` (the same margins as the row above the last) | 1,024 | second | 8,328 | clean in the end, after the stubborn places were worked over many times | **-1.90 ns, fails** | 69 ps | |

(Explore runs 48252963713, 48256564812, 48260189149 and, for the last three
rows, 48301245171. *Overflow* is the
router's first count of places where more wires want to pass than fit; it
works those out afterwards if it can.)

What these say:

- **With 512 words the chip routes and keeps its timing, with either
  wiring**, and has about 1 ns to spare where `main` has 2.8.
- **With 1,024 words it was at the edge, and one setting brought it
  in.** The first two builds: one routes but fails hold in the fast
  corner by 26 ps, the other does not route at all. A retry of the first
  wiring with a larger hold margin asked of the tools routes with little
  overflow, 1.76 ns to spare and 168 ps of hold margin, better than any
  512-word build. It is one build, of the first wiring, and the scatter
  between builds of this design is as large as the difference; the
  second wiring with the same margins or another density did not come
  out as well.
- **The second wiring is not clearly better.** It was written because
  `store1` looked short of wire. At 512 words it has a little more slack
  and a little less hold margin; at 1,024 it fared worse. Two builds a
  wiring are not enough to tell a difference from the scatter that the
  same design shows between builds (the notes of [eth-rx-notes.md](eth-rx-notes.md) have
  examples of that scatter).
- **The smallest macro is not the easiest**: 256 words came out with as
  much overflow as 1,024, and took the most rounds to route. The freed
  area is not where the wires are short.
- **The layout is the circuit in every build that routed**: the
  comparison of layout with circuit (LVS) reports no error for `store1`,
  `store512` and `lean512`, the store and its macro included.
- **Magic's count is not the same in every build**: 115,237 with the
  1,024-word store against 115,228 for the same macro beside the
  unchanged chip, and 57,927 and 57,924 for the two 512-word builds. A
  handful of its errors therefore depend on the chip around the macro.
  Whether they lie inside the macro's outline is exactly what the build's
  own check now asks, and the 512-word build that is running will say.
- **What 512 words hold**: sixteen pages of a program, or 1,024 bytes of
  a stream. A full-size Ethernet frame is 1,514 bytes, so the first thing
  on this page that `main` cannot do needs the 1,024-word macro; 512
  words send a frame of up to 1,024 bytes.

## Two checks the macro fails

The second trial (the macro beside the unchanged chip, `gds` run
48245371602) went through every step after the power-grid analysis.
What each said:

| Check | Result |
| --- | --- |
| The router's own design rules | 0 errors |
| Antennas | 0 |
| Layout against circuit (LVS) | **0 errors: the layout is the circuit, macro included** |
| Timing in every corner | no violation; 1.67 ns and 142 ps, as in the first trial |
| Magic's design-rule check | **115,228 errors** |
| The overlap check | **14 errors** |
| Tiny Tapeout's precheck (with the process's own design-rule check, by KLayout) | not run: it runs only when the build above it passed |

Where the errors are, read from the build's own reports (workflow run
48271348501):

- **All 115,228 boxes of Magic's report lie inside the macro's outline;
  none is outside it.** By rule: 61,440 "Metal2 minimum area", 51,662
  "can't overlap those layers", and five kinds of a few hundred each that
  concern the memory cells' diffusion and contacts. The macro is the
  process's own block, drawn to the rules for memory cells, which are
  tighter than the rules for ordinary cells; Magic's rule file does not
  know all of them. Magic also took 71 minutes for this step, where it
  takes a few on `main`.
- **The 14 overlap entries are the nine places of the power-grid
  section**, each "obsm4 and metal4": a supply stripe of the tile passing
  over the band, 6.12 um tall, between the macro's two rows of supply
  columns. The macro's outline calls that band occupied on Metal4; its
  layout has nothing on that layer there. Nine stripes, of which five are
  cut in two by the way Magic reports them. `verif/layout/macro_supply.py`
  already checks those very places against the real layout.

The three other projects that use these macros switch both checks off,
and the power-grid one.

**The owner's decision (December 9):** as for the power grid. Both
checks keep running, a build may go on past their
errors, and an exact question stands in the place of each
(`verif/layout/macro_supply.py`, run by the build's `supply` job):

| The flow's check | The question in its place | What fails it |
| --- | --- | --- |
| Magic's design rules | Does every box of Magic's report lie inside a macro's outline? | One box outside, or straddling the outline; a rule of Metal4 even inside (the one layer on which the chip has shapes over the macro); a report that was not read whole |
| The overlap check | Is every entry a supply stripe over the macro's blockage, where the macro's layout is empty? | An entry of another kind; one outside the macro; one not inside a supply stripe; one on a real shape of the macro |

Nine faults planted in the trial's own results are found
(`sw/tests/test_macro_supply.py`). What neither question answers is
whether the macro's own layout obeys the process's rules. That is the
foundry's to say, and the check that can say it for the whole chip is the
process's own design-rule check in Tiny Tapeout's precheck, which these
two errors kept from running. Reaching it is the point of the next build.

**That build (the 512-word store, second wiring; `gds` run 48278529144 on
`exp/store-build-512`, December 9):**

| Job | Result |
| --- | --- |
| The flow, to the end | passes, with Magic's 57,924 errors and 26 overlap entries reported and passed over |
| The questions in their place (`supply`) | pass: all 57,924 boxes inside the macro's outline, none outside; the 26 entries on the nine stretches of supply stripe over the blockage; 22 stripes on the macro's columns; the macro's map equal to the process's own files |
| **Tiny Tapeout's precheck**, with the process's own design-rule check over the whole chip, macro included | **passes** |
| The latch check | passes |
| The whole-chip tests on the routed netlist, with the process's own model of the macro (`gl_retest` run 48312442897) | 21 of 22 pass. The store's own test stopped on an unknown value on the SPI data-out pad; see below |

**The unknown value, and what it was.** The process's model of the macro
starts with unknown content, as the real memory starts with anything; the
array this study had simulated with starts at zero. The same stop shows
on the plain Verilog once the model stands in for the array, at the same
clock, so it is not a matter of the routed circuit. What is unknown is a
word that was never written, sitting in the read-ahead register after
the host has read up to it. It reaches the data-out pad while the
address bits of a later access pass by that register's address, and the
test's recorder, which was watching another pad, converted all eight
pads to a number and stopped. No bit that the host samples is unknown:
the test's SPI port converts the pads in the same way at every sample
and never stopped. With the model's memory preset to zeros, to ones or
to a pattern, the test passes unchanged. The recorder now looks at its
own pad, the store's test passes on the Verilog with the model as it is,
and the run on the routed netlist was made again (`gl_retest` run
48325348445): **all 21 of the whole-chip tests of that day and the store's own pass on the routed circuit of the
512-word build**, the store's among them, with the process's own model of
the macro and its unknown content at the start.

**The same for 1,024 words (the first wiring, with the larger hold
margin asked of the tools; `gds` run 48336460043 on
`exp/store-build-1024a`, December 9).** Before the build, the first
wiring's own checks were run again on its commit: lint, the comparison
with the model on every clock, the proofs, the test through the pins with
the process's model, and on the build machines all 21 of the whole-chip tests of that day and the store's own.

| Job | Result |
| --- | --- |
| The flow, to the end | passes, with Magic's 115,231 errors and 13 overlap entries reported and passed over |
| The questions in their place (`supply`) | pass: all 115,231 boxes inside the macro's outline, none outside; the 13 entries on the nine stretches of supply stripe; the macro's map equal to the process's own files |
| Layout against circuit | 0 errors |
| Tiny Tapeout's precheck | **passes** |
| The latch check | passes |
| The whole-chip tests on the routed netlist, with the process's model of the macro | **22 of 22 pass** |
| Timing after routing | 1.76 ns to spare in the worst case (6.24 typical, 6.75 best); hold margin 168 ps in the fast corner. The same figures to the last digit as the trial `k1024-first-hold2`: the flow gives the same layout for the same input |
| What is not clean | one net changes more slowly than the library's limit in the slow corner, 2.60 ns against 2.51, counted three times (its driver and its two loads); and one buffer drives 14 inputs where the limit asked for is 8. `main` has neither. The flow reports them and does not stop for them |

The build took 3 hours 53 minutes, of which Magic's pass through the
memory is more than an hour; a build of `main` takes about two and a
half.

**The owner's decision (December 9): the store goes toward `main`, with
1,024 words, after the held-out round is published.** Until then
nothing of it touches `main`. This branch is back at the first wiring
for that reason: it is the one of which the 1,024-word build passed. The
second wiring, with the same macro, missed its timing by 1.9 and 2.0 ns
in two trials and did not route in a third, so "four narrow ways" was a
tidier drawing and a worse chip. What was still to do then,
and where it stands: the build's settings are in this branch's
`src/config.json`, each with its reason, and the stripes over the macro
are laid by our own step ("The power grid over the macro"); the
full-size Ethernet frame is sent from the store on the routed netlist
("Where it stands"); the slow net and the overloaded buffer are still
there (two trials with the flow's repair step did not remove them); and
on an FPGA the store has been synthesised and, on December 11, run on
the board: its memory, its streams, looking up and pages, all correct
([the board page](../flow/fpga/de10_standard/README.md), "On the board").
The memory there is the FPGA's own, not this macro.

So the handful of Magic errors that differ from build to build are inside
the macro's outline too. And the question this section could not answer
is answered for 512 words: the process's own rules, as Tiny Tapeout
checks them, have nothing against the chip with the macro in it.

## A trimmed outline: three of the four checks back on (December 10)

Four settings of the flow are switched off for the macro on this branch,
each with an exact check of our own in its place (the two sections above).
This section asks how many of them can be switched back on. It was tried
on a branch of its own (`exp/trim-lef`), and it is the form in which the
store goes into the chip.

**Where three of the four reports come from.** The tools do not read the
macro's layout while they place and route. They read its *abstract* (a LEF
file: the outline, the pins, and the areas a router must keep out of). Most
supply columns of this macro are in two pieces with a gap of 6.64 um
between them, and the abstract marks a band across each gap as occupied on
Metal4. The layout has no metal there. Our stripes run along the columns,
so each crosses such a band, and the power-grid analysis, the voltage-drop
report and the overlap check each report a short or an overlap that is not
in the layout.

**The change.** `flow/trim_macro_lef.py` writes a copy of the abstract in
which the band is cut out where it crosses a gap: 16 rectangles, each as
wide as a column plus the clearance the abstract itself keeps beside its
columns. Every other line is copied. The script refuses, and writes
nothing, if the layout has Metal4 in a piece it would cut away
(`sw/tests/test_trim_macro_lef.py`, six tests, plants that case). The copy
is `src/RM_IHPSG13_1P_1024x16_c2_bm_bist.trimmed.lef`; its first lines name
the file it was made from by checksum.

One more thing had to change for the power-grid check to mean anything.
The flow counts power-grid violations inside its own grid step, which runs
before our stripe step has put the stripes over the macro back; at that
moment the macro is not connected at all, and the count is 13,579. A second
small step, `Mimic.CheckPowerGrid`, asks the same tool the same question
again after our step, and that count is what the flow's checker reads.

**What the build says** (`gds` run 48479356595, complete, every job
passed: the build, the supply check, the latch check, Tiny Tapeout's
precheck, the gate-level tests):

| Setting | On the store's branch | In this experiment |
| --- | --- | --- |
| `ERROR_ON_PDN_VIOLATIONS` | off | **on: 0 violations** |
| `RUN_IRDROP_REPORT` | off | **on: the report runs; worst drop 0.22 mV (typical corner)** |
| `ERROR_ON_ILLEGAL_OVERLAPS` | off | **on: passes** |
| `ERROR_ON_MAGIC_DRC` | off | off: 115,231 boxes, every one inside the macro, as before |

The layout is the same as the store's build to the last digit (slowest
path 1.760 ns to spare in the slow corner, 167 ps of hold slack, 3 pins
over the slew limit, 1 over the fanout limit), which is as it should be:
the abstract changed, not the circuit or its settings.

**The control.** The same branch with the foundry's abstract as it came,
run as far as the power-grid checker (trial run 48480899198), stops there
with 9 violations, "shorted shape" among them. So it is the trimmed
abstract that satisfies the check, not the new step.

**What it costs.** The repository would carry a changed copy of a file
that is the foundry's (2,488 lines, made by a script that can be run
again), and the build has one more step. `verif/layout/macro_supply.py`,
which reads the routed layout itself, stays on either way: it is the
check that does not depend on any abstract.

**Decided.** Shown this table and the control, the owner chose this form
on December 10. So of the four settings named in the two sections above,
one is still off in the chip's build: `ERROR_ON_MAGIC_DRC`. The other
three are at the flow's defaults and pass.

## Tiny Tapeout's step in place of ours (December 10 and 11)

**Why look again.** The competition's page answers the question in its
FAQ: a memory macro that fails the power-pin check or is left without
power is to be fixed with the `ExtendPowerStripes` step of Tiny Tapeout's
CMOS5L SRAM example, and afterwards the comparison of layout with circuit
must match and the voltage-drop report must say that all shapes of the two
supply nets are connected. The same FAQ says that errors of Magic's
design-rule check inside the macro are no problem, because precheck and
the shuttle's sign-off use the process's own check. So the one setting
this branch switches off is one the organisers allow, and the step they
name is not the one this branch had.

**The first trial: their way to the letter** (`gds` run 48611416406).
Their step, the process's own abstract, and the power-grid check and the
overlap check switched off as in their example. (Their example also does
not run Magic's check at all; here it ran and was allowed to fail.)

- Their step ran cleanly on our macro, which is nearly three times as tall
  as the example's: it replaced the six supply and six ground stripes that cross
  the macro by eleven of each on the macro's own columns.
- The router finished without an error, and the timing was this branch's
  to the hundredth of a nanosecond.
- Then the build stopped in the voltage-drop report. OpenROAD took the
  band that the abstract draws across the gaps in the supply columns for
  metal and reported the stripes over it as shorted to the macro
  (`PSM-0043`, at the height of the gaps), and so the connectivity check
  failed (`PSM-0069`).

That band is the one "A trimmed outline" cuts away, and the layout has no
metal there. The example's own, smaller macro has the same band in its
abstract. Whether the example still builds with today's tools could not
be looked up from here.

**The second trial: their step, our trimmed outline, every check on**
(`gds` run 48660543458). Their step; then this project's power-grid check
on the grid as it then is; the trimmed abstract; the power-grid check, the
overlap check and the voltage-drop report at the flow's own settings;
Magic's check running and allowed to fail, with the `supply` job reading
its report.

| | Our own step (`gds` run 48479356595) | Their step (the second trial) |
| --- | --- | --- |
| Stripes over the macro | 22 | 22 (11 and 11) |
| Power-grid violations after the step | 0 | 0 |
| Voltage-drop report | all shapes connected | all shapes connected |
| Layout against circuit | no difference | no difference |
| To spare at 25 ns, worst case | 1.760 ns | 1.763 ns |
| Hold margin, fast corner | 167 ps | 168 ps |
| Cells | 622,473 um^2 | 622,473 um^2 |
| Wire | 2,947,840 um | 2,947,865 um |
| Magic's boxes, all inside the macro | 115,231 | 115,231 |
| Precheck, latches, `supply` | pass | pass |
| The routed netlist against the Verilog | equivalent (`gds` run 48604908322, the same sources) | equivalent |

The two steps build the same chip. So the choice between them is not
about the layout.

**What the branch has now.** Their step, copied unchanged with its source
and licence in its headers, in place of ours. Our step and its 20 tests
are gone from the tree. What stays ours: the trimmed abstract and the
script that makes it and refuses when the layout disagrees; the power-grid
check after the step; and the `supply` job, which looks at the routed
layout and the macro's real shapes and does not care which step drew the
stripes.

**Why theirs.** It is the step the organisers name, and Tiny Tapeout
maintain it: their example says the scheme has not been in silicon yet,
and a fault found there will be fixed there. What our own step had and
theirs has not is its refusals (it stopped if a supply pin of the macro
would be left without a stripe) and its tests; the checks that run after
it catch the same faults later in the build.

**What it does not change.** `ERROR_ON_MAGIC_DRC` is still off, for the
reason in "A trimmed outline", and the gate's first row is still not met
in that one point.

**Decided.** Shown the table above and what is given up, the owner chose
their step on December 10.

**The build for this study** was `gds` run 48686703391 of December 11, with
`main` of that day merged in: every job passes, the figures are the second
trial's, and all 24 tests through the pins pass on the routed netlist.
The chip has since been built with the four data lines of the host port
as well (`gds` run 48766766174, the same day; [STATUS.md](../STATUS.md)
has its figures). Nothing about the store changed in it. The margins by
which the flow repairs hold were raised once more, from 0.25 and 0.2 to
0.30 and 0.25 ns, after a first build of the two together failed hold on
one path between two flip-flops of a machine by 1.6 ps.

**What Tiny Tapeout say** (their Discord, read on December 10). Another
entrant had reported the same stop in the voltage-drop report a day
earlier, with the unchanged example. Tiny Tapeout answered that the
example is being updated; the author of the stripe step wrote that the fix
will probably have to be a trimmed copy of the macro's abstract, which is
what this branch has. One of Tiny Tapeout's team added a caution worth
keeping: the macro was meant to be fed from the metal layer above, which a
tile may not use, so stripes on this layer over the macro are a use its
makers did not plan, and the band in the abstract is theirs to fill in a
later version. The `supply` job would catch that: it compares the stripes
with the macro's real shapes at the version the build used. When the
example is updated, this branch should take its way of trimming.

## The foundry's outline throughout the build (December 14)

**Why look again.** The competition's FAQ warns against changing a LEF
to pass a check. The question here is whether the chip can be built with
the foundry's outline as it comes, and the gaps shown to just the checks
that take the band across them for metal.

**Which checks need it.** All three. For the control we left out the
three new steps and ran each check separately on the files from the
same build. That way a stop in one could not hide the result of the
next. Each run ended in error.

- After the stripes, `Mimic.CheckPowerGrid` counted nine violations on
  VPWR and none on VGND. The power-grid checker failed on the nine.
- On the routed chip, `OpenROAD.IRDropReport` reported the same nine
  shorts on Metal4 (`PSM-0043`) and stopped on VPWR (`PSM-0069`), as in
  trial run 48611416406.
- Magic reported 12 illegal overlaps. The check against the macro's
  layout (`verif/layout/macro_supply.py overlaps`) put all 12 on the
  same nine stretches of stripe over empty space. Magic split three
  of the stretches in two.

**What the steps do.** Placement, routing and writing the layout all use
the LEF in the process kit. For each of the three checks the steps in
`librelane_plugin_mimic.py` read the macro's pins and its actual Metal4
from that kit's LEF and GDS. They make a temporary copy of the outline
with `flow/trim_macro_lef.py`, by the rule in "A trimmed outline" above.
It cuts the 16 pieces and refuses if there is metal in any of them.
Putting a small rectangle of Metal4 in one gap in a spare copy of the
GDS stopped the step before the check ran.

OpenROAD calls the description of a cell its *master*. In the two
OpenROAD checks, `flow/sram_check.tcl` puts the one memory block on
the copy in a second library and puts it back on its own master when
the check ends. Neither check writes out a changed design. Magic reads
the list of placed cells (DEF) and the outlines itself. It gets the copy
only when it reads those cells to work out their connections for the
overlap check and the comparison with the circuit. The copy goes away
when the step ends, even on a failure.

**The two builds.** The figures for `main` are from its `gds` run
49151044998. The local build used the same flow and process kit
(LibreLane 3.1.0rc1, IHP `e73adb40`). The first three rows give setup
and hold slack, in that order, at a clock period of 25 ns.

| | `main`, trimmed outline | Foundry's outline |
| --- | --- | --- |
| Fast, 1.32 V, -40 C | 6.520692 / 0.089787 ns | 6.520692 / 0.089787 ns |
| Typical, 1.20 V, 25 C | 5.849217 / 0.430442 ns | 5.849217 / 0.430442 ns |
| Slow, 1.08 V, 125 C | 0.505757 / 0.971644 ns | 0.505757 / 0.971644 ns |
| Standard cells | 638,712 um^2 | 638,712 um^2 |
| Wire | 3,083,934 um | 3,083,934 um |
| Routing errors | 0 | 0 |
| Power-grid violations after the stripes | 0 | 0 |
| VPWR, worst drop | all shapes connected, 0.210 mV | all shapes connected, 0.210 mV |
| VGND, worst rise | all shapes connected, 0.192 mV | all shapes connected, 0.192 mV |
| Illegal overlaps | 0 | 0 |
| Layout against circuit (LVS) | no difference | no difference |
| Magic's boxes, all inside the macro | 115,231 | 115,231 |
| Tiny Tapeout precheck | pass | pass |

**What it does not change.** KLayout found no difference between the
two GDS files, shape for shape, in all 200 cells. Even the bytes of the
files agree once the dates of the library and the cells are set aside.
The routed netlists agree byte for byte. Both builds still report
three violations of the slew limit and four of the capacitance limit.

The checks keep their settings. Magic's design-rule check runs as
before, with `ERROR_ON_MAGIC_DRC` false. The separate check of its
report still fails on a single box outside the memory block. The check
of the stripes against the macro's real shapes stays too. The old
trimmed LEF stays in `src/` for the test of the script that made it.
The build no longer reads it.

**`main`'s own build with the change** is `gds` run 49392918203 of
December 14, and it passed every job. The 101 figures of the flow's
summary that our report prints (timing at the three corners, area by
kind of cell, wire, power, the counts of every kind of violation and of
differences between layout and circuit) equal those of `main`'s build
before the change, run 49277186236. The voltage-drop report says all shapes of
both supplies are connected, and its log shows the memory block put on
the copy for the check and back on the foundry's outline after it. All
38 tests through the pins pass on the routed circuit.

## What is still open

These were open questions in the proposal. The implemented swap
[starts at word zero](registers.md#the-store), as the [page test](../sw/tests/test_store.py)
checks. See the register map for the current pin functions.

1. **Where a swapped machine continues.** The plan says address 0 of the
   new page. An alternative is the address after the one it left, which
   would make a page a subroutine. Address 0 is simpler to explain and to
   check.
2. **A watchdog that loads a page.** Today the stall watchdog sends a
   machine to an address. It could send it to a page ("the recovery
   program"). Left out of the first version.
3. **A page chosen by data.** With `out pins` allowed to reach the page
   pins as well, a command byte that has just arrived could choose the
   page that handles it. The CRC unit's pins do not allow this, and the
   study has not decided whether the page pins should.
4. **Pins 28 to 31 as inputs** are free and could read "the outgoing
   stream is finished" and "the incoming stream is full", so that a
   program can wait for them. Cheap, probably in.

## Running programs straight from the macro (not this plan)

Other entries keep their programs in a macro and run them from there. For
Mimic that is a different chip: a memory macro answers one clock after it
is asked, while a PIO machine reads its instruction and acts on it in the
same clock. It needs either a fetch one instruction ahead (and a lost
clock on every jump that is taken, which PIO does not have) or a slower
clock. It is the second step, to be tried only if this one is in and time
is left.

## Order of work

1. The trial build: does the chip route and keep its timing with the macro
   in it? It does (table above). Whether it passes every check is open
   ("The power grid over the macro").
2. The store in the reference model (`sw/mimic`), with tests, and two
   programs that need it: an Ethernet frame sent from the store, and a
   program of two pages.
3. The Verilog, compared with the model clock by clock as every other
   block is, and proofs for the engine (it never writes a program memory
   of a machine that is running; a stream never leaves its addresses).
4. Complete builds.

## The gate

Written on December 9, before anything was built: the store goes on only
if all of this holds; otherwise the chip without it is submitted as it is:

- a complete build with every check that `main` has, none switched off
  or weakened, all passing;
- 40 MHz in the worst case, and no less hold margin than `main` has;
- every test of today passing unchanged, with the new settings at 0;
- the two demonstration programs running in the model, in the Verilog and
  on the routed circuit.

**How it came out (December 10).**

| The gate asked for | What there is |
| --- | --- |
| A complete build with every check that `main` has, none switched off or weakened | **Not met in one point.** Every job of the complete build passes, Tiny Tapeout's precheck with the process's own design-rule check among them, and three of the four settings that had been switched off for the macro are back at the flow's defaults. One is not: Magic's design-rule check stops on 115,231 reports, every one inside the outline of the foundry's memory block, whose inner layout follows rules that Magic's rule file for ordinary cells does not know. The check still runs and its count is kept; it does not stop the build. In its place stands a count of our own: every report must lie inside the macro's outline, and none may be about Metal4, the one layer on which the chip has shapes over the macro ("Two checks the macro fails") |
| 40 MHz in the worst case, and no less hold margin than `main` | Met: 1.76 ns to spare of the 25, where `main` has 2.81; hold margin 167 ps, where `main` has 163 |
| Every test of today passing unchanged, with the new settings at 0 | Met |
| The two demonstration programs in the model, in the Verilog and on the routed circuit | Met: the full-size Ethernet frame from the store, and a program that goes on in another page |

The owner was shown the first row as it stands and decided to go on.

