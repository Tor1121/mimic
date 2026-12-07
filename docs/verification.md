# Verification

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

The plan has seven layers. This file records what each layer checks, what has
actually been run, and what is still missing. Numbers are from the runs
recorded at the bottom; rerun with the `make` target shown.

## Layers

| Layer | Question it answers | Independent of our own code? | Status |
| --- | --- | --- | --- |
| 1. Assembler vs `pioasm` | Do we encode instructions correctly? | Yes: the official Raspberry Pi assembler is the oracle | Done: every `.pio` file of pico-examples and of this repository, identical output |
| 2. Reference model tests | Does the model run real programs correctly, including the official ones unmodified, and does it do what `isa.md` says in the corners? | Partly: programs are Raspberry Pi's, waveforms are decoded by separate decoders | 465 software tests in all (Dec 6), the protocols written for this project among them; all 34 official programs |
| 3. Model vs rp2040js | Is the model PIO? | Yes: an emulator written by other people | 11.8 million instructions over 100,000 random programs, plus the 34 official example programs: no unexplained difference |
| 4. Lockstep, RTL vs model | Is the RTL the model, cycle for cycle? | n/a (equivalence) | Clean after every change to the RTL: 40 seeds of 5,000 cycles with flip-flop storage and 20 of 4,000 with the foundry's latch cell model; mutation-checked |
| 5. Whole chip through the pins | Does the SPI interface and top level work, in RTL and gates? | Same tests on a gate-level netlist with foundry cell models | 15 tests: RTL, a gate-level netlist, and the netlist that came out of place and route; through the SPI bus class that the board uses |
| 6. Formal properties | Do invariants hold for all inputs, not just the simulated ones? | Yes: a solver, not a test | FIFO pair, write sequencer and SPI block proven; pad merge and watchdog not started |
| 7. Latch enables in the netlist | Can a latch enable glitch, or its data move, after synthesis and place-and-route have had their way? | Yes: a script that reads the gate-level netlist, not the RTL | 2,725 latches pass on the sign-off build's netlist; three planted faults caught; runs on the final netlist in the `gds` workflow |

### 1. Assembler (`make sw`)

`sw/tests/test_asm_vs_pioasm.py` assembles every `.pio` file in the official
pico-examples tree (24 files, 34 programs) and our own examples with both
`pioasm` and `mimic-asm` and requires identical instruction words, wrap
points, origin, side-set settings and public symbols.

### 2. Reference model (`make sw`)

`sw/mimic/model.py` is a cycle-accurate model of the whole core, written
before the RTL. `test_model_programs.py` runs complete programs: UART transmit
(waveform decoded independently), UART transmit to receive across two machines
through the loopback, SPI loopback, a different program in each machine's memory, one load to all four, read-back
including one that wraps, the stall watchdog, and the joined 8-deep FIFO.

`test_official_examples.py` takes programs from the official pico-examples
tree as `pioasm` would emit them, configures the machine the way each
example's C init function does, and checks the pins with a checker that knows
the protocol and not the program: addition, hello, blink, the three
squarewaves, pwm, ws2812 and ws2812_parallel (decoded by pulse width), uart_tx
into uart_rx and uart_rx_mini on two machines, the four SPI programs (bytes
recovered from SCK and MOSI, chip select framing each byte), st7789_lcd,
manchester and differential manchester transmitter into receiver,
clocked_input, apa102_mini, and quadrature_encoder, which fills all 32 words
and must sit at address 0, beside another machine's program. With the two
I2C programs below that is 26 of the 34 official programs.

`test_official_examples_more.py` runs the other eight:

- the three IR programs together (carrier bursts, the NEC frame timer that
  triggers them through an IRQ flag, and the receiver), joined by a model of
  a demodulating IR receiver module: frames sent come back intact;
- one-wire against a model of a slave on an open-drain line: reset and
  presence detect, two command bytes written, four bytes read;
- HUB75 row select and output-enable pulse widths; HUB75 pixel data in three
  bit planes, the plane chosen by overwriting two instructions of the loaded
  program, as the example does;
- apa102_rgb555 (two 15-bit pixels per FIFO word, the ISR rotated to shift
  out). Its frames are checked against what the instructions produce, which
  agrees with rp2040js. That is not the frame table in the file's own
  header comment as we read it (brightness, then blue, green, red), and
  nothing in pico-examples uses the program, so the comment was not taken
  as the specification;
- the sub-step quadrature decoder (all 32 words, a jump table at origin 0,
  `mov pc` from the FIFO status): the step count follows the encoder in both
  directions.

**All 34 programs in pico-examples/pio run unmodified.**

`test_i2c.py` runs the official I2C master, driven by a line-for-line port of
its C driver, against an I2C slave model, with every transaction also decoded
from the SCL and SDA waveforms: write, read back, a missing slave, a bus scan,
and a slave that holds the clock low forever, with and without the watchdog.

`test_own_protocols.py` covers the programs written for this project
(`sw/examples`): a PS/2 receiver against a PS/2 device model, including a
frame abandoned half way, received with and without the watchdog (without it
every later frame is garbled); and a JTAG master against a model of an IEEE
1149.1 TAP that starts in an arbitrary state (reset, IDCODE, instruction and
data register scans, BYPASS). The device models are in `sw/mimic/peers.py`.

