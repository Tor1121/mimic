# Mimic architecture

Mimic is a protocol emulator: four small processors whose only job is to read
pins, write pins and count clock cycles exactly. A protocol (UART, SPI, I2C,
...) is a short program, loaded after fabrication over SPI.

This document explains what is in the chip and, for every decision, why. It
describes the design as it stands; features that are planned but not built are
listed at the end and marked as such.

**How to read this.** If you are new to the project, read
[start-here.md](start-here.md) first: it explains what a state machine,
a FIFO, side-set, a CRC and the build steps are, and this document assumes
them. Words you do not know are in the [glossary](glossary.md). Every
section below starts with a box marked **In short**, written without
jargon; the boxes alone are the ten-minute version of this document. The
text after each box is the full argument with the measurements, and it is
dense on purpose: it is the record of what was tried.

## 1. The design question


> **In short.** We kept the Raspberry Pi Pico's instruction set (PIO) exactly,
> because it is proven and hundreds of programs exist for it. But PIO was
> designed to sit next to a fast processor that helps it: the processor
> computes checksums, restarts stuck programs, moves data between state
> machines. Our chip has no such neighbour; its controller is at the far end
> of a slow serial link. So every feature we added answers one question:
> *what does the processor normally do for PIO, and how can the chip do
> without it?* The table in this section is that list.

The competition brief points at the RP2040's PIO and asks what you would do
differently. Two observations set the direction.

**PIO's instruction set is already right.** Nine instructions, one per clock,
with a side-set field that changes pins in the same cycle as any instruction
and a delay field that pads an instruction to an exact number of cycles. It has
been proven on hundreds of protocols and there is a body of existing programs
for it, including the competition's stretch goals (USB, CAN and 10BASE-T
transmitters all exist as PIO programs). Inventing a new instruction set would
throw that away and would have to be proven from nothing.

**But PIO was designed to sit next to a CPU.** On an RP2040 a 133 MHz
dual-core processor with DMA is one bus cycle away from the state machines. It
relocates programs when it loads them, computes CRCs, inserts stuff bits,
recovers from a stuck bus by resetting the state machine, and moves data in and
out of the FIFOs as fast as they can take it. A protocol emulator chip has none
of that: its host is on the other side of a serial link, hundreds of clock
cycles away. Everything PIO leaves to the CPU either has to move into the chip
or has to stop being necessary.

So Mimic is **PIO-compatible at the binary level** (it runs the output of the
unmodified `pioasm`), and what it does differently is exactly the list of
things a remote host cannot do for it:

| The CPU next to PIO does this | Mimic |
| --- | --- |
| Relocates jump targets when loading a program; only one program per block can sit at address 0 | Each machine has its own 32-word program memory. Programs are loaded as assembled, at address 0. Built. |
| Notices a machine is stuck (slave never released the clock, start bit never came) and resets it | Stall watchdog: after 2^N ticks stuck on a WAIT the machine jumps to a recovery address by itself. Built. |
| Reads X, Y, shift registers by injecting instructions; single-steps for debug | Registers are readable directly; any instruction can be injected. Built. |
| Wires TX to RX on the board to test | Internal loopback, including open-drain behaviour. Built. |
| Feeds FIFOs with DMA, one bus cycle per word; writes bytes and half-words that the bus repeats across the 32-bit word | Streamed SPI transactions with 1, 2 or 4 bytes per FIFO word, repeated the same way; narrow reads from either end of the word. Built. |
| Inverts a pad's level or output enable in the GPIO override muxes (open-drain I2C, SPI clock polarity, inverted UART) | Per-pad invert of level, output enable and input. Built. |
| Takes what one machine received and hands it to another (a protocol bridge is a loop in C) | FIFO links: a machine's TX FIFO can be fed by the RX FIFO of the machine before it, a word a clock, with no host in the path. Built. |
| Computes CRCs, bit-stuffs, NRZI/Manchester encodes | Planned: CRC unit and line coder controlled through virtual pins (section 7). |
| Combines pins in software (SE0 = both lines low) | Planned: small lookup tables on the pins (section 7). |
| Captures traces with DMA into RAM | Planned: edge capture with timestamps (section 7). |

All extensions are reached through configuration registers and through pin
numbers 16 to 31, never through new opcodes, so `pioasm` stays the assembler.

## 2. Block diagram


> **In short.** A serial (SPI) interface on the left turns the host's
> messages into reads and writes of numbered registers. Behind it are four
> identical state machines, each with its own program memory and its own
> pair of queues (FIFOs). At the bottom, the machines share the pins: if two
> write the same pin at once, the higher-numbered machine wins.

```
                 +------------------------------------------------------------+
  HOST_CSN  ---->|            +-----------+   register bus (7-bit addr,       |
  HOST_SCK  ---->|  mimic_spi |  SPI to   |   32-bit data, 1 access / clock)  |
  HOST_MOSI ---->|            |  bus      |------------+                      |
  HOST_MISO <----|            +-----------+            |                      |
                 |                                     v                      |
                 |   +------------------------- mimic_core ----------------+  |
                 |   |  four program memories,       global registers      |  |
                 |   |  32 x 16 each                  (CTRL, IRQ, FDEBUG)  |  |
                 |   |    mem     mem    mem    mem                        |  |
                 |   |      v      v      v      v                         |  |
                 |   |   +-----+ +-----+ +-----+ +-----+   each: PC, X, Y, |  |
                 |   |   | SM0 | | SM1 | | SM2 | | SM3 |   ISR, OSR, clock |  |
                 |   |   +-----+ +-----+ +-----+ +-----+   divider, config |  |
                 |   |    |FIFO|  |FIFO|  |FIFO|  |FIFO|   TX 4 + RX 4 x32 |  |
                 |   |      \       \      /       /                       |  |
                 |   |    pin write merge (highest machine wins)           |  |
                 |   |    8 IRQ flags (set wins over clear)                |  |
                 |   |    input synchronisers, loopback                    |  |
                 |   +-----------------------------------------------------+  |
                 +---------|---------------------|----------------|-----------+
                    GPIO0..7 (uio)        GPIO8..15 out (uo)   GPIO8..15 in (ui)
```

Source files: `src/mimic_sm.v` (one state machine), `src/mimic_fifo.v` (a
TX/RX FIFO pair), `src/mimic_core.v` (everything behind the register bus),
`src/mimic_spi.v` (host interface), `src/tt_um_tor1121_mimic.v` (pins).

## 3. The state machine


> **In short.** A state machine does one instruction per tick, start to
> finish, with nothing carried over to the next tick. That is the whole
> point: if every instruction takes exactly one tick, a program's timing can
> be read off by counting its instructions. This section then covers what
> the four machines share (pins and eight flag bits, and who wins when two
> machines touch the same one), and four things we built that PIO does not
> have:
>
> - **FIFO links.** One machine's output queue can feed the next machine's
>   input queue directly. Example: a UART receiver hands bytes to an LED
>   driver with no host in between.
> - **A program memory per machine.** PIO shares 32 slots among four
>   machines; here each machine has 32. Our first attempt (one big shared
>   memory) could not be wired up on the chip, which is why it changed.
> - **Settings kept in latches.** Half the chip's storage is programs and
>   settings that are written once and then only read. A latch is a smaller
>   storage cell than a flip-flop, so we use latches for these, with a small
>   controller that makes writing them safe.
> - **A watchdog.** If a program has been waiting on a pin for too long, it
>   jumps to a recovery point instead of hanging forever.

One instruction per tick. A tick is a system clock on which the machine's
fractional divider (16.8 bits, the RP2040 layout) fires. Each machine has:

- a 5-bit program counter with a programmable wrap (free unconditional loop),
- two 32-bit scratch registers X and Y (loop counters, comparison values),
- a 32-bit input shift register (ISR) and output shift register (OSR) with
  bit counters, optional automatic push/pull at a threshold,
- a 4-word TX FIFO and a 4-word RX FIFO, joinable into one 8-word FIFO,
- a 5-bit delay counter.

The instruction set is in [isa.md](isa.md). The hardware evaluates an
instruction entirely combinationally in one cycle: fetch from its program memory,
decode, read sources (pins, registers, FIFO head), shift, decide whether the
instruction stalls, and produce the next state plus requests on shared state
(pin writes, IRQ flag sets and clears, FIFO push and pop). Nothing is
pipelined, because one instruction per clock with zero latency is the feature:
a program's cycle count is its timing.

Two instructions cannot be finished in the cycle they start in and need one
bit of memory (`phase`): an `IN` whose automatic push finds the RX FIFO full
(the shift has happened, the push is pending) and an `IRQ ... wait` (the flag
has been raised, now wait for someone to clear it).

