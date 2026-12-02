# Mimic architecture

Mimic is a protocol emulator: four small processors whose only job is to read
pins, write pins and count clock cycles exactly. A protocol (UART, SPI, I2C,
...) is a short program, loaded after fabrication over SPI.

This document explains what is in the chip and, for every decision, why. It
describes the design as it stands; features that are planned but not built are
listed at the end and marked as such.

## 1. The design question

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
| Relocates jump targets when loading a program; only one program per block can sit at address 0 | Each machine addresses a 32-word *window* of a 64-word memory. Programs are loaded as assembled, anywhere. Built. |
| Notices a machine is stuck (slave never released the clock, start bit never came) and resets it | Stall watchdog: after 2^N ticks stuck on a WAIT the machine jumps to a recovery address by itself. Built. |
| Reads X, Y, shift registers by injecting instructions; single-steps for debug | Registers are readable directly; any instruction can be injected. Built. |
| Wires TX to RX on the board to test | Internal loopback, including open-drain behaviour. Built. |
| Feeds FIFOs with DMA, one bus cycle per word; writes bytes and half-words that the bus repeats across the 32-bit word | Streamed SPI transactions with 1, 2 or 4 bytes per FIFO word, repeated the same way; narrow reads from either end of the word. Built. |
| Inverts a pad's level or output enable in the GPIO override muxes (open-drain I2C, SPI clock polarity, inverted UART) | Per-pad invert of level, output enable and input. Built. |
| Computes CRCs, bit-stuffs, NRZI/Manchester encodes | Planned: CRC unit and line coder controlled through virtual pins (section 7). |
| Combines pins in software (SE0 = both lines low) | Planned: small lookup tables on the pins (section 7). |
| Captures traces with DMA into RAM | Planned: edge capture with timestamps (section 7). |

All extensions are reached through configuration registers and through pin
numbers 16 to 31, never through new opcodes, so `pioasm` stays the assembler.

## 2. Block diagram

