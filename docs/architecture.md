# Mimic architecture

**The chip runs a Pico's PIO programs and answers in time without a processor beside it.** Around the four
machines are the parts that make this possible: 4 KB of memory, two checksum units, a line coder, an Ethernet receiver
and a watchdog.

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
> designed for a system with processors and [DMA](pico-dma.md). DMA
> can move data between state machines and calculate selected checksums.
> Software can detect and restart a stuck program. Our chip has no such neighbour; its controller is at the far end
> of a slow serial link. So every feature we added answers one question:
> *what does the processor normally do for PIO, and how can the chip do
> without it?* The table in this section is that list.

The competition brief points at the PIO block of the Raspberry Pi Pico's
RP2040 chip and asks: what would you do differently? Two observations set the
direction of the whole project.

**First: PIO's instruction set is already right, so we kept it.** PIO has
nine instructions. Allow one tick each plus delays and stalls. Two small fields on every
instruction do most of the work of making protocols compact:

- *side-set* changes pins in the same tick as the instruction, whatever the
  instruction is;
- *delay* makes the instruction last a chosen number of extra ticks.

PIO transmitters already exist for USB, CAN and Ethernet. The competition
lists **low-speed USB and 10 Mbit Ethernet** as stretch goals. It suggests
CAN as another protocol to consider. A new instruction set would give up
that library and would have to earn trust from zero.

**Second: PIO was designed to sit next to a processor, and our chip has
none.** The RP2040 has two cores and a DMA controller on the same bus
fabric as PIO. A processor can set up several kinds of help.

- When it loads a program, it adjusts the jump addresses so that several
  programs can share one memory (this is called *relocation*).
- The DMA sniffer computes CRC-32 or CRC-16-CCITT on transferred data.
  PIO itself can handle line coding.
- Software can watch for a stuck program and restart it.
- DMA can feed and drain queues without a processor instruction per word.
  The rate depends on requests and bus contention.

A protocol emulator chip has none of that. Its host is at the far end of a
serial link, hundreds of clock cycles away. The chip handles the
decisions that cannot wait for that round trip. The host can still
prepare data, load programs and provide replies between transfers.

The 56 tested PIO programs run unchanged. The [instruction table](isa.md)
lists the supported encodings and exceptions.