`test_crc.py` covers the CRC unit. A textbook shift register written in
the test is the reference, and ten published CRCs (USB's two, MODBUS, XMODEM,
CCITT-FALSE, CRC-32, CRC-32/MPEG-2, 1-Wire, SD commands, CAN) must give their
published check values, each with its own width, start value and bit order.
The rest are the unit's rules, one test each: bits shifted in count as well
as bits shifted out; `CRC_OK` accepts a good USB data packet and token and
rejects each with any one bit flipped, and a token under the wrong parameter
set; the CRC a program appends is the right one, bit for bit on the pin, and
sending it does not touch the OSR; machines that are not attached, and shifts
of more than one bit, do nothing; what can and cannot write the control
pins; that the unit belongs to the machine that switched it on. The two
example programs (`sw/examples/crc.pio`) then run as a pair through the
loopback: the receiver's verdict for a good packet and for five damaged ones.

`test_defined_behaviour.py` has one directed test for each numbered rule under
"Defined behaviour" in [isa.md](isa.md): the corners the datasheet leaves
open, where a silent change would break programs that rely on them.

### 3. Model against rp2040js (`make oracle`)

Layer 4 proves the RTL is the model. It cannot say whether the model is PIO.
For that the model is compared with [rp2040js](https://github.com/wokwi/rp2040js),
the RP2040 emulator behind Wokwi, whose PIO was written by other people from
the same datasheet. A misreading would have to be shared by both to get
through.

`verif/oracle/differential.py` runs one state machine on a random program in
both. rp2040js is not cycle accurate, so the comparison is per instruction:
after every completed instruction the two must agree on PC, X, Y, ISR, OSR,
both shift counters, how many TX words have been consumed, the IRQ flags, the
pin and direction latches, and every word pushed to RX. Programs, pin mapping,
thresholds, shift directions, wrap, side-set, the TX data and the pad activity
are random; `--examples` runs the official pico-examples programs instead,
with their own wrap and side-set settings and everything else random. The
environment (when data arrives, when a waited-for pin changes) follows one
fixed policy, implemented once in JavaScript and once in Python.

**What it found.** No error in the Mimic model. It found ten kinds of
disagreement, and each was settled by going back to the datasheet:

| Difference | Who follows the datasheet |
| --- | --- |
| `push iffull` / `pull ifempty` are only honoured by rp2040js when autopush / autopull is on | Mimic. The datasheet attaches no such condition |
| `pull` with autopull on and the OSR full: rp2040js pulls and loses the word | Mimic: "PULL is a no-op when the OSR is full". pico-sdk drains a FIFO with `out null, 32` for this reason |
| Background autopull: Mimic refills an empty OSR at once, rp2040js at the next OUT | Mimic (datasheet 3.5.4.2). Only visible to a program that reads the OSR in between, which the datasheet calls undefined |
| `out x, 32` leaves the OSR unchanged in rp2040js | Mimic: a shift by 32 leaves zero |
| A value given to EXEC with bits above 15 set runs nothing in rp2040js | Mimic: an instruction is 16 bits |
| `out pc` that had to wait for data: rp2040js also steps the PC; `out exec` that had to wait runs one instruction late | Mimic |
| `out pins` that had to wait for data, with side-set on the same pins: the OUT wins in rp2040js | Mimic: side-set has priority |
| A WAIT on pin 30 or 31 never completes in rp2040js | Neither is wrong: the RP2040 has 30 pins, Mimic's pin space is 32 |
| `mov pindirs`, `wait jmppin` | PIO version 1 (RP2350); rp2040js models version 0 |
| EXEC of an instruction that EXECs itself: rp2040js overflows its stack | Mimic runs it, one per cycle |

While reading rp2040js for this test, one rule in the model was re-read and
changed before the first run: PULL with autopull on used to be a no-op
whenever the OSR was not empty. It is now a no-op only when the OSR is full,
so a `pull` in the middle of a word still discards the rest of it, as it does
without autopull. This is our reading of one sentence in the datasheet and is
the first thing to check on real RP2040 hardware (see "Not done yet").

**How the differences are handled.** Two are corrected inside the emulator
wrapper and counted (the 32-bit OUT and the 16-bit EXEC). For the others, the
run is compared up to the instruction that would hit the difference and then
stopped, and the reason is counted. The summary prints how every run ended,
so the filter cannot hide anything: in the recorded run 56% of the random
programs ran their full 200 instructions, 42% were cut short by a known
difference after being compared up to that point, and the rest ended in a
state neither side can leave (starved of data or waiting on a pin that reads
a constant), which must and does happen at the same instruction in both.

**Programs by other people.** A second corpus, fetched at pinned commits by
`tools/fetch_third_party.sh`: the Raspberry Pi Debug Probe's SWD and baud
detection programs, Pico-PIO-USB's USB transmitter and receivers, and from
pico-extras I2S, PWM audio, S/PDIF, the SD card interface and the video
timing and scanline programs. 22 programs in 11 files. The assembler's output
is identical to `pioasm`'s on all of them, and 500,226 instructions over
3,000 random set-ups compare with rp2040js without an unexplained
difference. (One file in pico-extras, `control.pio`, is left out: `pioasm`
itself rejects it.) These are compared instruction by instruction.

One of them is also run against its protocol (`test_third_party.py`): the
Debug Probe's `probe.pio`, driven the way `probe.c` drives it (command words
taken with `out pc`), talks to a model of a Serial Wire Debug target on a
pulled-up line. It performs a line reset, reads the ID code, writes and
reads back two registers with parity and turnaround in both directions, and
gets no answer to a request with bad parity.

