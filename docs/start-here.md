# Start here with Mimic

**Mimic turns a stage-lighting signal into an LED-strip signal.**
The host loads two programs. A FIFO link, a queue that delivers the
oldest value first, passes brightness levels from
one machine to the other without further help from the host.

![Simulated pins. Each incoming brightness level on the top wire triggers a burst of bits on the bottom wire.](img/wave_bridge.svg)

In the [lighting demo](demo.md#5-no-host-at-all-one-protocol-in-another-out),
each brightness level on the top wire triggers a burst on the bottom
wire. The computer that loaded the programs, called the **host**, never
has to read or write a register (a numbered location in the chip) while the lights change.
The picture shows simulated pins. A decoder reads these levels back as data.

## How do we know the signals are right?

**212 protocols and devices work in simulation:** [the whole list](everything.md). Other people's tools read the wires wherever
they can. Another AI tool invented 40 protocols to test the chip, and all 40 work. You need none of this to
read on.

<details>
<summary>Who chose the protocols, and who checked them</summary>

1. **An outside decoder reads the wires.** Sigrok reads **24** of the
   **64 wire families** [tested at the pins](protocols.md#read-by-a-decoder-nobody-here-wrote)
   and all **39** [device protocols](protocols.md#device-trials-on-december-18).
   For example, the bus rules tell you how to send a byte. The display’s
   rules tell you which byte lights a particular segment.
2. **Another AI tool invented 40 protocols to test the chip.** [All 40 work](invented.md)
   in simulation. In 11 of them the chip does everything alone, and in the others a small processor calculates.
3. **Blind trials tested protocols that we did not pick one by one.** In the last round
   [all 31 real devices](held-out-5.md) work, after a second try. On the blind first try 26 did for sending and 15 for
   reading recordings. Before that came 39 protocols. In the [blind trials](held-out-3.md#the-three-rounds-side-by-side),
   the same AI model that wrote the chip's code wrote the first 16 in fresh
   sessions with the frozen repository, a brief and one public
   specification. They could run the decoder without reading its source.
   Round two could read round one's archived runs. Of 24 left after
   the draws, MDIO had already been tried here. A different tool with
   access to both rounds took the 23 eligible protocols. Decoders read 30 in full and 7 in part. One trial was void
   and one unfinished.
4. **A checker applies the specification.** For the remaining wire families,
   we wrote checkers from specifications or reference drivers. In the
   [latest trials](protocols.md#wire-trials-on-december-19) each checker
   had to accept the signal and reject a damaged copy.

We chose the devices and the latest wire trials ourselves. The blind
trials are a separate experiment. [Other checks](#7-how-we-know-it-works)
use `pioasm` to check instruction bits, an emulator and a real RP2040 to
check what instructions do, and the Linux kernel to test Ethernet.
The [build flow](#8-from-verilog-to-a-chip) checks the layout and timing.

- [Debugger](debugger.md) — Stop one machine and watch its registers change as you step through the program.
- [Program limits](program-limits.md) — Programs and host drivers lifted **25 of 101** limits without changing the hardware. Another **29** needed hardware. This chip has three of them.
- [VGA picture](../flow/fpga/de10_standard/vga/README.md#what-the-pins-draw) — See what the simulated pins draw from the store, the chip’s memory.
- [Ethernet](../flow/reports/ping-second-reply-2026-12-17.md) — Catch one more frame during a ping reply, then read it and restart reception.

Two smaller blind rounds were on December 22, [infrared](held-out-4.md)
and [other wire protocols](held-out-4b.md). All eight protocols work now. On the blind try it was 1 of 4 and 3 of 4.

</details>

## Follow one byte through the chip

In about 20 minutes you'll trace a letter from a program to a pin, then
see how to check the circuit. A first course in digital logic is enough.
The [glossary](glossary.md) explains the terms in bold.

1. [What makes a protocol](#1-what-makes-a-protocol)
2. [How a program sets the timing](#2-how-a-program-sets-the-timing)
3. [A whole program, line by line](#3-a-whole-program-line-by-line)
4. [What is inside the chip](#4-what-is-inside-the-chip)
5. [How you use it](#5-how-you-use-it)
6. [What we changed, and why](#6-what-we-changed-and-why)
7. [How we know it works](#7-how-we-know-it-works)
8. [From Verilog to a chip](#8-from-verilog-to-a-chip)
9. [Where to go next](#9-where-to-go-next)

## 1. What makes a protocol

Two chips that share a wire need to agree on what the wire's ups and downs
mean. That agreement is a **protocol**: how long a bit lasts, which bit comes
first, how the receiver knows where a message starts.

A concrete one. A **UART** (the serial port behind every "print to the
console" on a microcontroller) sends one byte like this:

- The line rests high.
- A **start bit**: the line goes low for one bit time. This tells the
  receiver "a byte begins now".
- Eight data bits, least significant bit first.
- A **stop bit**: the line goes high for one bit time.

The letter `A` is the number 0x41, in binary `0100 0001`. Sent least
significant bit first that is 1, 0, 0, 0, 0, 0, 1, 0, so the wire does this:

```
          idle  start  d0   d1   d2   d3   d4   d5   d6   d7  stop  idle
 value      1     0     1    0    0    0    0    0    1    0    1     1
 high    ______      _____                          _____      __________
 low           |____|     |________________________|     |____|
```

At 115,200 bits per second each of those slots is 8.68 microseconds long, and
the receiver expects the edges where the protocol says they are. If a bit is
a few percent too long or short, the byte is read wrong.

There are hundreds of protocols like this (SPI, I2C, the WS2812 LED strip
protocol, USB, CAN, JTAG, ...). They differ in details, but they all come
down to the same three things:

1. put a level on a pin, or read one,
2. wait an exact amount of time,
3. repeat, with a little counting and deciding.

A normal processor is bad at this. It can set a pin, but *when* the pin
changes depends on what else the processor is doing: an interrupt arrives, a
cache misses, and the bit is late. So chips usually contain one fixed circuit
per protocol (a "UART peripheral", an "SPI peripheral"). That is exact, but
it only speaks the protocols someone chose when the chip was designed.

A **protocol emulator** is a chip that can be taught a protocol *after* it is
made. That is what the competition asks for, and what Mimic is.

## 2. How a program sets the timing

Mimic contains four very small processors called **state machines**. (In a
logic course a "state machine" is a circuit that steps through states; here
the name means a tiny programmable one.) Each holds 32 instructions at a time. A longer program can
load its next page from the shared store. The instructions can do only a few things: set pins, read
pins, shift bits in or out, count, jump.

**Count one tick per ordinary instruction, plus delays and stalls.** For example,
an instruction that sets a pin low with seven delay ticks keeps it low
for eight ticks before the next instruction. A blocking pull retries
each tick until data arrives. For [MOV and OUT to EXEC](isa.md#what-a-tick-does),
count a separate tick for the supplied instruction and only its delay.

A **tick** is one step of the state machine. Each machine has a **clock
divider** that sets how long a tick is: with the chip's 48 MHz clock and a
divider of 48, a tick is one microsecond.

The **PIO** block in the RP2040 works this way. People have used it for
hundreds of protocols. Mimic runs the same nine instructions with the
same binary encoding. The assembler (`pioasm`) turns program text into
those bits. The 56 tested examples run unchanged. [Section 6](#6-what-we-changed-and-why)
explains the extra circuits that let the programs work together.

## 3. A whole program, line by line

Here is the complete UART transmitter, `sw/examples/uart_tx.pio`. Four
instructions.

```
.program uart_tx
.side_set 1 opt

    pull       side 1 [7]  ; stop bit / idle: line high, wait for a byte
    set x, 7   side 0 [7]  ; start bit: line low for 8 ticks, 8 bits to send
bitloop:
    out pins, 1            ; one data bit ...
    jmp x-- bitloop   [6]  ; ... held for 8 ticks in total
```

Three things to know before reading it:

- **`side N`** (called **side-set**) sets a pin to N *at the same moment*
  the instruction runs. It is how a program changes a pin without spending an
  instruction on it.
- **`[N]`** is a **delay**: after the instruction, do nothing for N more
  ticks. So an instruction with `[7]` takes 1 + 7 = 8 ticks.
- The program is set up so that one bit lasts 8 ticks. The clock divider is
  chosen so that 8 ticks are one bit time:

  $$\text{divider} = \frac{f_\text{clk}}{8 \times \text{baud rate}} = \frac{48\,000\,000}{8 \times 115\,200} \approx 52.08$$

Now the four lines:

| Line | What it does | What the wire shows |
| --- | --- | --- |
| `pull side 1 [7]` | Takes the next byte the user wants to send and puts it in the **output shift register** (a 32-bit register the program can push bits out of, one at a time). If there is no byte yet, the machine waits here. Meanwhile `side 1` holds the line high. | High: the stop bit of the previous byte, then idle for as long as there is nothing to send |
| `set x, 7 side 0 [7]` | Sets the counter register X to 7, and `side 0` pulls the line low for 8 ticks. | Low for one bit time: the start bit |
| `out pins, 1` | Shifts one bit out of the output shift register onto the pin. | The next data bit |
| `jmp x-- bitloop [6]` | "If X is not zero, jump back to `bitloop`; either way subtract 1 from X." Then wait 6 more ticks. | The data bit stays on the wire: 1 tick (`out`) + 1 (`jmp`) + 6 (delay) = 8 ticks |

The loop runs 8 times (X counts 7, 6, ..., 0), sending 8 bits. Then the
program **wraps** around to the first line: `pull` drives the line high
again, which is the stop bit, and fetches the next byte.

That is the whole UART transmitter. To change it to a different protocol you
change the program, not the chip. The [tutorial](tutorial.md) does exactly
that for DMX512, the stage-lighting protocol, which is "a UART with a long
low pulse in front" and needs 8 instructions.

You can run this yourself with nothing but Python installed: the example in
the [README](../README.md#try-it) sends an `A` and writes a waveform file you
can open in a viewer. [demo.md](demo.md) runs six demonstrations the same way,
USB and Ethernet among them, with a picture of the wires for each.

## 4. What is inside the chip

```
   your computer or            +----------------------- Mimic -----------------------+
   microcontroller             |                                                     |
   (the "host")     SPI        |   settings and programs                             |
        o---------------------->   (written once, before a program runs)             |
                               |                                                     |
                               |   machine 0     machine 1     machine 2   machine 3 |
                               |   +---------+   +---------+                         |
                               |   | program |   | program |      ...        ...     |
                               |   | 32 words|   | 32 words|                         |
                               |   | X, Y    |   | X, Y    |                         |
                               |   | shift   |   | shift   |                         |
                               |   | regs    |   | regs    |                         |
                               |   | FIFOs   |   | FIFOs   |                         |
                               |   +----+----+   +----+----+                         |
                               |        |             |                              |
                               +--------+-------------+------------------------------+
                                        |             |
                                     24 pins: 8 in/out, 8 out, 8 in
```

Each of the four state machines has:

| Part | What it is | Everyday picture |
| --- | --- | --- |
| **Program memory** | 32 slots, one instruction each | The sheet of music the machine plays |
| **Program counter (PC)** | Which instruction runs next | A finger on the sheet |
| **X and Y** | Two 32-bit registers for counting and comparing | Two scratch pads |
| **Output shift register (OSR)** | Holds a word; `out` pushes its bits to pins one (or more) at a time | A toothpaste tube: squeeze bits out of one end |
| **Input shift register (ISR)** | `in` collects bits from pins into it | The opposite: bits pile in |
| **TX FIFO** | A queue of 4 words going *to* the program from the host | An in-tray |
| **RX FIFO** | A queue of 4 words coming *from* the program to the host | An out-tray |
| **Clock divider** | Sets how long a tick is | A metronome |

A **FIFO** ("first in, first out") is a queue: words come out in the order
they went in. It is there because the program and the host run at different
speeds. The host drops a few bytes in the in-tray whenever it gets around to
it; the program takes them exactly when the protocol needs them.

All four machines share the pins and eight **IRQ flags**: single bits that
one machine can raise and another can wait for. That is how machines
coordinate ("I have seen the start of a packet, you take it from here").

The **host** is whatever computer controls the chip. It talks to Mimic over
**SPI**, a simple four-wire serial link, and through it reads and writes the
chip's **registers**: numbered storage locations that hold the settings, the
programs and the FIFO ends. The full list is in [registers.md](registers.md).

## 5. How you use it

Four steps, always the same:

1. **Load** a program into a machine's memory.
2. **Configure** the machine: which pins it uses, how long a tick is, which
   way the shift registers shift.
3. **Enable** it. It starts running at the first instruction.
4. **Put** data in the TX FIFO, or **get** data from the RX FIFO.

This fragment assumes a connected host and the assembled UART program
`prog`. The [complete example](../README.md#try-it) sets up both in simulation.

```python
host.load_program(prog, 0)           # 1. into machine 0
cfg = SMConfig.for_program(prog)     # 2. settings ...
cfg.set_out_shift(True, False, 32)                 # ... low bit first
cfg.set_out_pins(12, 1).set_sideset_pins(12)       # ... pin 12 is TX
cfg.set_clkdiv(48e6 / (8 * 115200))                # ... 8 ticks per bit
host.sm_init(0, cfg)
host.set_enabled(1)                  # 3. go
host.put(0, ord("A"))                # 4. send an 'A'
```

The same eight lines work in three places: on a software model of the chip
on your laptop, in a simulation of the real circuit, and (once it exists) on
the chip itself. Only what `host` is connected to changes.

## 6. What we changed, and why

On the RP2040, PIO has two processors and a DMA controller nearby.
[DMA](pico-dma.md) copies data and can calculate some checksums on the
way. A processor can set up the transfer and then go to sleep.

**Mimic has no processor next to it.** Its host is on the far side of a slow
serial link, hundreds of clock ticks away. So the question behind every
design decision was: *what can a Pico do locally, and how
can Mimic do it while its host is busy?* Each answer is one feature.

| A Pico can... | Mimic instead has... | A concrete case |
| --- | --- | --- |
| Find room for several programs in one shared 32-slot memory | **A 32-slot memory for each machine** | USB needs four programs of 17, 26, 32 and 16 instructions. They do not fit in 32 shared slots; here each has its own |
| Notice a stuck program and restart it | **A watchdog**: if a program waits on a pin for too long, it jumps to a recovery point by itself | An I2C device that never answers would otherwise freeze the program forever |
| Copy data between machines with DMA or software | **FIFO links**: one machine's out-tray feeds the next machine's in-tray inside the chip | The lighting demo at the top of this page. Each brightness level goes straight to the LED-strip program |
| Compute selected CRCs with DMA or use software | **Two CRC units** in hardware | Check the bits as they arrive so the USB reply can start on time |
| Decode signalling in PIO or software | **A line coder** and a clock divider that follows the incoming signal | USB, below |
| Wire a test cable from output to input | **Loopback**: a switch that connects outputs to inputs inside the chip | The first test on real silicon needs no external hardware |

One more addition has no line in this table, because it replaces nothing
a processor would do: the **Manchester receiver**. Ethernet at 10 Mbit
sends each bit as an edge in the middle of the bit's time, rising for a 1
and falling for a 0 (the **Manchester code**). At 40 MHz a bit lasts four of the
chip's clocks and at 48 MHz fewer than five, so a program has four instructions for it: too few to find
that edge and to follow a sender whose clock drifts. A small fixed circuit
does that part, and a program takes the bits from it one at a time with an
ordinary `in` instruction. The chip receives and checks each frame. For ping the host reads
the request, rearms reception and composes the reply with its checksum.
The chip sends the reply and can receive one more frame meanwhile.

Two of the table's lines need a little more explanation.

**The CRC units.** A **CRC** (cyclic redundancy check) is a checksum that
protocols append to a message so the receiver can detect corruption. The
sender runs every data bit through a small shift-and-XOR circuit and sends
what is left in it at the end; the receiver does the same and compares. USB,
CAN, SD cards and Ethernet all use one. Computing it takes one step per data
bit, and a PIO program has no instruction for it. Mimic has two CRC circuits,
so two protocols can check their messages at the same time. A program
switches its circuit on and off through pins: while it is on, every bit
the program shifts also passes through the CRC, and the program can ask "was
the CRC right?" with a single jump instruction.

**The units for USB.** USB signalling has three habits that a plain PIO
program cannot follow by itself:

- A 0 is sent as a *change* of the line and a 1 as *no change* (this is
  called **NRZI**).
- After six 1s in a row the sender inserts an extra 0 that is not data, so
  that the line changes often enough for the receiver to stay in step (**bit
  stuffing**).
- The two ends have separate clocks that differ slightly, so the receiver
  must keep re-aligning itself to the edges it sees.

Mimic's **line coder** does the first two as bits pass through a machine's
shift instructions, and its **edge-following clock divider** does the third.
Four programs make a low-speed USB device, with 91 instructions in the source.
The [driver](../sw/mimic/drivers/usb_device.py) changes the token loop and
adds five instructions to the receiver, loading 96 in all. The host prepares
the data and the chip times each reply to the USB computer.

Everything we added is reached through settings and through extra pin
numbers, never through new instructions. That is why the standard assembler
still works. See the [compatibility limits](isa.md) for unsupported settings.

The reasoning behind each choice, with what was tried and rejected, is in
[architecture.md](architecture.md).

## 7. How we know it works

A chip cannot be patched after it is manufactured, so most of the work in a
chip project is checking. We check in layers, each one resting on the one
before. The claim at each layer is written as a question.

| Layer | The question | How it is answered |
| --- | --- | --- |
| Assembler | Does our assembler produce the same bits as the official one? | Both assemble all 34 official example programs; the outputs are compared |
| **Reference model** | Do we have a precise description of what the chip should do? | A Python program that imitates the chip tick by tick. It is easy to read and easy to test, and the core is compared against it |
| Model vs. the real PIO | Does the model behave like PIO? | The model and an independent RP2040 emulator run random programs and the official examples side by side. A real RP2040 settled questions the datasheet leaves open. One answer changed Mimic |
| Other people's decoders | Did we read the protocols right? | The waveforms go to sigrok's decoders, which nobody here wrote, and for Ethernet to the Linux kernel |
| **Lockstep** | Does the Verilog do what the model does? | The Verilog and the model run the same random programs, and *[architectural state is compared after every tested clock](../verif/lockstep/test_lockstep.py)*. CI runs 20 seeds of 5,000 cycles per storage mode. Local defaults are 20 seeds of 4,000 cycles, plus directed tests |
| Whole chip | Does it work through its actual pins? | 68 tests that only touch the pins, the way a real host would: load a UART over SPI, send a byte, watch it come out |
| **Gate level** | Does it still work after the tools turn the Verilog into gates? | All of them passed on the routed netlist. The earlier local gate rerun covered 38 |
| **Formal proof** | Which rules hold for all allowed inputs? | [Proofs for ten blocks](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344562) cover stated properties for inputs allowed by their assumptions |
| **Planted faults** | Would the tests notice a broken chip? | A tool changes one small thing at a time. In the final chip none of 2,327 planted faults that matters goes unnoticed. [All of them](../verif/mutation/final/README.md) |

Some terms from that table:

- **RTL** ("register transfer level") is the Verilog as we write it:
  registers and the logic between them.
- A **netlist** is what a synthesis tool makes from the RTL: a list of
  actual gates from the manufacturer's catalogue and the wires between them.
  A **gate-level simulation** runs the tests on that list.
- A **formal proof** does not run tests. A tool reasons about the circuit as
  a set of equations and shows that a stated property can never be violated,
  whatever the inputs.
- We also **plant faults**: deliberately break something and check that a
  test notices. A test that still passes on a broken design is not testing
  what we thought.

Details are in [verification.md](verification.md), and selected historical runs in
[verification-log.md](verification-log.md).

## 8. From Verilog to a chip

Turning the Verilog into something a factory can make is called **physical
design**. The steps, each done by a tool:

1. **Synthesis** turns the Verilog into gates from the factory's catalogue
   (the **standard-cell library**). Result: tens of thousands of cells.
2. **Placement** decides where on the silicon each cell goes.
3. **Routing** draws the metal wires that connect them.
4. **Checks** make sure the result can be built and will work.

The checks have names you will see everywhere in the other documents:

| Check | The question it answers |
| --- | --- |
| **DRC** (design rule check) | Can the factory physically make these shapes? (wires not too thin, not too close together, ...) |
| **LVS** (layout versus schematic) | Is the drawn layout the same circuit as the netlist? |
| **Timing** (also STA, static timing analysis) | Do signals arrive on time? See below |
| **Precheck** | Does the layout pass Tiny Tapeout's checks, including KLayout DRC? |

When all of them pass for a particular version of the design, we call that
version **signed off**.

**Timing in two sentences.** A signal leaves one flip-flop at a clock edge,
passes through gates and wires, and must reach the next flip-flop before the
next clock edge: this is the **setup** requirement, and the slowest such
path decides how fast the clock may run. It must also *not* arrive so fast
that it overwrites the value the next flip-flop is still capturing from the
previous edge: this is the **hold** requirement. **Slack** is the margin by
which a requirement is met; negative slack means it fails.

Transistors get faster or slower with temperature, voltage and
manufacturing variation, so timing is checked at several **corners**: a slow
one (hot, low voltage), a typical one and a fast one (cold, high voltage).
Setup is hardest in the slow corner, hold in the fast one.

The complete build of this source passed on December 29
(`gds` run 52417529541, commit `f891c23`).

| | |
| --- | --- |
| Cells | 669,470 µm² of cells occupy 55.41% of the core (54.64% of the die). Memory takes another 140,183 µm² (11.60% of the core). [area report](https://github.com/Tor1121/mimic/actions/runs/52523781171/job/162499549469) |
| Slowest path, slow corner | 19.854 ns, leaving 0.979368 ns to spare in a 20.833333 ns clock period. We chose 48 MHz because our [full-speed USB implementation](../sw/tests/test_usb_full_speed.py) uses four clock cycles per bit at 12 Mbit/s. The competition sets no clock target. |
| Hold slack, fast corner | 225.199 ps (a ps is a thousandth of a ns) |
| DRC, LVS, precheck | Passed. The layout check covers the whole chip. Its automatic stop is disabled globally. The replacement check found all 229,417 boxes inside SRAM and none naming Metal4. [Details](memory-waiver.md) |

**Wiring was the constraint.** The manufacturing process gives us only one layer of metal for
horizontal wires, in a block that is much wider than tall. Several early
versions fitted easily by area and could not be wired. That story, and what
fixed it, is section 6 of [architecture.md](architecture.md).

## 9. Where to go next

| If you want to... | Read |
| --- | --- |
| See it run on your own computer | [demo.md](demo.md) |
| See a new protocol built from nothing | [tutorial.md](tutorial.md) |
| Look up a word | [glossary.md](glossary.md) |
| Understand why the chip is built this way | [architecture.md](architecture.md) (each section starts with a plain summary) |
| Know exactly what an instruction does | [isa.md](isa.md) |
| Program the chip: every setting | [registers.md](registers.md) |
| Know what has been tested and how | [verification.md](verification.md) |
| Know what the owner decided and what the AI tools did | [ai-usage.md](ai-usage.md) |
| Know the current state of the project | [../STATUS.md](../STATUS.md) |

### What remains untested

Mimic has yet to be manufactured. The [board runs](verification.md#on-real-hardware)
used an FPGA, a programmable chip loaded with the design. The digital
simulations cannot tell us whether the pins meet USB electrical limits or
how a real cable will affect the signal. The [tour](tour.md#5-what-has-not-been-shown)
lists the limits of the hardware tests.