| Options on the RP2040 | Mimic |
| --- | --- |
| Relocates jump targets when loading a program; only one program per block can sit at address 0 | Each machine has its own 32-word program memory. Programs are loaded as assembled, at address 0. Built. |
| Notices a machine is stuck (slave never released the clock, start bit never came) and resets it | Stall watchdog: after 2^N ticks stuck on a WAIT the machine jumps to a recovery address by itself. Built. |
| Reads X, Y, shift registers by injecting instructions; single-steps for debug | Registers are readable directly; any instruction can be injected. Built. |
| Wires TX to RX on the board to test | Internal loopback, including open-drain behaviour. Built. |
| Feeds FIFOs with DMA, up to one word per clock; writes bytes and half-words that the bus repeats across the 32-bit word | Streamed SPI transactions with 1, 2 or 4 bytes per FIFO word, repeated the same way; narrow reads from either end of the word. Built. |
| Inverts a pad's level or output enable in the GPIO override muxes (open-drain I2C, SPI clock polarity, inverted UART) | Per-pad invert of level, output enable and input. Built. |
| Bridges queues with DMA when pacing allows, or uses a buffer or software | FIFO links: a machine's TX FIFO can be fed by the RX FIFO of the machine before it, a word a clock, with no host in the path. Built. |
| Computes selected CRCs using DMA. PIO or software can handle stuffing and NRZI | Two CRC units controlled through pins 24 to 26, with results on 24, 25, 28 and 29. Shared line coder settings in `CODER_CTRL` (section 7). Built. |
| Combines pins in software (USB's "both lines low") | One dedicated pin number for that case (section 7). Built. General lookup tables on the pins were considered and postponed: USB turned out not to need them. |
| Captures traces with DMA into RAM | The [logic analyser](logic-analyser.md) fills linked queues. The store variant also captures samples before the trigger |

One rule kept all of this compatible: **every addition is reached through
a setting or a pin number, never through a new instruction.** Pin numbers 16
to 31 do not exist on the chip's package, so we use them for internal
signals (section 4). The assembler never needs to know.

## 2. Block diagram

> **In short.** A serial (SPI) interface on the left turns the host's
> messages into reads and writes of numbered registers. Behind it are four
> identical state machines, each with its own program memory and its own
> pair of queues (FIFOs). At the bottom, the machines share the pins: if two
> write the same pin at once, the higher-numbered machine wins. A shared
> 4 KB memory (the store) feeds the queues and holds more program.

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
                 |   |    input synchronisers, loopback, 2 pin matches     |  |
                 |   |                                                     |  |
                 |   |  2 CRC units | line coder | Manchester receiver     |  |
                 |   |  store: 2,048 words x 16, streams <-> FIFOs,        |  |
                 |   |         look-up, pages -> program memories          |  |
                 |   +-----------------------------------------------------+  |
                 +---------|---------------------|----------------|-----------+
                    GPIO0..7 (uio)        GPIO8..15 out (uo)   GPIO8..15 in (ui)
```

Reading the diagram from the top: the host's SPI signals enter `mimic_spi`,
which turns each transaction into one access on an internal *register bus*
(an address of 7 bits, a data word of 32 bits, at most one access per
clock). Everything else, `mimic_core`, hangs off that bus: the four program
memories, the four state machines with their FIFOs, the shared units
(section 7), the [store](registers.md#the-store), and a few registers
that belong to no machine in particular. At the bottom the machines' pin
writes are merged and go out to the pads, and the pads' values come back in
through synchronisers.

Where each part lives in the source:

| File | What it is |
| --- | --- |
| `src/mimic_sm.v` | One state machine |
| `src/mimic_fifo.v` | One pair of queues (TX and RX) |
| `src/mimic_core.v` | Everything behind the register bus |
| `src/mimic_store.v` | The store: its memory block, streams, look-up and page swaps |
| `src/mimic_crc.v` | One CRC unit (the chip has two) |
| `src/mimic_mrx.v` | The Manchester receiver for Ethernet |
| `src/mimic_cfg.v`, `src/mimic_seq.v` | The latches that hold programs and settings, and the controller that writes them |
| `src/mimic_spi.v` | The host interface |
| `src/tt_um_tor1121_mimic.v` | The top level: which signal is on which pin |

## 3. The state machine

> **In short.** Count one tick per instruction, plus its delay and one
> tick per unsuccessful attempt during a stall. A wait for an input
> that never arrives can last forever. This section covers what
> the four machines share (pins and eight flag bits, and who wins when two
> machines touch the same one), and five things we built that PIO does not
> have:
>
> - **FIFO links.** One machine's output queue can feed the next machine's
>   input queue directly. Example: a stage-lighting receiver hands each
>   level to an LED-strip driver with no host in between.
> - **A program memory per machine.** PIO shares 32 slots among four
>   machines; here each machine has 32. Our first attempt (one big shared
>   memory) could not be wired up on the chip, which is why it changed.
> - **Settings kept in latches.** Half the chip's storage is programs and
>   settings that are written once and then only read. A latch is a smaller
>   storage cell than a flip-flop, so we use latches for these, with a small
>   controller that makes writing them safe.
> - **A watchdog.** If a program has been waiting on a pin for too long, it
>   jumps to a recovery point instead of hanging forever.
> - **The store.** A shared memory of 4 KB, for data that does not fit in
>   the queues and programs that do not fit in 32 instructions.

### What a machine has

A machine executes one instruction per *tick*. A tick is a clock cycle on
which the machine's clock divider fires; the divider has a 16-bit whole part
and an 8-bit fraction, the same layout as on the RP2040, so a tick can be
any length from one clock up to 65,536 clocks. Each machine has:

- a 5-bit program counter, with a programmable *wrap*: when it reaches a
  chosen last instruction it continues at a chosen first one, which gives
  every program one free loop;
- two 32-bit registers, X and Y, for counting loops and holding values to
  compare against;
- a 32-bit input shift register (ISR) and output shift register (OSR), each
  with a counter of how many bits have been shifted, and the option to push
  or pull automatically when the count reaches a threshold;
- a 4-word TX FIFO and a 4-word RX FIFO, which can be joined into one
  8-word FIFO in either direction;
- a 5-bit counter for the delay field.

The instructions themselves are in [isa.md](isa.md).

### What happens in one tick

The hardware evaluates one instruction as combinational logic within one
clock cycle: fetch it from the program memory, decode it, read what it
needs (pins, registers, the front of a FIFO), shift, decide whether it has
to wait, and work out the machine's next state.

Most processors split this work across several clock cycles (a *pipeline*)
to run at a higher clock frequency. We deliberately do not. In a pipeline,
an instruction's effect appears some cycles after it starts, and a jump
costs extra cycles. Here an instruction that sets a pin sets it on that
tick. For a path with no stalls, delays or multi-phase operations,
the executed instruction count gives the tick count. A stall repeats
the attempt and a delay adds idle ticks.

Even with no delay, `irq ... wait` takes more than one tick. It raises
a flag and then waits for someone to clear it. It needs one bit of memory (called `phase`) to remember that it is
half-done.

(There used to be a second: an `in` that fills the ISR and must push it
automatically but finds the RX FIFO full. We had it shift first and owe
the push. A real RP2040 showed that the chip does not shift until there
is room, so that `in` is now simply run again on every tick; section 7,
"One rule corrected by a real chip".)

### What the machines share, and who wins

- **Pins.** Each pad has one output value and one direction, shared by all
  machines, as on the RP2040. If several machines write the same pin on the
  same clock, the highest-numbered machine wins. Within one machine,
  side-set wins over the instruction's own pin write.
- **IRQ flags.** Eight single-bit flags. If one machine sets a flag on the
  same clock that another clears it, the set wins, so an event is never
  lost.
- **Timing between machines.** Every machine decides what to do based on
  the state at the start of the clock. A flag raised on clock *t* is seen
  by the others on clock *t*+1. A pin written on clock *t* is on the pad on
  clock *t*+1.

### FIFO links

**The need.** Suppose you want to receive bytes on a serial port and send
them to an LED strip. On an RP2040 that is a few lines of C: read a word
from the UART machine's RX FIFO, write it to the LED machine's TX FIFO,
repeat. Mimic's host could do the same over SPI, but far too slowly, and it
should not have to be there at all.

**What we built.** A setting, `SMx_EXTCTRL.TXLINK`, connects machine x's TX
FIFO to the RX FIFO of the machine before it. The four machines form a
chain (machine 0 has no machine before it, so its bit does nothing). On any
clock on which the earlier RX FIFO holds a word and the later TX FIFO has
room, one word moves across.

Nothing else changes, and that is what makes it safe. The receiving program
pushes as it always did; the sending program pulls as it always did; each
one waits on a full or empty FIFO as it always did. So if the last machine
in a chain is slow, the wait travels back up the chain (this is called
*back-pressure*), and no word is lost or duplicated.

**A worked example.** The word moves unchanged, all 32 bits. Sometimes the
two programs disagree about where in the word the data sits: a receiver
that shifts right leaves its byte at the top of the word, and a transmitter
that shifts right wants it at the bottom. A program can fix that in one
instruction, or a machine in the middle can do something more useful.
`sw/examples/bridge.pio` contains `pack3`, seven instructions that collect
three bytes into one 24-bit word. With it, three linked machines running a
UART receiver, `pack3` and the official `ws2812.pio` are a serial-to-LED
converter that needs the host only to set it up
(`sw/tests/test_fifo_link.py`).

**A second example: a lighting desk drives an LED strip.** DMX512 is the
bus that stage lighting uses; a WS2812 strip is the LED strip everyone
uses. They have nothing in common: one is 250,000 bits per second with a
long low "break" before each frame, the other is 800,000 bits per second
with each bit a pulse of one of two widths. Two linked machines turn the
first into the second (`sw/examples/dmx_rx.pio`, 21 and 4 instructions):

```
  desk --DMX512--> [ machine 0: dmx_rx ] ==FIFO link==> [ machine 1: leds ] --WS2812--> strip
```

`dmx_rx` does the protocol work. It finds the break, checks that the
frame's first byte (the *start code*) says "levels follow" and skips the
frame if it says anything else, and pushes each level. `leds` sends every
byte it is given. The break between two frames of the desk becomes, without
anyone arranging it, the pause that tells the strip "that was all, show
it". Run it with `python3 sw/examples/dmx_leds_demo.py`; it also runs as a
whole-chip test on the Verilog and on the gate-level circuit, with a third
machine playing the desk (`dmx_to_led_strip` in `test/test.py`).

Its limit is worth knowing, because it shows what the chip has and has not
got. The bridge forwards byte by byte and stores nothing. A strip takes any
pause longer than 50 microseconds as "that was all". A desk sends its bytes
44 microseconds apart, which is fine, but the DMX512 standard also allows a
desk to pause between bytes, and a desk that did would make the strip
restart in mid-frame. Holding a whole frame back until it is complete needs
a few hundred bytes of memory. The [store](#the-store), added later, has them,
but this example does not use it.

**The host is not locked out.** It can still write to a linked TX FIFO (to
send a header before the stream, for example). On that clock the host goes
first and the link waits. It can also read a linked RX FIFO. The link waits
from the moment the SPI port copies a word until it removes it, so every word
goes to exactly one reader ([queue-proof.md](queue-proof.md)).

**Cost.** One multiplexer on each TX FIFO's input and 32 wires between
neighbours: 4,300 um^2 in synthesis, 1% of the chip.

**Why a chain and not a ring.** The first version closed the loop, so that
machine 0 took its words from machine 3. In logic that is one more
multiplexer. In layout it made the difference between a design that wires
up comfortably and one that barely does. We built it nine ways to find out
(three link styles at three placement densities, each all the way through
routing):

| Link | Density | Global-routing overflow | Track demand | Wire | Cells after routing | Hold slack |
| --- | --- | --- | --- | --- | --- | --- |
| none (the design before links) | 48 / 50 / 52 | 1,322 / 2,143 / 1,802 | 57 to 59% | 2.64 to 2.76 m | 522,700 to 525,900 um^2 | 89 to 109 ps |
| ring of four | 48 / 50 / 52 | 4,746 / 4,693 / 5,448 | 60 to 63% | 2.78 to 2.89 m | 530,400 to 533,300 um^2 | 131 to 175 ps |
| chain, 0 to 3 | 48 / 50 / 52 | 80 / 33 / 31 | 53 to 55% | 2.56 to 2.61 m | 533,400 to 535,700 um^2 | 82 to 172 ps |

How to read this table: *overflow* is the routing tool's count of places
where more wires want to pass than there is room for, so lower is better.
The ring is around 5,000; the chain is under 100.

All nine builds finished with no violations, so this is a difference in
margin, not pass against fail. But margin is what a later feature has to
live on, and the ring builds also needed 19 to 28 repair rounds in routing
where the chain needed 16 to 18. (The first row was built with a smaller
hold margin, which is why it has fewer cells and less hold slack; three
more ring builds with that margin had overflow 4,550 to 5,342.)

Notice that the chain routes *better than having no link at all*, with the
same cells. Our explanation, which we have not proven: the links tell the
placement tool which machines are neighbours. A chain can be laid out in a
row with short wires between each pair. A ring has to bring its two ends
back together across everything in between.

What a ring would add is a pipeline whose last stage feeds its first. No
protocol we have tried wants that, and a pipeline of four still works.

A caution about the measurement: overflow varies a lot between builds that
ought to be alike (a ring build with the CRC unit added came out at 1,719).
We treat a difference as real only when it is this large and repeats at all
three densities.

### Program memories

Each machine fetches its instructions from a 32-word memory of its own.

On the RP2040, all four machines share one 32-word memory. That has three
consequences, all of which go away here:

- **No relocation.** A program is assembled to start at address 0 and is
  loaded at address 0 of the machine that runs it. Nobody has to adjust its
  jump addresses.
- **Computed jumps work for everyone.** Some programs calculate a jump
  target (`mov pc, x`, or a jump table). Those only work when the program
  sits at address 0, so on a shared memory only one such program fits. Here
  every machine can run one.
- **A program can be 32 instructions long whatever the others are doing.**
  Real multi-machine protocols need this: our USB device uses four programs
  of 17, 26, 32 and 16 instructions, 91 in total, which is far more than 32.

Loading the same program into several machines is still one operation: a
load can be addressed to any set of machines at once.

This is not the design we started with. The first one had a single 64-word
memory with a movable 32-word window per machine. On paper it did the same
job. In practice it could not be wired: every bit of the memory had to
reach four large multiplexers spread across the chip (section 6). Four
small memories, each next to the one machine that reads it, hold twice as
much and wire up easily.

### Settings and programs are stored in latches

**The observation.** About half of the chip's storage never changes while a
program runs: the program memories (2,048 bits) and the configuration
registers (about 1,100 bits in today's chip). The host writes them once, before anything
starts.

**Why that matters.** The usual storage element is a flip-flop, which takes
a new value on every clock edge. To make a flip-flop *keep* its value, its
output is fed back to its input through a multiplexer. In this cell library
that costs:

| | Area |
| --- | --- |
| The flip-flop | 49 um^2 |
| The multiplexer that feeds its output back | 18 um^2 |
| A delay cell, needed in practice because that feedback path is so short it violates the hold requirement | 16 um^2 |
| **Total per stored bit** | **83 um^2** |
| A latch instead | 27 um^2 |

A *latch* is a simpler element: it passes its input through while an enable
signal is high and holds the value when the enable goes low. It needs no
feedback path. For 3,161 bits the saving is large, and the reduction in
wiring matters even more than the area.

**The risk, and how it is handled.** Latches have a bad reputation because
they are easy to get wrong: if the data changes while the latch is closing,
or the enable signal glitches, the stored value is unpredictable. So every
write to this storage goes through one small controller in `mimic_core`
(the *write sequencer*), which makes the timing trivially safe:

1. The word to write and its address are captured into ordinary flip-flops
   and held still for three clocks.
2. During the middle clock, one flip-flop output (`sw_go`) opens the
   addressed latch.
3. So the data is not moving while a latch is open or closing, and the
   enable rises once and falls once.

Nothing here depends on matched delays or on clock skew. The price is that
such a write lands one clock later than it would with flip-flops, and each
takes two clocks. The host cannot tell: a setting is a 32-bit word and an
instruction 16 bits, which take the SPI interface 64 clocks or more at its
fastest. (Words for a FIFO can come faster, down to eight clocks for a byte
on four lines. They do not go through these latches.)

**How we know it is right.** The reference model contains the same
sequencer, so the lockstep comparison checks it clock by clock, including a
run that uses the factory's simulation model of the real latch cell
(`make -C verif/lockstep STORAGE=latch`). The sequencer is also one of the
ten parts of the chip with formal proofs, and a separate script checks every latch
enable in the final gate-level circuit.

**A bug this caught, worth knowing about.** The latch is the library's own
latch-with-reset cell, placed by name in the Verilog. Our first attempt let
the synthesis tool infer latches from ordinary Verilog instead. The tool
built each one from a plain latch, with the reset mixed into both the data
and the enable. For a bit that should reset to 1, those two signals then
change at the same moment when reset is released, and which one wins is a
race. A gate-level simulation caught exactly that: the `EXECCTRL` register
read 0 after reset instead of `0x1F000`. With the reset on the cell's own
pin there is nothing to race. (Bits that reset to 1 are simply stored
inverted.)

Builds that do not use the factory's cell library, such as an FPGA build or
a plain Verilog simulation, use flip-flops driven by the same sequencer.
They behave identically at every clock edge.

### Stall watchdog

**The problem.** A program often waits for something: `wait 1 pin 0` means
"do nothing until pin 0 goes high". If the other device never responds, the
program waits forever. An I2C device that holds the clock line low, or a
UART byte that is cut off halfway, would hang a program until someone
noticed. On an RP2040 software can watch for this. Here the host may be too late.

**What we built.** Each machine has a watchdog with three settings: on or
off, a timeout of 2^N ticks, and a recovery address. When a `wait` (or an
`irq ... wait`) has been stuck for 2^N ticks in a row, the machine gives
up, jumps to the recovery address, and sets a flag that the host can read
or be interrupted by. That the wait can never last longer is proven
([verification.md](verification.md), layer 6).

Waiting on a FIFO does not count. Waiting for the host to supply data is
normal and may take arbitrarily long.

In the USB device this does real work. The receiving program waits for
the CRC unit to say "the checksum was right". For a damaged packet that
never happens, and the watchdog takes the program back to its "wait for the
next packet" instruction.

### The store

**The need.** A program has 32 instructions and a queue has 4 words. A full
Ethernet frame is 1,518 bytes. On a Pico, the processor's memory and DMA fill
that gap.

**What we built.** One memory block of the process's own library, 2,048 words of 16
bits, shared by the four machines. It can do three things for a machine, and
no instruction was added for any of them:

| Use | What happens | Example |
| --- | --- | --- |
| **Streams** | The chip feeds a machine's TX queue from the store, or empties its RX queue into it | A frame of 1,514 bytes goes out with one machine and no host write after the start. Without the store it takes four machines and 343 writes |
| **Pages** | A machine names a page by writing pins 27 to 31, and the chip loads those 32 instructions and starts them. That takes 100 clocks, about 2 µs | A program longer than 32 instructions |
| **Look-up** | A machine pushes an address and gets the word back four clocks after its `push`. It can also write a word at an address | The chip as the program memory of an old Intel 8048 processor |

The numbers come from [what each addition buys](what-each-addition-buys.md) and
[test_store.py](../sw/tests/test_store.py). [The register page](registers.md#the-store)
has every rule, and [store-study.md](store-study.md) tells how it was built.

**When the memory is busy.** It does one thing in a clock. The host goes first, then
page words, then data from a machine, then data to one.

**Cost.** The block is 140,183 µm², 11.6% of the core. The same number of bits in
latches would need about six times that area, almost three quarters of the core.

### Added at the end of December

These came with one large change around December 25. Each one is off after
reset, so older programs run as before.

| Addition | What it is for |
| --- | --- |
| [Second CRC unit](registers.md#two-crc-units) | Two protocols check their packets at the same time, for example CAN and Modbus |
| [Second half of the store](registers.md#two-halves) | 4 KB instead of 2 KB |
| [Second pad comparison](registers.md#a-combination-of-pads), pin 30 | Wait for two different pad patterns |
| [Pico timing](registers.md#pio_compat) | The chip keeps a Pico's timing in every case that we could score on a real one |
| [48 MHz Ethernet receiver](registers.md#line-coder) | Ethernet and full-speed USB on one clock |
| [Fair page order](registers.md#the-store) | Machines that ask for pages at once take turns |

## 4. Pins

> **In short.** A program sees 32 numbered "pins". Numbers 0 to 15 are the
> chip's real pads. Numbers 16 and up are not pads at all: they are signals
> inside the chip (the eight flag bits, the CRC unit's "the checksum was
> right" signal, and so on) presented as if they were pins. This is the
> trick that lets us add features without adding instructions: a program
> tests "pin 24" with the ordinary jump-if-pin-high instruction and is
> really asking the CRC unit a question. The section also covers three
> conveniences: inverting a pad (some standard programs need it), a
> synchroniser on ordinary pad inputs by default (to reduce the risk
> of sampling an unsettled signal), and loopback (outputs wired to inputs
> inside the chip, for testing without hardware).

A program sees 32 pin numbers:

| Pin numbers | Reading | Writing |
| --- | --- | --- |
| 0 to 7 | `uio_in[7:0]` | `uio_out[7:0]`, direction per pin |
| 8 to 15 | `ui_in[7:0]` | `uo_out[7:0]` (always driven) |
| 16 to 23 | IRQ flags 0 to 7 | ignored |
| 24, 25 | CRC unit: `CRC_OK`, `CRC_BIT` | CRC unit: `CRC_EN`, `CRC_SEND`, for a machine attached to it; otherwise ignored |
| 26 | "the pads match": every pad named in `PIN_MATCH` had its level, a clock ago (0 while none is named) | CRC unit: `CRC_SET`, likewise |
| 27 | Zero unless `PAIR_EN` is set. Then frame arriving with `MANCH`, otherwise pair driven | Page bit 0 with `EXTCTRL.PAGES` |
| 28, 29 | Second CRC unit: `CRC_OK`, `CRC_BIT` | Page bits 1 and 2 with `EXTCTRL.PAGES` |
| 30 | "The pads match" for the second comparison, `PIN_MATCH_B` | Page bit 3 with `EXTCTRL.PAGES` |
| 31 | 0 | Page bit 4 with `EXTCTRL.PAGES` |

With SET or side-set based at 27 these writes request a page swap.
Without paging they are ignored. See [the store](registers.md#the-store).
With `PIO_COMPAT` bit 3, pins 16 to 31 all read 0, as on a Pico.

Four of the real pads are needed for the host's SPI link: pins 8 to 10 as
inputs are the host's three SPI inputs (chip select, clock and data-in),
and pin 11 as an output is replaced by the SPI data-out. Pin 10 as an output can be replaced by an
interrupt signal to the host.

### Why internal signals are presented as pins

A PIO program can only ask questions about pins: `jmp pin` ("jump if this
pin is high") and `wait` ("wait until this pin has this value"). By giving
internal signals pin numbers, those same instructions can ask about things
inside the chip. Two examples:

- Pin 24 reads "the CRC came out right". A receiving program ends with
  `jmp pin good_packet`.
- Pins 16 to 23 read the eight IRQ flags. PIO's own way of testing a flag
  also clears it. Reading it as a pin tests it and leaves it alone, which
  PIO cannot do.
- Pin 26 reads "the pads match". `wait` and `jmp pin` look at one pin, so a
  PIO program cannot wait for "address lines 1011 and the strobe low": it
  can only wait for one line after another, and is then fooled by lines
  that were right in turn but never together. The register `PIN_MATCH`
  names the pads that count and a level for each; one comparator, shared
  by the four machines, compares them on every clock and pin 26 carries
  the result a clock later. The first two held-out rounds met protocols that
  needed this (a parallel bus with a handshake, a clocked memory with a
  chip select). It is one flip-flop late on purpose: taken straight, the
  comparison would lie in the chip's slowest path, from a pad through a
  machine to a pad.

### Pad inverts

Each pad has settings that flip a signal: its output level (`PAD_OUT_INV`),
its input level (`PAD_IN_INV`) and, for the bidirectional pads 0 to 7, its
direction (`PAD_OE_INV`). They exist because standard programs depend on them.

The official I2C program is the clearest case. An I2C line is *open-drain*:
a device either pulls the line low or lets go of it, and never drives it
high. The program expresses this by writing 1 to a pin's direction to let
go and 0 to pull low, and relies on the RP2040 inverting the direction
signal outside PIO. Without `PAD_OE_INV` that program would have to be
rewritten. The official SPI program gets its clock polarity the same way.

### Synchronisers

An outside signal can change at any moment, including the instant a
flip-flop is sampling it, which can leave the flip-flop briefly undecided.
Ordinary pad inputs default to two flip-flops in a row (a
*synchroniser*). This costs two clocks. The [host SPI clock](registers.md#spi-framing) has its own path.
For a signal that is already timed by the chip's own clock (the data line
of an SPI device we are clocking, for example) the delay is unnecessary and
harmful, so each pin has a bypass setting.

### Loopback

With `SYSCFG.LOOPBACK` set, every pad reads what the chip itself is driving
instead of the outside world. A bidirectional pad that no machine is
driving reads 1, like a line with a pull-up resistor. What comes back is the
machines' output after `PAD_OUT_INV`. The host's functions on shared pins
come later: while GPIO10 carries the interrupt, loopback still reads what
the machines write there.

A transmitter on one machine can then be tested against a receiver on
another with no hardware at all, and open-drain protocols like I2C behave
correctly. The first thing to run on the manufactured chip is a loopback
self-test: it tells us the logic works before any wiring is involved.

### The pin assignment

The [ETR demo board](https://tinytapeout.com/specs/pcb-etr/) routes all four host signals to the
RP2350's **SPI0** pins. The [board pinout](https://github.com/TinyTapeout/tt-demo-pcb/blob/bbf3dd1f771d5aed249b07ddf130b3ddc8261d60/README.md#rp2-pinout)
and [firmware map](https://github.com/TinyTapeout/tt-micropython-firmware/blob/f2e54ebe45083b6f8ddb3192c042a450c2b8809e/src/ttboard/pins/gpio_map_dbv3.py#L90-L122) agree.

| Mimic pin | Signal at Mimic | Controller pin | Hardware function |
| --- | --- | --- | --- |
| `ui_in[0]` | Chip select, active low | GPIO17 | SPI0 CS |
| `ui_in[1]` | Serial clock | GPIO18 | SPI0 SCK |
| `ui_in[2]` | MOSI in | GPIO19 | SPI0 TX |
| `uo_out[3]` | MISO out | GPIO36 | SPI0 RX |
| `ui_in[3]` | UART RX | GPIO20 | UART1 TX |
| `uo_out[4]` | UART TX | GPIO37 | UART1 RX |

[The host driver](../sw/board/tt_demo.py) uses `SoftSPI` on those pins
and drives select itself. The UART pair follows one of the
[recommended serial connections](https://tinytapeout.com/specs/pinouts/#uart-to-usb).
A program must assign the UART signals to those pins to use it.

## 5. Host interface

> **In short.** The host talks to the chip over SPI: one byte that says
> "read or write register number N", then the data. Two details matter in
> practice. Data words can be 1, 2 or 4 bytes, so sending a stream of bytes
> does not cost four bytes each. And a read only takes effect once the host
> clocks out the first bit of the word, so a read that is broken off before
> that loses nothing from a queue.

The link is SPI mode 0. The chip samples the SPI signals with its own
clock, so the SPI clock may run at up to one eighth of the chip clock.
A transaction that only writes may run at a sixth, because the limit
comes from the answer on MISO and a write needs none; at a quarter once
the port's spike filter (below) is switched off
([registers.md](registers.md), "SPI framing"). FIFO data can also travel
on four lines, four bits to an SPI clock, if the host is lent three input
pins for writing and three output pins for reading (`SYSCFG.HOSTNIB_W`,
`HOSTNIB_R`; the same section).

**A transaction** is one command byte followed by data for as long as chip
select stays low:

```
  command byte:   1 bit: write or read      7 bits: register address
  then:           data words, least significant byte first, all to that same register
```

So writing 100 words to a FIFO is one transaction, not 100. While the
command byte is being clocked in, the chip sends back a status byte that
says, for each machine, whether its TX FIFO has room and its RX FIFO has
data. Polling the chip therefore costs one byte.

**Word sizes.** Most registers are 4 bytes. Instructions are 2. The FIFOs
are 4, 1 or 2 bytes, set per machine, so that a stream of UART bytes costs
one SPI byte per byte and not four.

A narrow word written to a TX FIFO is repeated to fill all 32 bits (the
byte `0x41` becomes `0x41414141`). That looks odd but is exactly what the
RP2040's bus does with a byte write, and the official drivers rely on it:
the data is then in the right place whether the program shifts left (takes
bits from the top) or right (takes them from the bottom). A narrow read
takes the bottom of the RX word or, per machine, the top.

**A read can be abandoned up to its first bit.** Reading a FIFO removes a
word from it. The chip does that when the host clocks out the first bit of
the word, not when the transaction starts. So a command without data, or a
read that asks for more words than there are, loses nothing. After the first
bit the word is gone from the queue, also if the host stops there: with 5
and 6 waiting, one data bit and a raised chip select leave only the 6.

**Spikes on the wires.** The host's wires are the one part of the chip's
surroundings that nobody on this project chooses: a breadboard, a ribbon
cable, a demo board. Where two wires run side by side, a change of level
on one puts a short spike on the other. The port's two control wires
cannot afford that. A spike on the SPI clock counts as a clock edge, and
every later bit of the transaction lands one place off. A spike on chip
select ends the transaction and begins another. On the FPGA board both
happened: with the clock and chip-select wires next to each other, 20 of
50 program reads came back wrong.

The cure is the oldest one there is: do not believe one look. The level of
the clock (and of chip select) that the port works with changes only when
two samples in a row agree on the new level. A spike shorter than one
clock of the chip can be in one sample only, so it never gets through.
Example: the clock is low and the samples read 0, 0, 1, 0, 0. Without the
filter the port sees a rising edge and a falling edge. With it, it sees
nothing.

The same rule has a price at the other end. A real level is seen only if
two samples in a row show it. A level three samples long with a spike in
the middle reads 1, 0, 1 and is never seen, so on wires that put spikes on
the clock itself the host must give each level five clocks. The other
well-known filter, the majority of the last three samples, would see that
level. It was tried on paper and in a test over every short sequence, and
not taken: with two bad samples three apart it makes an edge that was
never there, and a clock edge too many is worse than a rule about speed
([registers.md](registers.md), "SPI framing", has the exact promises).

Waiting for a second sample costs one clock, and the read path had none
to give: at an eighth of the chip's clock the host takes the bit four
clocks after the clock falls, and the chip already needed three. So the
answer does not wait. The port puts the next bit on MISO as soon as it
sees the clock low once, and takes it back if the next sample says that
was a spike. A host reads MISO only when the clock rises, so the bit it
reads is always the settled one. Reads therefore keep their speed.
Writes pay: two samples of each level need three clocks to a level where
one sample needed two, a sixth of the clock where it was a quarter. A host
with clean wires gets the quarter back with one bit
(`SYSCFG.HOSTFILT_OFF`); the filter is on from reset, because a host with
poor wires could not rely on the write that would turn it on.

What it took: 7 flip-flops, one more bit of `SYSCFG` and the logic
between them. What says it
works: the proof of the port (every master that keeps the rules, with
spikes allowed on every wire, [verification.md](verification.md)) and a
whole-chip test with a spike after every change of level
(`spikes_on_the_host_port`), which fails with the filter switched off.

**Compatibility.** The register map is in [registers.md](registers.md).
Registers that exist on the RP2040 keep the RP2040's bit layout, and
`sw/mimic/host.py` uses the same function names as the official SDK, so
configuration code written for a Pico carries over almost line for line.

## 6. Size, speed and the physical build

> **In short.** This is the story of getting the design to fit on the
> silicon, and it did not go the way we expected.
>
> - **Area was never the problem; wires were.** The cells and the memory fill two
>   thirds of the block. But this manufacturing process gives us only *one* layer
>   of metal for horizontal wires, in a block that is two and a half times
>   wider than tall. Early versions fitted easily and could not be wired.
> - **What fixed it.** (1) Giving each machine its own small program
>   memory next to it, instead of one shared memory whose every bit had to
>   reach all four machines across the chip. (2) Storing programs and
>   settings in latches, which are a third the size of what a flip-flop
>   ends up costing. (3) Tuning how tightly the placement tool packs the
>   cells (the "density" setting), which turned out to matter a great deal
>   and unpredictably.
> - **Speed.** We built the chip for 48 MHz (20.833333 ns) because our
>   [full-speed USB implementation](../sw/tests/test_usb_full_speed.py)
>   uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target.
>   Its [FAQ](https://blog.janestreet.com/protocol-emulator-asic-competition/)
>   recommends choosing a clock that meets timing and suits the protocols.
>   The slowest signal path takes 19.854 ns in the worst case in
>   the current build (December 29); the build of December 11, before
>   the four changes of December 12, took 23.8 ns. The first build with the memory
>   block took 23.2 ns; without that block it took 22.2 ns, and 24.6 ns
>   in the build before, made
>   from the same sources by the previous version of the tools. Getting
>   from 36 to 40 MHz took one setting that the flow leaves off ("Where
>   the design stands", below).
> - **How decisions were made.** By building. A full build took about four
>   hours then (about seven with today's checks), so we ran many builds side by side with one setting changed in
>   each, and the tables here are their results. Where a table has fourteen
>   rows, that is fourteen builds.
>
> If you read only one part of the detail, read "What these say" under the
> first table.

### Where the design stands

**The 48 MHz design passed the complete Tiny Tapeout build.** The last
column shows the complete build of this source
(`gds` run 52417529541, commit `f891c23`). The first two columns show
earlier designs. The December 11 build included the [store](store-study.md),
four data lines and memory look-up. The December 13 build added a host
write that waits for the sequencer, the pin comparator, the SPI spike
filter and writes to the store at an address chosen by a program. The build
before this one, of December 17, had half the store and one CRC unit
([its report](../flow/reports/final-chip-50136308829.md)). The current build has been
[measured in the same way](../flow/reports/final-chip-52417529541.md).

| | December 11 (run 48813873266) | December 13 (run 49151044998) | Current design (December 29) |
| --- | --- | --- | --- |
| Cells after place and route | 633,000 um^2, 53% of the block; the memory block 79,700 um^2, 7% | 639,000 um^2, 53%; the memory block the same | 669,470 µm² of cells occupy 55.41% of the core (54.64% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| Clock period | 25 ns | 25 ns | 20.833333 ns |
| Setup slack: slow / typical / fast corner | 1.24 / 6.1 / 6.6 ns | 0.51 / 5.8 / 6.5 ns | 0.979368 / 5.366117 / 5.751022 ns |
| Slowest path: worst case, typical | 23.8 ns (42 MHz), 18.9 ns | 24.5 ns (40.8 MHz), 19.2 ns | 19.854 ns, 15.467 ns |
| Hold slack, fast corner | 250 ps | 90 ps | 225.199 ps |
| Wire | 3.01 m | 3.08 m | 3.246716 m |
| LVS, antenna, the router's rules, precheck | all pass | all pass | all pass |
| Slew / capacitance / fanout violations | — | — | 0 / 0 / 0 |
| Setup / hold / routing / antenna / LVS violations | — | — | 0 / 0 / 0 / 0 / 0 |
| Routed pin tests | — | — | 68 / 68 |
| Magic's design-rule check | 115,229 reports inside the memory | 115,231 inside | The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 229,417 boxes inside SRAM and none naming Metal4. [Separate outline checks](memory-waiver.md) |

The second build passes with less to spare. Trial builds of nearly the
same design have differed by more than that from one layout to the next
([the record](verification-log.md), December 12), so how much of the
drop the four changes cause has not been measured.

An earlier build on `main`, `gds` run 49392918203 of December 14,
reproduced the December 13 layout and figures. What changed
was the file from which the flow reads the memory block's outline: the
foundry's own, as it comes ([store-study.md](store-study.md), "The
foundry's outline throughout the build").

The rest of this section is the chip before the store, which is where
the experiments were made. Two complete builds of that Verilog are shown,
because the tools changed between them: on December 8 Tiny Tapeout's build action moved
from LibreLane 3.1.0.dev8 with Yosys 0.70 to LibreLane 3.1.0rc1 with
Yosys 0.71. The left column shows the result on December 8.

| | December 8 flow (`gds` run 48195595475, commit 9ae2a66) | The flow before (`gds` run 47966528228, commit b164134) |
| --- | --- | --- |
| Cells after place and route (the tools add buffers) | 554,900 um^2, 46% of the block | 556,500 um^2, 46% |
| Clock period used for the build | 25 ns (40 MHz) | 25 ns (40 MHz) |
| Slack at 25 ns: slow / typical / fast corner | 2.81 / 6.0 / 6.5 ns | 0.36 / 5.8 / 6.4 ns |
| Slowest path: worst case, typical | 22.2 ns (45 MHz), 19.0 ns | 24.6 ns (40 MHz), 19.2 ns |
| Hold slack, fast corner | 163 ps | 166 ps |
| Wire; overflow after global routing | 2.56 m; 0 | 2.60 m; 0 |
| DRC, LVS, antenna, precheck | all pass | all pass |
| Whole-chip tests on the manufactured circuit's netlist | 21 of 21, in the build itself | 21 of 21 (17 in the build itself; all 21, four of them written since, in a repeat on its netlist: `gl_retest` run 48022732705) |

Changing tools moved the worst case by 2.4 ns while the typical case
hardly moved. The left column suggested 45 MHz for that layout alone,
so the December 8 design kept its 40 MHz rating. The
[current design](codex-experiment.md) meets 48 MHz.

Two settings made 40 MHz possible then. The Ethernet receiver routed at
40% density and failed at 42%. We also turned on timing-driven placement.
Fourteen other settings were tried first and none met 25 ns;
[eth-rx-notes.md](eth-rx-notes.md), "Towards 40 MHz", has the table. The
design at a 40 ns clock before that (with the receiver, `gds` run
47836804872, commit 4079130): 566,400 um^2, slowest path in the slow
corner 32.5 ns including the flow's 8 ns of assumed delay outside the
chip, 145 ps of hold slack.

Before the receiver, the build with the coder setting for CAN used a
40 ns clock period (`gds` run 47703655657, commit 89159bf).

| | |
| --- | --- |
| Cells after place and route (the tools add buffers) | 562,900 um^2, 47% of the block |
| Slowest path: slow / typical / fast corner | 27.4 / 20.1 / 15.8 ns |
| Hold slack, fast corner | 125 ps |
| DRC, LVS, antenna, precheck | all pass |
| Whole-chip tests on the manufactured circuit's netlist | 15 of 15 |

(That build was made on the branch the setting was developed on; the
sources of the chip are the same as on `main`. The build before it,
without the setting: commit aee6edc, 565,500 um^2, 27.3 ns, 166 ps of hold
slack.)

The rest of this section is how it got there. It is organised as five
lessons, in the order we learned them.

### Words used in this section

All of these are in the [glossary](glossary.md); the ones that carry the
argument here:

| Word | Meaning here |
| --- | --- |
| **Density** | A setting of the placement tool: how tightly, in percent, it packs the cells. We change it often |
| **Overflow** | The routing tool's count of places where more wires want to pass than fit. Zero is ideal; a few thousand can still be routed, with effort |
| **Slack** | By how much a timing requirement is met. In the five lessons we quote it against the 40 ns clock those builds had: a slack of 13.3 ns means the slowest path takes 26.7 ns. (Today's build has a 20.833333 ns clock, above) |
| **Corner** | Slow (hot, low voltage), typical, or fast (cold, high voltage). Setup is tightest in the slow corner, hold in the fast one |
| **Hold margin** | How much extra hold slack we ask the tool to create by inserting delay cells. More margin is safer and costs area |
| **Slew** | How long a signal takes to switch. The cell library is only characterised up to 2.51 ns; slower than that is a warning |
| **Repair margin** | How early the tool starts strengthening weak signals. Explained in lesson 2 |
| **Sign-off build** | The full official build with every check, now about seven hours |
| **Experiment build** | The same flow run on the side with one setting changed, to compare. Many run at once |

### The block, and why wires were the limit

The 8 by 4 tiles measure about 1,724 by 711 µm. The [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469)
gives 1,225,260 µm² for the full die (1.22526 mm²) and 1,208,170 µm²
for the core inside its border. Divide the final standard cell area by
the core area for utilization. A placement density target tells the
placer how tightly to pack cells in available rows. Memory and reserved
space reduce those rows, and routing can add buffers. The target and
the measured area fraction answer different questions.

A chip's wires run in stacked layers of metal, and by convention each layer
runs in one direction only. Our layout uses three layers for signals.
Metal2 and Metal4 run vertically. **Metal3 is the only
horizontal layer**, and the block is two and a half times wider than it is
tall. One row of cells is only nine Metal3 tracks high.

Everything below follows from that. The design was never too big in cell
area. It needed more horizontal wire than exists.

For orientation, this is where the logic was at the first sign-off (four
machines, before FIFO links, the CRC unit and the USB units), from
synthesis:

| Block | Cells | Area (um^2) |
| --- | --- | --- |
| State machine, each of 4 | 3,800 | 52,500 |
| FIFO pair, each of 4 | 990 | 23,700 |
| Program memories (4 x 32 words), configuration, sequencer, pin merge, bus read mux | 6,800 | 129,000 |
| **Whole chip, flattened, with the SPI interface** | **26,400** | **415,500** |

Most of a state machine is its 32-bit datapath: the shift registers can
shift by any amount from 1 to 32 bits in either direction in one tick, and
mapping a program's "pin 0" onto a real pin is a 32-bit rotation.

### Lesson 1: getting it to fit at all

Every row below is one complete build with the Tiny Tapeout flow on
GitHub's servers. The later ones ran through our experiment workflow
(`.github/workflows/explore.yaml`), which builds several configurations
side by side.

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

What the fourteen builds taught us:

**1. The density setting was our first mistake (rows 3 to 6).** We assumed
`PL_TARGET_DENSITY_PCT` was a ceiling the design would stay under. It is
not: the placement tool packs the cells *to* that density and leaves the
rest of the block empty. At the default of 60, a design that needs a
quarter of the block is squeezed into a corner and wired as if the block
were full. A two-machine design failed at 60 and was nearly free of
overflow at 35.

**2. The tools add a fifth more cells after placement.** Once the cells are
placed, the flow adds buffers for signals with many destinations (about
5,600 cells), the clock distribution network, and delay cells to fix hold
(2,000 to 2,500). These are dropped into the already-chosen region, which
is not spread out again. So the density the routing tool faces is about a
fifth higher than the one we asked for.

Lower density is not always better, and the result is noisy. Rows 10 to 13
are the same design at densities 50, 45, 55 and 60, with overflow 4,700,
5,900, 1,377 and 4,200. Below what the design needs, the placement tool
starts spreading cells to relieve congestion and the wires get longer.

**3. Storage that the host writes belongs in latches (rows 7 and 8).** This
is the measurement behind section 3: a flip-flop that holds its value costs
83 um^2 per bit once its feedback multiplexer and hold buffer are counted,
a latch 27. The same design with its program memories in flip-flops came
out 122,000 um^2 larger.

**4. The shape of a memory mattered more than its size (rows 2 and 7).** A
single 64-word memory read by four machines sends every one of its 1,024
bits to four large multiplexers spread over the block. Four 32-word
memories, each next to its only reader, hold twice as much and use less
wire.

**5. Making the report look better is not the same as making routing
easier.** The routing tool has a safety margin setting (`GRT_ADJUSTMENT`).
Reducing it from 0.3 to 0.2 made the overflow report read zero, and the
real routing step then started with *more* violations to fix (57,500
against 48,900). We left it at the default.

**Where the remaining congestion is.** We ran the routing tool locally on
the placed design (`flow/local/`, six minutes per run) to look. About 1,100
wires cross any vertical line drawn through the design, and there are
roughly 1,180 Metal3 tracks available. Two thirds of those wires are the
internal wiring of whichever state machine the line passes through, not
buses between machines. A 32-bit datapath is wide in exactly the direction
this process is short of. (The local tool is an older version without the
power grid and does not reproduce the official numbers. It is for finding
out *where* and *why*, not for predicting whether a build passes.)

### Lesson 2: a warning we could have ignored was hiding a quarter of the speed

**Starting point.** Timing after routing for the first designs that fitted,
against the 40 ns clock:

| Corner | Four machines (row 12) | Three machines (row 14) |
| --- | --- | --- |
| slow, 1.08 V, 125 C | 30.6 ns (32 MHz) | 27.8 ns (36 MHz) |
| typical, 1.20 V, 25 C | 20.9 ns (47 MHz) | 17.4 ns (57 MHz) |
| fast, 1.32 V, -40 C | 16.4 ns | 13.8 ns |

The slow-corner figure moved with placement: 30.6 to 34.2 ns across the
four-machine builds.

**A hold failure, 23 ps wide.** The first attempt at a sign-off build
routed, passed the design rule check (70 minutes by itself) and LVS, and
then stopped: one path between two flip-flops missed its hold requirement
by 23 ps in the fast corner.

The cause was ours. To save area we had lowered the hold margin from the
template's 0.1 ns to 0.03 ns. That saved 7,000 um^2 of delay cells and left
no room for what routing does to a short path. With the margin back at 0.1,
five builds went through the whole flow and all five passed everything:

| Build | Cells after hold fixing | Slow-corner path | Hold slack, fast corner | Antenna nets left |
| --- | --- | --- | --- | --- |
| density 50, six antenna rounds (`main`, the `gds` workflow) | 527,800 | passes at 40 ns | positive | 0 |
| density 50, three antenna rounds | 527,800 | 33.3 ns | 87 ps | 1 |
| density 55 | 527,400 | 32.8 ns | 62 ps | 0 |
| density 50, hold margin 0.15 | 537,800 | 32.2 ns | 170 ps | 0 |
| density 50, timing repair after global routing | 527,800 | 34.2 ns | 72 ps | 0 |

A full build takes a little over four hours, 70 minutes of it the design
rule check.

**The warnings.** Every one of those passing builds also printed 550 to 760
*slew* warnings and 80 to 120 *capacitance* warnings. Nothing failed, and
it would have been easy to move on. We asked what they meant instead.

Slew is how long a signal takes to switch between low and high. The cell
library's delay tables only go up to a slew of 2.51 ns. In the first
signed-off build, 606 pins were slower than that, the worst at 6.3 ns. The
cause in almost every case: a small, weak gate in a datapath driving a wire
that turned out to be long once it was routed. The cure is a buffer (a cell
that re-drives the signal), and the flow has a step that adds buffers. But
that step runs *before* routing, on estimated wire lengths, and its
estimates were too optimistic.

Why it matters even though timing passed: beyond 2.51 ns the tools
extrapolate the delays instead of looking them up, so those paths are known
less accurately than the rest. And a slow edge is a slow path.

**The handle.** The buffering step has a margin. At its default of 20% it
fixes anything it estimates to be above 80% of the limit. Since the
estimate is what is wrong, raising the margin makes it act sooner. We built
fourteen variants, identical except for this setting (and density, where
shown):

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

All fourteen routed cleanly with no timing violation. What the table shows:

- **It works, and steeply.** A margin of 50% removes three warnings in
  five; 70%, nine in ten; 80%, all but a dozen; 90%, all but two.
- **It buys speed.** With the long wires buffered, the slowest path is
  about 5 ns shorter at 70% and 8 ns or more at 90%.
- **It is cheap up to a point.** 3% more cells at 70%, 7% at 80%. Then it
  gets expensive: a quarter more cells at 90%, with nothing more gained
  than at 80%.
- **Doing the repair a second time later in the flow** (builds I2, I6)
  changed nothing worth the extra time.

**Choosing the setting.** We first adopted 70%, because three builds at
three densities agreed on it, and that version passed a full sign-off
(commit 2dcf754). Then build I4 finished: at 80% it had five warnings and
was the fastest build so far, for 21,000 um^2 more. One build is not enough
to change a setting, so we ran 80% at three more densities, with 75% and
85% on either side. All four 80% builds were clean, with 3 to 12 warnings
and 23 to 26 ns in the slow corner. `src/config.json` has used 80% since.

The three sign-off builds side by side. The logic is the same in all
three; only the setting changed:

| | Flow default (first sign-off) | 70% | 80% (the setting used since) |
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

**So a tool setting, found by asking why a warning was printed, was worth a
quarter of the cycle time** (32 to 34 ns down to 24.3 ns).

Two more facts from this stage:

- The slowest path at this point started at a program counter and ran
  through the instruction fetch, the decoder, the source multiplexer, the
  shifter and the FIFO decision. That is one instruction, end to end, as
  section 3 describes.
- Changing the build's clock period from 20 ns to 40 ns left the area
  unchanged. The buffers the flow adds are for hold, not for speed.

### Lesson 3: finding where the area is, and taking some back

With a signed-off design, the next question was what a new feature would
have to displace. The script `flow/ablate.py` answers it directly: it
synthesizes the chip with one thing removed at a time and prints the
difference. (These variants change what the chip does, so they are
measurements, not proposals. Differences under about 2,000 um^2 are within
the noise of synthesis.)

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

A quarter of the area is flip-flops and a sixth is the program memories'
latches; both are as small as this library makes them. The rest is spread
thin. No single part of a state machine is worth more than a few percent,
which is what you would expect of nine instructions that all share one
datapath.

**Three rewrites that change nothing the chip does**, and were adopted:

- **The FIFO pair as two banks (saved 15,200 um^2).** The eight words had
  been one memory that both sides could write and read anywhere, because a
  joined FIFO may use all eight. But in every mode, each half of four words
  has exactly one writer. So the choice "is this the TX side or the RX
  side?" can be made once per half instead of once per stored bit. The
  formal proof of the FIFO pair was extended to cover the change and
  passes.
- **Masks that were applied twice (5,800 um^2).** Data headed for the pins
  was trimmed to the pin count, rotated into position, and then masked
  again with a mask that already removed everything the first trim removed.
- **One decrementer shared by X and Y (2,800 um^2).** A jump looks at X or
  at Y, never both.

Two candidates were measured and *not* adopted: a cheaper watchdog (saves
5,400 um^2 but would no longer count the machine's own ticks exactly), and
a different way of reading the program memory (saves only 1,100).

In synthesis the three rewrites took the chip from 439,000 to 415,100
um^2, 5.4%. After place and route they are worth more, because every cell
removed takes its wires and buffers with it:

| | Before | After |
| --- | --- | --- |
| Cells after routing | 558,600 to 563,800 um^2 | 522,700 to 525,900 um^2 |
| Routed wire | 2.9 to 3.2 m | 2.6 to 2.8 m |
| Global-routing overflow | 2,563 to 6,193 | 1,322 to 2,143 |
| Slow-corner path | 23.2 to 25.6 ns | 23.5 to 24.6 ns |
| Pins over the slew limit | 3 to 12 | 12 to 16 |
| Hold slack, fast corner | 99 to 105 ps | 89 to 109 ps |

The row that matters is overflow. It is routing room, not cell area, that
a new feature needs.

**A side effect: less hold slack.** The full build of the smaller design
passed everything, but its hold slack in the fast corner was 35 ps, where
the previous sign-off had 90 ps and three experiment builds of the same
design had 89 to 109 ps. Nothing was violated. But the variation between
builds that ought to be alike was larger than the margin left, which is
not comfortable for a failure that cannot be fixed after manufacture. We
tried larger hold margins one at a time:

| Hold margin after placement / after global routing | Hold slack, fast corner | Cells |
| --- | --- | --- |
| 0.10 / 0.05 (as signed off) | 89 ps | 522,700 um^2 |
| 0.10 / 0.10 | no change | no change |
| 0.15 / 0.10 | 169 ps | + 6,700 um^2 |
| 0.20 / 0.15 | 203 to 212 ps | + 29,000 um^2 |

0.15 / 0.10 costs 6,700 um^2 and is what `src/config.json` uses now. Seven later
experiment builds with it had 82 to 175 ps.

### Lesson 4: one bad shape, and what an experiment can and cannot tell you

The rewrites, the FIFO links and the CRC unit went to `main` together. The
first full build of that version (commit 9b677ef, density 50) passed
routing, the antenna check, LVS and timing in every corner. Then the design
rule check found **one** piece of Metal2 smaller than the minimum area
allowed.

The routing tool had reported no violations. The shape is a scrap of metal
under a connection between layers that the tool did not enlarge. Nothing in
our design causes it and nothing in our design can fix it. The flow is
exactly repeatable, so the same commit would fail the same way every time.

The practical fix is to make the tools produce a different layout. We
changed the density from 50 to 48, and that build (commit b485c77) passed
everything:

| | dab4e59 (sign-off of Dec 4) | b485c77 (sign-off of Dec 5) |
| --- | --- | --- |
| Design | four machines | plus FIFO links and CRC unit |
| Cells after routing | 566,500 um^2 (47%) | 545,900 um^2 (45%) |
| Wire | 3.37 m | 2.90 m |
| Global-routing demand, overflow | 69% of the tracks, 4,102 | 58%, 10 |
| Slow corner / typical / fast path | 24.3 / 17.2 / 14.1 ns | 23.4 / 17.0 / 13.9 ns |
| Hold slack, fast corner | 90 ps | 153 ps |
| Slew / capacitance warnings | 2 / 1 | 4 / 0 |

So the chip had two more features than the day before and was smaller,
faster and far easier to route.

**The lesson about method.** Our experiment builds had been stopping after
the timing analysis, one hour short of the one check that failed. They now
run through the design rule check as well.

**And a mistake in our own tooling.** When we tried to reproduce that
failure in an experiment build, it would not fail. The reason: the
experiment workflow installed a fixed version of the flow software
(LibreLane 3.1.0.dev4), and the official build had since moved to a newer
one (dev8). Each version repeats itself exactly, but they do not produce
the same layout as each other:

| Merged design (9b677ef / b485c77) | Experiment workflow (dev4) | Sign-off build (dev8) |
| --- | --- | --- |
| Routing tracks counted by the global router | 681,091 | 683,729 |
| Density 48: cells, overflow | 543,700 um^2, 705 | 545,900 um^2, 10 |
| Density 48: slow-corner slack, hold slack (fast corner) | 15.7 ns, 168 ps | 16.6 ns, 153 ps |
| Density 50: cells, overflow | 538,800 um^2, 799 | 548,200 um^2, 77 |
| Density 50: slow-corner slack, hold slack (fast corner) | 15.8 ns, 166 ps | 15.4 ns, 85 ps |
| Density 50: Magic DRC | clean | 1 error |
| Densities 51, 52: Magic DRC | clean, clean | not built |

What this means for everything above:

- **Comparisons still hold.** Ring against chain, the repair margins, the
  hold margins, the densities: each was measured within one version of the
  flow, and the two versions agree on the size of things (cell area within
  2%, slowest path within 1 ns).
- **Exact outcomes do not carry over.** One leftover shape, the overflow
  count, and hold slack (which differs by 15 ps at one density and 81 ps at
  the other) depend on the exact layout. A clean experiment build made a
  clean sign-off likely, not certain.

The workflow now reads the version from the official build action every
time it runs. The first run after the fix rebuilt both commits: b485c77
matched its sign-off build in every figure, and 9b677ef failed with the
same single error. An experiment build is now the build the sign-off will
do.

### Lesson 5: the same design at three densities, and two cautions

The USB units (section 7) were added next. Their sign-off build is commit
ae78e72, and alongside it we built the same design at two other densities:

| USB units, sign-off flow | Density 48 (signed off) | 50 | 52 |
| --- | --- | --- | --- |
| Outcome | clean | detailed routing stops with an error | clean |
| Cells, um^2 | 557,900 (46%) | | 559,000 |
| Wire | 3.02 m | | 3.09 m |
| Global-routing overflow | 822 | 1,306 | 515 |
| Slack at 40 ns: slow / typical / fast | 13.3 / 20.4 / 24.5 ns | | 13.2 / 20.2 / 24.3 ns |
| Hold slack, fast corner | 57 ps | | 159 ps |
| Slew / capacitance warnings | 9 / 1 | | 6 / 3 |

Two things to take from this:

- **Density 50 no longer builds at all.** Every sign-off before this one
  used 50. With the USB units, the routing tool stops immediately with an
  internal error at that density. It is a failure of the tool, not a rule
  our design breaks, but it shows how sensitive the result is to this one
  setting.
- **Hold slack is the smallest any sign-off of this chip has had.** 57 ps,
  where the version before had 153 ps. To keep this in proportion: the
  flow's hold check already assumes 0.25 ns of clock uncertainty, and 57 ps
  is what is left after that. It passes in every corner. But density 52
  gives 159 ps for the same area and speed, so the next change to `src/`
  should be built at 52 as well as 48 before a density is chosen.

**That is what was done for the next change.** The status flag of section 7
(`EXTCTRL.STATIRQ`, a few gates per machine) was built at three densities
before it went to `main`, now that an experiment build is the build the
sign-off will do:

| With the status flag | Density 48 | 52 | 54 (chosen) |
| --- | --- | --- | --- |
| Outcome | clean | clean | clean |
| Cells, um^2 | 562,700 | 561,600 | 559,400 |
| Wire | 3.11 m | 3.04 m | 2.93 m |
| Global-routing overflow | 74 | 15 | 2 |
| Slack at 40 ns, slow corner | 13.7 ns | 13.3 ns | 14.4 ns |
| Hold slack, fast corner | 144 ps | 154 ps | 167 ps |
| Slew / capacitance warnings | 0 / 0 | 5 / 0 | 2 / 1 |

Density 54 is best on every row but the warnings, so `src/config.json`
used it for that version, and the sign-off build at 54 (commit 325aa3c)
passed every job with exactly the figures of that column.

The change after that one, the Manchester setting for Ethernet (section
7), turned this around: with it the design routes well only at densities
42 and 44, and stops in the router at 46, 52 and 54. The table and what it
means are in section 7 under "Ethernet, sending".

Notice also what the first column of the table above says about the 57 ps:
the same density, with a change of a few gates, now gives 144 ps. Hold
slack moves this much between layouts that ought to be alike, which is why
the margin has to be judged over several builds and not from one.

Every change since (the setting for CAN, the Ethernet receiver, the 40 MHz
clock, the rule corrected by a real RP2040) went through the same routine:
trial builds at several densities, then a complete build, then the merge.
Their figures are at the top of this section, under "Where the design
stands", and in the record below.

### Record: the builds referred to above

For anyone who wants to check a figure. A `gds` run is a full sign-off
build on GitHub (`gh run view <run> -R Tor1121/mimic`); the figures of a
finished run can be printed with `gh workflow run explore.yaml --ref
exp/report -f run_id=<run> -f cases='[{"name":"none"}]'`.

| What | Commit | Run |
| --- | --- | --- |
| Sign-off with the flow's default repair margin (rows of the five-build table) | 3ee4b14 | |
| Sign-off at 70% repair margin | 2dcf754 | 47095477189 |
| Sign-off at 80% repair margin (the "Dec 4" column) | 0eb1b37, again at dab4e59 with every figure identical | 47187083364, 47248053275 |
| Full build after the three rewrites (hold slack 35 ps) | | 47393454475 |
| The build that failed on one Metal2 shape (rule M2.d, minimum area 0.144 um^2, at 1598.8, 85.2 um) | 9b677ef, density 50 | 47473309756 |
| Sign-off with FIFO links and CRC unit (the "Dec 5" column) | b485c77, density 48 | 47496124798 |
| First experiment run with the sign-off's flow version | | 47522634291 |
| Sign-off with the USB units | ae78e72, density 48 | 47524402088 |
| The status flag at three densities (experiment) | 73df408 | 47575443858 |
| Sign-off with the status flag | 325aa3c, density 54 | 47596298458 |
| Ethernet sending at eight densities (experiment) | 7ab89af | 47619906067, 47622800547, 47621353293 |
| Sign-off with Ethernet sending | aee6edc, density 42 | 47645219092 |
| The CAN setting at four densities (experiment) | branch `can` | 47667305184, 47669276994 |
| Complete build with the CAN setting, before the merge | branch `can`, d9a9f7c, density 42 | 47680974386 |
| Sign-off with the CAN setting | 89159bf, density 42 | 47703655657 |
| Ethernet receiving: complete build on the branch | `eth-rx`, 93b9b43, density 40 | 47745599249 |
| Sign-off with Ethernet receiving, 40 ns clock | 4079130, density 40 | 47836804872 |
| Eighteen settings towards 40 MHz (experiment) | 93b9b43 | 47753824977, 47774421836, 47782982684, 47783130962 |
| Sign-off at 40 MHz, timing-driven placement | 8245324, density 40 | 47836899335 |
| Sign-off with the IN rule measured on an RP2040 (25 ns clock) | b164134, density 40 | 47966528228 |
| The same build repeated on `main` after the merge, every figure identical | 9d15b2b | 47996717517 |
| Nine builds at a 21 ns clock, towards 48 MHz (experiment; the best reaches 45 MHz) | the signed-off sources (8245324) and branch `speed48`, 218a1c7 | 47901617262, 47902486232 |
| The current flow (LibreLane 3.1.0rc1, Yosys 0.71): complete builds, all the same layout | 46a6a66, 1017cc0, e0485d5, 9ae2a66, density 40 | 48134690981, 48141617025, 48192289751, 48195595475 (figures: report runs 48191899317 and 48223100027) |
| Eight builds with the current flow at clocks of 20.8 to 25 ns (experiment; none reaches 48 MHz) | `main` (9ae2a66) and branch `speed48`, 218a1c7 | 48196049598, 48206665056 |

In the three-column table of lesson 2, the default column's slew and area
figures come from experiment build H1 and its timing from the five-build
table; the other two columns are each one sign-off run's own figures. Path
lengths are 40 ns minus the reported slack.

## 7. Extensions for USB, Ethernet and CAN

> **In short.** Low-speed USB was the stretch goal that showed what was still
> missing. How much the Pico processor does depends on the USB
> implementation. Mimic has four features that help it answer locally.
>
> - **A CRC unit** (since December 25 there are two). USB packets end in a checksum (a CRC). The unit
>   computes it on the bits as a program shifts them, and the program asks
>   "was it right?" by testing a pin.
> - **A line coder.** USB sends a 0 as a change of level and a 1 as no
>   change, and inserts an extra 0 after six 1s. The coder does both as
>   bits pass through.
> - **A clock divider that follows the line.** The USB host's clock and ours
>   are never exactly equal, so the receiver re-aligns itself at every edge
>   it sees.
> - **A flag that can veto "ready".** One machine can make another
>   machine's "is my data ready?" test say no. USB needs it so that a new
>   request cancels the answer to an old one.
>
> With these, four programs (91 instructions in the source, one program per machine)
> make the chip a low-speed USB device. The driver changes the token
> loop and adds five receiver instructions, loading 96 in all.
> It answers a computer's requests
> with correct timing while the host library only supplies the data, and
> a modelled computer can enumerate it (reset it, read what it is, give it
> an address). On the FPGA board a Windows laptop has done the same, and a
> program on it reads the board's switches and sets its lights through
> the device (December 8).
> ([demo.md](demo.md), section 2, runs it and shows the wires.)
>
> The same building blocks, in a different combination, send **10 Mbit
> Ethernet** frames: the FIFO links hold the frame, the line coder (with a
> Manchester setting added) codes it, and the CRC unit appends the checksum.
> Receiving needed one small fixed block more: [eth-rx-notes.md](eth-rx-notes.md).
>
> And in a third combination they make a **CAN** node on three machines:
> it sends, receives, acknowledges in the right bit, and gives way when
> another node wins the bus.

### Why USB, and what makes it hard without a processor

USB is a good test of a protocol emulator because it is strict about
*time*. When a computer sends a packet to a device, the device must start
its answer between 2 and 6.5 bit times later. At low speed (1.5 million
bits per second) that is no later than about 4 microseconds after the
packet ends. In [the demonstration](../sw/examples/demos.py#L128-L217)
the host runs only after each 640 clocks, about 40 bit times. Polling
that slowly cannot guarantee the deadline. The machines decide and send
the answer themselves.

The [Pico-PIO-USB implementation](https://github.com/sekigon-gonnoc/Pico-PIO-USB/tree/c55e698a5c2ebd8265668bf8ea9561a087ae9935)
is one example. Its split of work is a design choice.

- **Receiving.** Its PIO programs find the bits and undo the line coding,
  using 32 instructions on two machines. Everything after that is left to
  the processor: checking the checksum, recognising the packet type and the
  address, and deciding what to answer.
- **Transmitting.** The processor prepares the whole packet in advance in
  C, including the line coding and the checksum, and writes it to the FIFO
  as two bits per signal level. Our host could do that too for packets it
  can foresee, but at two bits per level a FIFO holds a packet of about
  eleven bytes at most.

So the chip needs to do two things a prepared FIFO cannot: **tell the
program, in time, whether the packet it just received was good**, and **let
the FIFO hold plain data** (twice as much per word, and no checksum to
compute anywhere).

We started with low-speed USB. Full speed is eight times faster.
The current design gives the [full-speed device](../sw/tests/test_usb_full_speed.py)
four clocks per bit at 48 MHz. That result covers the digital logic.
The electrical behaviour of the pads remains untested.

The budget shaped everything that follows: four machines of 32
instructions each, for finding the bits, the line coding, the checksum,
the packet types, the address, and the answers. For each piece the question
was "can a program do this in a few instructions?". Where it could not, we
added a small general-purpose unit.

### The CRC unit

Source: `src/mimic_crc.v`. The programmer's reference is in
[registers.md](registers.md).

**What a CRC is.** A checksum computed one bit at a time with a shift
register. For each data bit: compare it with the top bit of the register;
shift the register left; and if the comparison said "different", XOR a
fixed pattern (the *polynomial*) into it. The sender transmits what is left
in the register after the last data bit. The receiver runs the same
procedure over the data *and* the transmitted checksum, and if nothing was
corrupted its register ends at a known constant (the *residue*).

In Verilog terms: `fb = reg[31] ^ bit; reg = (reg << 1) ^ (fb ? POLY : 0)`.

**Shared units, one bit at a time.** The chip has two. This section
describes one, and [registers.md](registers.md#two-crc-units) says how a
machine is given the other. A program that puts a CRC on a
wire already handles one bit per instruction, so the unit takes one bit per
instruction.

**Any width, either bit order, with no extra settings.** The register is 32
bits. A shorter CRC (USB uses 5 and 16 bits) lives in the top bits, with
its polynomial written left-aligned; the lower bits stay zero by
themselves. Bits enter the unit in the order they are on the wire, and that
turns out to make the two families of CRC found in the wild ("reflected"
ones like USB's, and the others like CAN's) the same hardware.

**Two sets of parameters, A and B.** Each set is a polynomial, a residue,
whether the register starts as all ones or all zeros, and whether the CRC
is sent inverted. Two, because of how USB works: a *token* packet carries a
5-bit CRC, and the data packet that follows it a microsecond later carries
a 16-bit one. The host cannot reconfigure in between.

**How a program uses it: through pins.** A machine with `EXTCTRL.CRC` set
is attached to the unit. Three pin numbers control it and two report back:

| Pin | Written by the program | Read by the program |
| --- | --- | --- |
| 24 | `CRC_EN`: switch the unit on | `CRC_OK`: the register equals the residue |
| 25 | `CRC_SEND`: output the CRC instead of taking in data | `CRC_BIT`: the next CRC bit |
| 26 | `CRC_SET`: use parameter set B | |

Here is the end of our USB data receiver, to show how little it takes:

```
    set pins, 0b101         ; CRC on, parameter set B (the 16-bit CRC)
payload:
    in pins, 1              ; each bit shifted in also steps the CRC
    jmp pin payload         ; ... until the packet ends
    wait 1 gpio 24          ; continue only if the CRC came out right
    irq set 0               ; ask for an ACK to be sent
```

No new instruction and no changed encoding. The official assembler produces
this.

**What changed while building it.** Each of these was found by writing the
test before the hardware:

- *Sending the CRC must not use up the output shift register.* As first
  written, an `out` that sent a CRC bit still counted as a normal `out`. It
  consumed positions in the OSR, and with autopull it stopped to wait for
  more data from the FIFO halfway through the CRC. Now a CRC-sending `out`
  leaves the OSR and the FIFO alone.
- *A machine that is not attached must see no difference.* The first model
  let any machine drive the control pins, and `CRC_OK` read 1 on a unit
  nobody had set up (because 0 equals 0). Random programs then behaved
  differently from the RP2040 emulator we compare against. Now only
  attached machines drive the controls and both status pins read 0 while
  the unit is off.
- *One instruction can select the set and start the unit.* The register's
  starting value depends on the set. The first model took it from the set
  that was selected *before* the instruction that switched the unit on.
- *The control pins got their own narrow path.* At first they were handled
  by the general pin-writing logic, which made them reachable by any
  instruction and cost 6,500 um^2 across the four machines, half as much
  again as the unit itself. Programs only ever use `set pins` and side-set
  for this, so those are decoded directly. The unit's total fell from
  19,200 to 12,600 um^2.
- *The host reads the stored result.* After a run, the result stays
  readable until the next run begins.
- *The unit has an owner.* In the USB device several attached machines
  listen to the same line. While one sends a packet with its CRC, the
  others shift the same bits on other clocks, and would step the unit too.
  The unit now belongs to the machine that switched it on until it is
  switched off; only that machine's shifts and control writes count.

**Cost.** In synthesis the unit adds 12,600 um^2 to the chip, 3.0%. By
itself it is 132 latches (the parameters), 36 flip-flops and about 500
gates. We measured what each option costs by removing it (`flow/ablate.py`):
a 16-bit register would save about 3,300 um^2; a single parameter set, no
send mode, or a fixed start value would each save less than synthesis
varies from run to run. None is worth giving up. After place and route, in
three builds with and three without: about 6,000 um^2 more cells, and
routing overflow of 705 to 1,224 against 31 to 80, still below the design
before FIFO links.

**How it was checked.** Ten published CRCs against their published check
values (CRC-16/USB, MODBUS, XMODEM, CCITT-FALSE, CRC-32, CRC-32/MPEG-2,
CRC-8/MAXIM, CRC-7/MMC, CRC-15/CAN, CRC-5/USB), both checking and
generating; a sender and a receiver (`sw/examples/crc.pio`) that exchange a
packet whose CRC is never in a FIFO, on the model and through the chip's
pins; and in lockstep, where the unit's register and controls are compared
with the model on every clock.

**Limit.** Each unit has one register, so it computes one CRC at a time.
That suits any bus where only one side talks at once (USB, 1-Wire, CAN, SD
card commands). Ethernet ping keeps one unit on receive and has
the host compute the outgoing CRC before transmission.

### Staying in step with the sender (`EXTCTRL.EDGESYNC`)

**The problem.** The sender and the receiver each have their own clock, and
no two clocks agree exactly. A receiver that simply counts "one bit time,
sample, one bit time, sample" drifts, and after enough bits it samples the
wrong one. Real receivers fix this by re-aligning to the signal's edges.

A PIO program can wait for an edge. What it cannot do is wait "for an edge
*or* for one bit time, whichever comes first", and that is what following a
signal with long runs of equal bits needs. Pico-PIO-USB spends its first 13
instructions working around this.

**What we built.** With `EDGESYNC` set, an external edge on the first IN pin
realigns the divider so that the next tick comes
half a tick period later. The machine's ticks are thereby tied to the
line's edges, and no instruction is spent on it. A receive loop of two
ticks per bit then samples three quarters of the way through each bit, and
each qualifying edge corrects drift. The chip ignores self-driven
edges and a [host divider restart](../src/mimic_sm.v#L743-L770) wins
on the same clock.

One thing it does not do by itself: it lines up the *ticks* with the edges,
not the *program* with the ticks. If a tick happens to fall on the very
clock in which an edge is seen, the instruction on that tick already sees
the new level, and the program is one tick ahead of where its author
thought it was. "How much a real line may wobble" below is about what that
cost us and how the USB programs deal with it.

Nothing in this is specific to USB. It is what a UART receiver does at
each start bit, done at every edge instead; CAN calls it
resynchronisation. Edges on a pad that the chip itself is driving are
ignored, so a machine that receives and then answers does not retime
itself on its own output.

**Measured** (in the model, before any Verilog was written:
`sw/tests/test_edgesync.py`). A two-instruction receiver, against a stream
of 416 bits with runs of up to six equal bits:

| | Clock mismatch it tolerates |
| --- | --- |
| With `EDGESYNC`, 16 clocks per bit | sender 4% fast to 3% slow |
| With `EDGESYNC`, 8 clocks per bit | 4% fast to 2% slow |
| Without | lost within a hundred bits at 1% |

A USB host is within 0.25%.

When the Verilog arrived, lockstep found one disagreement: the model
decided "is the chip driving this pad?" after that clock's instruction had
changed it, the Verilog before. The model was wrong and was fixed.

### The line coder (`EXTCTRL.CODER`)

USB does not put data bits directly on the wire. It uses two rules, and the
coder applies both to a machine's one-bit shifts:

- **NRZI.** A 0 is sent as a change of level, a 1 as no change.
  Receiving, `in pins, 1` therefore shifts in "did the line stay the same?"
  and not the level itself.
- **Bit stuffing.** After six 1s in a row (six bit times without a change),
  the sender inserts a 0 that is not data, so the receiver always has edges
  to follow. Receiving, the coder drops that bit: the `in` executes but
  shifts nothing. Sending, the coder emits the extra bit without taking one
  from the OSR.

Sending also drives *two* pins with opposite levels, because USB is a
differential pair.

Whether NRZI is on, the run length that triggers a stuff bit, and the idle
level are settings (`CODER_CTRL`). So this is not a USB block: HDLC, for
example, stuffs after five 1s.

**Where the state lives.** Each machine keeps, for each direction, the last
level and a 3-bit count of consecutive 1s. Our first model had one coder
shared by all machines, like the CRC unit. That requires every listening
machine to take each bit on the same clock, and it broke as soon as one
machine ran at four ticks per bit and the others at two. Each machine now keeps its own
state. The [coder settings](registers.md#line-coder) still apply to
every machine, as the [CAN and HDLC test](../sw/tests/test_together.py#L329-L361) shows.

**Stuff bits and loop counters.** A typical bit loop is a one-bit shift
followed by `jmp x-- loop`, which counts the bits. A stuff bit is an extra
trip around the loop that must not be counted. So while a stuff bit is due,
the counting jump jumps *without decrementing*. The alternative (giving the
program a status pin to test) costs five to seven instructions in a
transmit loop, which the budget does not have.

The first version of this rule skipped the count *after* the stuff bit had
gone by. That misses a stuff bit that is due after the very last data bit,
because by then the loop has already finished. The test for exactly that
case is what caught it.

**Pin 27: "the pair is being driven".** USB marks the end of a packet by
pulling both lines low. Pin 27 reads 1 when the two pads named in
`CODER_CTRL` are not both low, so `jmp pin` on it is "keep going until the
packet ends".

**What we planned and did not need.** A lookup table that would let one
`jmp pin` test several conditions, and a pin carrying the last decoded bit.
Both were for telling packet types apart bit by bit. The programs below
compare a whole 32-bit token against a constant instead, which is simpler
and much shorter.

### What the USB units cost

In synthesis, the edge-following divider, the coder, the jump rule, pin 27
and CRC ownership together add 5,200 um^2, 1.2% of the chip. (Synthesis
varies by about 3,000 um^2 from run to run, so read this as "a few
thousand".)

After place and route, three builds with the units against three without.
These are experiment builds made with the older flow version (lesson 4 in
section 6 explains why that matters), so compare the columns with each
other, not with the sign-off figures:

| Density 48 / 50 / 52 | Without (9b677ef) | With the USB units (908ce59) |
| --- | --- | --- |
| Cells after routing, um^2 | 543,700 / 538,800 / 538,400 | 555,600 / 556,200 / 555,600 |
| Wire | 2.88 / 2.65 / 2.62 m | 2.77 / 2.81 / 2.70 m |
| Global-routing overflow | 705 / 799 / 1,224 | 2,327 / 1,445 / 1,216 |
| Slack at 40 ns, slow corner | 15.7 / 15.8 / 16.2 ns | 13.4 / 14.0 / 11.0 ns |
| Hold slack, fast corner | 168 / 166 / 146 ps | 168 / 151 / 178 ps |
| Slew / capacitance warnings | 6 / 3 / 6 slew | 0 / 5 / 2 slew, 0 / 2 / 1 capacitance |
| Magic DRC | clean at 50, 51 and 52 (48 stopped before it) | clean at 48, 50 and 52 |

So the units cost 12,000 to 17,000 um^2 once the tools have added their
buffers (1.0 to 1.4% of the block) and 2 to 5 ns of slack. The sign-off
builds agree: without and with, 545,900 and 557,900 um^2, and 16.6 and
13.3 ns of slack in the slow corner.

**The slowest path changed character.** Before the units, the slowest path
ran from one flip-flop to another. Now it starts at an *input pad*: the
timing analysis assumes an outside signal that arrives 8 ns after the clock
edge, on a pin whose synchroniser is bypassed, followed by 18 to 21 ns of
logic. We have not traced which of the new pieces lengthened it (the
decoder in front of the shift register is the likely one). A USB receiver
does not bypass the synchroniser, so the path that matters in real use is
shorter than the one reported. But the reported one is what limits the
clock, and it is the first place to look when we work on speed.

### A low-speed USB device in four programs

The programs are in `sw/examples/usb_device.pio`, their driver in
`sw/mimic/drivers/usb_device.py`, and a test USB host written from the USB
specification in `sw/mimic/peers_usb.py`.

The USB computer (the *USB host*) starts every exchange with a short **token** packet
that says who is being addressed and what should happen next: **SETUP** (a
request follows), **OUT** (data for the device follows) or **IN** (the
device should send data now). The receiver of data answers with a
**handshake**: **ACK** (received), **NAK** (not ready, ask again) or
**STALL** (not supported).

| Machine | Program, source instructions | Its job |
| --- | --- | --- |
| 0 | `usb_token`, 17 | **Recognise tokens addressed to us.** It shifts every packet through its ISR, so at the end of any packet the ISR holds the last 32 bits, and a token is exactly 32 bits. It compares them with two constants (the SETUP and OUT tokens for our address, checksum included). On a match it passes the token to machine 1 through the FIFO link, and raises a flag that says "a new exchange has begun" |
| 1 | `usb_data`, 26 | **Receive the data that follows a token.** A few bits into each packet it checks whether machine 0 has just handed it a token. If so, this packet is that token's data: it goes through the CRC unit into the RX FIFO. If the CRC is right it asks machine 3 for an ACK and hands the data to the SPI host |
| 2 | `usb_in`, 32 | **Answer IN tokens.** If the SPI host has queued a complete packet, it sends it, with the CRC appended by the CRC unit. If not, it asks machine 3 for a NAK |
| 3 | `usb_hs`, 16 | **Send handshakes.** ACK, NAK or STALL, on request from the other machines |

A whole exchange then runs like this. The computer sends SETUP and its
request; the chip ACKs. The computer sends IN; the chip answers NAK until
the SPI host has read the request and queued the answer, then sends the
answer with its CRC. The computer ACKs, and a final short exchange closes
the transfer. The SPI host only empties one FIFO and fills another, as
slowly as it likes: USB allows a device to say NAK for as long as it needs.

Measured answer times, with the computer's clock between 1% slow and 0.5%
fast (the allowed window is 2 to 6.5 bit times):

| Answer | Starts after |
| --- | --- |
| ACK | 2.9 to 3.3 bit times |
| Data | 2.9 to 3.0 |
| NAK | 4.0 to 4.3 |
| STALL | 4.3 to 4.5 |

On a line at the limits of what USB allows ("How much a real line may
wobble", below) the answers of a whole enumeration start between 2.4 and
4.9 bit times after the computer's packet. `sw/tests/usb_margins.py`
measures all of this.

This runs on the reference model (`sw/tests/test_usb_device.py`) and, for a
single request, on the pins of the Verilog and of the gate-level circuit
(`usb_control_read` in `test/test.py`). A whole enumeration also runs on
the Verilog, inside the simulation of the FPGA version
(`flow/fpga/de10_standard/sim`). And on the FPGA board itself a Windows
laptop has enumerated the device and talked to it (December 8; the first
try failed, and "A driver as slow as a real one", below, has why).

**What made it fit in the instruction budget.** The full story, including
the versions that did not work, is in [usb-notes.md](usb-notes.md). The
four ideas:

- *Compare, do not decode.* Recognising a token by examining its type bits,
  then its address, then its checksum took sixty instructions. One
  comparison of all 32 bits with a constant does all three.
- *Start again at the end of every packet* instead of counting header bits.
- *Hand the token to the data machine through the FIFO link.*
- *Use the watchdog as the "else" branch.* "Wait for the CRC to be right"
  has no else. The watchdog timing out is the else.

### Enumeration, and four faults it found

*Enumeration* is what a computer does with a newly connected device: reset
it, ask for its descriptors (blocks of data that say what it is), assign it
an address, and select a configuration.

`usb_device.Control` handles the device's side of this from the SPI host.
It reads each request, cuts the answer into eight-byte packets, changes the
address when told to, answers STALL to requests it does not know, and goes
back to address 0 on a bus reset. Against a modelled computer that performs
a complete enumeration (twelve transfers, two of them deliberately
abandoned halfway, two for requests the device does not support) every
transfer returns the right bytes. That is on the reference model; the
board's own script does a shorter enumeration on the Verilog, in the
simulation of the FPGA version.

Writing it exposed four faults in the driver that a single request could
not show:

- An empty packet was reported as sent before it had been.
- A packet whose length was not a multiple of four bytes left the unused
  part of its last word behind, and the next packet would have started
  with it.
- The driver replaced two constants in machine 0 at a moment when machine 0
  might be in the middle of swapping them, leaving it deaf to one kind of
  token. The address is now changed with the machines stopped, and a test
  changes it at forty different moments around the end of a packet.
- A packet still queued when the computer abandoned a transfer came back as
  the answer to the *next* request.

Each of these is now one of twenty-six faults that
`sw/tests/plant_usb_faults.py` deliberately plants, eighteen in the driver
and eight in the programs. The tests catch twenty-four. The other two
change nothing a computer could observe.

### A flag that can veto "ready" (`EXTCTRL.STATIRQ`)

The fourth fault above could only be narrowed in software. The driver
could drop the stale packet as soon as it noticed the new request, but an
IN token arriving sooner than that (within about 70 microseconds) would
still be answered with the old packet. It has a valid checksum, so the
computer would accept wrong data.

A real USB controller prevents this in hardware: a SETUP blocks anything
waiting to be sent. For us that meant machine 2 testing one more condition
before it sends, and its program is full at 32 instructions.

**What we built.** Machine 2 already asks "is a packet ready?" with one
instruction, `mov x, status`, which compares its FIFO level with a number.
With `STATIRQ` set, that same test also says "not ready" while a chosen IRQ
flag (one of flags 4 to 7) is raised. Then:

- Machine 0 raises flag 7 at every token addressed to us (one instruction;
  it had room). From that clock on, machine 2 answers NAK whatever is
  queued. Nothing was added to machine 2's program.
- The driver, once it has read the new request, discards whatever was
  queued and lowers the flag.
- The same mechanism gives **STALL**. Machine 3's status test is set to
  look at flag 6 alone. The driver raises it for a request it does not
  support; machine 3 then sends STALL where it would send NAK; and machine
  0 lowers it at the next token, so a stall ends by itself.

In the hardware this is one AND gate and one OR gate per machine and three
configuration bits. Synthesis cannot tell the chip with it from the chip
without (438,700 against 438,400 um^2).

For comparison: the newer RP2350's PIO lets a program use an IRQ flag
*instead of* a FIFO level as its status. Ours is *in addition to* the
level, because machine 2 has room for only one test.

**Tests.** With the driver deliberately doing nothing, three IN tokens sent
straight after a SETUP that follows an abandoned transfer all get NAK, and
the answer after the driver wakes up is the new one. A stalled device
answers NAK, not STALL, to the IN after the next SETUP. And the whole
enumeration passes with the driver polling only every 150 bit times, which
is slower than a SETUP and the IN after it. Before this change it could
not.

The extra test made machine 3's answers slower. We won the time back by
removing four idle ticks from machine 2's path to its decision. (The table
of answer times above is later still: it is from after the changes in the
next part.)

### How much a real line may wobble

Everything so far was tested against a modelled computer whose edges come
exactly when they should, apart from a clock that runs a little fast or
slow. A real USB line is allowed to be worse, and the USB 2.0 specification
says by how much (tables 7-10 and 7-11, low speed). A bit lasts 667 ns.

| What may happen | How much is allowed |
| --- | --- |
| An edge comes early or late, measured from the edge before it | 75 ns |
| The last bit of a packet is stretched before both lines go low | 100 ns straight from a computer; 300 ns after one hub |
| The first bit of a packet is too long or too short | 60 ns after a hub |

On December 6 we gave the modelled computer these three knobs
(`first_bit`, `last_bit`, `jitter` in `sw/mimic/peers_usb.py`) and ran the
enumeration again. **The programs as they stood failed inside the allowed
range**: packets were lost with the last bit stretched by 208 ns, and with
edges 83 ns from where they should be. On a real computer this would have
shown up as a device that enumerates sometimes.

There were two causes, and neither needed a change to the chip.

**Cause 1: one tick early, one time in eight.** A receiver starts with
`wait 1 pin 0` (wait for the line to go high: a packet begins). The edge
restarts the divider so that the next tick comes half a tick later, and
the wait normally ends on that tick. But if a free-running tick lands on
the exact clock in which the edge is seen, the wait ends *then*, one tick
early, and every instruction after it runs one tick early too. With two
ticks per bit and 16 clocks per bit that is a one in eight chance per
packet. The program still reads every bit correctly, at one quarter of the
bit instead of three quarters. What breaks is the end of the packet: the
test for "both lines low" now comes *before* the end of the last bit, so a
last bit that is a little too long is read twice.

The fix is two instructions at the start of each receiver:

```
    wait 1 pin 0      ; a packet begins (this may end one tick early)
    in pins, 1        ; its first bit: the line is high either way
    wait 0 pin 0      ; the second bit begins
bits:
    in pins, 1        ; from here on: three quarters into each bit
    jmp pin bits
```

The second wait can only end on the tick after the second bit's edge (the
tick before it still sees the first bit), so whatever happened at the
first wait, the program is in step from the second bit on.

**Cause 2: four ticks per bit leave no room.** An edge that arrives more
than half a tick early or late makes a machine lose or gain a tick, and
then it is out of step for the rest of the packet. At two ticks per bit
half a tick is 167 ns. Machine 2 ran at four ticks per bit (its sending
part wanted the extra ticks), so its half tick was 83 ns, about what the
specification allows an edge to be off, before our own 42 ns of sampling
uncertainty is added.

Machine 2 now runs at two ticks per bit like the other receivers. Its
sending part was rewritten for one spare instruction per bit instead of
three. The trick that made it fit: the last bit before the checksum is
sent by the same two instructions whether it is the last bit of the data
or, in a packet with no data, the last bit of the header. Machine 3 only
sends, so it went the other way, to four ticks per bit: the instructions
between "an answer is wanted" and its first bit now take half as long,
which is why the answer times in the table further up improved. (That made
one answer too quick: with the last bit of the computer's packet a little
long, an ACK started 1.995 bit times after it, and 2 is the minimum.
Machine 3 now waits half a bit more before it starts.)

**Result**, for a complete enumeration on the reference model:

| | Allowed | Before | Now |
| --- | --- | --- | --- |
| Edge off, measured from the edge before | 75 ns | fails at 83 ns | passes at 125 ns, fails at 146 ns |
| Last bit stretched | 300 ns | fails at 208 ns | passes at 458 ns |
| First bit too long or short | 60 ns | passes at 83 ns | passes at 83 ns, fails at 125 ns |
| All three at their limits together, and with the edges a third further off | | not tried | 48 of 48 runs pass |

The limits are now tests (`test_a_host_enumerates_the_device_on_a_line_as_bad_as_usb_allows`),
another test starts a packet on each of the eight clocks of a tick, and
removing the second wait from a receiver is one of the planted faults that
the tests must catch. What this does not cover: the model's line is
still digital. Slow edges, reflections and noise are for the FPGA test.

We had also believed that a hub may shorten the start-of-packet pattern,
and had "handle a shortened pattern" on the list. That rule is for
high-speed USB only. At low speed a hub may change the *width* of the first
bit, by the 60 ns in the table.

### A driver as slow as a real one

The other thing a real set-up has that our tests did not: time. In the
tests the driver (the Python on the far side of SPI) looked at the chip
every few bit times, and the modelled computer left 0.1 ms where a real one
leaves 10 ms. On the FPGA the driver will be MicroPython on a Pico, which
gets round about once a millisecond. So we ran the enumeration again at
real time scales: the driver looking every 1, 2.3 and 4.1 ms, resets of
10 ms, and the computer keeping the bus alive in between as a real one does
(both lines low for two bit times, once a millisecond).

**It failed, at the fifth request, every time.** The cause was the size of
a queue.

Machine 1 hands what it receives to the driver through its RX FIFO, which
holds four words. A request arrives as a SETUP packet, and the request
before it ends with a short OUT packet. A computer may send the two a
fraction of a millisecond apart, so a slow driver finds both waiting. As
the programs stood, the OUT took two words and the SETUP four: six words
for a queue of four. The fifth word stalled machine 1 in the middle of the
SETUP, bits were lost, the checksum failed, and the computer got no ACK.

Of those six words, three carried nothing the driver uses: each packet's
start pattern and type, and its checksum, which the chip has already
checked. Machine 1 now empties its ISR after the type bits, and the 16
checksum bits never fill a word, so they are not passed on either:

| | Before | Now |
| --- | --- | --- |
| A SETUP with its 8 bytes | 3 words and the token | 2 words and the token |
| An OUT with an empty packet | 1 word and the token | the token |
| The two together | 6 words | 4 words: they fit |

The instruction that empties the ISR had no tick of its own: every tick
around it was taken. It shares one with switching the CRC unit on, which
became possible by giving machine 1's instructions a side-set field for the
CRC controls (`mov isr, null side 0b101`). The program got two instructions
shorter in the process.

A second thing depended on the driver's speed. After SET_ADDRESS a computer
starts using the device's new address, at the earliest 2 ms later. The
driver used to change the address once it saw that the request was
complete, which is a race against those 2 ms. Now it gives machine 0 the
new address as soon as it reads the request. That is safe, because until
the request is complete the computer sends only IN tokens to the old
address, and machine 0 does not handle IN. The first SETUP to the new
address is then heard however slow the driver is.

Machine 2, which answers IN tokens, has to keep the old address until it
has answered the status stage, so it could not be changed early in the
same way. The driver changed it when it saw that answer gone, and that
was still a race. The first real computer won it on December 8: it asked
at the new address before the Pico had made the change, its IN tokens got
no answer, and it started over, every time. Now the last word
of every packet in machine 2's FIFO is the token to listen for after that
packet, and the program takes it into Y when it has sent. The empty
packet that ends a SET_ADDRESS carries the token of the new address, so
the chip changes address by itself, about a microsecond after that
packet. ([usb-notes.md](usb-notes.md#december-8-evening-the-first-real-computer)
has the session and why no test had shown this.)

With these changes the enumeration passes at all three speeds, on a line
at the allowed limits. Three tests keep it that way: one with the driver
looking once a millisecond, one where every register access also takes
the 200 µs it takes from a Pico and the computer asks again at once, and
one where the driver goes to sleep in the middle of SET_ADDRESS.

One more change for the real bus, in the driver: a reset is "both lines low
for 10 ms". The driver recognised it by finding both lines low on two
looks in a row. But both lines are also low for two bit times at the end of
every packet and in every keep-alive, and two looks a millisecond apart can
each land on one of those. The driver now looks a third time straight away.
Over SPI that third look comes tens of microseconds after the second, and
only a reset lasts that long.

*That reasoning was wrong, and the next part but one says how it was found
out.*

### A stuff bit between the data and its checksum

This one had been in the sending program since it was written, and none of
our tests had the data to show it. It turned up on December 6 in a first
CAN transmitter, which uses the same line coder, and then we looked for it
in USB and found it there.

Recall how a stuff bit gets sent. The program's loop is `out pins, 1` and a
counting jump. After six 1s the coder makes the *next* `out` send the stuff
bit instead of its own bit, and the counting jump before that `out` knows a
stuff bit is due and does not count that turn. So the loop still sends
exactly as many real bits as it was told to.

The last data bit was not sent from the loop. It was sent by an `out` of
its own, followed by an instruction that switched the CRC unit to sending,
and then the CRC loop. If that last data bit happened to complete six 1s,
the stuff bit was due at the first `out` of the CRC loop. It was sent, as
it should be. But the instruction before that `out` was not a counting
jump, so nothing uncounted the turn: the loop sent the stuff bit and then
fifteen CRC bits instead of sixteen. **Any packet whose data ended in six
1s went out one bit short**, and a computer would have thrown it away. A
last byte of 0xFC to 0xFF does it.

The fix: the instruction between the last data bit and the CRC is now a
counting jump too (`jmp y-- crc`, with Y one higher to make up for the
count it takes). There was no instruction to spare for it; the room came
from moving one bit of the packet header into the second word the host
writes, which made one of the program's two "is a packet ready?" tests
unnecessary.

`test_a_payload_may_end_in_any_bits` sends a hundred payloads chosen to end
in every awkward way, and undoing this fix is one of the planted faults.

What we take from it: the tests were thorough about timing and thin about
data. The enumeration sends the same few descriptors every time.

### An end of packet taken for a reset

Found on December 6, the first time the script written for the Pico
(`sw/board/usb_demo.py`) ran against the FPGA wrapper in simulation, with
every register access a real SPI transaction (`flow/fpga/de10_standard/sim`).
Ten requests into an enumeration the device decided that the computer had
reset the bus, went back to address 0, and stopped answering.

The driver's test for a reset was three looks at the pins: both lines low
at one poll, and at the next, and once more straight after. The thought
was that only a reset keeps the lines low that long. But three looks are
three instants, and say nothing about the time between them. While the
driver has not yet queued an answer, the computer asks again and again and
the device says NAK each time. That puts two ends of packet, each two bit
times of "both lines low", about 24 bit times apart: the end of the
computer's token, and the end of the device's NAK. One register read over
SPI at the wrapper's speed takes 24 bit times. So the second and third look
fell on those two ends of packet, not by bad luck but by arithmetic.

No number of looks fixes this, because some pattern of traffic fits any
spacing. What separates a reset from two ends of packet is that *nothing
happens in between*. The chip knows that; the driver did not ask it.

Now machine 1, which follows every packet anyway, raises IRQ flag 4
whenever a packet has ended (one instruction). The driver lowers the flag,
looks at the pins, lets five bit times pass, looks again and reads the
flag. Both lines low at both looks and no packet ended in between is one
unbroken stretch of low, longer than any end of packet. USB allows a
device to call that a reset after 2.5 microseconds.

One trap on the way: machine 1's stall watchdog fires again and again
while the bus is quiet, and its vector was the program's first
instruction. With the flag raised there, a reset would have raised it
sixteen ticks later by itself. The vector is now the instruction after.

Tests: the driver's looks placed, to the clock, on two and on three ends
of packet in a row; a computer that asks seventy times while the driver
looks whenever it likes; a reset looked at from every moment; an idle bus
with keep-alives. Four planted faults take the mechanism apart piece by
piece. The first of these tests was written second: the planted faults
showed that looking at random never hit the coincidence, so the test that
was meant to guard against it guarded nothing.

What we take from it: the model tests gave the driver register accesses
that cost nothing, or a round number of clocks. The real cost of an SPI
access is a number like any other, and it happened to be the wrong one.

### Ethernet, sending

The competition's other stretch goal is 10 Mbit Ethernet (10BASE-T). The
chip does both directions. Sending came first and needed almost nothing
new; this part is about it. Receiving needed a small block of its own and
is the part after it.

**What the wire wants.** Ethernet at this speed uses *Manchester* coding:
every bit is sent as two halves of opposite level, low-then-high for a 1 and
high-then-low for a 0. A bit lasts 100 ns, so the line can change every
50 ns. A frame is a fixed 8-byte start pattern (the *preamble*), then the
addresses and data, then a 32-bit CRC, and it must go out in one unbroken
burst.

**Why sending is within reach.** One tick per 50 ns half-bit takes 20 MHz.
The Ethernet transmit build (`aee6edc`) met its 40 ns clock period.
The harder part is supplying the *data* at 10 million bits per
second, when the SPI link delivers a small fraction of that and one
machine's FIFO holds 16 bytes. On a Pico DMA can feed the
FIFO. Here, three things we had already built do the job together:

| Need | What provides it |
| --- | --- |
| Somewhere to hold a whole frame | **FIFO links.** Machines 0 to 2 run a two-instruction program that only passes words along, so the four machines' FIFOs become one queue of 39 words. The host fills it as slowly as it likes |
| The checksum | **The CRC unit**, set up for CRC-32. It was already one of the ten CRCs we had verified |
| Manchester coding at two ticks per bit | **The line coder**, with one setting added (below) |

Machine 3 then sends the burst. Its program is 25 instructions with the
link pulses described below (`sw/examples/ethernet_tx.pio`), and its core
is the same two-instruction bit loop as everywhere else in this chip:

```
frame:
    out pins, 1         side 0b001  ; one bit, through the CRC unit
    jmp x-- frame       side 0b001  ; count it
```

**The one addition: a Manchester setting (`CODER_CTRL.MANCH`).** At two
ticks per bit there is no tick to spare: one is the `out`, the other is the
loop's jump. So the program cannot produce the second half of each bit
itself. With `MANCH` set, `out pins, 1` drives the first half, and the chip
inverts the pair one tick later by itself, whatever instruction runs in
that tick (unless that instruction writes pins itself, in which case the
second half is dropped).

**A lesson in what "small" means on this chip.** The first version gave the
second half its own path to the pins: one more 32-bit rotator per machine,
to put two bits on the right pair. In synthesis that was 3,300 um^2, under
1% of the chip, and it looked finished. Place and route said otherwise:

| With the Manchester setting, first version | Density 48 | 52 | 54 |
| --- | --- | --- | --- |
| Outcome | detailed routing stops with an error | clean | detailed routing stops with an error |
| Global-routing overflow | 13,114 | 12,994 | 8,396 |
| For comparison, the same design without it | 74 | 15 | 2 |

Under 1% more cells, and several hundred times the routing overflow.

Our first explanation was the rotator: 32 wires wide in the direction this
block is short of, on the pin path where all four machines' wide buses
already meet. So the second version sends the second half through the
pin-write path that every instruction already has (the tick's instruction
is not using it, by definition), at the cost of the exception above. It
adds one flip-flop and a few multiplexer inputs per machine: 1,600 um^2 in
synthesis, half the first version.

**That explanation was wrong, or at least not the whole of it.** The second
version, at the same three densities, was no better. What the builds that
followed showed is that the result depends on the density setting far more
than on which version of the logic is used:

| Second version, density | 42 | 44 | 46 | 48 | 50 | 52 | 54 | 58 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Global-routing overflow | 664 | 627 | 11,899 | 10,168 | 9,652 | 10,809 | 10,642 | 10,503 |
| Outcome of the full build | clean | clean | router stops | clean | (not run) | router stops | router stops | (not run) |
| Hold slack, fast corner | 166 ps | 145 ps | | 43 ps | | | | |
| Slack at 40 ns, slow corner | 12.7 ns | 13.5 ns | | 13.1 ns | | | | |

There are two regimes with nothing in between: an overflow of about 650,
or about 10,000. Below density 46 the placement tool spreads the cells
enough for the wires; from 46 up it does not, and the routing tool then
either gets through with almost no hold margin (density 48) or gives up
with an internal error. As a control we built the design with the setting
tied off: overflow about 2,000 at densities 52 and 54, where the design
without the setting at all has 15 and 2. So the setting does cost routing
room, the cost is not proportional to its size, and where exactly the
design falls over depends on the density.

What we take from this:

- **The design is now close to what this block can wire.** Before the
  Manchester setting, every density from 48 to 54 worked. With it, only 42
  and 44 did. The next addition to the hardware will have to be paid for, by
  removing something or by finding a cheaper form for it.
- **Synthesis area says nothing about this.** Both versions looked nearly
  free.
- **Quick builds make it manageable.** A build that stops after global
  routing takes twenty minutes and already shows which regime a density is
  in. We now run a handful of those before any four-hour build.

`src/config.json` used density 42 for this version, which had the most
hold slack. (With the receiver, below, it is 40.)

It is a setting of the existing coder, next to NRZI and bit stuffing, not
an Ethernet block. Manchester coding is also used by other protocols (RFID
readers, the DALI lighting bus), and those could use it at any speed.

**How big a frame.** The queue holds 39 words. Three are overhead (two
counters and the preamble), leaving 36 words: a frame of up to 144 bytes,
148 with its CRC. That is enough for a short UDP packet, which is what one
would send from a sensor or a status beacon. The Ethernet minimum of 60
bytes fits with room to spare; shorter frames are padded by the driver.

**What has been checked.** On the reference model, frames of 60 to 144
bytes are decoded back from the pins: every bit must be exactly two clocks
of opposite halves, the preamble and data must match, and the CRC must
equal the one Python's `zlib.crc32` computes for the same bytes
(`sw/tests/test_ethernet.py`). On the Verilog, one frame is loaded over SPI
and checked the same way on the chip's pins (`ethernet_frame` in
`test/test.py`). The new setting is compared between Verilog and model on
every clock in lockstep, like everything else, and the whole-chip tests
pass on the gate-level circuit too. The link
pulses are checked for shape and spacing on the model, with a frame started
at every moment around one; the whole-chip test has pulses before and after
its frame. And the board's demo script runs against the FPGA wrapper in
simulation, where what leaves the header pins is decoded down to the UDP
text (`flow/fpga/de10_standard/sim`).

**Link pulses: the watchdog as a timer.** Between frames an Ethernet port
sends a short pulse every 16 ms (8 to 24 are allowed) so that the other
end knows the cable is alive. A port that hears nothing for longer drops
its link, and a computer shows nothing of what arrives on a port without a
link. So without link pulses no real cable would ever show a frame.

No new hardware was needed. Between frames, machine 3 sits in a `wait`
for the host's "a frame is queued" flag. A wait that lasts too long is
exactly what the stall watchdog watches for; it was built so that a
program stuck on a dead bus could recover. Set to 2^18 ticks, which is
13.1 ms at 20 MHz, its "recovery" is five instructions that put TD+ high
for one bit time and go back to waiting. A frame resets the count by
itself, because sending is not waiting.

**And one more fault found by running a script meant for the board.** The
board's demo (`sw/board/eth_demo.py`) sends a small UDP packet once a
second. In the simulation of the FPGA wrapper the first packet was right
and the second was 36 bits of nonsense. A frame is queued in 4-byte words;
the demo's frames are 69 bytes, so the last word is only partly sent, and
what was left of it was taken for the beginning of the next frame. Every
earlier test had sent either one frame, or frames whose length is a
multiple of four. The program now empties the shift register after each
frame (two instructions), and a test sends seven frames of awkward lengths
in a row.

**What is not done, and matters for a real cable.**

- *The electrical side.* A real Ethernet port has a small transformer
  between the chip and the cable. The FPGA test uses two resistors
  instead, over a short cable. On December 13 a laptop's network adapter
  took the link and the frames that way
  ([the board page](../flow/fpga/de10_standard/README.md), "On the
  board"); a long cable or another adapter has not been tried.
- *If the queue runs dry mid-frame* (the host raised the flag before
  queueing the whole frame), the frame is corrupted and the line is left
  driven. The driver prevents this; the program does not defend against it.

### Ethernet, receiving

When the sending side was written, this document said receiving could not
be done: to read a signal that changes every 50 ns a receiver has to look
at it several times per half-bit, and a state machine gets one instruction
per clock. Both halves of that turned out to have an answer, and since December 7
the host has composed ping replies for the chip to send in simulation. The full account,
with the trial builds, is [eth-rx-notes.md](eth-rx-notes.md); this is the
short version.

**Why a program cannot do it.** At 40 MHz a bit is four clocks, so four
instructions, and "look at the pin and jump" is already two. There is no
room for finding the edge in the middle of each bit, telling it from the
edges that fall between bits, and following a sender whose clock drifts.

**What was added: the Manchester receiver** (`src/mimic_mrx.v`; the
first version had about 120 lines and twenty flip-flops). It does only the part that is too fast:

- It samples the receive pad on *both* edges of the clock, so eight times
  a bit at 40 MHz. One flip-flop in the whole chip is clocked on the
  falling edge, for this.
- A counter follows the edge in the middle of each bit and moves by one
  sample when the sender's clock has drifted that far.
- It recognises the start of a frame (the end of the alternating
  preamble) and the end (a bit with no edge in its middle).
- It hands each bit to a program: a coded `in pins, 1` takes the next
  bit, and waits if there is none. That wait counts for the stall
  watchdog, which is how the program learns that the frame is over.

Everything after the bits is what the chip already had. A 17-instruction
program (`sw/examples/ethernet_rx.pio`) takes the bits, the CRC unit
checks the CRC-32 as they pass, and the FIFO chain holds a frame of up to
100 bytes until the host has read it. The transmitter stays on its own
machine beside it, because link pulses must go on while the chip listens:
a port that hears none takes the cable for dead.

**At 48 MHz.** This chip runs at 48 MHz, for full-speed USB. There a bit
is 9.6 samples long, so the middles of the bits no longer fall on the same
sample. The host picks one of two further ways to count in
[MRX_CLOCK](registers.md):

| Mode | How it follows the sender | 100 simulated frames of 128 bytes |
| --- | --- | --- |
| Fixed window | Counts afresh from each middle edge and takes an edge 7 to 12 samples later as the next one | All 100 right with edges up to 6 ns off. It misses some at 8 ns |
| Tracking | Keeps the phase in 48ths of a bit and moves its window by only one 48th for an edge that is off | All 100 right with edges up to 12.5 ns off |

The [comparison](../sw/tests/test_mrx_track.py) uses the same edges for both. On a real cable a trial version
with this receiver answered [300 of 300 pings](../flow/fpga/de10_standard/README.md#december-21-2026)
at 48 MHz.

**What the first version cost, at 40 MHz.** About 3,500 um^2 of cells, 0.6% of the chip, and two
things that cost more than area. It needs a 40 MHz clock, where the chip
was guaranteed only to 36 MHz; one setting of the flow that is off by
default (timing-driven placement) closed that gap, after fourteen others
had not. And the design then routed at placement density 40 and no longer
at 42.

**What has been checked.** Frames with jittered and distorted edges and a
sender's clock off by the standard's limit, on the model; Verilog against
model on every clock; frames both ways through the chip's pins
(`ethernet_both_ways`); the board's `ping` script on the FPGA version in
simulation; and the Linux kernel pinging the modelled chip in the
automatic tests ([verification.md](verification.md), layer 2).

**Receiving during a reply.** The FIFO version above can lose a request
while sending. The board and Linux ping paths now run `ethernet_store_rx`
on machine 0. It uses the CRC unit and streams into store words 0–760.
The host reads that frame and rearms the receiver before composing the
reply. Machines 1 and 2 relay the outgoing words to machine 3 running
[`ethernet_tx_fcs`](../sw/examples/ethernet_tx.pio). The host supplies
the last four bytes, so machine 3 never takes the CRC unit.

**Its limit.** There is room for one unread frame, even during transmission.
If a third request arrives before the second is read and reception rearmed,
it passes by. The [timing tests](../sw/tests/test_ping_store.py) compare
the same burst with and without a host read in the gap.

**Short bursts.** [BurstEthernet](program-limits.md#ten-more-limits-in-priority-order)
keeps the same transmitter and replaces only machine 0's program with
[`ethernet_burst_rx`](../sw/examples/ethernet_duplex.pio). The receiver
starts looking for the next preamble after each frame. Its 1,023 store
words hold one word per byte including FCS plus four words per frame.
That fits 15 minimum frames at the minimum gap or a single frame of
1,019 bytes including FCS. Stop and rearm to reclaim space.

### CAN: a third protocol from the same parts

CAN is the bus that connects the computers in a car. It asks for three
things at once that no host over SPI can do in time: remove stuff bits as
they arrive, check the CRC as it arrives and, after one recessive delimiter bit,
pull the bus low in the ACK slot. The line coder and the CRC
unit were built for exactly this kind of job, for USB.

One thing did not fit. USB stuffs a bit after six 1s. CAN stuffs after
five equal bits *of either kind*. The coder got one more setting,
`CODER_CTRL.LEVELS`, a few gates per machine, and it is the only hardware
CAN needed. Before it went in it was built on a branch at four densities;
at the density the chip already used it changed neither speed nor area and
cost 40 ps of hold slack.

With it, three state machines are a CAN node: one sends, one receives and
acknowledges, and a ten-instruction "arbiter" takes the sender off the bus
the moment another node wins it (CAN's rule for two nodes that start at
once: whoever sends a 1 and sees a 0 has lost). The node has its own page,
[can-notes.md](can-notes.md), with the programs, the six things that went
wrong on the way and the limits of the original programs. Later programs
added [29-bit identifiers and error signalling](protocols.md#what-is-missing).

Two of those six are worth knowing even if you never touch CAN, because
they are about the coder and not about the bus: where a stuff bit may fall
*between two loops* of a program, and what a counting jump does while one
is due. The first had been wrong in the USB sending program since the day
it was written ("A stuff bit between the data and its checksum", above).
Building a second protocol on the same unit is what exposed it.

### Modbus, HDLC and DALI: the test of whether the units are general

A unit built for one protocol proves little about flexibility. The CRC
unit and the line coder were shaped by USB, then stretched for CAN and
Ethernet. The fair test is a protocol nobody had in mind when they were
built. Three were tried on December 8, with no change to the chip.

**Modbus RTU** (industrial controllers) ends every frame with a CRC-16 and
has no length field: a frame is over when the line has been quiet for
three and a half bytes. The receiving program
(`sw/examples/modbus_rx.pio`, 14 instructions) lets every bit pass through
the CRC unit as it arrives, reads the unit's verdict with one `jmp pin`,
and uses the stall watchdog as the timer for the quiet. With the sending
program it makes a Modbus device that answers register reads and writes,
and the host never computes a CRC.

**HDLC** (router serial ports) marks frames with the flag `01111110` and
puts a 0 after every five ones inside a frame so that no flag appears
there. Sending (`hdlc_tx`, 22 instructions) is the line coder with its
stuffing set to five and the CRC unit making the frame check; the flags
are written with `mov pins`, which the coder does not see. Receiving
could not use the coder: stuffing is exactly what hides the flags, so the
program (`hdlc_rx`, 22 instructions) counts ones itself and uses only the
CRC unit. One detail shows how such a unit is used in practice. By the
time the program knows it has seen a flag, six of the flag's bits have
gone through the CRC unit as if they were data. That does no harm: after
a good frame those six bits leave the unit at one fixed value, and the
unit's "expected value" is simply set to that.

**DALI** (building lighting) shows the same for the stall watchdog. A
DALI frame does not say how long it is: a controller's command has 16
bits (24 in DALI-2), a lamp's answer 8, and a frame is over when the
change of level in the middle of the next bit does not come. The first
receiver here counted sixteen bits and used the watchdog only to give up
on rubbish. The second (`dali_rx`, 17 instructions) lets the watchdog end
every frame, which is the protocol's own rule, and puts a 1 in front of
the bits so that the host can see how many arrived. One program now
receives all three lengths, on the lamp's side and on the controller's.
The sender (`dali_tx`, 14 instructions) takes the length from the host's
word, and the rest before the frame as well: a lamp must begin its answer
between 5.5 and 10.5 ms after the command, and a host on the far side of
an SPI port cannot promise that to the millisecond. The program can: it
keeps the least time, and the host only has to be no slower than 3.5 ms.

What this showed: the units carried protocols they were not designed
for, and where a unit did not fit (HDLC receiving), a plain program did
the job with the other one. [protocols.md](protocols.md) has the tests.

### One rule corrected by a real chip

Everything so far was checked against a software emulator of the RP2040.
On December 7 the project's owner put six questions to a real one, on a
Raspberry Pi Pico. Five answers matched. The sixth was this: an `in` with
autopush finds the receive FIFO full and has to wait, and the pin it
reads changes during the wait. Our model, and the emulator, kept the pin
level from when the `in` first ran. The real chip's word had the later
level: it runs the `in` again on every tick of the wait and takes nothing
until there is room.

The change in the Verilog was a dozen lines. The lesson is about
evidence: two independent implementations agreed with each other and were
both wrong, and only the silicon could say so. [verification.md](verification.md), "A real
RP2040", has the measurement.

### What remains untested or limited

- **USB.** The original [low-speed device](usb-notes.md#december-8-why-a-keyboard-does-not-fit)
  used one endpoint for the switches and lights. At full speed the
  programs can [retry a packet](../sw/tests/test_usb_retry.py) after
  a missing ACK or use [a second endpoint](../sw/tests/test_usb_reports.py)
  for reports. They cannot do both together. The control driver does
  not handle a data stage from the computer to the device.
- **USB on a board.** Both speeds have met one Windows laptop through a hub
  on the FPGA board, low speed on December 8 and [full speed](../flow/fpga/de10_standard/README.md#december-21-2026)
  on December 21. Those runs used earlier versions of the chip. Other
  computers, other hubs and a direct port remain untested. There are
  no measurements of the signals on the wires.
- **CAN.** The [error tests](../sw/tests/test_can_errors.py) cover
  only part of fault handling. The node does not handle overload frames.
- **Ethernet.** The ping path receives one frame of up to 1,518 bytes
  including FCS and sends up to 100 bytes before FCS. Linked FIFOs alone
  hold 100 in and 104 out, or 144 out for send-only use, before FCS.
  The store also supports separate full-frame [transmission](../sw/tests/test_store.py)
  and [reception](../sw/tests/test_ethernet_store_rx.py). On the FPGA board both ping
  paths, linked FIFOs and store, answered 299 of 300 pings over a cable at 40 MHz. A trial version with the
  receiver that is now in the chip answered 300 of 300 at 48 MHz. The manufactured chip's pads remain untested.

### Considered and postponed

- **Pin lookup tables.** Two or four small tables, each computing any
  function of four pins and presenting the result as a pin (numbers 28 and
  up, which were free then). Useful for differential decoding and trigger patterns. USB turned
  out not to need them, and we checked whether one would have closed the
  stale-packet problem above: it would have cost three more instructions
  in a program that has none to spare. Postponed until a protocol needs
  one.
- Not planned: a timer with edge capture (a program can time edges by
  counting). Two rarely used PIO options that stood here (`OUT_STICKY`,
  `INLINE_OUT_EN`) are in the chip since December 25 and work after the host sets a bit of
  [PIO_COMPAT](registers.md#pio_compat).
