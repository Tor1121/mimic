# Verification

**We planted every small fault that our tool can make in the final chip, 2,327 of them, and none that matters goes unnoticed.**
The routed circuit is proven equal to the Verilog for every input and every state. The model matches a real
Pico in 14,414 of 14,414 programs and cases, with [one setting](registers.md) on.

*New here? [start-here.md](start-here.md) explains the ideas first, and the [glossary](glossary.md) defines the terms.*

> **In short.** A chip cannot be patched after it is made, so the question
> this page answers is: *how do we know it is right?* There are nine
> layers of checking, each answering one question, and wherever possible
> the judge is something we did not write: Raspberry Pi's assembler, an
> emulator of the real chip, a real Pico, sigrok's decoders, the Linux
> kernel, a mathematical solver. Layer 8 turns the question round: a tool
> plants small faults in the Verilog, one at a time, to see whether the
> other layers notice. Pin tests now catch errors the old checks missed
> when they ran out of time. Layer 9 checks what reaches the chip.
> The netlist that is laid out is proved to be the circuit of the Verilog.

How to read this page: the table below is the whole story in nine rows.
Each layer then has its own section, which starts with a short summary
and ends with what that layer does *not* show. [Selected historical runs](verification-log.md) give dates and results.
The [check guide](check-it-yourself.md) separates local targets from
checks that need saved artifacts or a board.

Three words used throughout:

- The **model** is a description of the chip in Python
  (`sw/mimic/model.py`), written before the Verilog. It says what the chip
  does on every clock.
- The **RTL** is the Verilog in `src/`, the description the chip is built
  from.
- A **netlist** is the chip as a list of gates, after a tool has turned
  the RTL into cells of the manufacturing process.

## Layers