### Shared state and arbitration

- **Pins.** There is one output latch and one direction latch per pad, shared
  by all machines, as on the RP2040. If several machines write the same pin in
  the same cycle the highest-numbered machine wins; inside one machine,
  side-set wins over the instruction's own write.
- **IRQ flags.** Eight flags. A set wins over a clear in the same cycle, so an
  event is never lost.
- **Timing between machines.** Every machine evaluates against the state at
  the start of the cycle. A flag raised in cycle t is visible to the others in
  cycle t+1; a pin written in cycle t is on the pad in t+1.

### FIFO links

On an RP2040 a protocol converter is a loop on the CPU: read a word from one
machine's RX FIFO, write it to another's TX FIFO. Mimic's host cannot do
that at any speed worth having, and should not have to be there at all.

With `SMx_EXTCTRL.TXLINK` set, machine x takes the words for its TX FIFO
from the RX FIFO of machine x-1 (the four form a chain; machine 0 has no
machine before it). In any clock in which that RX FIFO has a word and the TX FIFO has
room, the word moves: at most one a clock, which is as fast as a machine can
produce or consume them. Nothing else changes: the receiving program pushes
as it always did, the sending program pulls as it always did, and each
stalls on a full or empty FIFO as it always did, so back-pressure runs the
whole length of a chain and no word is lost or repeated.

The word is moved as it is, 32 bits. Where the two programs disagree about
where the data sits in the word (a receiver that shifts right leaves a byte
at the top; a transmitter that shifts right wants it at the bottom) a
program fixes it in one instruction, or a machine in between does something
more: `sw/examples/bridge.pio` has a UART transmitter that takes its byte
from the top, and `pack3`, seven instructions that turn three bytes into one
24-bit word. With those, a UART receiver, `pack3` and the official
`ws2812.pio` on three linked machines are a serial-to-LED-strip converter
that needs the host only to set it up (`sw/tests/test_fifo_link.py`).

The host keeps its access. It can still write a linked TX FIFO (to send a
header before the stream, say) and read a linked RX FIFO; a clock in which
it does either is the host's, and the link waits for the next. Nothing
moves in a clock in which either FIFO is flushed.

The cost is one multiplexer on each TX FIFO's write data and 32 wires
between neighbours: 4,300 um^2 in synthesis, 1% of the chip.

**Why a chain and not a ring.** The first version closed the ring: machine 0
took its words from machine 3. In logic that is one more multiplexer. In
layout it was the difference between a design that routes with room to
spare and one at the router's margin. Nine builds, each to the end of
detailed routing, same settings except as shown:

| Link | Density | Global-routing overflow | Track demand | Wire | Cells after routing | Hold slack |
| --- | --- | --- | --- | --- | --- | --- |
| none (the design before links) | 48 / 50 / 52 | 1,322 / 2,143 / 1,802 | 57 to 59% | 2.64 to 2.76 m | 522,700 to 525,900 um^2 | 89 to 109 ps |
| ring of four | 48 / 50 / 52 | 4,746 / 4,693 / 5,448 | 60 to 63% | 2.78 to 2.89 m | 530,400 to 533,300 um^2 | 131 to 175 ps |
| chain, 0 to 3 | 48 / 50 / 52 | 80 / 33 / 31 | 53 to 55% | 2.56 to 2.61 m | 533,400 to 535,700 um^2 | 82 to 172 ps |

(The first row was built with the smaller hold margin, which is why it has
fewer cells and less hold slack; three more ring builds with that margin had
overflow 4,550 to 5,342.) All nine finished with no routing, timing or
antenna violation, so this is margin, not pass or fail: the ring builds took
19 to 28 repair rounds in detailed routing, the chain builds 16 to 18.

A chain routes better than no link at all, with the same cells. The
likely reason, not proven: the links tell the placer which machines are
neighbours, and a chain can be laid out in a row with short wires between
each pair, while a ring has to bring its two ends together again across
everything in between. What a ring would add is a program whose last stage
feeds its first, and no protocol in the test set wants that; a pipeline
of four still works. One caution on the measure itself: overflow moves a
lot between builds that should be alike (the ring with the CRC unit added
came out at 1,719), so only a difference this size, repeated at three
densities, is read as real.

### Program memories

Each machine fetches from a 32-word memory of its own. A program assembled at
origin 0 is loaded at address 0 of the machine that runs it, so there is no
relocation, programs that use computed jumps (`mov pc, x`, jump tables at
origin 0) are not limited to one per chip, and a program can use all 32 words
whatever the other machines run. The RP2040 has 32 words for four machines;
real multi-machine protocols (USB with separate transmit and receive programs)
do not fit in that. A load is addressed to any set of machines at once, so
running one program on all four costs one load, as it does on PIO.

The first design had one 64-word memory with a movable 32-word window per
machine. It did the same job on paper and was unroutable in practice: every
bit of the memory had to reach four 64-to-1 multiplexers spread over the
block (section 6). Four memories with one reader each hold twice as much and
route.

### Host-written state lives in latches

Half of the chip's state never changes while a program runs: the program
memories (2048 bits) and the configuration registers (about 500). In this
cell library a flip-flop that holds its value costs 49 um^2, an 18 um^2
multiplexer to feed its output back to its input, and in practice a 16 um^2
delay cell, because that feedback path is shorter than the hold margin the
flow requires. A latch costs 27 um^2.

All of that state is therefore kept in latches (`src/mimic_cfg.v`), and every
write to it goes through one sequencer in `mimic_core`: the word and its
address are captured into flip-flops and held still for three clocks; during
the middle one a single flip-flop output (`sw_go`) opens the addressed latch.
The data does not move while a latch is open or closing, and a latch enable
is `sw_go` ANDed with a decode of signals that are not moving, so it rises
once and falls once. Nothing depends on clock skew or on delays being
matched. The cost is that these writes land one clock later than a flip-flop
would take them, and need two clocks each, which the SPI interface (at least
sixteen clocks per word) cannot notice. The reference model has the same
sequencer, so lockstep checks it clock by clock, with the real cell model
(`make -C verif/lockstep STORAGE=latch`).

The latch is the library's resettable latch instantiated by name. An inferred
latch with a reset turns into a plain latch with the reset multiplexed into
both data and enable; for a bit that resets to 1 those two then change
together when reset is released, and which one wins is a race. A gate-level
simulation of the first attempt caught exactly that (`EXECCTRL` read 0 after
reset instead of `0x1F000`). With the reset on the cell's own pin there is
nothing to race; bits that reset to 1 are stored inverted. Builds that do not
name the cell library (FPGA, plain RTL simulation) use flip-flops loaded by
the same sequencer, which behave identically at every clock edge.

### Stall watchdog

Per machine: enable, a 5-bit vector and a timeout exponent N. When a `WAIT` or
an `IRQ ... wait` has stalled for 2^N consecutive ticks, the machine abandons
it, loads the vector into the program counter, and sets a sticky flag that can
interrupt the host. FIFO stalls do not count: waiting for the host to supply
data is normal.

This is what makes unattended protocol programs robust. An I2C master whose
slave holds SCL low, or a UART receiver that sees half a frame, would
otherwise hang until the host noticed.

## 4. Pins


> **In short.** A program sees 32 numbered "pins". Numbers 0 to 15 are the
> chip's real pads. Numbers 16 and up are not pads at all: they are signals
> inside the chip (the eight flag bits, the CRC unit's "the checksum was
> right" signal, and so on) presented as if they were pins. This is the
> trick that lets us add features without adding instructions: a program
> tests "pin 24" with the ordinary jump-if-pin-high instruction and is
> really asking the CRC unit a question. The section also covers three
> conveniences: inverting a pad (some standard programs need it), a
> synchroniser on every input (so an outside signal changing at a bad
> moment cannot confuse the logic), and loopback (outputs wired to inputs
> inside the chip, for testing without hardware).

The state machines see a 32-bit pin vector:

| Pin numbers | Reading | Writing |
| --- | --- | --- |
| 0 to 7 | `uio_in[7:0]` | `uio_out[7:0]`, direction per pin |
| 8 to 15 | `ui_in[7:0]` | `uo_out[7:0]` (always driven) |
| 16 to 23 | IRQ flags 0 to 7 | ignored |
| 24 to 26 | CRC unit: `CRC_OK`, `CRC_BIT`, 0 | CRC unit: `CRC_EN`, `CRC_SEND`, `CRC_SET`, for a machine attached to it; otherwise ignored |
| 27 | "the pair is driven": not both pads of the pair named in `CODER_CTRL` are low | ignored |
| 28 to 31 | 0 (reserved for extension status) | ignored (reserved for extension controls) |

Pins 8 to 10 as inputs are the host SPI lines, pin 11 as an output is replaced
by HOST_MISO, and pin 10 as an output can be replaced by the host interrupt.

**Overrides.** Each pad has three invert bits (`PAD_OUT_INV`, `PAD_OE_INV`,
`PAD_IN_INV`), the part of the RP2040's GPIO override muxes that PIO programs
actually depend on. The official I2C program writes 1 to a pin's direction to
release the line and 0 to pull it low, and relies on the output enable being
inverted outside PIO; the official SPI program gets clock polarity the same
way. Without these three registers those programs would have to be rewritten.

Inputs pass through a two-flop synchroniser, with a per-pin bypass for signals
that are synchronous to the chip's own clock (an SPI slave's MISO, for
example). Reading IRQ flags as pins means `jmp pin` and `wait` can test a flag
without consuming it, which PIO cannot do.