So is Pico-PIO-USB, on three machines: its transmitter (which takes line
states as jump addresses with `out pc, 2`, the NRZI coding and bit stuffing
done by the host, ported from its `pio_usb_ll_encode_tx_data`), its edge
detector and its NRZI decoder. A full-speed DATA0 packet with a run of ones
is sent on D+ and D-. A separate USB line decoder in the test samples the
wire, undoes NRZI and stuffing, and must find SYNC, the PID, the payload, a
correct CRC16 and a two-bit SE0; the receiver's FIFO must hold the same
bytes, with the start and end-of-packet flags set and no stuffing error.
The receive programs need both inputs inverted (a GPIO override on an
RP2040, `PAD_IN_INV` here) and the transmit FIFO is fed bytes (replicated
across the word by the RP2040's bus, and by Mimic's SPI interface). What the
test does not show is throughput: over SPI a host can keep a full-speed
transmitter fed only for packets that fit the FIFO; low speed is eight times
more forgiving.

**Is the checker alive?** Three bugs planted in the model (bit reversal made
the identity, relative IRQ numbers ignoring the machine number, the IN pin
rotation off by one) were each reported within 400 cases.

Honest limits: per instruction, not per cycle, so delay counts, the one-cycle
latency of flags and pins between machines and stall timing are not checked
here (the directed tests and real programs cover those). One state machine at
a time. And it is a comparison with another reading of the datasheet, not with
silicon.

### 4. Lockstep (`make lockstep`)

The RTL core and the model receive identical inputs every clock: random
instruction memory (including reserved encodings and pure noise), random
configuration, random pad activity, and random host traffic (FIFO reads and
writes, forced instructions, restarts, flag forcing, configuration and memory
rewrites while running). After every clock edge, every architectural register
must match: program counters, X, Y, ISR, OSR, both shift counters, delay
counter, pending-instruction state, watchdog and divider counters, FIFO
contents in order, IRQ flags, pad latches and sticky flags. The combinational
bus read data is compared every cycle for a random address.

The run also counts functional coverage and fails if any of these was never
seen: every opcode; a stall on each instruction that can stall; all 8 jump
conditions; all 4 wait sources; all 8 OUT and MOV destinations; autopull
refill; EXEC; a watchdog firing; a two-phase instruction in its second phase.

The line coder is covered the same way (its level and run count in each
machine are compared every clock), with two directed programs mixed into
the CRC profile: one that takes the CRC unit through a whole cycle (on,
data, send mode, off), and a bit loop of a one-bit shift and a counting
jump with short stuff lengths, so that stuff bits come due next to a
counting jump. The run fails if it never saw a decoded bit, a dropped stuff
bit, a bit dropped at the end of a packet, a coded bit sent, a stuff bit
sent, and a jump that did not count.

One seed in seven uses a stimulus profile aimed at the CRC unit: machines
attached to it, pin bases at its control pins, programs made mostly of
one-bit shifts, `set pins` and `jmp pin`, and host writes of polynomials and
residues the register can reach. The CRC register, its control bits and the
unit's registers are compared like everything else, and the run fails if it
never saw: the unit enabled, a data step, a step in send mode, `CRC_OK`
high, parameter set B in use, a shift by a machine that does not own the unit, and the
controls written by `set pins` and by side-set.

**Is the checker alive?** Four bugs were planted in the RTL one at a time.
Three were caught within 350 cycles. The fourth (dropping one term from the
autopull condition) survived, which showed that term to be redundant: it is
implied by another term in the same expression.

Honest limit: this proves RTL = model. It says nothing about whether the model
is right; that is what layers 1, 2 and 3 are for.

### 5. Whole chip (`make chip`, `make gl`)

`test/test.py` drives the pins only: a Python SPI master running the same host
library that drives the model. Tests: identity and reset values, instruction
memory round trip in one streamed transaction, UART transmit decoded from
`uo_out[4]`, UART loopback across two machines with 8-bit FIFO streaming, and
that an abandoned read pops nothing; 8 and 16-bit FIFO words in both
directions; and JTAG end to end (program loaded over SPI, the TAP model wired
to `uio[3:0]`, IDCODE read back through the FIFOs); and a DMX512 frame, the
program and driver of `docs/tutorial.md` as they are, decoded from
`uo_out[5]`; three machines relaying UART bytes through a FIFO link with
the host idle; a low-speed USB control read on uio[2] and uio[3], by a host
written from the specification with its clock a quarter of a percent off,
answered by the four state machines with the driver on SPI only reading the
request and queueing the answer; and the CRC unit: a packet whose CRC16 the chip appends,
decoded from `uo_out[5]`, then a good and two damaged packets received
through the loopback, with the verdict read from the IRQ flags; and a lighting desk
driving an LED strip (one machine sends DMX512, two linked machines receive
it through the loopback and send each level down a WS2812 line on
`uo_out[5]`, with the host idle). `make gl` synthesizes the chip with Yosys
to IHP cells and reruns the same tests on the netlist with the foundry's cell
models.

The host's SPI clock has nothing to do with the chip's clock, and the other
tests hide that: their SPI master moves its pins exactly on clock edges.
`spi_clock_at_any_phase` runs transactions with SCK half periods of 80, 83,
97 and 211 ns against the 20 ns clock (80 ns is the documented limit, clk/8),
each started at seven different points within the clock period. Run by hand
with faster clocks, the interface still works at every phase with a 60 ns
half period (clk/6) and fails at 50 ns (clk/5): the documented limit leaves
one clock of margin in each half period, in a simulation without pad or wire
delay. Metastability itself cannot be simulated this way; the inputs go
through two flip-flops (three for SCK) before anything uses them.

The SPI framing in these tests is `mimic.spi.SpiBus`, the class the board
next to the real chip uses (`sw/board/tt_demo.py`); only the function that
moves bytes differs (pin wiggling in the simulator, `machine.SoftSPI` on the
board). So the bytes that will reach silicon are produced by code that has
driven the RTL and the netlist.