| Layer | Question it answers | Independent of our own code? | Status |
| --- | --- | --- | --- |
| 1. Assembler vs `pioasm` | Do we encode instructions correctly? | Yes: the official Raspberry Pi assembler is the oracle | Identical instruction words and metadata in the official example tree and `sw/examples/*.pio`. [Separate comparison for the extra 22](check-it-yourself.md#pico-programs) |
| 2. Reference model tests | Does the model run real programs correctly, including the official ones unmodified, and does it do what `isa.md` says in the corners? | Partly: programs are Raspberry Pi's, waveforms are decoded by separate decoders | All 34 official programs, the protocols written for this project, and [all 40 invented protocols](invented.md) work on the model |
| 3. Model vs rp2040js, and a real RP2040 | Is the model PIO? | Yes: an emulator written by other people, and the silicon itself: six open questions, 300 random programs, then 14,414 programs and cases compared clock by clock | No unexplained difference over 11.8 million compared instructions in 100,000 random programs or in the 34 official examples. About 42% of random runs stopped at a known difference. With [one setting](registers.md#pio_compat) on, the model matches a real Pico in all 14,414 cases |
| 4. Lockstep, RTL vs model | Do core states agree on each tested clock? [Job](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344482) | Random comparison at the register bus | Both storage modes use 20 seeds of 5,000 cycles in CI and 20 seeds of 4,000 cycles locally by default. The optional long run uses 40 seeds of 5,000 cycles. Protocol replay compares external signals separately |
| 5. Whole chip through the pins | Does the SPI interface and top level work, in RTL and gates? | Same tests on a gate-level netlist with foundry cell models | 68 tests (27 + 15 `test_store_chip.py` + 4 `filter_frames.py` + 12 `test_experiment.py` + 10 for this month's additions) passed on RTL and the routed netlist. The December 14 local gate rerun covered 38 |
| 6. Formal properties | Do the stated properties hold for all inputs allowed by each proof? | Yes: a solver, not a test | [Proof job for ten blocks](https://github.com/Tor1121/mimic/actions/runs/52457857280/job/162279344562) including the FIFO pair, the write sequencer, the SPI block, the stall watchdog, the reset synchroniser, the store's engine, the configuration latches, the CRC unit, the Manchester receiver and a machine's control |
| 7. Latch enables in the netlist | Can a latch enable glitch, or its data move, after synthesis and place-and-route have had their way? | Yes: a script that reads the gate-level netlist, not the RTL | 3,161 latches pass on the netlist of the current build; three planted faults caught; runs on the final netlist in the `gds` workflow |
| 8. Faults planted in the Verilog | Would the checks notice a fault? | A tool picks each small change to the circuit | In the final chip the checks notice every planted fault that matters: 2,232 caught, 80 proven harmless, 15 do not build. [Results](../verif/mutation/final/README.md) |
| 9. The routed netlist against the Verilog | Does the routed netlist compute the same next state and outputs as the RTL? | Yes: ABC's equivalence checker, on the library's own description of each cell | Equivalent for every input and every state: 21,083 outputs over 6,085 inputs; all 3,161 latches and all 2,825 flip-flops accounted for; a netlist with one gate changed fails |

### 1. Assembler (`make sw`)

> **In short.** A program is text; the chip runs numbers. If our assembler
> turned the text into the wrong numbers, every test after it would be
> testing the wrong program. So its output is compared, word for word,
> with the official assembler's.

[test_asm_vs_pioasm.py](../sw/tests/test_asm_vs_pioasm.py) assembles every `.pio` file in the official
pico-examples tree (24 files, 34 programs) and our own examples with both
`pioasm` and `mimic-asm` and requires identical instruction words, wrap
points, origin, side-set settings and public symbols.
It also tries each of the assembler's 55 own words as a name on both
tools ([isa.md](isa.md), "Some words cannot be names").

### 2. Reference model (`make sw`)

> **In short.** The model is run on real programs, and what comes out of
> its pins is read by something that knows the *protocol* and not the
> program: a UART decoder, an I2C device, a USB host. All 34 of Raspberry
> Pi's example programs run unchanged. We check **64 wire families**.
> Sigrok reads **24** of those and all **39** [device protocols](protocols.md#device-trials-on-december-18),
> from the first [19 distinct device protocols](protocols.md#device-roles-and-replies) through **34** device protocols on December 17 to the latest [device trials](protocols.md#device-trials-on-december-18).
> For Ethernet the other end is the Linux kernel.

`sw/mimic/model.py` is a cycle-accurate model of the whole core, written
before the RTL. [test_model_programs.py](../sw/tests/test_model_programs.py) runs complete programs: UART transmit
(waveform decoded independently), UART transmit to receive across two machines
through the loopback, SPI loopback, a different program in each machine's memory, one load to all four, read-back
including one that wraps, the stall watchdog, and the joined 8-deep FIFO.

[test_official_examples.py](../sw/tests/test_official_examples.py) takes programs from the official pico-examples
tree as `pioasm` would emit them, configures the machine the way each
example's C init function does, and checks the pins with a checker that knows
the protocol and not the program: addition, hello, blink, the three
squarewaves, pwm, ws2812 and ws2812_parallel (decoded by pulse width), uart_tx
into uart_rx and uart_rx_mini on two machines, the four SPI programs (bytes
recovered from SCK and MOSI, chip select framing each byte), st7789_lcd,
manchester and differential manchester transmitter into receiver,
clocked_input, apa102_mini, and quadrature_encoder, which occupies 24 words
and must sit at address 0, beside another machine's program. With the two
I2C programs below that is 26 of the 34 official programs.

[test_official_examples_more.py](../sw/tests/test_official_examples_more.py) runs the other eight:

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

[test_i2c.py](../sw/tests/test_i2c.py) runs the official I2C master, driven by a line-for-line port of
its C driver, against an I2C slave model, with every transaction also decoded
from the SCL and SDA waveforms: write, read back, a missing slave, a bus scan,
and a slave that holds the clock low forever, with and without the watchdog.

[test_own_protocols.py](../sw/tests/test_own_protocols.py) covers the programs written for this project
(`sw/examples`): a PS/2 receiver against a PS/2 device model, including a
frame abandoned half way, received with and without the watchdog (without it
every later frame is garbled); and a JTAG master against a model of an IEEE
1149.1 TAP that starts in an arbitrary state (reset, IDCODE, instruction and
data register scans, BYPASS). The device models are in `sw/mimic/peers.py`.

`test_onewire_device.py` covers the chip as a 1-Wire device
(`sw/examples/onewire_device.pio`). The other end is Raspberry Pi's own
1-Wire master program on another machine of the same chip, driven as its C
library drives it, on one modelled wire with a pull-up: reset, presence,
READ ROM, the 64-bit code, a reset in the middle of the code and in the
middle of a command, a master that pauses a millisecond between bits, a
wire shorted for two milliseconds. One master is one master, though, and a
device has to take whatever the protocol allows. So a second master, made
of nothing but a list of lows on the wire, finds each limit and the test
pins it to the clock: the presence pulse (37 us after the reset, 120 us
long), the answer in a read slot (low until 34 us), how long a low is
still a 1 (under 27 us), how close two slots may be (36 us; the protocol's
least is 61), how soon the code may be asked for (at once), and how long a
low is a reset (259 us, or 287 in the middle of a command). Two limits are
short of the protocol's: after a 0 the wire must rest 2 us, where 1 is
allowed, and a master's low after such a rest must last 2 us, where 1 is
allowed.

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

[test_defined_behaviour.py](../sw/tests/test_defined_behaviour.py) has one directed test for each numbered rule under
"Defined behaviour" in [isa.md](isa.md): the corners the datasheet leaves
open, where a silent change would break programs that rely on them. Three
more tests there hold what an `out` does at the end of a FIFO word.

**A decoder nobody here wrote.** The decoders and device models used above
were written for this project from the specifications, so a misreading
could sit on both sides of a test. **Outside decoders read 24 families.**
[The first suite](../sw/tests/test_sigrok.py) checks 15 families counting
both roles once. [Five more](../sw/tests/test_more_protocols.py) are MIDI,
Modbus, LIN, DALI and Wiegand. Four have separate checks for
[MDIO](../sw/tests/test_mdio.py), [AM2302](../sw/tests/test_am2302.py),
[EM4100](../sw/tests/test_em4100.py) and [RC5](../sw/tests/test_rc5.py).
The tests compare decoded fields with the expected traffic.
[protocols.md](protocols.md#read-by-a-decoder-nobody-here-wrote) has the
table and what sigrok's decoders could not do. The waveforms are still the
model's, not a real wire's.

**An operating system as the other end.** For Ethernet there is no sigrok
decoder, but there is something better: a computer. `verif/linux/tap_ping.py`
gives the Linux kernel a network device made of software (a TAP device)
whose cable ends at the model's pads. The kernel then does what it does
with any network card: it asks who has the chip's address, believes the
answer, sends echo requests and checks the replies, and `ping` prints
`64 bytes from 169.254.77.77`. Every frame the kernel sends is put on a
modelled line as soon as the standard allows, so the chip gets no more time
than a real computer would give it. The other direction is checked too:
datagrams the chip sends arrive in an ordinary UDP socket. It runs in the
automatic tests on every change. The register-bus check requires all
replies. Only the SPI check permits loss of just the first ping, an
allowance from the [FIFO version](eth-rx-notes.md).

For board and Linux ping the chip receives into the store. The host reads
the request, rearms reception and composes the reply including the CRC. The [old schedules](../sw/tests/test_ping_second_reply.py) still
show the FIFO loss. The [store tests](../sw/tests/test_ping_store.py)
replay the same inputs on the model and Verilog. One request can arrive
during a reply. Another goes by if the host has yet to read and rearm.

### 3. Model against rp2040js (`make oracle`), and against a real RP2040

> **In short.** Layer 2 shows the model runs programs correctly as *we*
> read the datasheet. Here the model is compared with two other readings:
> an emulator of the Pico's chip written by other people (on 100,000
> random programs), and the silicon itself (a real Pico, for the questions
> the datasheet leaves open). The emulator comparison found no error in
> the model. The Pico found one, which the emulator shared, and the chip
> was changed to match the silicon.

Layer 4 compares the RTL and model on the clocks it exercises. It cannot say whether the model is PIO.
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

**What it found.** No unexplained difference in the compared steps. The test found ten kinds of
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
without autopull. The December 7 hardware check below confirmed both the partial-word
and just-refilled cases.

**How [the comparison](../verif/oracle/differential.py) handles differences.** Two are corrected inside the emulator
wrapper and counted (the 32-bit OUT and the 16-bit EXEC). For the others, the
run is compared up to the instruction that would hit the difference and then
stopped, and the reason is counted. The [December 20 rerun](verification-log.md#instruction-comparisons-on-december-20)
found zero mismatches over 11,801,645 compared instructions. Of 100,000
random programs, 55,765 (about 56%) ran the full 200 instructions,
41,735 (about 42%) stopped at a known difference and 2,500 stalled
at the same instruction on both sides. This checks only the steps
before a known difference.

**Programs by other people.** A second corpus, fetched at pinned commits by
`tools/fetch_third_party.sh`: the Raspberry Pi Debug Probe's SWD and baud
detection programs, Pico-PIO-USB's USB transmitter and receivers, and from
pico-extras I2S, PWM audio, S/PDIF, the SD card interface and the video
timing and scanline programs. 22 programs in 11 files. The assembler's output
is identical to `pioasm`'s on all of them, and [500,226 instructions](verification-log.md#22-extra-programs) over
3,000 random set-ups compare with rp2040js without an unexplained
difference. (One file in pico-extras, `control.pio`, is left out: `pioasm`
itself rejects it.) These are compared instruction by instruction.

One of them is also run against its protocol ([test_third_party.py](../sw/tests/test_third_party.py)): the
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

**A real RP2040.** The emulator is other people's reading of the same
datasheet, so where the datasheet is silent the emulator and our model can
be wrong together. `verif/silicon/pio_corner_cases.py` puts six such
questions to a Raspberry Pi Pico under MicroPython, with nothing wired, and
prints the chip's answer beside the model's. The project's owner ran it on
a Pico W on December 7. Five answers agreed (PULL with autopull on and the
OSR partly used; PULL right after an automatic refill; MOV from an OSR
that just ran empty; the OSR after `out x, 32`; and a control). One did
not:

> An IN with autopush finds the RX FIFO full and has to wait. The pin it
> reads changes during the wait. Which level is in the word that is pushed
> when room appears?

The model, like the emulator, said the level from when the IN first ran.
The Pico's word held the later level. A second script,
`verif/silicon/pio_in_stall.py`, separated the possible rules: in both
directions of the pin, and with 24 known bits shifted in before the IN
that waits, the real chip keeps the earlier bits and takes the pins as
they are when the push happens. So the IN takes nothing while it waits
and is run again each tick. The model and the Verilog were changed to
that ([isa.md](isa.md), rule 1), and `sw/tests/test_silicon.py` replays
the Pico's six words for each of the four cases on the model.

**Release 1.4.4 of rp2040js fixed the same error** reported on
December 9 in [issue 165](https://github.com/wokwi/rp2040js/issues/165).
For example, if a pin goes low while the receive queue is full, version
1.4.3 keeps the old high level. Version 1.4.4 reads the low level when
space opens, just as the Pico does. The project now uses 1.4.4.
The usual `make oracle` comparison empties the queue after each step,
so it never makes an IN wait for space.

Six questions are few. `verif/silicon/pico_random.py` therefore holds 300
small random programs, each with what the model says the chip will hold
when the program comes to rest (the words it pushed, its registers, what
is left in its FIFO), as scripts for a Pico that need nothing wired. One
command runs them all and prints every difference. The project's owner
ran it on December 8: **300 programs, 300 as the model says, none
different.** (Before that, the scripts themselves had been checked: their
MicroPython text assembles to the same words as ours, and their runner,
tried with the model in the Pico's place, reports no difference.)

A program meets this only if it reads pins with autopush while nobody
empties its FIFO, and then it had an older sample than a Pico would. It
is the first fault in the design found by hardware instead of by
simulation, and the comparison with the emulator could not have found
it.

**Clock by clock, in late December.** The scripts above look at where
a program comes to rest. A Pico W then also ran 14,414 programs
and cases that drive pins, use IRQ flags and run EXEC, and the timing was
compared too. It showed differences. Those became one
setting, [PIO_COMPAT](registers.md#pio_compat). With it on, the model prints
what the Pico printed in every case. With it off, the chip keeps its own
timing.

### 4. Lockstep (`make lockstep`)

> **In short.** The Verilog and the model are given the same random
> inputs. After *every clock*, [the comparison](../verif/lockstep/test_lockstep.py)
> checks the architectural state. One mismatched bit there stops the run. The result covers
> the tested core states and input sequences at the register bus.

The RTL core and the model receive identical inputs every clock: random
instruction memory (including reserved encodings and pure noise), random
configuration, random pad activity, and random host traffic (FIFO reads and
writes, forced instructions, restarts, flag forcing, configuration and memory
rewrites while running). After every clock edge, every architectural register
must match: program counters, X, Y, ISR, OSR, both shift counters, delay
counter, pending-instruction state, watchdog and divider counters, FIFO
contents in order, IRQ flags, pad latches, sticky flags, and the switch
that hands a pin to the host interrupt. The combinational
bus read data is compared every cycle for a random address. The same
comparison is made once while reset is held, before the first clock: a
register with the wrong reset value that the first clock happens to
overwrite would otherwise never be seen.

[The run](../verif/lockstep/test_lockstep.py#L447-L495) also counts functional coverage and fails if any of these was never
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

**Is the checker alive?** In a historical manual check four bugs were planted in the RTL one at a time.
Three were caught within 350 cycles. The fourth (dropping one term from the
autopull condition) survived. Reading the expression showed that the term is
implied by another term in the same expression. This is an inspection
argument. A missed fault on its own cannot establish equivalence.

A match covers the inputs and clocks exercised. Untested sequences can
still differ. Layers 1 to 3 check the model against outside evidence.

#### The model's own tests, with the Verilog beside the model (`verif/replay`)

> **In short.** Lockstep uses random programs. The protocols are tested
> on the model. Replay gives a compiled core the same pad inputs
> and register accesses each clock, where the test can be reproduced
> through that interface. Directly setting internal state bypasses it.

A plugin for pytest does it ([verif/replay](../verif/replay/README.md)), so
no test had to be rewritten. What it compares is what a chip shows to the
world: the level on every pad it drives, which pads it drives, and the
answer to every read by the host. It does not look at the registers
inside; lockstep does.

**On the submitted chip: 142,044,822 clocks across 8,579 simulated chips, and no difference.**
That is the replay of December 30 ([report](../flow/reports/final-chip-52417529541.md)). It leaves out 81
models that a test had altered on purpose.

The numbers from here on are older. Test selection and model exclusions
change between revisions. The [release candidate](codex-experiment.md)
compared 90,588,066 clocks across 5,323 chips with 43 exclusions.
The December 13 window branch recorded 68,983,016 clocks with 11
exclusions.

**The three saved records show zero circuit mismatches.** Their test
populations differ.

- [December 12 software](../verif/replay/suite-2026-12-12.tsv) covered
  1,180 tests with eligible models. It excluded five models and lacked
  the official examples.
- [Rounds one and two](../verif/replay/heldout-2026-12-12.tsv) covered
  538 tests from 16 runs. [Five long cases were skipped](held-out.md#results).
  A separate [December 13 replay](../verif/replay/heldout-2026-12-13.tsv)
  on the revised chip produced the identical record.
- [Round three](../verif/replay/heldout3-2026-12-14.tsv) covered all 190
  tests from 23 runs. [Six failed their protocol checks](../verif/heldout/judge3/results.tsv).
  A matching replay of a failure means the circuit reproduced the model's
  behaviour. It earns no extra protocol credit.

The following table quotes the original labels for comparison with
[the first two records](../sw/tests/test_replay.py#L79-L93) and
[the third](../sw/tests/test_heldout_3_results.py). “Every test” here
refers only to the recorded cases after the exclusions above.

| Historical label within the saved record | Tests | Chips simulated | Clocks | Tests in which the Verilog differed |
| --- | --- | --- | --- | --- |
| The software suite (`sw/tests`), every test that makes a model of the chip | 1,180 | 2,544 | 60,367,975 | 0 |
| The 16 runs of the two held-out rounds, every test | 538 | 688 | 58,009,781 | 0 |
| The 23 runs of the third held-out round, every test (December 14) | 190 | 223 | 55,620,948 | 0 |

The December 12 suite deliberately excluded five models:
two whose memory a test breaks (a stuck bit, two addresses on one word),
two of the chip as it was before it could look words up, and one of a
chip without its store that is asked for one of the store's registers. Before
they were left out, the Verilog, which has none of these faults, answered
otherwise in each of those tests (for the stuck bit at clock 1,297,957):
the comparison is alive. The first row was made on a machine without
the official examples; the automatic run has them and replays their
tests as well (job `replay` of the `verify` workflow, which fails if a
test fails or if fewer than forty million clocks were replayed). The second row is in
[held-out.md](held-out.md) and [held-out-2.md](held-out-2.md),
"Afterwards", and was made by hand, because the automatic runs do not have
those rounds' decoders.

**Is the checker alive?** `make -C verif/replay check` makes the watchdog
count by two in a copy of the Verilog; 34 of the SPI target's 35 tests
then differ.

Honest limits: outputs only, and the Verilog, not the layout (layer 9
ties those two together).

### 5. Whole chip (`make chip`, `make gl`)

> **In short.** Layer 4 checks the core from the inside. These 68 tests
> use nothing but the chip's pins, the way a board will: programs go in
> over SPI and the protocol comes out of the pads. All 68 passed on
> RTL and the routed netlist from the complete build of this source on
> December 29 (`gds` run 52417529541, commit `f891c23`). With the real
> wire delays, 67 of 68 pass at each corner. The other one,
> `reset_held_releases_the_pads`, allows 1 ns
> ([report](../flow/reports/final-chip-52417529541.md)).

`make gl` synthesizes local gates. The [December 14 rerun](../flow/reports/gates-after-host-fix-2026-12-14.md)
recorded 38 passes. One simulator crashed on exit after an isolated pass.
The table below covers the first file. Its SPI master uses the same host
library as the model.

| Test (`test/test.py`, 27) | What goes through the pins |
| --- | --- |
| `identity_and_reset_values` | The chip says who it is, and every register reads its reset value |
| `reset_held_releases_the_pads` | A machine drives pads; `rst_n` then goes low between two clock edges and stays low for six clocks. Every pad must be released at once and stay released. (A planted fault showed that no test looked at the chip *while* reset is held) |
| `host_interrupt_pin` | The interrupt pin follows its cause, the enable mask and the switch that hands the pin over |
| `settings_out_of_range` | Counts and pin numbers past their limits are cut down as documented |
| `program_memories` | A program written in one streamed transaction and read back, per machine and to all at once |
| `uart_transmit` | UART bytes decoded from `uo_out[4]` |
| `uart_loopback_two_machines` | One machine sends, another receives, with the host moving one byte per FIFO word |
| `reads_have_no_side_effect_until_clocked` | A read the host abandons after the command byte pops nothing |
| `narrow_fifo_words` | FIFO words of 8 and 16 bits in both directions |
| `jtag_through_the_pins` | The JTAG program loaded over SPI, a model of a JTAG device on `uio[3:0]`, its ID read back through the FIFOs |
| `a_program_answers_to_an_address` | `PIN_MATCH` and pin 26: a machine drives a pad high while five other pads read its address with the strobe low, for that address only and only while strobed; the answer five clocks after the pads match |
| `spi_clock_at_any_phase` | The host's SPI clock unrelated to the chip's clock (below) |
| `spi_writes_at_a_sixth_of_the_clock` | Writes with SCK at a sixth of the chip's clock, where reads need an eighth, with an even and an uneven SCK, read back at the ordinary speed (below) |
| `spi_writes_at_a_quarter_of_the_clock` | The same at a quarter of the clock, with the port's spike filter switched off (below) |
| `spikes_on_the_host_port` | Every change of SCK or chip select puts a spike of 12 ns on the port's other wires, and each of the two gets one more in the middle of its own level: 78,840 spikes, every transaction right, on one line and on four. With the filter switched off the same spikes make every run wrong (below) |
| `fifo_data_on_four_lines` | FIFO words of 32, 16 and 8 bits written and read four bits to an SPI clock, each direction alone and both, at all three speeds for writes (a quarter of the clock with the spike filter off); every other register on one line meanwhile; pins 8 to 10 the machines' at every clock outside such a read |
| `driven_by_a_pico_s_pio` | The host is a Raspberry Pi Pico's PIO machine running the port's program of `sw/board/pio_port.py`, played by the reference model and wired pin to pin to the chip: registers and a program on one line, FIFO words on four lines and on one, with a host that is quick and one that makes the Pico's machine wait (below) |
| `dmx512_frame` | The program and driver of [tutorial.md](tutorial.md) as they are; the frame decoded from `uo_out[5]` |
| `dmx_to_led_strip` | One machine sends DMX512; two linked machines receive it and send each level down a WS2812 line, with the host idle |
| `fifo_link_relay` | Three machines pass UART bytes along through a FIFO link, with the host idle |
| `crc_unit_sends_and_checks` | A packet whose CRC-16 the chip appends, decoded from `uo_out[5]`; then a good packet and two damaged ones received, with the verdict read from the IRQ flags |
| `usb_control_read` | A low-speed USB control transfer on `uio[2]` and `uio[3]`, by a USB host written from the specification whose clock is a quarter of a percent off. The four machines answer; the driver on SPI only reads the request and queues the answer |
| `ethernet_frame` | An Ethernet frame in one burst, with link pulses, and the pad beside the pair held high |
| `can_node` | Frames to and from another CAN node, acknowledged in the slot |
| `ethernet_both_ways` | A frame received by the Manchester receiver and one sent |
| `spi_target_and_controller` | The chip as an SPI target, answering an SPI controller that is the chip too |
| `i2c_target` | The chip as an I2C target on two open-drain wires, with a controller written in the test from the protocol: bytes written to it, an address that is not its own, bytes read from it |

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

That limit is the limit of reading: the chip moves MISO three clocks after
SCK falls. A transaction that only writes needs no MISO. How fast it may
go depends on the port's spike filter, which wants two samples of each
level of SCK where a port without it wants one
([registers.md](registers.md), "SPI framing"). Two tests, one body: a
configuration register, four words into a FIFO in one transaction, and a
five-instruction program are written, each from three points in the clock
period, and everything is read back at the ordinary speed, the FIFO words
after a machine has moved them to its RX FIFO.

| Test | Filter | SCK half periods | And an uneven SCK |
| --- | --- | --- | --- |
| `spi_writes_at_a_sixth_of_the_clock` | on, as from reset | 60, 63 and 71 ns (60 ns is clk/6) | 45 ns high and 75 low, and the other way round |
| `spi_writes_at_a_quarter_of_the_clock` | off | 40, 43 and 53 ns (40 ns is clk/4) | 25 ns high and 55 low, and the other way round |

Run by hand (`SPI_WRITE_NS`), with the clock 20 ns:

| Filter | Still right | Wrong |
| --- | --- | --- |
| On | a half period of 50 ns, even or with levels of 42 and 58 ns; 40 ns with both levels exactly 40 | 40 ns with levels of 25 and 55 ns; 30 ns; 20 ns |
| Off | 20 ns (one clock); 30 ns; 40 ns with levels of 25 and 55 ns | 17 ns |

So each rule leaves a clock to spare: the filter needs a level longer than
two clocks and the rule says three; without it a level needs one clock and
the rule says two. The row "40 ns exactly" is why the rule with the filter
is not a quarter: it works only while SCK is perfectly even, which a real
clock is not. Reads were measured again with the filter on
(`SPI_HALF_NS`): right at 70 and 60 ns at every phase, wrong at 50 ns at
four phases of seven, as before the filter. Both tests fail on a chip
that swaps two bytes of a write.

`spikes_on_the_host_port` is the test of the filter itself. Its SPI master
disturbs its own wires the way neighbouring wires on a board do: 2 ns
after SCK changes, chip select and the data wires show the wrong level
for 12 ns; 2 ns after chip select changes, SCK and the data wires do;
and 42 ns after its own change each of SCK and chip select shows the
wrong level for 12 ns once more. 12 ns is less than the clock's 20, so a
spike is in one sample at the most. Eighteen runs (SCK half periods of
80, 83, 97 and 211 ns from different points in the clock period, on one
line and on four) each read the ID, write and read back a register,
write four words through a FIFO and read them back, and write and read
back a program: 78,840 spikes, nothing wrong. Then the control: the
filter is switched off and four runs repeat the work with the same
spikes. All four must go wrong, and do. (With SCK a multiple of the clock
the spikes can fall between the samples every time; the control uses 83
and 97 ns, where they cannot.) The chip is then reset and must work
again.

**What that test did not try, and who found it.** Its spikes sit in the
middle of levels four clocks long or longer, and its transactions are far
apart. A second AI tool, asked to find faults in the filter's branch
without having written any of it, tried the edges and found two places
where the page promised more than the chip does
([ai-usage-log.md](ai-usage-log.md), December 12). The Verilog was as
proven; the page and the tests were short.

| What it tried | What the chip did | What is true |
| --- | --- | --- |
| Chip select high for 25 ns between two transactions (the clock is 20 ns) | The two ran into one: a register got a wrong value and the next read answered zeros | One sample of chip select high is a spike to the filter. The rule, now on the page: three clocks (two with the filter off, where 25 ns works) |
| One spike of 12 ns in the middle of a 60 ns level of SCK, in a write at a sixth of the clock | The write was lost | A level is seen when two samples in a row show it, and here they read high, low, high. With spikes on SCK itself each level needs five clocks |

Both are tests now, in `test/filter_frames.py`, a third file of whole-chip
tests with raw frames and no host library: pauses of 80 and 60 ns work
from three points in the clock period and 25 ns runs two transactions
together (and works with the filter off); a spike at each of seven places
in a five-clock level, high or low, from three points in the clock
period, spoils neither a write nor a read (84 transactions); the spike in
the middle of a three-clock level loses its bit. The two things known not
to work are asserted as such, so that a change to the filter shows.
`sw/tests/test_spike_filter_rule.py` takes the filter's rule alone and
tries every signal and every pattern of bad samples up to 13 samples
long: a spike never makes an edge; a level of four samples is always
seen when bad samples are three apart; a level of three can be lost. It
also runs the filter that was not chosen, the majority of three samples,
which keeps that level and in exchange makes edges that were not there.

**A fault that every layer above had missed: host writes lost during a
page swap.** It was found on December 12 by a second AI tool that was
reviewing another branch and had written none of the chip
([ai-usage-log.md](ai-usage-log.md)). A page swap writes 32 words to a
program memory through the write sequencer, one every three clocks, and
the sequencer refuses a write in the two clocks after it has taken one.
The host's configuration writes go through the same sequencer. So with a
swap under way, a host write met a busy sequencer two times in three and
was dropped.

Why nothing had caught it:

| Layer | Why it was blind |
| --- | --- |
| Lockstep | The model had the same rule, written from the same thought: "two host writes are never that close". Model and Verilog agreed on every clock, in losing the write |
| The sequencer's proof | It proves that a refused write changes nothing, which is true |
| The store's proof | It proves that the host goes first *in a clock they share*. This is the clock after |
| The store's tests | None wrote a configuration register while a machine swapped pages |

On `main` as it was, through the pins: 15 of 30 writes of a
configuration register lost while one machine swapped pages without
pause. On the model behind its SPI port: 37 of 60, and all 20 words of a
program loaded into another machine wrong.

The cure is in the store: a refused host write waits, the engine stands
back, and the write is made again in the first clock the sequencer is
free, at most two clocks later ([registers.md](registers.md), "Sequenced
writes"). What says it works:

- `host_writes_while_a_machine_swaps_pages` (in `test/test_store_chip.py`):
  the whole chip over SPI, 60 register writes and 40 program words with a
  machine swapping without pause, none lost. The same test on the Verilog
  of `main` fails.
- `sw/tests/test_host_write_waits.py` (6 tests): the same on the model, at
  the bus and behind the SPI port; a write at every one of 111 clocks of a
  swap lands 2, 3 or 4 clocks later and the swap ends at most 3 clocks
  late; the model of the chip as it was loses them.
- Lockstep: with pages swapping and the host loading programs meanwhile,
  the host's writes wait 155 times and are made again 110 times (the
  others are overtaken by a new access of the host's); in the random run,
  64 and 17. Model and Verilog equal on every clock.
- The store's proof has four new assertions (a write refused for a page
  word waits; while
  it waits the engine has no access and the bus carries the host's
  address and data; it waits only for a busy sequencer; it is made once).
  The port's proof has one: for three clocks after a write strobe the
  port's address and data do not change and no other strobe comes, which
  is what the store relies on when it makes the write again.
- Eight faults planted in the new lines: lockstep finds seven, and the
  eighth changes nothing the chip does (the write put on the bus while
  the sequencer is still busy is refused again). The first time this
  was run, every fault looked caught, and so did the Verilog with no
  fault in it: the shortened run failed its own count of what it had
  exercised. The table is from a second run with that control in it,
  which looks for a difference between model and Verilog and for nothing
  else.
- The first version of the cure made every refused host write wait,
  also one that followed another write of the host's own within two
  clocks, which only a simulation at the register bus can produce. An
  old test caught that: `test_a_chip_whose_store_is_left_alone_is_the_chip`
  compares the chip with an idle store against the chip without one on
  random accesses, clock by clock, and they no longer agreed. Now only a
  page word makes a write wait, and the test passes as it was. One planted in the port
  (the written word cleared after its strobe) fails the port's proof.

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
CPython (134 of them when this was written). `sw/board/wire_test.py` is for
a board whose SPI wires disturb one another, which the first board session
met: it writes and reads back values with few and with many changes of
level and counts the wrong ones, one row of a table for each SPI speed, so
that two ways of wiring can be compared. The same file tests it on the
model (every count zero, the register it borrows put back), with that
session's fault planted (busy values wrong, quiet ones and the identity
right) and under MicroPython. What this does not cover is the dozen lines of `tt_demo.py` that
touch the board's SDK and `machine`; those cannot be run without the board.
`SpiModel`, which puts the reference model behind an SPI port for these
tests, works a transaction at a time; it is not a cycle-accurate model of
`mimic_spi.v`. The pin tests exercise that block and layer 6 proves
its sampled behaviour under the stated timing assumptions.

**The host's side of the four lines, before there is a board to try it
on.** A host needs four lines out and four lines in to use the four data
lines, which a Raspberry Pi Pico's SPI controller does not have. Its PIO
has them. PIO is the instruction set this chip runs as well, so the chip's
reference model can play the Pico: `driven_by_a_pico_s_pio` loads the
Pico's program (23 instructions, `sw/board/pio_port.py`) into a model,
connects the model's pads to the chip's pins as the wires on a board
would, and lets the host library talk through it. The Pico's clock is 23
ns there and the chip's 20, so the two drift past each other. The first
version of the program failed this test, and would have failed on the
board in the same way: it put a ten-bit header before the data, so the sixth
half byte of a write lay across two of the 32-bit words the host sends. A
PIO machine does not carry one `out` over from one word to the next; it
sends what is left and fills up with zeros, and all that followed arrived
two bits late. The header is twelve bits now. `sw/tests/test_pio_port.py` holds that for every length
with a stand-in for the chip, compares the program with pioasm's output,
runs the host's part under MicroPython, and runs `connect()` with
stand-ins for the two MicroPython modules it needs. What is still open is
the Pico itself: MicroPython's own assembler (which `connect()` checks
against the simulated words when it starts), the wires and the edges.

### 6. Formal (`make formal`)

> **In short.** A test tries some inputs. A proof covers all of them: a
> solver shows that a property holds for every sequence of inputs, however
> long. Ten parts of the chip have proofs: the FIFO pair, the write
> sequencer, the SPI port, the stall watchdog, the reset synchroniser,
> the store's engine, the configuration latches, the CRC unit, the
> Manchester receiver and a machine's control. A proof says what it assumes about the inputs (for
> the SPI port: how close together a master may change its lines), and
> holds for everything within that. Each proof was itself tested by
> planting faults and seeing it fail.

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
the master's rules: chip select is high for four clocks after reset, and the
word widths and the four-line mode change only just after the host wrote
them. A register's content may change in any clock. "The right bit" is then
the content in the one clock in which it was copied.

> **An assumption hid two faults.** Until December 27 this proof took for
> granted that only the host changes a register. A queue changes by itself,
> and so a word could be lost unseen. [Every other assumption in our proofs
> has been checked since](proof-assumptions.md).

**Spikes.** [The SPI proof](../verif/formal/spi.sby) and [its assumptions](../verif/formal/spi_props.vh) describe sampled inputs. The port has a spike filter on SCK and on chip select
([registers.md](registers.md), "SPI framing"), and the proof is run with
it on. So the master's wires may misbehave: SCK, chip select, MOSI and
the three other data lines may each show the wrong level for one sample,
whenever the solver likes, under these rules. Never in two samples
running on one wire. On SCK and chip select: not in the sample of the
wire's own change, the one before or the one after. On the data lines:
not in the sample after SCK is first seen high, which is when the block
reads them. The three theorems are proven as they stand, with the strobes
one clock later (within four clocks of the SCK edge). The pin-side
description never sees the spikes: it follows the wires as the master
drove them. So the proof says that under those rules a spike changes
nothing at all, not even the clock on which a strobe comes. The rules
are narrower than what the filter survives: a spike next to the wire's
own change of level moves the moment the change is seen by a clock or
two and breaks nothing, and the proof leaves it out because its
description of the port follows the wires at a fixed distance. Those
cases, and the ones the filter does not survive, are tried one by one
in the tests above (`test/filter_frames.py`,
`sw/tests/test_spike_filter_rule.py`).

[The SPI negative control](../verif/formal/mutate_spi.py) asks whether the proof can fail. It plants
twenty-nine faults in the block, one at a time (read strobe a bit late, narrow
write not repeated, bytes swapped, wrong word width for the program memory,
a stray write strobe, status byte not frozen, SCK taken a synchroniser
stage early, and so on): the proof fails for every one. Seven of them are
in the filter: none on SCK, none on chip select, one that lets a spike
through while SCK is low, one that lets it through while the chip is
selected, read lines that wait for the filter, read lines that run ahead
whenever SCK is low, MOSI read a clock early. It
also runs the proof with the master allowed two clocks between edges, where
it fails (MISO is not ready in time), and with four, where it passes. That
agrees with the simulation above (works at clk/6, fails at clk/5) and says
why the documented limit of clk/8 has a clock to spare in each half period.
Seven cover statements show that the rules permit traffic (a read strobe, a
one-byte FIFO write and a byte read back on one line; a byte written and a
byte read on four lines; a byte written with three spikes on each of SCK,
chip select and MOSI on the way, at clock 103; a byte read on four lines
with spikes on SCK, chip select and the data lines, at clock 62); two
deeper ones (a whole 32-bit word
written, and one read) need a search some 250 clocks deep and are a separate
task, `deep`, run by hand: both were reached, at clocks 242 and 245, in 43
minutes (on the port before it had the filter; not repeated since).

**A second proof, for faster writes** (task `fastwrite`). The master here
only writes and keeps two clocks between changes where the first master
keeps three. Theorem 1 is proven for it as it stands: one write strobe
for every complete word, with that word's address and data, and none
otherwise. So is "no read strobe ever". Theorem 3, about MISO, is left
out, because it is false at that speed and such a master does not look
at MISO. The planted faults that concern a write (fifteen of the
twenty-nine) each make this proof fail too; the others concern reading,
MISO or spikes that such a master's rules leave no room for, and are not
its business. Three cover statements (`fastcover`) show that such writes
happen: a two-byte word on four lines at clock 55, a one-byte FIFO word
on one line at clock 71 and a two-byte word on one line at clock 103.
With one clock between changes this proof fails: the filter needs its two
samples. The rule for a real master is three clocks to a level, a sixth
of the clock, because a real SCK edge does not arrive on the chip's clock
edge: a level of three clocks is in two samples whatever happens, a level
of two is sometimes in one.

**The port with the filter switched off** (`SYSCFG.HOSTFILT_OFF`; tasks
`prove_off`, `fastwrite_off`, `fastcover_off`). The same properties file,
with no spikes and with the block asked to follow the master two clocks
behind and not three: the port as it was before it had a filter. All
three theorems are proven again. The faster master is proven with ONE
clock between changes, and the covers are reached at clocks 29, 35 and
35, so the proof is not empty: without the filter one sample of each
level is enough for a write, and the rule of two clocks, a quarter of the
clock, has one to spare. Two more planted faults are for these proofs,
"the switch does nothing" on SCK and on chip select: both caught. So are
the twenty-four of the twenty-nine that can show without a spike.

What the proofs do not cover: the clock at which the switch itself
changes. They hold the switch still. The argument for that clock is
short (the level the block works with moves only towards what the
samples say, with the filter or without, and an edge is counted from
that level, so none can be counted twice), and the whole-chip tests
change the switch dozens of times between transactions.

**Four data lines** (`SYSCFG.HOSTNIB_W`, `HOSTNIB_R`) are part of both
proofs. The pin-side description knows the rule (in the data of a FIFO
register's transaction, if the bit for that direction is set, a byte is
two half bytes on four pins) and the three theorems are proven with it:
theorem 3 then says that at every rising edge of a read the four output
pins carry the right half byte. One theorem is added: the signal that
hands three output pins to the port is high only inside the data of a
read on four lines, and is low once chip select has been high for four
clocks (three with the filter off). The master may set either bit, between transactions. Ten of the
twenty-nine planted faults are in this logic (the two halves of a byte
swapped, four lines for a register that is no FIFO or in the command
byte, the bit for reads used for writes and the other way round, the
three pins taken during a write or kept a clock too long, and so on).
The two deep covers, which ask for a whole 32-bit word on one line, were
repeated with this logic in the block: reached at clocks 242 and 245, as
before, in 61 minutes.

**The stall watchdog** (`verif/formal/wdt.sby`, properties in
`verif/formal/wdt_props.v`). The watchdog is what gets a program off a dead
bus, so programs rely on its bound. The properties file keeps a count of
its own, written from the description in [registers.md](registers.md): one
for every tick a machine waits, back to zero when it does anything else.
Proven by k-induction, for every program, every setting and every input:

1. the machine's counter always equals that count, and stops at its top
   (16,777,215) instead of going round;
2. the watchdog fires on a tick of waiting, when it is switched on and the
   count has reached 2^`WDT_LOG2`, and at no other time;
3. having fired, the machine is at the vector;
4. so with the watchdog on from the start of a wait, no wait lasts more
   than 2^`WDT_LOG2` + 1 ticks.

Why a proof here: the counter has 24 bits. A fault in what happens at its
top needs 16.7 million ticks of waiting to show, and no simulation here
waits that long. A proof starts from *any* state, the top included. Of the
34 faults the tool of layer 8 can plant in the watchdog's lines, the proof
fails for the 23 that touch the watchdog (the other 11 are in neighbouring
logic that lockstep covers).

The task `measured` proves the same with a Pico's timing switched on
(`PIO_COMPAT`), where an `IRQ WAIT` can end between two ticks. The first
version of the proof left that setting out, and there the count of one wait
went on into the next: a limit of 100 ticks ended the second wait after 41.
A line-by-line review found it ([report](../verif/line_review/README.md)).

**A restart leaves nothing behind** (`verif/formal/fresh.sby`,
`fresh_props.v`). Two copies of a machine begin with different, arbitrary
registers, as two earlier programs may have left them, and both are started
as the library does it. After that every register that still matters is equal
in the two, apart from X, Y and OSR, which a program may find as they were.
The proof found that the line coder's five registers survived: a sender
stopped in the middle of a Manchester bit wrote the other half to the pins of
the next program. `SM_RESTART` now clears them.

**The clock divider** (`verif/formal/divider.sby`, `divider_props.v`). For
every sequence of settings, also when `SM_CLKDIV` changes while the machine
runs: the next tick comes INT or INT + 1 clocks after the last, with the INT
that was set at that last tick, and never sooner. `CLKDIV_RESTART` and
`EDGESYNC` start afresh. The same review had found a case with two ticks one
clock apart.

**The reset synchroniser** (`verif/formal/reset.sby`, `reset_props.v`).
The reset pin may be released at any moment, so the reset the logic sees
is released by the clock, through two flip-flops. Proven: while the pin
holds the chip in reset, so does the inner reset; after the pin is
released the inner reset holds for two more clock edges, not one; and
after those it is released. A simulation cannot tell two edges from one
(the chip just starts a clock sooner and behaves the same), which is why a
fault here survived every simulation. The proof fails for each of the four
faults the tool can plant in those lines.

Neither proof needed a change to `src/`: the scripts make the handful of
inner signals they need visible with the proof tool's `expose` command,
and the properties stand outside the design.

**Four more blocks** (`cfg.sby`, `crc.sby`, `mrx.sby`, `sm.sby`; written
by a second AI tool from what [registers.md](registers.md) and
[isa.md](isa.md) promise, without the tests in front of it; its notes
are in [the proof notes](../verif/formal/unit_proofs.md)):

| Block | What is proven |
| --- | --- |
| The configuration latches (`mimic_cfg.v`) | A host write through the sequencer reads back, masked, two clocks after it is taken and stays, with flip-flops and with latches |
| The CRC unit (`mimic_crc.v`) | Its five registers; which polynomial, start value and residue are used; that the lowest machine asking gets the unit and nobody else can step it; the feedback; sending with zeros coming in; the result kept after the unit is switched off |
| The Manchester receiver (`mimic_mrx.v`) | Sampling in half clocks; the correction of phase; the count of the preamble and the delimiter; the end of a frame at a bit without an edge; the newest bit handed over |
| A machine's control (`mimic_sm.v`, machine 0) | The program counter holding and wrapping; the conditions of `JMP` and its decrement; delays; instructions written by the host; waiting for a flag and for the receiver; a full RX FIFO; `OUT` and its refill; sending from the CRC unit. Not the whole instruction set: what each instruction computes is the business of layers 3 and 4 |

The machine-control check in `sm.sby` uses the reset settings with
[PIO_COMPAT](registers.md#pio_compat) off. A separate [unbounded step
comparison](proved-for-every-program.md#the-measured-comparison-at-0x40)
covers all four machines with only MEASURED set, subject to the word,
host and timing limits listed there.
With Pico timing on, [one step of the
control](../verif/formal/e1/schedule.py) is proven for every state and setting:
counter, delay, waiting and watchdog. The rest is the comparison with the
model on every clock.

All four pass, and twelve cover statements are reached. Three faults
were planted in each block ([fault script](../verif/formal/mutate_units.py), a mask reversed, the
lowest machine losing the unit to a higher one, a frame starting after
five alternations where six are needed, a delay counting by two, and
eight more): each of the twelve makes its proof fail.

The proofs also settled two readings of the pages, kept as tasks that
must fail (`mrx.sby boundary`, `sm.sby boundary`). "The receiver keeps
the latest bit until a machine takes it" does not hold across frames: a
new frame discards a bit nobody took. "An `OUT` that sends from the CRC
unit leaves the OSR's count alone" does not hold with autopull on: an
empty OSR is refilled in the background in that clock as in any other.
The chip is as it was; [registers.md](registers.md) now says both.

### 7. Latch enables (`make latches`)

> **In short.** Most of the chip's settings are stored in latches, which
> are smaller than flip-flops but unforgiving: a glitch on a latch's
> enable corrupts it. A script reads the finished netlist and checks, for
> every one of the 3,161 latches, that its enable cannot glitch.

Host-written state is in latches (`docs/architecture.md`), and a latch is
only as safe as its enable. `verif/netlist/check_latches.py` reads a flat
gate-level netlist and walks the fan-in of every latch back to flip-flops.
It requires that each enable depends on the sequencer's `sw_go` flip-flop
through paths of one polarity with no XOR and no multiplexer select (so one
edge of `sw_go` makes at most one edge of the enable), and otherwise only on
a small set of flip-flops (the address registers); that every data input
comes from one 32-bit register of flip-flops; and that all latch resets are
one signal. On an earlier synthesis netlist, 2,554 latches, 154 distinct enables, 16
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

### 8. Faults planted in the Verilog (`verif/mutation`)

> **In the chip we submit, no planted fault that matters goes unnoticed.** We planted all
> 2,327 that the tool can make, one at a time. The checks caught 2,232, 80 are proven
> to change nothing, and 15 do not build. [All of them](../verif/mutation/final/README.md).

**An earlier version, where faults did get through.**

> **10 planted faults changed documented behaviour and went unnoticed until
> we added pin tests.** Time limits hid 9 of them. The old tool counted a
> timeout as a catch. The last fault passed every old check. Of 1,900
> hardware faults, 14 do not build. Standing checks now catch 1,814. The
> other 72 cannot change behaviour. Machine-checked proofs cover 72 verdicts
> and 0 rely on reading the code.

A standing check runs automatically on each change. A time limit only
tells us the check stopped. To count a catch we need evidence, such as a
wrong value read through the pins. In one test a program selects page 9
with four pins, then updates just three of them. The fourth bit should
stay set. One planted fault cleared it and selected page 1 instead.

The [results for that design](../verif/mutation/unnoticed/results.md)
show how the counts fit together. Some faults changed the result only when SPI signals broke
the timing or startup rules. The pin tests detect those too. They also caught an
inverted output whose earlier test never finished.

**Earlier designs, starting on December 8.**

All the layers above ask "is the design right?". This one asks "would the
checks notice if it were wrong?". `verif/mutation/mutate.py` makes a
*mutant*: the chip's Verilog with one small thing changed, such as `&`
for `|`, `==` for `!=`, a constant with its lowest bit flipped, a `~`
removed, or an `if` forced true. In the first trials each mutant went through
these checks until one failed.

1. lockstep against the model, 20 seeds of 5,000 clocks (layer 4);
2. the same with the host-written state in the process's latch cell;
3. the proof, if the changed block has one (layer 6);
4. the whole-chip tests through the pins (layer 5; 17 of them at the time
   of the first run, 19 at the second).

A mutant that no check notices is a *survivor*. A survivor is either a
hole in the checks or a change that makes no difference to what the chip
does. Before any mutant, the unchanged design goes through the same
stages and must pass all of them. Without that step a check that did not
run at all looks like a check that caught the fault, and the first
version of the tool made exactly that mistake.

**The result for 400 mutants** (chosen at random with seed 1; `mutation`
runs 47940364160 and 47955507474):

| | Mutants |
| --- | --- |
| Do not build (a loop made endless) | 2 |
| Caught by lockstep | 334 |
| Caught only with the latch cell | 12 |
| Caught by a proof | 27 |
| Caught by the whole-chip tests | 4 |
| Caught because a test never ended | 4 |
| **Caught in all** | **381 of 398** |
| Survived | 17 |

Each of the 17 survivors was read in the source. None changes what the
chip does:

| Where | The change | Why nothing notices |
| --- | --- | --- |
| `mimic_cfg.v:52` | latches replaced by flip-flops | The two kinds of storage behave the same by design; the difference is area |
| `mimic_cfg.v:63`, `:65` | in the stand-in for the latch cell | That stand-in is for a simulator without the cell library. No build and no check uses it; the tool now leaves it alone |
| `mimic_core.v:84` | `&&` for `\|\|` in an address decode | Differs only at addresses that hold no register |
| `mimic_core.v:349` | `&` for `\|` | Writes the word again that is already there |
| `mimic_crc.v:161` | a width off by two | The extra bits are cut off by the assignment |
| `mimic_seq.v:53` | a reset value | Loaded before it is first used (the sequencer's proof passes too) |
| `mimic_sm.v:136` | compare with 22 for 23 | A clamp that gives the same result either way |
| `mimic_sm.v:180`, `:363`, `:601` | a constant bit | The bit is never read, or is masked off |
| `mimic_sm.v:376` (three) | defaults of three signals | Each is assigned again wherever it is used |
| `mimic_spi.v:88`, `:89` | two reset values | Overwritten while the chip is not selected, before any transfer (the SPI proof passes too) |
| `tt_um_tor1121_mimic.v:87` | in the sink for unused inputs | The wire goes nowhere; the tool now leaves it alone |

**What the first run found.** The first run of 332 mutants had 20
survivors, and eight of them were holes:

- Four reset values of a state machine were wrong for the first clock
  only. Lockstep compared state after every clock, never during reset. It
  now compares once while reset is held.
- With one bit flipped in the reset synchroniser, the chip was not held
  in reset while the reset pin was low. No test looked at the chip during
  reset. The whole-chip test `reset_held_releases_the_pads` now does.
- Three faults in the SPI port went by because its proof was not one of
  the tool's stages. It is now; all three fail the proof.

Two machines of the first runs were shut down by GitHub each time. The
cause was a mutant: it turned `w = w + 1` in a loop into `w = w - 1`, the
loop never ended, and the compiler took all the memory. The tool now caps
the memory of everything it starts and counts such a mutant as one that
does not build.

**Then every possible mutant** (all 1,343 the tool can make of the
design as merged on December 8; `mutation` run 48003067978, about
fifty minutes on twelve machines):

| | Mutants |
| --- | --- |
| Do not build | 5 |
| Caught by lockstep | 1,114 |
| Caught only with the latch cell | 48 |
| Caught by a proof | 91 |
| Caught by the whole-chip tests | 8 |
| Caught because a test never ended | 9 |
| **Caught in all** | **1,270 of 1,338** |
| Survived | 68 |

All 68 survivors were read in the source. **Four were holes in the
tests.** Each now has a test, and each fault was planted again by hand to
see its new test fail:

| Where | The fault | What was missing | The test now |
| --- | --- | --- | --- |
| `mimic_core.v:323` | the switch that hands a pin to the host interrupt, inverted | No test had ever switched the interrupt pin on. Lockstep compared the interrupt itself, not the switch | `host_interrupt_pin`, through the pins: the pin follows the cause, the enable mask and the switch |
| `mimic_sm.v:564` | the Manchester coder writes three pads for two | The pad beside the pair was always low in the tests, and the fault writes a 0 there | `ethernet_frame` holds that pad high through a frame |
| `mimic_sm.v:130` | an OUT count of 33 is not cut down to 32 | Random settings never met count 33 with the one pin base where it shows | `settings_out_of_range` |
| `mimic_core.v:102` | the pad after the last one reads 1 | It shows only when `PAIR` is 15, a pair with no second pad | `settings_out_of_range` |

The other 64 change nothing that the chip does, with three kinds that
deserve the exact words:

| How many | The change | Why nothing notices |
| --- | --- | --- |
| 2 | latches replaced by flip-flops, or the reverse (`mimic_cfg.v:52`) | The two kinds of storage behave the same by design |
| 4 | a width off by two (`mimic_core.v:311`, `mimic_crc.v:161`, `mimic_fifo.v:56`, `:57`) | The extra bits are cut off by the assignment |
| 16 | a bit set that is then masked off or never read (`mimic_core.v:318` to `:320`, `mimic_fifo.v:98`, `:99`, `mimic_sm.v:180`, `:181`, `:365`, `:577`, `:596`, `:597`, `:600`, `:601`, `:453` twice, `mimic_core.v:84`) | For `:453`: the count of equal bits past the stuffing length is never looked at. (**Wrong for one of the two, as the run of December 13 showed:** with stuffing switched on while a run of ones is already under way, the count that stops at 6 where it must stop at 7 does change what is sent. It is caught now; see the end of this section.) For `:84`: differs only at addresses that hold no register |
| 6 | a clamp or a case label moved by one (`mimic_sm.v:131`, `:132`, `:136` twice, `:468`, `mimic_core.v:349`) | The result is the same value, or the same "nothing". (Wrong for one of the two at `:136`: see "The whole run again", below) |
| 13 | a default or a guard that is redundant (`mimic_core.v:445`, `:446`, `:462`, `mimic_sm.v:378` three times, `:489`, `:492`, `:521`, `:706`, `:15`, `mimic_mrx.v:54`, `mimic_seq.v:60`) | Assigned again on every path that uses it; or the guarded action would change nothing |
| 20 | a value at reset (`mimic_spi.v:88` to `:91`, thirteen; `mimic_seq.v:48` to `:53`, six; `mimic_fifo.v:109`) | Overwritten before first use: the SPI port sets its state again on every clock in which the chip is not selected, and reset guarantees one such clock. Four of these make one write or read of register 0 on the first clock after reset; that register holds 0 and gets 0 |
| 2 | the stall watchdog's counter wraps instead of stopping at its top (`mimic_sm.v:686`) | It shows only for a machine that has waited 16.7 million ticks with the watchdog off and then has it switched on during that same wait. No test waits that long. This one is a real difference, far out of reach |
| 1 | the first flip-flop of the reset synchroniser starts at 1 (`tt_um_tor1121_mimic.v:48`) | The chip leaves reset one clock sooner. A simulation cannot see more than that; on silicon it is one stage less of protection against a reset released near a clock edge. No simulation here would catch it, and that is a limit of simulation, not of the design |

So after that run the count for single small faults was: 1,274 of 1,338
make a check fail, 61 make no difference to anything a program or a host
can do, 2 differ only after 16.7 million ticks of waiting, and 1 is
invisible to simulation by its nature.

**The last three, closed by proofs.** Those three are real differences
that no simulation could reach, which is what proofs are for. Layer 6 now
has a proof of the watchdog and one of the reset synchroniser. Each of the
three faults was planted again and its proof fails; so do all four faults
the tool can make at the counter's top (`mimic_sm.v:686`) and all four in
the synchroniser. Both proofs are stages of the tool from now on. Lockstep
also compares the interrupt-pin switch now, so the first of the four holes
above is caught twice.

**The whole run again** (`mutation` run 48147685481, December 8, with
the new tests and proofs as stages):

| | Mutants |
| --- | --- |
| Do not build | 5 |
| Caught by lockstep | 1,115 |
| Caught only with the latch cell | 48 |
| Caught by a proof | 98 |
| Caught by the whole-chip tests | 10 |
| Caught because a test never ended | 7 |
| **Caught in all** | **1,278 of 1,338** |
| Survived | 60 |

Eight of the first run's survivors are caught now, one more than the
seven expected: the four holes (three by the whole-chip tests, the
interrupt-pin switch by lockstep), the three real ones (by the two
proofs), and an eighth, which the reading above had put among the
harmless. It is the second fault at `mimic_sm.v:136`: a watchdog time-out
setting above the largest (24 to 31) is cut down to 22 instead of 23, so
that the watchdog would fire after half the time. It shows only for a
setting out of range and after four million ticks of waiting, which no
simulation here reaches; the watchdog proof does. So the reading was
wrong about one in 61, in the direction that matters, and it took a proof
to say so.

**Historical tally.** Checks caught 1,278 of 1,338. The other 60 were
judged by inspection. See the 1,900-fault campaign above for current results.

Honest limits: the mutants are single small changes; a fault that needs
two changes at once is not tried. "Makes no difference" for the 60 is a
judgement from reading the code, not a proof, and that judgement has been
wrong once (above).

#### The store's Verilog (December 9, on its branch)

The store (`src/mimic_store.v`, [store-study.md](store-study.md)) is new
Verilog, so the same question was put to it: the tool can make 299
mutants of it, and all were run (`mutation` run 48410128481), with the
store's two proofs added to the checks a mutant has to pass.

| | Mutants |
| --- | --- |
| Caught by lockstep | 273 |
| Caught by the store's proofs | 4 |
| Caught because a test never ended | 3 |
| Survived that run | 19 |

The 19 were read in the source, and this time not only read:

- **One was a hole in the tests.** The stream into the store may take a
  word from a machine in the very clock in which the word before it goes
  into the memory, if two addresses are left. With "two" changed to
  "three" the last word but one is taken a clock late and nothing is
  lost, so only a comparison on every clock can see it, and the random
  lockstep run seldom ends a stream at full rate. A directed lockstep
  test now runs every length from 1 to 9 at a word a clock
  (`store_stream_in_to_its_last_word`) and catches it.
- **Eleven are in the lines that wire up the memory macro,** which the
  lockstep run does not build: it uses a plain array in the macro's
  place. The tool now has a check for them: the store's tests through the
  pins with the process's own model of the macro. Four are caught: the
  memory's enable (`|` for `&`), one bit of its write mask, its self-test
  switched on, and its delay setting, which the model itself refuses
  ("A_DLY must be tied to 1'b1"). The other seven change the level of a
  self-test input, and the model takes no self-test input into account
  while self-test is off.
- **Seven make no difference:** a number that only has to differ from
  four others; a comparison that a proven property already makes true
  (a stream that runs has an address left); bits above the sixteen that
  a program word has; two widths of zero padding; a default that is
  always overwritten; and the array reading when it was not asked to,
  which says that nothing relies on the memory holding its output.

**So 285 of 299 make a check fail, and the other 14 change nothing the
chip does** (seven of them by the word of the macro's model, not of the
macro).

**The same question, asked of the programs.** The chip speaks a protocol
through a program, and a program's only check is its own tests. On
December 9 a fault in the CAN transmitter was found that 54 tests had
passed ([can-notes.md](can-notes.md)), so a second tool was written,
`verif/mutation/programs.py`: it changes one small thing in a program (a
tick of delay, a side-set bit, a number, a jump, X for Y, `pins` for
`pindirs`, an instruction for one that does nothing) and runs that
protocol's tests on the result.

| Programs | Faults planted | Caught by the tests as they were | Holes found, now closed | Read one by one, no difference |
| --- | --- | --- | --- | --- |
| CAN: transmitter, arbiter, receiver (`can.pio`) | 236 | 188 | 19, by 11 new tests | 29 |
| DMX512 receiver, and the LED-strip program it feeds (`dmx_rx.pio`) | 94 | 63 | 9, by 5 new tests | 22 |
| DMX512 sender (`dmx_tx.pio`) | 40 | 39 | 0 | 1 |
| Ethernet, receiving (`ethernet_rx.pio`) | 58 | 58 | | |
| Ethernet, sending (`ethernet_tx.pio`) | 121 | 84 | 4, by 2 new tests | 33 |

**CAN.** The 19 holes were promises of the programs that no test had
asked for: that the transmitter waits for a slow host, that it looks at
the bus last thing before it starts, that its start bit is one bit time
to the clock, where in the ACK slot it reads, where in a bit the receiver
reads. The table of them, and the reason for each of the 29, is in
[can-notes.md](can-notes.md), "faults planted in the three programs".

**DMX512, the protocol of the tutorial.** Its receiver had the weakest
tests of the four: a third of the faults passed. What the 9 holes were:

| What a fault could change unnoticed | Faults | The test that now notices |
| --- | --- | --- |
| A frame that is not levels (another start code) is taken for levels after a zero among its slots | 3 | such frames, with zeros in them, between frames of levels |
| Slots are taken as levels before any break has been seen | 1 | a receiver switched on in the middle of a frame |
| Where in a bit the receiver reads | 2 | a desk whose clock is 4% off either way (it was 2%) |
| The LED strip's pulses a tick longer, or a 1 with a longer low after it | 3 | every pulse measured: high for 3 or 6 ticks, low for 4 or 7 |

The first two are faults a strip would show as wrong colours. The 22
left: four give the same result by another way (the receiver clears a
register whose old content is shifted out anyway, twice; and "not in a
frame" may be 3 as well as 2). Seventeen add a tick between two slots or
after a break, where the line stays high for 12 ticks and the longest way
back to waiting takes 7. One is not without effect: the receiver reads
each bit an eighth of a bit sooner. It still reads right with the desk's
clock 4% off; its margin for a slow desk is smaller. The sender's one
survivor shortens the stop bits in front of a break by a tick, which the
driver never lets happen: it asks for a new frame only when the line has
been idle.

**Ethernet, receiving.** All 58 faults were caught by the tests as they
were, most of them by the test that plays a bad line against the program.

**Ethernet, sending.** The 4 holes were about the line after a frame and
after a link pulse: the pulse that ends a frame a clock too long, the
pair held low a clock longer, and one pad of the pair left an output (the
tests asked whether *both* pads were driven, and one alone is not both).
Two tests now measure the end of a frame to the clock and look at each
pad by itself. The 33 left: 18 raise the CRC unit's control pin outside
the frame, where it does nothing (the unit takes a bit only if it was
already running, and goes back to its start value when the pin falls); 13
add a tick before a frame starts, after it has ended, or around a link
pulse, or in the machines that only pass words on; one asks for 17 bits
of a word that has 16 left and gets the same count; and one, the jump at
the very end of the program made into nothing, still arrives at the
start, because the empty word after the program is a jump to it. That
last one works by what happens to lie in memory, and is noted as such.
These 33 were sorted by kind and each kind reasoned; they were not each
traced on the model as the CAN ones were.

What this first run does not show: only five program files went
through it. The USB device's programs have 351 such faults and its tests
take six minutes a run, which is a job for the build machines and not yet
done.

**Eleven more program files** (December 13; a second AI tool wrote these
programs and ran the tool on them: [program-faults.md](program-faults.md)).
1,556 faults were planted. The tests the programs came with caught 1,123;
25 more test functions, written from the specifications, brought that to
1,224. The other 332 are listed one by one with the reason the device at
the other end could not tell the difference, most of them timing that
stays inside the specification's limits. The run also showed two of the
new programs to be wrong at one timing each (the 1-Wire device that can
be searched for, and the CAN node with error frames); both are corrected,
and each has a sweep of the timing around the fault as its test.

**The earlier `hw/window` chip (December 13).** It had the store's
look-up, the four data lines and the four changes of December 12
(`mutation` runs 49052959386, 49113960401 and 49113967595).
The old count below included 41 timeouts as catches. This is why it
cannot tell us how many faults the checks actually detected.
The tool made 1,817 faults in that design. The first run did not finish.
Seven of its twelve machines reached the time limit of the build
machines, because a fault in the store's lines needs the slow tests
through the pins. What they had finished was read from their logs and
the rest was run again in two smaller runs.

| | Faults |
| --- | --- |
| Planted | 1,817 |
| Do not build | 5 |
| Make a check fail | 1,753 (1,532 the comparison with the model, 117 a proof, 50 only with the latch cell, 41 a test that never ends, 9 the whole-chip tests, 4 the tests with the process's model of the memory block) |
| Not noticed by any check | 59 |

All 59 were read one by one. A second AI tool read 57 of them, given the
list and nothing else (its pull request 71; `verif/mutation/window/`).
The last two finished after that list was made and were read here.

- **52 change nothing a program or a host can observe.** Each has its
  reason in `verif/mutation/window/README.md`, and nineteen proofs
  stand behind the reasons a proof can state: most compare the changed
  block with the unchanged one for every input (`prove.py`). Most of
  the 52 are of the kinds met before: a value at reset that is
  overwritten before anything reads it, a padding bit above the bits
  that are used, the memory block's self-test inputs, which are switched
  off.
- **5 were holes in the tests.** A bit-stuffing run counted to 6 where it
  must count to 7 (judged harmless on December 8; it is not, when
  stuffing is switched on while a run of ones is already under way); and
  four faults in how many pins of `SET` and of side-set reach the page
  pins, two of each. A check through the pins now catches each
  (`host.py` plants the fault and requires its own check to fail).
- **2 show only with SPI waveforms the rules do not allow** (chip select
  toggled before the first clock with SCK high; a high level of one
  clock with the filter off). They are kept as checks all the same.

Run here: the nineteen proofs pass, and the six pin checks pass on the
chip as it is and fail, each at its own place, with each of the seven
faults planted. `make formal` runs both, so the `verify` workflow does
on every change.

### 9. The routed netlist against the Verilog (`verif/equiv`)

> **In short.** Everything above checks the Verilog, or a netlist a test
> happens to exercise. Between the Verilog and the chip stand three
> programs that rewrite the circuit: synthesis turns it into cells of the
> process, placement and routing add some 10,000 buffers and delay cells and a
> clock tree. This check takes the netlist at the far end, the one the
> layout is drawn from, and proves that it computes what the Verilog
> computes: not for the cases a test tried, for every input and every
> state. A netlist with one gate changed fails it.

**The idea.** A circuit with memory is hard to compare, because two
circuits may differ now and only show it a million clocks later. So the
memory is taken out of both. Every flip-flop, every latch and (on the
store's branch) the memory macro is removed, and its pins become pins of
the circuit: what it holds is an input, what it is told is an output.
What is left has no memory, and for such a circuit "the same" is a
question a solver answers outright. If the two sides have the same memory
elements, start them the same way, and tell each of them the same thing
in every situation, they stay the same for ever.

| Step | What is done | With what |
| --- | --- | --- |
| 1 | The Verilog is read and flattened | Yosys |
| 2 | The netlist is read, each cell as the process's library file describes it (its logic function, or "a flip-flop with this clock, this reset") | Yosys, the `.lib` file of IHP's open PDK |
| 3 | Every memory element is cut out of both, and its pins get the same names on both sides | `verif/equiv/cut_registers.py` |
| 4 | Both are written as circuits of AND gates and inverters, and compared output by output, matched by name | ABC, `cec` |

Think of cutting a register as exposing two wires. Supply the same
current value on each side, then check what each would store next.
The solver can vary that current value. A [replay](../verif/replay/recorder.py)
instead compares a particular sequence at pins and bus reads.

**Matching the registers** is the part that is ours, and where it could
go wrong. A latch is easy: the Verilog names the library's latch cell
itself, so the netlist has it under the same name. A flip-flop has lost
its name in the netlist; what survives is the name of the wire it drives.
The [comparison job](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851593)
accounts for 2,825 flip-flops. These are the four cases in search order.
The log gives exception counts, without a separate count for name matches.

| Case | How many, on the chip of `main` | How it is matched |
| --- | --- | --- |
| The wire carries a name of the register's signal (its own, or another name of the same signal; place and route may have put a buffer in between) | Included in total | By name, through every name the signal has |
| The netlist stores the bit inverted | 13 | Compare opposite values across runs or trace dependencies. [The matching script](../verif/equiv/cut_registers.py) proposes pairings that the solver then checks |
| Synthesis changed the state encoding | 5 register bits in 2 recoded states | The code is found the same way, by running both sides. The comparison then gets the code as a claim to check: it holds at reset, it still holds after any step, and neither side can reach a value that is not listed |
| A register of the Verilog has no flip-flop at all, because nothing reads it | 4 absent | Its value is made a free input on both sides, so the comparison passes only if no output depends on it |

Nothing rests on how a match was found. A wrong match, a wrong code or a
register wrongly called unread makes the comparison fail, because the
solver then finds an input for which the two sides tell some memory
element different things.

**What it compares, for each memory element:** the value it will take at
the next clock, its clock, its reset and the value reset gives it; for a
latch its data, its enable and its reset; and the chip's own outputs.

**Earlier results** (the `equiv` job of the `gds` workflow, on every build; in CI
first in `gds` run 48524836615, where the comparison itself took 14
seconds and the job with its three comparisons five minutes):

The current design includes the store. Its comparison covers 6,085 inputs
and 21,083 outputs. The figures below predate adoption.

| | Before the store | Store trial branch |
| --- | --- | --- |
| Inputs of the cut circuit | 5,061 | 5,270 |
| Outputs compared | 17,478 | 18,336 |
| Verdict | equivalent | equivalent |
| Time | about two minutes | about two and a half |

The job checks one control automatically. The other two are historical observations. **One gate changed** (a NAND made
a NOR, by [the control script](../verif/equiv/plant.py)): the job runs this on every build and
fails unless the comparison fails. Two more were tried by hand on
December 10 and fail as they should: **a flip-flop's input rewired** to
another signal, and **the state machine's code with two values swapped**.

**What it does not show.**

- That the Verilog is right: that is every layer above this one.
- That the layout is the netlist: that is the flow's comparison of layout
  with circuit (LVS), which runs on every build.
- That the cells do what the library file says, or that the timing holds:
  the first is the foundry's, the second the flow's timing analysis.
- Undefined values. Where the Verilog leaves a value open (a `case` with
  no default, a shift past the end), synthesis may pick any value. The
  comparison is run twice, with every such value taken as 0 and as 1, and
  the netlist is equivalent both times. That is strong evidence that no
  open value reaches an output, not a proof of it.
- It trusts Yosys to read the Verilog. The chip's own synthesis is also
  Yosys, so a fault in the way Yosys reads Verilog would be on both
  sides. [Lockstep](../verif/lockstep/test_lockstep.py) compares the RTL core
  with the model at the register bus, including a run with the library
  latch. [Routed pin tests](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851501)
  exercise the netlist through its pins. They check selected behaviours
  independently of the equivalence reader.
- It is tied to one version of the tools. The scripts read the text form
  in which Yosys writes a design, as the tools of 2026-06-01 write it,
  and the job installs exactly those. The job's first runs in CI showed
  what happens otherwise: with the newest Yosys the scripts recognised no
  flip-flop and stopped with an error. That is the right way to fail, a
  refusal and not a verdict, but it took 46 minutes to get there. Now
  `run.sh` checks this first and stops at once
  (`test_another_yosys_gets_no_verdict`), and the job has a time limit.

## On real hardware

The first hardware trials caught errors missed in simulation.

| What | What it showed | What it found |
| --- | --- | --- |
| Six questions and then 300 random programs on a real RP2040 (a Raspberry Pi Pico, nothing wired) | The model does what the silicon does, for those programs | One rule of the model was wrong, and the emulator shared the mistake (layer 3) |
| 14,414 test programs and cases on a real Pico, in seven sets | With [one setting](registers.md#pio_compat) on, the model gives every result that we scored. 14,144 of them compare everything that the Pico printed. The other 270 are other people's programs, and [rules written down before](../verif/silicon/public/README.md) say what can be scored: 38 of them gave two different readings on the Pico itself. Among them are programs that drive pins, use IRQ flags and run EXEC | Differences in timing, which became that setting |
| The chip's Verilog on an FPGA board (a DE10-Standard), driven by a Pico over SPI: the self-test, the logic analyser, and SPI, DMX512 and DALI with the chip at both ends | The SPI port, the registers, four machines and the pads work as a circuit at 24 MHz | The original SPI input took a one-sample spike for an edge. The [filter](registers.md) now defaults on; the board scripts failed when run one after another (fixed) |
| The USB device on that board, with a Windows laptop | A real computer enumerates the device, loads its own driver for it, and a program on it reads five switches and sets five lights | The device took its new address too late for a real computer (fixed in the program and the driver; a test now has the driver at a Pico's pace) |
| [The same board on December 21](../flow/fpga/de10_standard/README.md#december-21-2026) | At 48 MHz an earlier version was a full-speed USB keyboard on that laptop. A trial version with today's receiver answered 300 of 300 pings | One ping of 300 was lost by the version at 40 MHz, for a reason we do not know |

The [December 13 records](../flow/fpga/de10_standard/witness/README.md)
include external UART and I2C peers, four-line SPI, store and pin-match
tests, USB enumeration and cable traffic. The host composed ping replies.
The earlier linked queues returned 299 of 300. The SPI link was too quiet
that day to establish filter effectiveness. The pin tests inject spikes.

What this is not: the FPGA is not the chip (no latches, another clock
tree, other pads), nothing was measured on the wires, and one laptop
through one hub is one case. The page for the board
([flow/fpga/de10_standard/README.md](../flow/fpga/de10_standard/README.md),
"On the board") has every result as it was seen.

## Not done yet

- The chip as we submit it on the FPGA board. [Three tests](bench-48mhz.md) are prepared.
- A proof for the pad merge (which machine wins when two write one pad in
  the same clock). It has none: lockstep compares the pads on every clock,
  and every fault the tool can plant there was caught by it.
- Metastability and pad delays on the SPI pins: the proof and the tests work
  on sampled values.
- The lockstep test covers the core at the register bus, not through SPI;
  the SPI block is covered by its proof and the whole-chip tests.

## Recorded runs

Selected historical runs, with dates and results, appear in
[verification-log.md](verification-log.md).