**Loopback.** With `SYSCFG.LOOPBACK` set, every pad reads what the chip drives
instead of the outside world; a bidirectional pad that no machine drives reads
1, like a line with a pull-up. A transmitter on one machine can then be tested
against a receiver on another with no hardware at all, and open-drain protocols
(I2C) behave correctly. The first thing to run on real silicon is a loopback
self-test.

The pin assignment matches the Tiny Tapeout demo board: the host SPI pins are a
hardware SPI port of the board's RP2 microcontroller, and `ui_in[3]`/`uo_out[4]`
are its usual UART pins.

## 5. Host interface


> **In short.** The host talks to the chip over SPI: one byte that says
> "read or write register number N", then the data. Two details matter in
> practice. Data words can be 1, 2 or 4 bytes, so sending a stream of bytes
> does not cost four bytes each. And a read only takes effect once the host
> actually clocks the data out, so an interrupted read never loses data
> from a queue.

SPI mode 0, sampled by the system clock (SCK up to clk/8). A transaction is one
command byte, `{write, address[6:0]}`, then data words, least significant byte
first, for as long as chip select is low; every word goes to the same register.
While the command byte is clocked in, the chip returns a status byte (TX-not-full
and RX-not-empty for each machine), so polling costs one byte.

- Words are 4 bytes, except the instruction memory port (2) and the FIFOs,
  whose width is set per machine to 4, 1 or 2 bytes. A UART byte stream then
  costs one SPI byte per data byte. A narrow word written to a TX FIFO is
  repeated to fill 32 bits, which is what the RP2040's bus does with a byte or
  half-word write and what the official drivers rely on: the data is at the
  top for a program that shifts left and at the bottom for one that shifts
  right. A narrow read takes the bottom of the RX word or, per machine, the
  top.
- A read has no side effect until the host clocks the first bit of the word.
  An aborted or over-long read never loses FIFO data.

The register map is in [registers.md](registers.md). Registers that exist on
the RP2040 keep the RP2040's bit layout, so pico-sdk configuration code ports
directly (`sw/mimic/host.py` mirrors the pico-sdk function names).

## 6. Size, speed and the physical build


> **In short.** This is the story of getting the design to fit on the
> silicon, and it did not go the way we expected.
>
> - **Area was never the problem; wires were.** The cells fill under half
>   of the block. But this manufacturing process gives us only *one* layer
>   of metal for horizontal wires, in a block that is two and a half times
>   wider than tall. Early versions fitted easily and could not be wired.
> - **What fixed it.** (1) Giving each machine its own small program
>   memory next to it, instead of one shared memory whose every bit had to
>   reach all four machines across the chip. (2) Storing programs and
>   settings in latches, which are a third the size of what a flip-flop
>   ends up costing. (3) Tuning how tightly the placement tool packs the
>   cells (the "density" setting), which turned out to matter a great deal
>   and unpredictably.
> - **Speed.** The slowest signal path takes 26.7 ns in the worst case, so
>   the chip could run at 37 MHz; we require 25 MHz.
> - **How decisions were made.** By building. A full build takes about four
>   hours, so we ran many builds side by side with one setting changed in
>   each, and the tables here are their results. Where a table has fourteen
>   rows, that is fourteen builds.
>
> If you read only one part of the detail, read "What these say" under the
> first table.

Synthesis estimates, Yosys against the IHP SG13CMOS5L typical library
(`make synth`, `make gl`):

| Block | Cells | Area (um^2) |
| --- | --- | --- |
| State machine, each of 4 | 3,800 | 52,500 |
| FIFO pair, each of 4 | 990 | 23,700 |
| Program memories (4 x 32 words), configuration, sequencer, pin merge, bus read mux | 6,800 | 129,000 |
| **Whole chip, flattened, with the SPI interface** | **26,400** | **415,500** |

2,224 flip-flops and 2,554 latches. Most of the logic in a state machine is
its 32-bit datapath: the shift registers take any shift of 1 to 32 bits in
either direction in one cycle, and pin mapping is a rotation.

### The block

The 8x4 Tiny Tapeout block is 1724 x 711 um, 1.21 mm^2 of core. This process
gives a Tiny Tapeout design three signal layers: Metal2 and Metal4 run
vertically, and **Metal3 is the only horizontal layer**, in a block two and a
half times wider than it is tall. A standard-cell row is nine Metal3 tracks
high. Everything below follows from that: the design was never too big in
cell area, it needed more horizontal wire than there is.

### What was tried, in order

All builds are the Tiny Tapeout flow (LibreLane 3.1, OpenROAD) on GitHub's
runners; the later ones through `.github/workflows/explore.yaml`, which runs
several configurations side by side and publishes a report while each is
still running. "Overflow" is the global router's count of routing cells that
need more tracks than they have.

| # | Design | Flow settings | Cells after hold fixing | Metal3 use, overflow | Detailed routing |
| --- | --- | --- | --- | --- | --- |
| 1 | First design: 4 machines, one 64-word memory with four read ports | defaults | 1.22 mm^2 (101%) | did not place | |
| 2 | same | `SYNTH_STRATEGY` AREA 0 | 630,000 (52%) | 117% | stopped at 46,600 violations |
| 3 | same, 2 machines | density 60 | 382,000 | 55%, 3,899 | stuck at 11,000 after 9 passes |
| 4 | same, 3 machines, 32 words | density 60 | 441,000 | 61%, 2,107 | clean after two hours |
| 5 | as 3 | density 35 | 380,000 | 69%, 59 | converging quickly when stopped |
| 6 | as 4 | density 40 | 441,000 | 77%, 116 | clean in under an hour |
| 7 | One memory per machine (latches), shared rotators; 4 machines | density 50 | 557,000 | 79%, 5,400 | stopped early, superseded |
| 8 | as 7 with the memories in flip-flops | density 55 | 679,000 | 83%, 7,400 | |
| 9 | as 7, 3 machines | density 45 | 423,000 | 63%, 0 | clean in half an hour |
| 10 | **Configuration in latches too (the design described here); 4 machines** | **density 50** | **528,000 (44%)** | **87%, 4,700** | **clean after 9 passes** |
| 11 | same | density 45, hold margin 0.03 | 520,700 | 88%, 5,900 | still running |
| 12 | same | density 55, hold margin 0.03 | 520,600 (43%) | 83%, 1,377 | clean after 10 passes; one hold violation |
| 13 | same | density 60, hold margin 0.03 | | 73%, 4,200 | still running |
| 14 | same, 3 machines | density 42 | 403,000 | 66%, 0 | clean after 6 passes |

What these say:

- **Rows 3 to 6: the placement density setting was the first mistake.**
  `PL_TARGET_DENSITY_PCT` is not a limit the design stays under; the placer
  packs the cells to that density and leaves the rest of the block empty. At
  the default of 60, a design that fills a quarter of the block is routed as
  if the block were full. Two machines failed at 60 and were nearly free of
  overflow at 35.
- **The density the router sees is a fifth higher than the one asked for.**
  After placement the flow adds buffers for fanout (about 5,600 cells), a
  clock tree, and delay cells for hold (2,000 to 2,500: almost every flip-flop
  that feeds itself through an enable multiplexer gets one, because that loop
  is shorter than the 0.25 ns of clock uncertainty the flow requires). They
  are dropped into the region the placer chose and it is not spread again.
  A lower density setting is not always better either, and the result is
  noisy (rows 10 to 13: overflow 4,700, 5,900, 1,377 and 4,200 at 50, 45, 55
  and 60): below what the netlist needs, the placer's congestion-driven mode
  inflates cells and the wires get longer.