**The board's code.** `sw/board/selftest.py` is the first thing to run on a
returned chip: identity, program memory read-back, UART loopback through two
machines. `sw/tests/test_board.py` runs it on the reference model behind the
SPI port, checks that it fails on a chip whose MISO is stuck and on one whose
loopback does not switch on, and then runs it under MicroPython (the unix
port) against the recorded SPI traffic: the host library, the SPI bus and the
self-test put byte for byte the same transactions on the wire as under
CPython (134 of them when this was written). What this does not cover is the dozen lines of `tt_demo.py` that
touch the board's SDK and `machine`; those cannot be run without the board.
`SpiModel`, which puts the reference model behind an SPI port for these
tests, works a transaction at a time; it is not a cycle-accurate model of
`mimic_spi.v`, which is checked by the whole-chip tests only.

### 6. Formal (`make formal`)

`src/mimic_fifo.v` carries its properties in an `ifdef FORMAL` block and
`verif/formal/fifo.sby` proves them by k-induction with SymbiYosys and Yices,
for every possible sequence of pushes, pops, flushes and join changes:

1. neither FIFO ever holds more than its depth, and a FIFO whose storage was
   joined to the other holds nothing;
2. the pointers stay inside the region their FIFO owns and agree with the count;
3. the two FIFOs never write the same word of the shared storage;
4. an arbitrary word pushed into either FIFO is still intact in the slot the
   read pointer will reach after exactly the words that were in front of it
   (order and integrity, whatever the other FIFO does in the meantime);
5. the empty flags agree with the counts.

Four cover statements show the interesting states are reachable (both FIFOs
full, a joined FIFO holding eight words, a tracked word reaching the head).
Three planted bugs (RX region placed on top of TX, an off-by-one in `full`,
a read pointer that does not wrap) each make the proof fail.

The only assumption is the one `mimic_core` guarantees: the join bits change
only in the cycle after a flush.

**The SPI block** (`verif/formal/spi.sby`, properties in
`verif/formal/spi_props.vh`). The whole-chip tests reach the SPI block only
with the transactions they happen to send, and nothing else models it. The
proof compares it, for all time, with a second description of the protocol
that is written from the pins' side and knows nothing of how the block is
built: it watches the raw SCK, chip select and MOSI and says what a
transaction means.

The master is any master that keeps the rules: mode 0, SCK low while chip
select moves, at least three clocks between any two changes of SCK or chip
select (the documented limit is four, SCK no faster than clk/8), MOSI
changing only while SCK is low. Everything else is left to the solver: how
long each phase of SCK lasts, where chip select rises (also in the middle of
a byte or a word), the bytes, the register contents, the FIFO word widths.
Proven by k-induction:

1. a write strobe comes once for every complete word, within three clocks of
   the SCK edge that completes it, with that word's address and data (a
   narrow word repeated to fill 32 bits), and at no other time;
2. a read strobe (the side effect: a FIFO pop) comes once for every word
   read, within three clocks of the SCK edge that takes the word's first
   bit, and at no other time; in particular a host that stops after the
   command byte has read nothing;
3. at every rising SCK edge MISO already carries the right bit: the status
   byte during the command, the register's content during a read (as it was
   before the side effect; a narrow FIFO word from the low or the top end as
   configured), zero during a write.