```
                 +------------------------------------------------------------+
  HOST_CSN  ---->|            +-----------+   register bus (7-bit addr,       |
  HOST_SCK  ---->|  mimic_spi |  SPI to   |   32-bit data, 1 access / clock)  |
  HOST_MOSI ---->|            |  bus      |------------+                      |
  HOST_MISO <----|            +-----------+            |                      |
                 |                                     v                      |
                 |   +------------------------- mimic_core ----------------+  |
                 |   |  instruction memory 64 x 16   global registers      |  |
                 |   |      |      |      |      |    (CTRL, IRQ, FDEBUG)  |  |
                 |   |   window  window window window                      |  |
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

One instruction per tick. A tick is a system clock on which the machine's
fractional divider (16.8 bits, the RP2040 layout) fires. Each machine has:

- a 5-bit program counter with a programmable wrap (free unconditional loop),
- two 32-bit scratch registers X and Y (loop counters, comparison values),
- a 32-bit input shift register (ISR) and output shift register (OSR) with
  bit counters, optional automatic push/pull at a threshold,
- a 4-word TX FIFO and a 4-word RX FIFO, joinable into one 8-word FIFO,
- a 5-bit delay counter.

The instruction set is in [isa.md](isa.md). The hardware evaluates an
instruction entirely combinationally in one cycle: fetch from the window,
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

### Program windows

Instruction memory holds 64 words. Machine *k* fetches from address
`(PROG_BASE[k] + pc) mod 64`. Because every jump target is relative to the
window, a program assembled at origin 0 runs at any base with no relocation,
two machines can share one program by pointing at the same base, and programs
that use computed jumps (`mov pc, x`, jump tables at origin 0) are no longer
limited to one per chip. The RP2040 has 32 words for four machines; real
multi-machine protocols (USB with separate transmit and receive programs) do
not fit in that.

Cost, measured by synthesizing both variants: 512 extra flip-flops and wider
read multiplexers, 50,200 um^2, or 4.1% of the die.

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

The state machines see a 32-bit pin vector:

| Pin numbers | Reading | Writing |
| --- | --- | --- |
| 0 to 7 | `uio_in[7:0]` | `uio_out[7:0]`, direction per pin |
| 8 to 15 | `ui_in[7:0]` | `uo_out[7:0]` (always driven) |
| 16 to 23 | IRQ flags 0 to 7 | ignored (reserved for extension controls) |
| 24 to 31 | 0 (reserved for extension status) | ignored |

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

Synthesis estimates, Yosys against the IHP SG13CMOS5L typical library
(`make synth`, `make gl`):

| Block | Cells | Area (um^2) |
| --- | --- | --- |
| State machine, each of 4 | 5,350 | 63,700 |
| FIFO pair, each of 4 | 1,660 | 26,400 |
| Instruction memory, registers, pin merge, bus read mux | 9,150 | 167,700 |
| **Whole chip, flattened, with the SPI interface** | **35,900** | **512,200** |

(The per-block rows were measured before the pad overrides were added; the
whole-chip row is current.) About 3,700 flip-flops. Most of the logic in a
state machine is shifters: the shift registers take any shift of 1 to 32 bits
in either direction in one cycle, and pin mapping is a rotation.

### What the real flow said (2026-12-01)

The 8x4 Tiny Tapeout block is 1724 x 711 um, 1.21 mm^2 of core. Three builds
with the Tiny Tapeout action (LibreLane, OpenROAD), none of them finished:

| Build | Result |
| --- | --- |
| Flow defaults (`SYNTH_STRATEGY` DELAY 4) | ABC inserted 37,000 buffers for fanout: 1.22 mm^2 of cells, 101% of the core. Global placement failed in the second build; in the first it scraped through and global routing ran for 40 minutes without converging |
| `SYNTH_STRATEGY` AREA 0 | 551,000 um^2 after synthesis, 630,000 um^2 (46,400 cells, 52% of the core) after the flow's own timing and fanout repair. Placed, clock tree built. **Global routing took 50 minutes and ended over capacity; detailed routing was stopped with 46,600 violations a third of the way through its first pass** |

The reason is in the routing report of the last build:

| Layer | Direction | Capacity after the flow's 30% margin | Demand | Use |
| --- | --- | --- | --- | --- |
| Metal2 | vertical | 212,400 | 191,700 | 90% |
| Metal3 | horizontal | 259,900 | 302,900 | **117%** |
| Metal4 | vertical | 208,700 | 105,200 | 50% |

This process gives a Tiny Tapeout design three signal layers, and only one of
them runs horizontally, in a block that is two and a half times wider than it
is tall. The design is not too big in cell area; it needs more horizontal
wire than Metal3 has. The estimate in the first version of this document
("42% should route") was wrong because it counted cells, not wires.

So the chip as described above does not fit this block yet. Something has to
give: fewer state machines, the 32-word memory, shared shifters (they are the
most wire-hungry logic), or a combination. `STATUS.md` records which
configurations have been tried and what they did.

No timing result exists yet: static timing needs a routed design. Before
wires, the longest path is 11.7 ns in the typical corner with area-oriented
mapping (it starts at a program counter and runs through the 64:1 instruction
fetch, decode, a shifter and the FIFO decision). Clock target: 50 MHz, not
yet demonstrated.

## 7. Planned extensions

Not built yet. Listed so the reserved pin numbers and register space make
sense. Each one will be added with its model, lockstep coverage and a protocol
program that needs it.

1. **Virtual output pins 16 to 31** as controls for the units below, so a
   side-set bit can, for example, mark exactly which bits enter a CRC.
2. **Pin lookup tables.** Two or four 4-input LUTs over any pins, readable as
   pins 24 and up: USB's SE0 (both lines low), differential decoding, trigger
   patterns.
3. **CRC unit.** 32-bit LFSR with programmable polynomial fed by the bits a
   machine shifts in or out; result readable as an IN/MOV source.
4. **Line coder.** NRZI and bit stuffing (USB, CAN) and Manchester, as a
   non-consuming OUT and a non-shifting IN, so stuffing does not disturb the
   program's bit loop.
5. **Timer and edge capture.** Timestamped pin transitions into an RX FIFO,
   with a trigger: the chip as a small logic analyser.
6. PIO features not yet implemented: OUT_STICKY, INLINE_OUT_EN.