- **Rows 7 and 8: storage that the host writes belongs in latches.** A
  flip-flop that holds its value costs a flip-flop, a multiplexer and a hold
  buffer: 83 um^2 a bit. A latch is 27. The same design with its program
  memories in flip-flops is 122,000 um^2 larger after hold fixing.
- **Rows 2 and 7: the shape of the memory mattered more than its size.** A
  64-word memory read by four machines sends every one of its 1,024 bits to
  four multiplexer trees spread over the block. Four 32-word memories, each
  next to its only reader, hold twice as much and use less wire.
- Reducing the global router's safety margin (`GRT_ADJUSTMENT` 0.2 instead of
  0.3) makes its report look perfect (no overflow) without making the
  detailed router's job easier: at density 55 that build began detailed
  routing with 57,500 violations against 48,900. Left at the default.

The local scripts in `flow/local/` (OpenROAD on the Yosys netlist, six minutes
per run) show where the remaining congestion is. About 1,100 nets cross any
vertical line drawn through the placed design, against roughly 1,180 Metal3
tracks at the router's margin. Two thirds of them are the internal wiring of
whichever machine the line passes through, not buses between machines: a
32-bit datapath placed as a cloud is wide in the one direction this process
is short of. That is the limit on this block, and it is why row 12 has little
room to spare. (The local tool is an older OpenROAD without the power grid,
and it does not reproduce the flow's numbers: it is for finding out where and
why, not for deciding whether a build will pass.)

### Speed

Static timing after routing (40 ns clock constraint, with the flow's 0.25 ns
uncertainty and 5% derating):

| Corner | Four machines (row 12) | Three machines (row 14) |
| --- | --- | --- |
| slow, 1.08 V, 125 C | 30.6 ns (32 MHz) | 27.8 ns (36 MHz) |
| typical, 1.20 V, 25 C | 20.9 ns (47 MHz) | 17.4 ns (57 MHz) |
| fast, 1.32 V, -40 C | 16.4 ns | 13.8 ns |

The slow-corner figure moves with the placement: 30.6 to 34.2 ns across the
four-machine builds, 33.3 ns for row 10.
These are the builds of the table above, made with the flow's default repair
margin. The current setting is faster (24.3 ns in the slow corner); see "The
slew warnings" below.

**Hold.** The first sign-off run used row 12's settings. It routed, passed
Magic DRC (70 minutes) and LVS, and then stopped: one register-to-register
path missed hold by 23 ps in the fast corner. The cause was the hold margin,
lowered from the template's 0.1 ns to 0.03 to save delay cells: 7,000 um^2
saved, and no slack left for what routing does to a short path. The builds
with the margin at 0.1 (rows 10 and 14) have 87 ps and 108 ps of hold slack
after routing and no violations. `src/config.json` is row 10.

**Sign-off.** With the margin back at 0.1, five four-machine builds went
through the whole flow, and all five passed routing, Magic DRC, LVS and
timing in every corner:

| Build | Cells after hold fixing | Slow-corner path | Hold slack, fast corner | Antenna nets left |
| --- | --- | --- | --- | --- |
| density 50, six antenna rounds (`main`, the `gds` workflow) | 527,800 | passes at 40 ns | positive | 0 |
| density 50, three antenna rounds | 527,800 | 33.3 ns | 87 ps | 1 |
| density 55 | 527,400 | 32.8 ns | 62 ps | 0 |
| density 50, hold margin 0.15 | 537,800 | 32.2 ns | 170 ps | 0 |
| density 50, timing repair after global routing | 527,800 | 34.2 ns | 72 ps | 0 |

(The `gds` workflow's log truncates its timing table; the second row is the
same build up to antenna repair and is where the figures in this section
come from.) A full build takes a little over four hours on GitHub's runners,
70 minutes of it Magic DRC. Every one of these builds also reported 550 to
760 slew and 80 to 120 capacitance warnings; the next paragraphs are about
those.

**The slew warnings.** They are counted per pin, in the slow corner, against
the library's limit of 2.51 ns. In the first signed-off build the 606 pins
belonged to roughly 200 nets; the worst had a transition of 6.3 ns. The
drivers were almost all single-strength inverting gates in the datapaths
(plus two fanout buffers), each driving a wire that turned out long once it
was routed. The library has few larger versions of those gates, so the
remedy is a buffer, and the flow's repair step had not added one: it works on
estimated wires, before routing. They did not break timing (setup was met
with 6 to 8 ns to spare at 40 ns, slow corner, with these slews in the
analysis), but beyond 2.5 ns the cell delays are extrapolated from the
library's tables, so those paths are known less well than the rest.

The repair step takes a margin: at the default of 20% it repairs whatever
its estimate puts above 80% of the limit. Since the estimate is what is
wrong, the margin is the handle. Fourteen builds, all four machines, all else
as in the first signed-off build, each run to static timing after routing:

| Build | Margin | Other | Slew / cap warnings | Worst slew | Slack at 40 ns, slow / typical | Hold slack, fast | Cells, um^2 | Global-routing overflow |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| H1 | 20% | | 606 / 84 | 6.28 ns | 6 to 8 ns slow | | 527,800 | |
| I1 | 50% | | 253 / 17 | 5.17 ns | 11.7 / 19.3 ns | 108 ps | 532,900 | 4,680 |
| I2 | 50% | and again after global routing | 233 / 13 | 5.69 ns | 11.2 / 19.8 ns | 100 ps | 532,400 | 4,680 |
| I3 | 70% | | 67 / 2 | 3.87 ns | 13.2 / 20.3 ns | 110 ps | 542,200 | 5,007 |
| I7 | 70% | density 48 | 57 / 6 | 4.88 ns | 11.6 / 19.2 ns | 103 ps | 542,300 | 4,275 |
| I8 | 70% | density 52 | 49 / 7 | 4.52 ns | 13.2 / 20.1 ns | 109 ps | 540,100 | 4,458 |
| I6 | 70% | and again after global routing | 71 / 2 | 4.72 ns | 11.8 / 19.4 ns | 108 ps | 542,100 | 5,007 |
| I4 | 80% | | 5 / 4 | 2.60 ns | 16.8 / 22.4 ns | 99 ps | 563,800 | 6,193 |
| J3 | 75% | | 34 / 2 | 3.78 ns | 14.6 / 21.0 ns | 110 ps | 546,300 | 5,186 |
| J5 | 80% | density 45 | 3 / 1 | 2.54 ns | 16.6 / 22.5 ns | 105 ps | 563,800 | 2,563 |
| J1 | 80% | density 48 | 12 / 0 | 3.95 ns | 16.3 / 22.2 ns | 99 ps | 563,600 | 5,069 |
| J2 | 80% | density 52 | 10 / 8 | 4.72 ns | 14.4 / 20.9 ns | 103 ps | 558,600 | 5,062 |
| J4 | 85% | | 9 / 0 | 3.13 ns | 18.4 / 23.4 ns | 98 ps | 597,200 | 6,993 |
| I5 | 90% | | 2 / 0 | 2.84 ns | 15.9 / 21.8 ns | 98 ps | 657,000 | 8,290 |

Every finished build routed with no violations left and has no setup or hold
violation in any corner. What the table says:

- The margin works, and steeply: 50% removes three warnings in five, 70%
  nine in ten, 80% all but a dozen at most, 90% all but two.
- It also buys speed: with the long nets buffered the slow-corner path is
  about 5 ns shorter at 70% (roughly 27 to 28 ns, 35 to 37 MHz) and 8 ns or
  more at 90%.
- It is nearly free up to 70% (14,000 um^2, 3% more cells), still cheap at
  80% (36,000 um^2, 7%) and then steep: 69,000 um^2 at 85% and 129,000 um^2,
  a quarter more cells, at 90%, with nothing gained over 80% in warnings and
  little in speed.
- Repairing a second time after global routing (I2, I6) changes nothing
  worth its extra routing rounds.

The setting was chosen in two steps. First 70%, when I4 and I6 were still
routing, because three builds at three densities agreed on it. The `gds`
workflow passed every job with it (commit 2dcf754, run 47095477189: routing
clean, Magic DRC, LVS, no antenna, precheck, the pin-level tests on the
netlist, the latch check). That build's own figures, read from its metrics:
543,000 um^2 of cells (45% of the block), 74 slew and 9 capacitance
warnings, worst slew 4.68 ns; slack at 40 ns of 13.4 ns slow (a 26.6 ns
path, 37 MHz), 20.6 ns typical (19.4 ns, 51 MHz) and 24.7 ns fast; hold
slack 101 ps in the fast corner.