The proof needs to know that the block is the pin-side description two
clocks later, so the file also asserts that, register by register; those
assertions are proven along with the rest, not assumed. Assumptions beyond
the master's rules: chip select is high for four clocks after reset, the
word widths do not change during a transaction, and a register's content
changes only through a host access (which is what makes "the right bit"
well defined; a FIFO level that moves under a read is the model's and the
lockstep test's business).

`verif/formal/mutate_spi.py` asks whether the proof can fail. It plants
eleven faults in the block, one at a time (read strobe a bit late, narrow
write not repeated, bytes swapped, wrong word width for the program memory,
a stray write strobe, status byte not frozen, the SCK edge taken a
synchroniser stage early, and so on): the proof fails for every one. It
also runs the proof with the master allowed two clocks between edges, where
it fails (MISO is not ready in time), and with four, where it passes. That
agrees with the simulation above (works at clk/6, fails at clk/5) and says
why the documented limit of clk/8 has a clock to spare in each half period.
Three cover statements show that the rules permit traffic (a read strobe, a
one-byte FIFO write, a byte read back); two deeper ones (a whole 32-bit word
written, and one read) need a search some 250 clocks deep and are a separate
task, `deep`, run by hand: both were reached, at clocks 242 and 245, in 43
minutes.

## Not done yet

- The few rules that rest on our reading of the datasheet (PULL under
  autopull, background refill, IN with autopush and a full FIFO) checked on a
  real RP2040. `verif/silicon/pio_corner_cases.py` is a MicroPython script
  that asks a Pico each question and prints where it differs from the model.
  It has been written but not yet run on hardware.
- Formal properties for the rest: the pad merge, the watchdog (always fires
  within its bound).
- sigrok protocol decoders as oracles for UART, SPI and I2C waveforms (the
  decoders used now were written for this project).
- More protocols: CAN framing, a USB device that answers.
- Metastability and pad delays on the SPI pins: the proof and the tests work
  on sampled values.
- The lockstep test covers the core at the register bus, not through SPI;
  the SPI block is covered by its proof and the whole-chip tests.

### 7. Latch enables (`make latches`)

Host-written state is in latches (`docs/architecture.md`), and a latch is
only as safe as its enable. `verif/netlist/check_latches.py` reads a flat
gate-level netlist and walks the fan-in of every latch back to flip-flops.
It requires that each enable depends on the sequencer's `sw_go` flip-flop
through paths of one polarity with no XOR and no multiplexer select (so one
edge of `sw_go` makes at most one edge of the enable), and otherwise only on
a small set of flip-flops (the address registers); that every data input
comes from one 32-bit register of flip-flops; and that all latch resets are
one signal. On the Yosys netlist: 2,554 latches, 154 distinct enables, 16
address flip-flops, 32 data flip-flops, pass. Three planted faults (an
enable taken from an unrelated net, an XOR in front of an enable, data taken
from elsewhere) are each reported.

What it does not show is that the address and data registers hold still
while `sw_go` is high and for a clock on either side. That is a property of
the sequencer, `src/mimic_seq.v`, and it is proven by induction
(`verif/formal/seq.sby`, part of `make formal`): nothing a latch sees moves
at the edge that opens it or at the edge that closes it; the enable is one
clock long and always follows a set-up clock; a set-up clock carries exactly
the write that was accepted. A sequencer that accepts a write during
`sw_go` fails the proof. Together: the proof says the inputs are still, the
netlist check says the enable is a clean function of them, and lockstep
with the cell model says the chip then behaves like the model.

## Recorded runs

| Date | Target | Result |
| --- | --- | --- |
| 2026-12-01 | assembler vs pioasm | 28 files (24 official with 34 programs, 4 ours) identical |
| 2026-12-01 | model tests | 6 passed |
| 2026-12-01 | lockstep, 40 seeds x 5000 cycles | 203,505 cycles, 0 mismatches, no coverage holes |
| 2026-12-02 | after the storage redesign: lockstep, 40 seeds x 5000 cycles, flip-flop storage | 218,290 cycles, 0 mismatches |
| 2026-12-02 | the same with the IHP latch cell model (`STORAGE=latch`) | 218,290 cycles, 0 mismatches |
| 2026-12-02 | model vs rp2040js, 100,000 random programs (seed 1) | 11,801,645 instructions, no unexplained difference |
| 2026-12-02 | model vs rp2040js, official examples, 2,000 cases | 358,829 instructions, no unexplained difference |
| 2026-12-02 | software tests; whole chip, RTL and gate level with latch cells; FIFO proof | 81 passed; 7/7 and 7/7; proven |
| 2026-12-02 | software tests with the remaining eight official programs | 87 passed |
| 2026-12-02 | Debug Probe SWD program against an SWD target model | 88 software tests passed |
| 2026-12-02 | Pico-PIO-USB: a full-speed packet sent, decoded from the wire, and received | 89 software tests passed |
| 2026-12-06 | DMX512 receiver (`dmx_rx.pio`) and the host-free bridge from DMX512 to a WS2812 strip (two linked machines, 21 and 4 instructions): the receiver against a modelled desk (frames with other start codes skipped, a slot before any break ignored, the desk's clock 2% off either way); the bridge with our LED program and with the official `ws2812.pio` unmodified (bytes, pauses inside a frame under 35 us, between frames over 148 us); a desk that pauses between slots (the strip latches early: the documented limit); desk, bridge and strip on one chip through the loopback; no change to the RTL | 329 software tests passed (10 new); whole-chip test `dmx_to_led_strip` passes on the RTL, on the Yosys netlist and, with the other thirteen, on the sign-off build's netlist (`gl_retest` run 47663469452, 14/14) |
| 2026-12-06 | Sign-off build with Ethernet sending (commit aee6edc, density 42, `gds` run 47645219092): build, precheck, gate-level test on the flow's netlist, latch check; the gate-level test again on that netlist with the rewritten USB programs (`gl_retest` run 47661063586) | all jobs passed; 13/13; 2,725 latches, passes; 13/13 |
| 2026-12-06 | USB device against what a real set-up does to it, on the model. (1) A line as bad as USB 2.0 allows at low speed: the modelled host's edges moved (first bit, last bit before the end of packet, random jitter). (2) Real time scales: the driver looking once a millisecond, 10 ms resets, keep-alives. The programs as they stood failed both: packets lost with the last bit 208 ns long or edges 83 ns from where the one before puts them; and a SETUP lost when the driver had not yet read the request before it (six words for a FIFO of four). All four programs rewritten (receivers get in step on the second bit; the sending machine at two ticks a bit and the handshake machine at four; the data machine passes on payload and token only); the driver gives machine 0 a new address before the status stage and reads the pins once more before it calls a reset; no change to the RTL | 319 software tests passed (139 on the USB device). Enumeration passes with the last bit up to 458 ns long, edges up to 125 ns off, the first bit 83 ns wide or narrow, 48 of 48 times with all three at or beyond the allowed limits, with a packet beginning on each of the eight clocks of a tick, and with the driver looking every 1, 2.3 and 4.1 ms at real reset and recovery times. Answers start 2.9 to 4.8 bit times after the host's packet on a clean line, 2.4 to 4.5 over enumerations with the last bit up to 458 ns long (allowed: 2 to 6.5; one version on the way answered after 1.995). The figures are made by `sw/tests/usb_margins.py`. 22 planted faults (17 in the driver, 5 in the programs): 20 caught, the other 2 invisible to a host. `usb_control_read` passes on the RTL and on the Yosys netlist |
| 2026-12-06 | Complete build of the design with `LEVELS` (branch `can`, commit d9a9f7c, density 42, `gds` run 47680974386): build, precheck, gate-level test on the flow's netlist, latch check, viewer | every job passed; routing, Magic DRC and LVS clean; no antenna, setup or hold violation; 562,896 um^2 of cells (46.6%), wire 3.11 m, overflow 552; slow path 27.4 ns, hold slack 125 ps (fast corner); slew 0, cap 1; gate-level test 15/15, `can_node` among them; 2,726 latches |
| 2026-12-07 | Logic analyser, a program only (no change to `src/`): `in pins, N` wrapped onto itself, a trigger of one or two WAITs, the FIFO links as memory ([logic-analyser.md](logic-analyser.md)). On the model: every sample compared with a pattern that differs at every clock (1 to 32 pins, 0 to 3 relays, dividers with and without a fraction); triggers to the clock; a UART and an I2C transfer recorded and decoded from the recording; a slow host through the SPI port | 72 tests passed; 20 of 20 planted faults caught (`sw/tests/plant_la_faults.py`). Found on the way: a relay passes a word every two clocks, so more than sixteen pins at every clock would lose samples through relays; the driver refuses it and a test shows the loss. Model only so far: no whole-chip test |
| 2026-12-07 | Two targets, programs only (no change to `src/`). SPI target (`spi_target.pio`, 22 instructions, one machine; the stall watchdog looks at chip select): a modelled controller at fourteen clock rates, pauses, transfers cut short, chip select falling at every moment against the watchdog, and the chip's own controller through the loopback. I2C target (`i2c_target.pio`, three machines): the controller is the official `i2c.pio` on the fourth machine over two modelled wires, with a decoder on the wires; bytes both ways, a repeated START, other addresses, clock rates | 25 and 16 tests passed. Three faults found by tests on the way: a clock edge lost when the watchdog fired just before it; a cut-short byte carried on with when chip select fell in the clock the watchdog fired; the first address bit taken twice because SCL is still high at a START. Model only so far: no whole-chip test of either |
| 2026-12-06 | Sign-off build of `main` after the merge (commit 89159bf, density 42, `gds` run 47703655657): build, precheck, gate-level test on the flow's netlist, latch check, viewer | every job passed; the figures are those of the branch build above to the last digit (562,896 um^2, overflow 552, wire 3.11 m, slow path 27.4 ns, hold slack 125 ps); gate-level test 15/15; 2,726 latches |
| 2026-12-06 | CAN. `CODER_CTRL.LEVELS` in model and RTL (stuffing on equal levels of either kind); a node on three machines (`can.pio`: transmitter 21 instructions, arbiter 10, receiver 31) with its driver; a second node written from the CAN 2.0 specification as the other end of the bus (`peers_can.py`: any clock rate, arbitrates, follows edges). Frames of every length both ways, a stuff bit at each change of loop, a wrong CRC, a 29-bit identifier, joining in the middle of a frame, a bus stuck low, the other clock off, a slow transceiver, both nodes starting in the same bit with either outcome | 465 software tests passed (54 on the node, 12 on the setting). Lockstep 40 seeds x 5,000 cycles (218,569 compared) and 20 x 4,000 with the latch cell: clean, the two new coverage items reached. Whole chip, fifteen tests with `can_node`: RTL and Yosys netlist. Lint clean. Receiving tolerates the other node's clock at +-1% (250 kbit/s), +-0.6% (500 kbit/s), +-0.3% (1 Mbit/s); sending at +-1% |
| 2026-12-06 | Place and route with `LEVELS`, sign-off flow: quick builds to global routing at densities 40, 42, 44, 46 (explore run 47667305184) and full builds through Magic DRC at 40, 42, 44 (run 47669276994) | overflow 504 / 552 / 895 / 2,340; 40: one hold violation (-4 ps, fast corner); **42: clean**, 562,900 um^2 of cells, wire 3.11 m, slow path 27.4 ns, hold slack 125 ps, slew 0, cap 1; 44: clean, 27.8 ns, hold slack 54 ps, slew 7 |
| 2026-12-06 | Ethernet: link pulses between frames (the stall watchdog at 2^18 ticks sends machine 3 through five instructions; programs and driver only) and `sw/board/eth_demo.py`, a UDP packet a second. Run against the simulated FPGA wrapper the demo showed a fault in `ethernet_tx`: the unsent part of a frame's last word led the next frame (every frame whose length is not a multiple of four, when another follows). The shift register is now emptied after each frame; no change to the RTL | 398 software tests passed: pulse shape (TD+ high for two clocks, then the pair let go) and spacing (2^18 clocks: 13.1 ms at 20 MHz), a frame started at fifty moments around a pulse, seven frames of awkward lengths in a row. Whole-chip test `ethernet_frame`, with pulses before and after its frame, passes on the RTL and on the Yosys netlist. FPGA wrapper simulation, three tests: self-test, USB enumeration, and two UDP packets decoded from the header pins down to their text. The fourteen whole-chip tests pass on the sign-off build's netlist (`gl_retest` run 47692679000; run 47690415232 for the commit before) |
| 2026-12-06 | The FPGA wrapper simulated (`flow/fpga/de10_standard/sim`: `de10_mimic.v` with the chip's Verilog, a stand-in PLL, the header's pins) with the board's own scripts over SPI: `selftest.py`, and `usb_demo.py` against the modelled computer with the pull-up on a pad. The second failed at first: with register accesses as long as SPI makes them the driver's three looks at the pins fell on ends of packet, and it took them for a bus reset in the middle of an enumeration. `usb_data` now raises IRQ flag 4 whenever a packet has ended (26 instructions) and `reset_seen()` asks for two looks five bit times apart with no packet ended between; no change to the RTL | 345 software tests passed, among them the driver's looks placed on two and three ends of packet in a row, a reset looked at from every moment, keep-alives. Wrapper: self-test passes; the computer reads the device's descriptors, sets address and configuration (12 of 12 transfers), answers 2 to 6.5 bit times. Line margins and answer times unchanged (48 of 48 corners; driver every 1, 2.3 and 4.1 ms). `usb_control_read` passes on the RTL and on the Yosys netlist. 26 planted faults (18 driver, 8 programs): 24 caught, 2 invisible to a host. The wrapper simulation runs in the `verify` workflow |
| 2026-12-06 | USB sending program, a fault from the day it was written: a data packet whose payload ends in six ones (a last byte of 0xFC and up) went out with fifteen CRC bits, because the instruction between the last payload bit and the CRC loop was not a counting jump and the stuff bit took a turn of the loop. Found through a CAN transmitter built the same way (experiment branch). `usb_in` rewritten (32 instructions; the first word carries fifteen header bits, so every packet has a second word and one readiness test is enough); new test `test_a_payload_may_end_in_any_bits` (a hundred payloads); no change to the RTL | 330 software tests passed. Line margins unchanged (last bit to 458 ns, edges to 125 ns between neighbours, first bit 83 ns; 48 of 48 at the limits together; driver every 1, 2.3 and 4.1 ms at real time scales). Answers: ACK 2.9 to 3.3, data 2.9 to 3.0, NAK 4.0 to 4.3, STALL 4.3 to 4.5 bit times; 2.4 to 4.9 with the last bit up to 458 ns long. 22 planted faults (16 in the driver, 6 in the programs, undoing this fix among them): 20 caught, 2 invisible to a host. `usb_control_read` passes on the RTL and on the Yosys netlist; the fourteen whole-chip tests pass on the sign-off build's netlist (`gl_retest` run 47675976211) |
| 2026-12-06 | Place and route of the Ethernet branch (commit 7ab89af) with the sign-off flow: full builds at densities 42, 44, 46, 48, 52, 54 (explore runs 47619906067, 47622800547), quick builds to global routing at 44, 50, 58 and with the setting tied off at 52, 54 (run 47621353293) | clean through Magic DRC at 42, 44 and 48; detailed routing stopped (DRT-0218) at 46, 52, 54; overflow 664 / 627 at 42 / 44 and 9,652 to 11,899 from 46 up; tied off: 1,845 and 2,136 |
| 2026-12-06 | The Manchester setting reworked to use the instruction's pin-write path (after the first version's place and route: overflow 8,396 to 13,114, two of three builds stopped in detailed routing): everything of the row below again | 274 software tests passed; lockstep clean, 218,569 and 89,319 cycles, second halves seen 95 and 10 times; whole chip 13/13 on RTL and 13/13 at gate level; latch check passes; lint clean; 440,300 um^2 in synthesis |
| 2026-12-06 | 10BASE-T sending (branch `eth`): `CODER_CTRL.MANCH` in model and RTL, `ethernet_tx.pio`, the driver. Frames of 60 to 144 bytes decoded from the model's pins (two clocks a bit, opposite halves, preamble, data, CRC against `zlib.crc32`); one frame loaded over SPI on the RTL and on the Yosys netlist; lockstep 40 x 5,000 and, with the latch cell, 20 x 4,000, the setting random; latch check; lint | 274 software tests passed; whole chip 13/13 on RTL and 13/13 at gate level; lockstep clean, 218,569 and 89,319 cycles, second halves of Manchester bits seen 119 and 11 times; passes; clean |
| 2026-12-06 | Sign-off build with the status flag (commit 325aa3c, density 54, `gds` run 47596298458): build, precheck, gate-level test on the flow's netlist, latch check | all jobs passed; 12/12; passes |
| 2026-12-05 | `SMx_EXTCTRL.STATIRQ` (STATUS held by an IRQ flag) in model and RTL, used by the USB device for "a token ends the transfer before it" and for STALL: software tests; lockstep 40 seeds x 5,000 with flip-flop storage and 20 x 4,000 with the latch cell, the option and its flag chosen at random; whole chip on RTL and on the Yosys netlist; latch check; lint; sixteen faults planted in the driver and each of the two new instructions of the token program removed | 264 passed; clean, 218,569 cycles compared, STATUS read as all-ones because of the flag alone 39 times (22 with latches); 12/12 and 12/12; passes; clean; fourteen caught and two that no host can see; tests fail without either instruction |
| 2026-12-05 | Sign-off build with the USB units (commit ae78e72, `gds` run 47524402088): build, precheck, gate-level test on the flow's netlist, latch check; the gate-level test again on that netlist with the changed USB driver (`gl_retest` run 47544459234) | all jobs passed; 12/12; 2,712 latches, check passes; 12/12 |
| 2026-12-05 | USB enumeration on the model: endpoint 0 from the far side of SPI (`usb_device.Control`) against a host that resets, reads descriptors, sets the address and a configuration and leaves two transfers unfinished; the address changed at forty moments around a packet's end; a read ended early at six polling phases; thirteen faults planted in the driver (`sw/tests/plant_usb_faults.py`); the whole-chip control read on the RTL with the changed driver | 260 passed; of the thirteen faults eleven make a test fail, and two change nothing a host can see (an extra empty packet that is dropped at the next SETUP; a queued packet kept over a reset, dropped at the next SETUP); passes |
| 2026-12-05 | USB device: programs as an example file with a driver; a host that reacts; software tests; whole chip on RTL and Yosys gate level, with `usb_control_read` | 211 passed (44 on the USB device: 39 on fixed sequences, the driver's tokens against the host's, a control read at three clock offsets); 12/12 and 12/12 |
| 2026-12-05 | Line coder (per machine), the uncounted jump, pin 27: software tests incl. the USB device on the model; emulator comparison (seed 13, 1,500 programs); lockstep 40 x 5000 and 20 x 4000 with latch cells; whole chip on RTL and gate level; latch check; lint | 206 passed; no unexplained difference; 218,512 and 89,256 cycles, 0 mismatches (the first short run failed: when a coder restarts and shifts in the same clock, the model let the shift win and the RTL the restart; model changed), coverage: 709 received bits, 132 stuff bits and 484 end-of-packet bits dropped, 2,126 bits and 59 stuff bits sent, 71 uncounted jumps; 11/11 and 11/11; passes; 0 warnings |
| 2026-12-05 | CRC unit with an owner: software tests; emulator comparison (seed 9, 1,500 programs); lockstep 40 x 5000 and 20 x 4000 with latch cells; whole chip on RTL and gate level; latch check; lint | 206 passed; no unexplained difference; 0 mismatches, 2,302 data steps and 3,155 shifts by machines that did not own the unit; 11/11 and 11/11; passes; 0 warnings |
| 2026-12-05 | EDGESYNC: software tests; emulator comparison (seed 7, 1,500 programs); lockstep 40 x 5000 and 20 x 4000 with latch cells; whole chip on RTL and gate level; latch check; lint | 206 passed; no unexplained difference; 218,482 cycles and the latch run, 0 mismatches, 7,434 divider restarts on edges compared (the first run failed: the model read the pad drive state a clock late; fixed in the model); 11/11 and 11/11; passes; 0 warnings |
| 2026-12-05 | FIFO link as a chain, with the CRC unit: software tests; emulator comparison (seed 11, 2,000 programs); lockstep 40 x 5000 and 20 x 4000 with latch cells, each with the linked-pipelines test; whole chip on RTL and Yosys gate level; latch check; lint; formal | 134 passed; no unexplained difference; 218,566 and 89,325 cycles, 0 mismatches, no coverage holes, 3,050 and 1,123 words moved by links; 11/11 and 11/11; passes; 0 warnings; all proofs pass, 11 planted faults caught |
| 2026-12-05 | CRC unit: software tests; emulator comparison with the unit present (seeds 3 and 11, 3,500 programs); lockstep 40 x 5000 and 20 x 4000 with latch cells; whole chip on RTL and Yosys gate level; latch check; lint | 133 passed; no unexplained difference; 218,566 and 89,325 cycles, 0 mismatches, no coverage holes; 11/11 and 11/11; passes (159 enables); 0 warnings |
| 2026-12-04 | formal, SPI block | proof by k-induction passed (depth 10); 3 of 3 quick covers reached, 2 of 2 deep ones (43 minutes); 11 of 11 planted faults fail the proof; fails at a two-clock half period, passes at four; the same in CI except the deep covers |
| 2026-12-03 | DMX512 (tutorial), SPI bus shared with the board, board self-test incl. under MicroPython 1.22 | 98 software tests passed; whole chip 9/9 on RTL and 9/9 on the Yosys gate-level netlist; latch check passes |
| 2026-12-03 | SPI with SCK unrelated to the clock: half periods 80, 83, 97, 211 ns x 7 phases; by hand 70 and 60 ns | all pass; 50 ns fails at 4 of 7 phases, 45 and 40 ns at all |
| 2026-12-02 | third-party corpus (22 programs): assembler vs pioasm; model vs rp2040js, 3,000 cases | identical; 500,226 instructions, no unexplained difference |
| 2026-12-01 | everything above, from a clean clone | lint 0 warnings; 34 software tests; lockstep 81,756 cycles; chip 5/5; gate level 5/5 |
| 2026-12-01 | mutation check | 3 of 4 mutants killed, 1 equivalent |
| 2026-12-01 | whole chip, RTL | 5 passed |
| 2026-12-01 | whole chip, Yosys gate level | 5 passed |
| 2026-12-01 | PULL rule changed; lockstep, 40 seeds x 5000 cycles | 203,505 cycles, 0 mismatches, no coverage holes |
| 2026-12-01 | model vs rp2040js 1.4.3, seeds 11 to 14, 25,000 random programs each | 11,810,835 instructions compared, 0 unexplained differences |
| 2026-12-01 | model vs rp2040js, 34 official example programs x 100 random configurations | 613,667 instructions compared, 0 unexplained differences |
| 2026-12-01 | mutation check of the rp2040js comparison | 3 of 3 planted model bugs reported |
| 2026-12-01 | model tests incl. defined-behaviour rules | 15 passed |
| 2026-12-01 | delay of host-written instructions honoured; pad overrides; narrow FIFO words: lint, lockstep 40 x 5000 | 0 warnings; 203,529 cycles, 0 mismatches, no coverage holes |
| 2026-12-01 | software tests (28 assembler, 36 model incl. 16 official-example and 5 I2C) | 64 passed |
| 2026-12-01 | whole chip, RTL and Yosys gate level | 6 passed, 6 passed |
| 2026-12-01 | model vs rp2040js after the changes, seed 21, 5,000 programs | 570,094 instructions, 0 unexplained differences |
| 2026-12-01 | software tests (30 assembler, 47 model) | 77 passed |
| 2026-12-01 | whole chip incl. JTAG, RTL and Yosys gate level | 7 passed, 7 passed |
| 2026-12-01 | `verify` workflow on GitHub's runners (clean machine) | 64 software tests, 1,199,922 instructions vs rp2040js, lockstep 101,765 cycles: all clean |
| 2026-12-01 | formal, FIFO pair | proof by k-induction passed; 4 of 4 covers reached; 3 of 3 planted bugs fail the proof |