Then I4 came in: five warnings and the fastest build so far, for 21,000 um^2
more than 70%. One build is not a setting, so 80% was run at three more
densities (J1, J2, J5) with 75% and 85% on either side. All four 80% builds
route clean and meet timing, with 3 to 12 slew warnings, 23 to 26 ns in the
slow corner (39 to 43 MHz) and hold slack of 99 to 105 ps. `src/config.json`
now uses 80%. The handful of pins that remain over the limit differ from
build to build; they are what is left when the estimate before routing and
the wire after it disagree most.

The `gds` workflow passed every job at 80% as well (commit 0eb1b37, run
47187083364, and again at dab4e59, run 47248053275, with every figure the
same), and that is the build the numbers elsewhere in this repository refer
to:

| | Flow default (first sign-off) | 70% | 80% (current) |
| --- | --- | --- | --- |
| Cells after routing | 527,800 um^2 (44%) | 543,000 um^2 (45%) | 566,500 um^2 (47%) |
| Pins over the slew limit | 606 | 74 | 2 |
| Worst slew (limit 2.51 ns) | 6.28 ns | 4.68 ns | 3.00 ns |
| Pins over the capacitance limit | 84 | 9 | 1 |
| Slow corner, 1.08 V, 125 C | 32 to 34 ns | 26.6 ns (37 MHz) | 24.3 ns (41 MHz) |
| Typical, 1.20 V, 25 C | about 21 ns | 19.4 ns (51 MHz) | 17.2 ns (58 MHz) |
| Fast, 1.32 V, -40 C | about 16 ns | 15.3 ns | 14.1 ns |
| Hold slack, fast corner | 62 to 170 ps | 101 ps | 90 ps |
| Antenna violations, DRC, LVS | none | none | none |

(The default column's slew and area figures are from experiment build H1 and
its timing from the five builds of the table further up; the other two
columns are each one `gds` run's own metrics. Path lengths are 40 ns minus
the reported slack.) So a setting of the flow, found by asking why it warned,
was worth a quarter of the cycle time. The logic is the same in all three
columns; the only RTL change in between was moving the write sequencer into
a module of its own.

On the build of `main` the Tiny Tapeout precheck passes, the pin-level tests
pass on the placed-and-routed netlist, and `verif/netlist/check_latches.py`
passes on it: 2,554 latches, whose enables are 444 nets after buffering, each
depending on `sw_go` with one polarity and on the 16 address flip-flops. The path starts at a program counter and
runs through the instruction fetch, decode, the source multiplexer, the
shared rotator and the FIFO decision. `CLOCK_PERIOD` is set to 40 ns (25 MHz),
which every corner meets. Relaxing the clock from 20 ns to 40 ns
did not change the area: the buffers added after the clock tree are for
hold, not for speed.

### Where the area is, and taking some of it back

With the build signed off, the question became what the next feature would
have to displace. `flow/ablate.py` answers it by synthesizing the chip with
one thing cut out at a time and printing the difference. These variants
change what the chip does, so they are measurements, not proposals; anything
under about 2,000 um^2 is within the noise of the synthesis heuristics
(removing MOV altogether came out as +1,700).

| Cut out (in all four machines) | Cells saved, um^2 | Of the chip |
| --- | --- | --- |
| Writing pins: OUT/SET/MOV PINS and PINDIRS, side-set, the pad merge | 44,500 | 10% |
| of which side-set | 8,600 | 2% |
| The instruction fetch multiplexers (32 words to 1, four times) | about 33,000 | 8% |
| FIFOs that can be joined, as first written | 29,800 | 7% |
| The shifter of IN and OUT | 19,000 | 4% |
| The IN pin rotator (IN_BASE) | 13,300 | 3% |
| The stall watchdog | 13,000 | 3% |
| OUT, the instruction | 13,100 | 3% |
| The Y register | 11,600 | 3% |
| The clock divider | 8,200 | 2% |
| Read-back of X, Y, ISR, OSR and state | 7,000 | 2% |
| EXEC and host-forced instructions | 5,800 | 1% |
| Bit reversal in MOV | 4,900 | 1% |
| Read-back of the five configuration registers | 4,800 | 1% |
| JMP X!=Y | 3,900 | 1% |

A quarter of the area is flip-flops and a sixth is the latches of the
program memories; both are as small as this library makes them. The rest is
spread thin: no single part of a state machine is worth more than a few
percent, which is what an instruction set of nine instructions that all
share one datapath should look like.

Three rewrites keep the behaviour and were adopted:

- **The FIFO pair as two banks** (15,200 um^2). The eight words were one
  memory with two write ports and two read ports, because a joined FIFO may
  use any word. But in every mode a bank of four words has exactly one
  writer: bank A is the TX FIFO or the first half of a joined RX FIFO, bank
  B the RX FIFO or the second half of a joined TX FIFO. So the choice between
  the TX side and the RX side can be made once per bank, by the join bits,
  instead of once per stored bit, and each bank needs one read multiplexer.
  Half of what joining cost is gone. The proof of the FIFO pair was extended
  to the read ports and passes.
- **Masks that were applied twice** (5,800 um^2). Data headed for the pins
  was cut to the pin count, rotated to the base pin, and then masked with the
  pin mask, which already drops every bit the first cut dropped.
- **One decrementer and one zero test for X and Y** (2,800 um^2). JMP looks at
  X or at Y, never both.

Two were measured and left: a watchdog that counts periods of one shared
timebase saves 5,400 um^2 but times in system clocks, to within a period,
where it now counts the machine's own cycles exactly; and reading the
program memory through an AND-OR of a decoded program counter saves 1,100.

In synthesis this is 439,000 to 415,100 um^2, 5.4%. After place and route it
is worth more, because every cell that goes takes wires and buffers with it
(three builds of the changed design at densities 48, 50, 52 against four of
the old one at 45 to 52, all at the 80% repair margin):

| | Before | After |
| --- | --- | --- |
| Cells after routing | 558,600 to 563,800 um^2 | 522,700 to 525,900 um^2 |
| Routed wire | 2.9 to 3.2 m | 2.6 to 2.8 m |
| Global-routing overflow | 2,563 to 6,193 | 1,322 to 2,143 |
| Slow-corner path | 23.2 to 25.6 ns | 23.5 to 24.6 ns |
| Pins over the slew limit | 3 to 12 | 12 to 16 |
| Hold slack, fast corner | 99 to 105 ps | 89 to 109 ps |

The overflow figure is the one that matters for what comes next: the first
builds of this design failed on routing at 52% utilization, and it is
routing room, not cell area, that an extension needs.

**Hold slack after the rewrites.** The full flow on the smaller design
(run 47393454475) passed every job: 532,350 um^2 of cells, 22.5 ns in the
slow corner. But its hold slack in the fast corner was 35 ps, against 90 ps
at the last sign-off and 89 to 109 ps in the three experiment builds of the
same design: nothing is violated, and the spread between builds that should
be alike is larger than what is left. The margins the flow repairs hold
violations to were tried one at a time:

| Hold margin after placement / after global routing | Hold slack, fast corner | Cells |
| --- | --- | --- |
| 0.10 / 0.05 (as signed off) | 89 ps | 522,700 um^2 |
| 0.10 / 0.10 | no change | no change |
| 0.15 / 0.10 | 169 ps | + 6,700 um^2 |
| 0.20 / 0.15 | 203 to 212 ps | + 29,000 um^2 |

0.15 / 0.10 is in `src/config.json` now. The seven later experiment builds
with it that have finished (FIFO links as a ring and as a chain, and the
ring with the CRC unit) have 82 to 175 ps.

**The sign-off of the merged design, and the build that failed before it.**
The rewrites, the FIFO links as a chain and the CRC unit went to `main`
together. The first full build (commit 9b677ef, density 50) passed routing,
antennas, LVS and timing in every corner, and then Magic's design rule check
found one Metal2 shape under the minimum area (rule M2.d, 0.144 um^2) at
(1598.8, 85.2) um. The detailed router had reported no
violations; it is a piece of metal under a via that the router did not
enlarge. Nothing in the design causes it and nothing in the design can fix
it; the flow is reproducible to the last digit, so the same commit would
fail the same way every time. The density was moved from 50 to 48, which
experiment builds had shown to be equal by every other measure, and that
build (commit b485c77, run 47496124798) passed every job. Both columns are
the sign-off builds themselves:

| | dab4e59 (sign-off of Dec 4) | b485c77 (sign-off of Dec 5) |
| --- | --- | --- |
| Design | four machines | plus FIFO links and CRC unit |
| Cells after routing | 566,500 um^2 (47%) | 545,900 um^2 (45%) |
| Wire | 3.37 m | 2.90 m |
| Global-routing demand, overflow | 69% of the tracks, 4,102 | 58%, 10 |
| Slow corner / typical / fast path | 24.3 / 17.2 / 14.1 ns | 23.4 / 17.0 / 13.9 ns |
| Hold slack, fast corner | 90 ps | 153 ps |
| Slew / capacitance warnings | 2 / 1 | 4 / 0 |

So the chip has two more features than the one signed off a day earlier and
is smaller, faster and far easier to route. The lesson of the failed build
is about the method: experiment builds stopped at timing after routing,
which is an hour short of the one check that failed. They now run through
Magic's design rule check.

**Experiment builds were not the sign-off flow (found Dec 5).** Looking for
that failure again in experiment builds turned up something else. The
experiment workflow installed LibreLane 3.1.0.dev4, the version the sign-off
action used when the workflow was written; the action has since moved to
3.1.0.dev8. Each flow repeats itself exactly (the merged design at density
52 was built twice by the experiment workflow, to the same cell area, the
same overflow of 1,224 and the same 146 ps of hold slack), but the two do
not give the same layout as each other:

| Merged design (9b677ef / b485c77) | Experiment workflow (dev4) | Sign-off build (dev8) |
| --- | --- | --- |
| Routing tracks counted by the global router | 681,091 | 683,729 |
| Density 48: cells, overflow | 543,700 um^2, 705 | 545,900 um^2, 10 |
| Density 48: slow-corner slack, hold slack (fast corner) | 15.7 ns, 168 ps | 16.6 ns, 153 ps |
| Density 50: cells, overflow | 538,800 um^2, 799 | 548,200 um^2, 77 |
| Density 50: slow-corner slack, hold slack (fast corner) | 15.8 ns, 166 ps | 15.4 ns, 85 ps |
| Density 50: Magic DRC | clean | 1 error |
| Densities 51, 52: Magic DRC | clean, clean | not built |

What this changes and what it does not. Every comparison in this document
between experiment builds stands as a comparison: ring against chain, the
repair margins, the hold margins, the densities were each measured inside
one flow. The two flows agree on the size of things (cells within 2%,
slow-corner slack within 1 ns). What does not carry over is anything that
depends on the exact layout: one leftover shape, the overflow, and hold
slack, which differs by 15 ps at one density and by 81 ps at the other. The
hold margins were chosen from experiment builds (169 ps at 0.15 / 0.10);
the two sign-off-flow builds with them have 153 and 85 ps, so the margins
do their job there too, with less room than the table above suggests. An
experiment build that was clean through Magic's check made a clean
sign-off build likely, not certain. The
workflow now reads the version from the action each time it runs and warns
when it differs from its own fallback (`.github/workflows/explore.yaml`).
The first run with it (47522634291) built b485c77 and 9b677ef again. The
first came out as its sign-off build in every figure (545,949 um^2 of
cells, overflow 10, 153 ps of hold slack, 16.62 ns of slack in the slow
corner, clean in Magic). The second came out as the sign-off build that
failed, with the same error in Magic's check. So an experiment build is
now the build the sign-off will do, including the one bad shape.

**The sign-off with the USB units (commit ae78e72, `gds` run 47524402088,
Dec 5).** Every job passed: the build with Magic DRC and LVS, the
precheck, the gate-level test on the flow's netlist (12/12, the USB
control read among them), the latch check. The same run of experiments
built its sources at three densities with the sign-off flow:

| USB units, sign-off flow | Density 48 (signed off) | 50 | 52 |
| --- | --- | --- | --- |
| Outcome | clean | detailed routing stops with an error | clean |
| Cells, um^2 | 557,900 (46%) | | 559,000 |
| Wire | 3.02 m | | 3.09 m |
| Global-routing overflow | 822 | 1,306 | 515 |
| Slack at 40 ns: slow / typical / fast | 13.3 / 20.4 / 24.5 ns | | 13.2 / 20.2 / 24.3 ns |
| Hold slack, fast corner | 57 ps | | 159 ps |
| Slew / capacitance warnings | 9 / 1 | | 6 / 3 |

Two things to take from it. Density 50, the setting of every sign-off
before today, does not build this design at all: the detailed router
stops at once ("guide is not connected to design" for two nets, an error
of the tool and not a rule the design breaks). And the hold slack at
density 48 is 57 ps where the design without the units had 153 ps. It is
positive in every corner and the flow's check passes, but it is the
smallest margin a sign-off of this chip has had (the first one had 90 ps),
and density 52 has 159 ps for the same area and speed. The next change to
`src/` should be built at 52 as well as 48 before a density is chosen.

## 7. Extensions for USB, and what is planned


> **In short.** USB was the stretch goal that showed what was still
> missing. A PIO program can wiggle the USB lines, but on a Pico the
> processor does the hard parts. We moved three of them into the chip:
>
> - **A CRC unit.** USB packets end in a checksum (a CRC). The unit
>   computes it on the bits as a program shifts them, and the program asks
>   "was it right?" by testing a pin.
> - **A line coder.** USB sends a 0 as a change of level and a 1 as no
>   change, and inserts an extra 0 after six 1s. The coder does both as
>   bits pass through.
> - **A clock divider that follows the line.** The host's clock and ours
>   are never exactly equal, so the receiver re-aligns itself at every edge
>   it sees.
>
> With these, four programs (82 instructions in total, one per machine)
> make the chip a low-speed USB device that answers a computer's requests
> with correct timing while the host library only supplies the data. It
> works in simulation and has not yet met a real computer.

The order, set by what USB needs: the CRC unit (built, below) and the line
coder (next), then the pin lookup tables. Each is added with its model,
lockstep coverage and a protocol program that needs it.

### What USB leaves to the CPU, and what that asks of the chip

Pico-PIO-USB is the reference for USB on PIO, and reading it settles what
the two units are for.

- **Receiving.** It already decodes NRZI and drops stuff bits in PIO: an
  edge detector (17 instructions, eight samples a bit) and a decoder (15
  instructions) on two machines. What it leaves to the CPU is the CRC check,
  the packet identifier and the address, and the decision what to answer.
  A USB device has about seven bit times to begin its answer. A CPU on the
  same chip can; a host on the far side of SPI cannot.
- **Transmitting.** The CPU prepares the whole packet before it starts:
  NRZI, stuff bits and CRC are computed in C and written to the FIFO as two
  bits per symbol. Mimic's host can do the same in advance, for packets it
  can foresee, but two bits per symbol in a FIFO of eight words is at most
  128 symbols: a packet of about eleven bytes.

So the units have to do two things a prepared FIFO cannot: **tell the
program, in time, whether what it just received was good**, and **let the
FIFO hold plain data bits** (twice as many per word, and no CRC to compute
anywhere).

Low-speed USB (1.5 Mbit/s) is the target: eight samples a bit is 12 MHz.
Full speed needs 48 to 96 MHz, above what this chip is signed off for.

### CRC unit (built)

`src/mimic_crc.v`; the programmer's view is in `docs/registers.md`. One
unit, shared, bit-serial: it takes one bit per instruction from a machine
that shifts one bit at a time, which is how every program that puts a CRC on
a wire already works.

**The register.** 32 bits, shifting left: `fb = reg[31] ^ bit;
reg = (reg << 1) ^ (fb ? POLY : 0)`. A CRC of width W is held in the top W
bits, with its polynomial written left-aligned; the bits below stay zero by
themselves, so there is no width setting. Bits enter in the order they are
on the wire, which is what makes "reflected" CRCs (USB, Modbus, 1-Wire) and
unreflected ones (CAN, SD cards, CCITT) the same hardware.

**Two parameter sets**, A and B, each a polynomial, a residue to compare
with, whether the register starts as ones or zeros, and whether the CRC is
sent inverted. Two, because a USB token carries a 5-bit CRC and the data
packet that follows it a microsecond later a 16-bit one, and the host cannot
reconfigure in between.

**Which bits.** A machine with `EXTCTRL.CRC` set can use the unit; the one
that switches it on owns it, and every `IN` or `OUT` that machine executes
with a bit count of one steps the register with that bit. Stuff bits will never reach it, because the
program does not shift them.

**The program's side is pins.** Three control pins, 24 to 26 (`CRC_EN`,
`CRC_SEND`, `CRC_SET`), written by `set pins` or side-set; two status pins,
24 and 25 as inputs (`CRC_OK`, `CRC_BIT`), read by anything that reads pins.
`jmp pin` on `CRC_OK` is the whole of "acknowledge only good packets". No
new instruction and no change to an existing encoding: the official
assembler produces these programs.

**What changed while building it**, each found by writing the test before
the hardware:

- *A CRC-sending `OUT` does not use the OSR.* As first written it sent the
  unit's bit but still counted as an `OUT`: it used up OSR positions, and
  with autopull it stopped for a TX FIFO that had nothing more to give,
  halfway through the CRC. Now it leaves the OSR, its count and the FIFO
  alone.
- *Nothing changes for a machine that is not attached.* The first model let
  any machine drive the control pins, and `CRC_OK` read 1 on a unit nobody
  had configured (0 equals 0). Random programs then behaved differently from
  the RP2040 emulator the model is compared with. Now only attached machines
  drive the controls, and both status pins read 0 while the unit is off, so
  with `EXTCTRL` = 0 the pin map is the old one. The emulator comparison
  runs with the unit present and is clean.
- *One `set pins` selects the set and starts the unit.* The start value
  depends on the set, and the first model took it from the set selected
  before the instruction that raised `CRC_EN`. The register now reads as the
  start value of the set selected at that moment until `CRC_EN` has been 1
  for a whole clock.
- *The controls have their own narrow path.* They were first taken from the
  general pin write, which made pins 24 to 26 reachable by any instruction
  with any base, and cost three more outputs on two 32-bit rotators in each
  machine: 6,500 um^2 for the four, half as much again as the unit itself.
  `set pins` and side-set with a base of 24, 25 or 26 are what programs use;
  those are decoded directly, and the unit's total fell from 19,200 to
  12,600 um^2.
- *The host reads the stored register,* not the value the next step would
  use. The difference shows only while the unit is off: the result of the
  last run stays readable until the next run begins.

- *The unit has an owner* (added for USB, Dec 5). As first built, every
  attached machine's shifts stepped it and every attached machine could
  write its controls, the higher-numbered machine winning a tie. The USB
  device has several machines attached that listen to the same line: while
  one sends a packet with its CRC, the others shift the same bits on other
  clocks, and one that loses interest executes its `set pins, 0`. The unit
  now belongs to the machine that raised `CRC_EN` until it is low again;
  only that machine's shifts and control writes count.

**Cost after routing.** Three builds of the whole design with the unit
(chain links, densities 48 / 50 / 52), all without violations: 538,400 to
543,700 um^2 of cells against 533,400 to 535,700 without it, wire 2.62 to
2.88 m against 2.56 to 2.61 m, global-routing overflow 705 / 799 / 1,224
against 80 / 33 / 31, hold slack 146 to 168 ps, and 15.7 to 16.2 ns of
slack at 40 ns in the slow corner. So the unit costs about 6,000 um^2 of
cells after buffering and takes back some of the routing room the chain
gave; the overflow is still below that of the design before any link.

**Cost in synthesis.** By itself the unit synthesizes to 10,600 um^2: 132 latches (four
parameter words and the control bits), 36 flip-flops, and about 500 gates
for the shift, the two multiplexed parameter sets, the comparison and the
start value. In the chip it adds 12,600 um^2 (3.0%). The options were
measured by removing them one at a time (`flow/ablate.py`): a 16-bit
register saves about 3,300 um^2; one parameter set instead of two, no send
mode, or a start value of zero only each change the total by less than
synthesis varies from run to run (about 3,000 um^2 here). None is worth
giving up.

**Checked.** Ten published CRCs from their check values (CRC-16/USB,
MODBUS, XMODEM, CCITT-FALSE, CRC-32, CRC-32/MPEG-2, CRC-8/MAXIM, CRC-7/MMC,
CRC-15/CAN, CRC-5/USB), bits shifted in and bits shifted out, the two USB
residues, and a sender and receiver (`sw/examples/crc.pio`) that exchange a
packet whose CRC is never in a FIFO, on the model and through the pins of
the chip. In lockstep the register, the control bits and every read of the
unit's registers are compared with the model on every clock, with a
stimulus profile that aims programs at the unit.

**Limit.** One register: one CRC in progress at a time. That is a
half-duplex bus, which USB, 1-Wire, CAN and SD commands are; two machines
that need CRCs at the same moment (a full-duplex link) would need a second
unit.

### Bit timing and line coding (built)

The budget decided the design. A USB device that answers by itself has four
machines of 32 instructions for everything: finding the bits, NRZI, stuff
bits, CRC, packet types, the address, and the answers. Pico-PIO-USB spends
27 instructions on two machines to find the bits and undo NRZI and stuffing,
and leaves all the rest to a CPU that Mimic does not have next to it. So the
question for each piece was whether a program can do it in a few
instructions; where it cannot, a small general unit does it.

**1. A divider that follows the line (`EXTCTRL.EDGESYNC`), per machine.**
What costs Pico-PIO-USB its first 13 instructions is staying in step with a
transmitter whose clock is not the receiver's: a program can wait for an
edge, but not "for an edge or for a bit time, whichever comes first". When
the machine's first IN pin changes, its clock divider is put half a period
before its next tick. The ticks are then tied to the line's edges, with no
instruction spent: a receive loop of two ticks per bit samples three
quarters of a bit after the last edge, and every edge corrects it by up to a
quarter of a bit either way. Nothing in it is about USB: it is what a UART
receiver does at each start bit, done at every edge, and CAN calls it
resynchronisation. Edges on a pad the chip itself is driving are ignored, so
a machine that receives and then answers does not retime itself on its own
output.

Measured in the model before any RTL (`sw/tests/test_edgesync.py`): a
receiver that is `wait 0 pin 0 [1]` and then `in pins, 1 [1]` for ever,
against a 416-bit stream with runs of up to six equal bits, receives every
bit from a transmitter between 4% fast and 3% slow (16 clocks a bit; 4% and
2% at 8 clocks a bit). Without it the same program needs the two clocks to
be equal: at 1% off it is lost within a hundred bits. A USB host is within
0.25%. Lockstep found one thing when the RTL arrived: the model looked at
which pads the chip drives after the instruction of that clock had changed
them, the RTL before; the model was wrong.

**2. A line coder in each machine (`EXTCTRL.CODER`),** on the machine's
shifts of one bit to or from pins. Receiving, `in pins, 1` shifts in the
decoded bit (with NRZI: did the line stay as it was); after six ones the
next bit is a stuff bit and is dropped, as is a bit taken while both lines
of the pair are low. Sending, `out pins, 1` writes a pin pair that changes
for a 0, and after six ones sends a stuff bit without touching the OSR. NRZI
on or off, the stuff length and the idle level are settings (`CODER_CTRL`),
so that it is not a USB block: HDLC stuffs after five. The CRC unit sits on
the data side of the coder.

The state is a level and a 3-bit count for each direction, in each machine.
The first model had one shared coder with an enable pin, like the CRC unit.
That needs every listener to take each bit on the same clock, and broke as
soon as one machine ran at four ticks a bit and the others at two. With the
state per machine there is nothing to share and nothing to enable: the
receiving side starts afresh while both IN pins are low, the sending side
while the chip is not driving the first OUT pin.

**3. A stuff bit is one uncounted turn of the bit loop.** The loop is a
one-bit shift and `jmp x-- loop`. While a stuff bit is due, the counting
jump jumps without counting. The alternative, a status pin for the program
to test, costs five to seven instructions in a transmit loop (the stuff bit
has to be sent from a second place, and again after the last bit), which the
budget does not have. A first version skipped the count after the stuff bit
had gone by; that misses a stuff bit due after the very last data bit,
because the loop has already run out.

**4. Pin 27, "the pair is driven"** (not both lines low): where a packet
ends. One pin for one pair of pads named in `CODER_CTRL`.

What was planned and turned out not to be needed: a lookup table to let
`jmp pin` test several conditions, and a pin with the last decoded bit. They
were for telling packet kinds apart bit by bit. The programs below compare a
whole token instead.

**Cost.** Edge-locked divider, coder, the jump rule, pin 27 and the CRC
unit's owner together: 5,200 um^2 in synthesis, 1.2% of the chip (433,200
to 438,400 um^2; synthesis varies by about 3,000 from run to run, so this
is "a few thousand").

After place and route, three builds with the units against three without,
at the same densities, all through Magic's design rule check or to timing
after routing, all clean. These are experiment builds with the older flow
version (section 6 says why that matters), so they compare with each other
and not with the sign-off figures:

| Density 48 / 50 / 52 | Without (9b677ef) | With the USB units (908ce59) |
| --- | --- | --- |
| Cells after routing, um^2 | 543,700 / 538,800 / 538,400 | 555,600 / 556,200 / 555,600 |
| Wire | 2.88 / 2.65 / 2.62 m | 2.77 / 2.81 / 2.70 m |
| Global-routing overflow | 705 / 799 / 1,224 | 2,327 / 1,445 / 1,216 |
| Slack at 40 ns, slow corner | 15.7 / 15.8 / 16.2 ns | 13.4 / 14.0 / 11.0 ns |
| Hold slack, fast corner | 168 / 166 / 146 ps | 168 / 151 / 178 ps |
| Slew / capacitance warnings | 6 / 3 / 6 slew | 0 / 5 / 2 slew, 0 / 2 / 1 capacitance |
| Magic DRC | clean at 50, 51 and 52 (48 stopped before it) | clean at 48, 50 and 52 |

So the units cost 12,000 to 17,000 um^2 once the flow has buffered them,
1.0 to 1.4% of the block, and 2 to 5 ns of slack. The sign-off builds say
the same (density 48, without and with: 545,900 and 557,900 um^2, 16.6 and
13.3 ns of slack in the slow corner; section 6 has the table). The slack goes to a path of
a new kind. Without the units the slowest path ran from flip-flop to
flip-flop. With them it starts on an input pad (one of the bidirectional
pins, in all three builds): the timing analysis assumes a signal that arrives 8 ns after the
clock edge on a pin whose synchroniser is bypassed, and 18 to 21 ns of logic
follow it. Which of the new pieces lengthened it (the decoder in front of
the shift register is the likely one) has not been traced. A USB receiver
does not bypass the synchroniser, so the path that matters in use is shorter
than the one reported; it is still the one the clock has to be chosen by,
and the first place to look when speed gets its turn.

### A low-speed USB device in four programs

`sw/examples/usb_device.pio` with its driver
(`sw/mimic/drivers/usb_device.py`), against a host written from the
specification (`sw/mimic/peers_usb.py`) on one pair of wires with the
device's own pad drivers: on the reference model
(`sw/tests/test_usb_device.py`) and, loaded over SPI, on the pins of the RTL
and of the gate-level netlist (`usb_control_read` in `test/test.py`). 82
instructions:

| Machine | Program | What it does |
| --- | --- | --- |
| 0 | `usb_token`, 13 | Shifts every packet through its ISR without autopush, so at each end of packet the ISR holds the last 32 bits; a token is exactly 32 bits. Compares with two constants (SETUP and OUT to this address, CRC5 included) in Y and OSR, which change places after a miss on Y. On a match pushes the token; its RX FIFO feeds machine 1's TX FIFO through the FIFO link |
| 1 | `usb_data`, 24 | Listens to the start of every packet. Fourteen bits in it looks (MOV STATUS) whether machine 0 has handed it a token. If so the packet is that token's data: the rest goes through the CRC unit into the RX FIFO. `wait 1 gpio 24` (CRC_OK) is the verdict and the stall watchdog its "else". Good: IRQ flag 0, and the token is pushed after the data, which ends the packet for the host and says SETUP or OUT |
| 2 | `usb_in`, 32 | Compares like machine 0, with the IN token. Nothing ready: IRQ flags 1 and 0 (a NAK from machine 3). A packet ready (first word in the OSR and the rest in the TX FIFO, so a packet half written over SPI is never sent): sends sync, identifier, payload, CRC16 from the unit, end of packet |
| 3 | `usb_hs`, 13 | On flag 0 sends sync and ACK (or NAK if flag 1 is set), both lines low for two bit times, idle, release |

A whole control transfer runs: SETUP and its request, ACK; IN answered by
NAK until the host on the far side of SPI has queued the answer, then the
answer with its CRC16; the host's ACK; the status stage. Every answer
starts 2 to 6.5 bit times after the host's end of packet, with the host's
clock 0.25% fast to 1% slow. The host on SPI only empties one FIFO and
fills another; USB lets a device say NAK for as long as that takes.

What made it fit is in `docs/usb-notes.md`, with the versions that did not.
In short: compare, do not decode (a tree on the identifier's bits, then the
address, then CRC5, was sixty instructions; one comparison of the whole
token does all three); start again at every end of packet instead of
counting header bits; hand the token to the data machine through the FIFO
link; and use the watchdog the chip already had as the other branch of a
test.

**Enumeration.** `usb_device.Control` is endpoint 0 on the far side of SPI:
it reads the requests, cuts an answer into eight-byte packets (DATA1 first,
an empty one where the rules ask for it), changes the address when
SET_ADDRESS is over and goes back to address 0 on a bus reset (both lines
low at two readings of the pin register). Against a modelled host that does
what a host does with a new device (reset, device descriptor, reset,
SET_ADDRESS, device and configuration descriptors, two strings,
SET_CONFIGURATION, GET_CONFIGURATION; two of the ten transfers left
unfinished) every transfer returns the right bytes, with this side polling
every four or every forty bit times. Model only; the pins of the RTL have
seen the single control read above.

Building it found four faults in the driver that the single control read
could not show. Each is now among the sixteen faults that
`sw/tests/plant_usb_faults.py` plants in the driver; the tests catch
fourteen, and the other two change nothing a host can see:

- An empty packet looked sent before it was (its only word is in the OSR
  at once, and the FIFO empty). "Sent" now also asks for the OSR.
- A packet that does not end on a word left the rest of the word in the
  OSR, and the next packet would have started with it. The driver clears
  it before it queues the next.
- Replacing machine 0's two constants while it is swapping them at the end
  of a packet leaves it deaf to one kind of token. The address is now
  changed with the two machines stopped, and they restart at their first
  instruction; a test changes the address at forty moments around a
  packet's end.
- A packet still queued when the host ends a transfer early came back as
  the answer to the next request.

Software could only narrow the last one: the packet was dropped when this
side of SPI saw the status stage or the next SETUP, and an IN that came
sooner (about a hundred bit times after the SETUP token, 70 us) still got
the old packet. A real device controller drops the waiting packet in
hardware when a SETUP arrives. Here that needed machine 2 to test one more
thing before it sends, and its program is full at 32 instructions.

**A flag that holds STATUS (`SMx_EXTCTRL.STATIRQ`, built Dec 5).** Machine
2 already asks "is a packet ready" with `mov x, status`, which compares its
TX FIFO level with a number. With `STATIRQ` set, STATUS is all-ones also
while one chosen IRQ flag (4 to 7) is up. So:

- Machine 0 raises flag 7 at every token for this device (one instruction).
  From that clock on machine 2's test says "not ready" and it answers NAK,
  whatever is queued. No instruction was added to machine 2.
- The host library, when it has read the request that came with the token,
  drops what was queued and lowers the flag. What it queues after that
  belongs to the new request.
- The same option gives STALL: the handshake machine's STATUS is flag 6
  alone (N = 0). The host library raises it for a request it does not
  know, the handshake machine then sends STALL where it would send NAK,
  and machine 0 lowers it at the next token, so a stall ends at the next
  SETUP without help from this side.

In the RTL it is one AND and one OR per machine and three configuration
bits; synthesis cannot tell the chip with it from the chip without (438,700
against 438,400 um^2, inside the run-to-run variation). The RP2350's PIO can
take an IRQ flag as the source of STATUS in place of a FIFO level; here it is
in addition to the level, because the program has room for one test.

Tests: with this side of SPI asleep, three INs straight after a SETUP that
follows an unfinished read all get NAK, and the answer after waking is the
new one; a stalled endpoint answers NAK, not STALL, to the IN after the
next SETUP; and the enumeration (now with two requests the device does not
know) passes with this side polling only every 150 bit times, slower than
a SETUP and the IN after it, which it could not before.

The answers got slower by the handshake machine's extra test, and were
made faster again by taking four idle ticks out of machine 2's way to its
decision. Over clocks from 1% slow to 0.5% fast, NAK comes 4.2 to 5.4 bit
times after the token, STALL 4.7 to 5.9, ACK 2.5 to 2.9, data 2.8 to 3.5
(the limits are 2 and 6.5).

Not done: OUT data that is not a multiple of four bytes; a sync field
shortened by a hub; sending a packet again when the host's ACK did not
come; an endpoint besides endpoint 0 (the four machines are all taken);
and none of it has met a real host.

### Later

- **Pin lookup tables.** Two or four 4-input LUTs over any pins, readable as
  pins 28 and up: USB's SE0 (both lines low), differential decoding, trigger
  patterns.
- Not planned: timer and edge capture (a program can time edges by
  counting); OUT_STICKY and INLINE_OUT_EN (no program in any of the example
  sets uses them).
