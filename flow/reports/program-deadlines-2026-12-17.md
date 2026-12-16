# Program deadlines on the chip's Verilog · 17 December 2026

> This trial records `1503570`. See the [corrected receiver and current checks](#follow-up-on-the-full-speed-receiver) for the follow-up.

**Low-speed USB passed from a correctly captured prefix. Full-speed USB
missed an ACK on a good packet.**
The unmodified full-speed device left the pads released for 18 bit times.
The solver produced a counterexample, the Python walk found the same
failure and a whole-core Verilog replay reproduced it. I stopped there.
The I²C and 1-Wire results stand.

| Pin event → response | Result in chip clocks | Protocol window | Method and depth | Wall time |
|---|---|---|---|---|
| I²C, SCL falls after a matching address and R/W bit → target pulls SDA low | Proved, 12 read or 15 write | ≤21 at 48 MHz | k-induction 34 | 10.62 s |
| 1-Wire, master releases DQ after reset → device pulls DQ low for presence | Proved, 37–40 | 15–60 at 1 MHz | k-induction 16 | 1.46 s |
| USB, host SE0 → J until first device-driven K | Low speed proved, 35–98 across four replies. Full speed failed, no ACK even by 30 | 32–104 at 24 MHz or 8–26 at 48 MHz | Bounded 142 low, 40 full | Low speed 99.79 s ACK and 240.89 s IN. Full speed 7.74 s |
| CAN, dominant ACK in the slot of a correctly received frame | Stopped before CAN | — | — | — |
| SPI target, output valid before the sampling edge at maximum rate | Stopped before SPI | — | — | — |

Times are wall seconds per SBY task including startup and Yosys. Some
tasks ran concurrently. The times exclude Python walks, covers and
mutations. Each proof assumes the inputs and starting state given below.

For I²C and 1-Wire, depth is the configured base and induction depth.
Both base cases and induction steps passed with `smtbmc yices`. The results
hold even if the trigger comes much later than that depth.

**Counting I²C and 1-Wire clocks.** Count the edge that first samples
the changed raw pin as clock one. Observe the registered output after each edge. For example,
a write ACK commits on edge 15, fourteen periods after the first low sample.
The monitor sees it before the next update with `age == 15`. This budgets up
to one period for sampling phase. The endpoint is output enable **and** a
zero output latch. A controller still holding the line low cannot satisfy it.

## I²C address ACK

I chose this first because one machine at one instruction per clock makes
both decisions. A read uses SET, a write goes back through the bit loop to
OUT, and both must meet the same deadline. The test starts before the
address arrives, so it also checks which path the eight pin samples select.

I opened [NXP UM10204, Rev. 7.0](https://www.nxp.com/docs/en/user-guide/UM10204.pdf),
cited in [External parts](../../docs/external-parts.md). Section 3.1.6
describes ACK on the ninth clock. Table 11, pages 44–45, note 11, defines
`tVD;ACK` from SCL LOW to the SDA output. Fast-mode Plus allows 0.45 µs.
At the [project clock](../../info.yaml) that is 21.6 periods. The monitor
requires low by 21 and checks it from the tighter program bound through
21. The worst digital response costs at most 312.5 ns of the 450 ns budget.

**Inputs and setup** ([monitor](../../verif/formal/programs/i2c.vh))

- Use the [stock target](../../sw/examples/i2c_target.pio), SM1, SDA 0,
  SCL 1, no stretching. The seven-bit configured address is arbitrary and
  fixed. The watcher has already signalled START on IRQ 4. The target clears
  it and no other START, STOP or IRQ arrives. SCL is high and SDA low during
  setup. The first fall ends START, then eight rises supply the address byte,
  MSB first. The next fall starts the timer. A match requires an ACK.
  Both directions and all address bytes are free.
- Allow any initial high of at least two running clocks, then at least six
  clocks low and two high, with no upper bound. SDA is free up to and
  including each rise, then holds that value while SCL stays high.
  These minima deliberately admit faster inputs than Table 11 requires
  (0.5 µs low and 0.26 µs high). There is no assumption that a paused
  controller eventually continues.
- Keep SCL low from the trigger through age 21. The controller's SDA drive
  is unrestricted then. The assertion observes the target's own drive.
  There is no ACK requirement for a different address.

**Independent count.** From the successful WAIT at PC 9,
[`mimic.paths.span`](../../sw/mimic/paths.py) finds 9 ticks to the read SET
at 24 and a maximum of 12 to the write OUT at 6. The write walk also finds
9 via PUSH because it branches both ways on `!OSRE`. After eight shifts
the threshold is nine, so that route belongs to a later byte. The
[cycle model](../../sw/mimic/model.py) resolves the branch. It runs all
256 address bytes with a matching address and again with one address bit
flipped. All misses take both unequal comparisons. With the START flag
cleared, these exhaust the different paths after the fall. The model uses
one legal clock schedule, while induction covers arbitrary waits. Adding
two synchronizer clocks and one for the inclusive count gives **12 and 15**.

## 1-Wire presence

The second case adds a free-running divider, instruction delays and a
watchdog that can fire again during reset. I could not open the DS2401
datasheet (HTTP 403). I used the standard-speed figures in
[Program faults, 1-Wire search](../../docs/program-faults.md#1-wire-search)
and the [device tests](../../sw/tests/test_onewire_device.py).
The master holds DQ low for at least 480 µs. The device must begin presence
15–60 µs after release. At the test's 1 MHz these are chip clocks.

**Inputs and setup** ([monitor](../../verif/formal/programs/onewire.vh))

- Use [`onewire_cmd`](../../sw/examples/onewire_device.pio) on SM0, DQ 0,
  starting at `watch`, with READ ROM in Y, one tick per two clocks and
  watchdog exponent 7. No other device or IRQ source acts on the wire.
- The master releases DQ during setup and can idle indefinitely. Its first
  low lasts at least 480 samples, with no maximum. If it releases, it stays
  released through age 60. The device sees its own pull-down through the
  synchronizer. No assumption forces a reset or a release.

**Independent count.** At each of the two divider phases the model holds
low for 480 clocks, then tries release at every subsequent clock until the
machine, synchronizer, IRQ and pad state repeat. There are 260 distinct
release states per phase. The successful WAIT at 1 to SET at 3 takes
17 ticks by `span`, including the delay on MOV. Add two synchronizer clocks,
zero or one to the next tick, possibly two more for the watchdog's IRQ
clear at 0, and one for the inclusive count. The model finds **37, 38, 39
and 40**. Even subtracting the sampling allowance, the earliest drive is
36 µs after release.

## How the I²C and 1-Wire checks can fail

The [runner](../../verif/formal/programs/run.py) inserts one NOP in memory
before `jmp ours` or before the presence SET and reassembles the copy.
A plain NOP breaks the tight program bound but leaves protocol margin.
A separate copy uses the delay field of that one instruction to exceed
the specification. For those runs `LIMIT_ONLY` removes the tighter check.

- I²C write with NOP took 16 clocks and failed at age 15 (BTOR step
  421, 1.28 s). NOP [7] took 23 and failed at 21 (427, 1.23 s).
- 1-Wire with NOP took 39–42 clocks and failed at age 40 (565, 2.30 s).
  NOP [11] took 61–64 and failed at 60 (585, 2.41 s).

The outputs were still disabled at all four failed checks.

For covers and counterexamples only, I²C uses address `0x3A`, 16 clocks of
START hold, 30 low and 18 high. SDA may change five clocks into low and
the master releases it then for ACK. The 1-Wire master starts immediately
and holds low for 519 clocks, putting release across a repeat watchdog
trip. With the shipped images, covers reached the first low at ages 12
and 15 (bounds 418 and 421, 1.28 s together) and 40 (565, 2.19 s).
I checked the traces at the listed ages. BTOR reports the failing or
covered property one step after the monitor sample.

## USB reply

After an addressed IN token or the good DATA packet of a transfer for
this device, count from the host's end-of-packet transition to idle
(both wires low, SE0, becoming J). The device must start the first K of
SYNC on **both enabled pads** between 2 and 6.5 bit times later. Enabling
the drivers at J does not count. This covers a queued DATA response and
the ACK, NAK and STALL handshakes.

**Low speed passed. Full speed failed on the unchanged receiver.**
At 24 MHz and 1.5 Mb/s, 16 clocks make one bit, so the window is 32–104
clocks. At 48 MHz and 12 Mb/s it is 8–26 clocks. The counterexample also
misses the more generous 7.5-bit deadline of 30 clocks.

### Where the numbers come from

I could not open the USB-IF specification download (HTTP 403). I used
[the repository's USB 2.0 figures](../../docs/usb-notes.md#december-9-the-latest-answer-worked-out-from-the-programs)
and [path tests](../../sw/tests/test_paths.py). The
[full-speed tests](../../sw/tests/test_usb_full_speed.py) use 7.5.
The distinction is cable type. USB 2.0 §§7.1.18.1 and 7.1.19.1 give
the interpacket timing, with 6.5 for a detachable cable (TRSPIPD1) and
7.5 for a captive cable (TRSPIPD2). I used 6.5 at both speeds.
These clause references and the EOP widths below come from two secondary
sources, a [USB 2.0 summary](https://github.com/CheeksTheGeek/carcilator/blob/8c2c97c6ac707907986809748c6079c8da6dd677/models/docs/ref/usb2/README.md#L63-L71)
and [full-speed timing notes](https://github.com/mithro/evampire/blob/779a359d9d18710a538960d3ad455e2471907a9f/docs/usb-serial/timing.rst#L265-L326).

USB 2.0 §§7.1.7.4.1 and 7.1.13.2.1 distinguish the SE0 a transmitter
generates (1.25–1.50 µs low speed, 160–175 ns full speed) from what a
receiver has to recognize (down to 670 ns TLEOPR and 82 ns TFEOPR).
For the digital trial I took the receiver minimum through the transmitter
maximum and rounded outwards for sample phase. That gives **16–36** and
**3–9** low samples respectively. For example, an 82 ns pulse starting
0.5 ns after a 48 MHz edge covers edges at 20.83, 41.67 and 62.50 ns
and ends before 83.33 ns. A transmitter cannot originate an 82 ns EOP.
Requiring eight low samples at the receiver would hide a failure. Even
160 ns spans only 7.68 clocks.

### Inputs and starting state

The [monitor](../../verif/formal/programs/usb.v) starts when the first
SE0 reaches the machines. The raw pins have already supplied two low
samples to the two input registers. The counter starts at 2, subtracts
the symbolic total low width and measures elapsed periods from the first
raw J sample (age zero) to the first observed driven K. A registered
pad write appears at the next observation. This convention matches the
USB peer's edge indices. Sub-clock phase can add up to a period to the
physical interval.

- Use the [endpoint-zero driver](../../sw/mimic/drivers/usb_device.py)
  and [shipped source](../../sw/examples/usb_device.pio), normal polarity,
  no bypass, no retry or interrupt endpoint. Low speed puts D+ on pad 0
  and D− on 1, full speed reverses them. In pad order 1,0 the host gives
  00 for the remaining SE0, then 10 (J driven or pulled up) through the
  response window. No other transmitter, reset, glitch or second packet
  intervenes. The receiver sees its own outputs when enabled. Both pads
  start released with J in the output latch. The check forbids partial
  drive or an invalid pair up to the first K.
- The proof assumes a correctly captured prefix. For ACK, SM1 has an
  accepted token and a good data CRC. CRC_OK is supplied high, the FIFO
  can accept data, and the stall counter and delay start at zero.
  Low speed may be at PC 19 or 20. Full speed may be anywhere at PCs
  19–23 with X and Y nonzero. The previous sampled D− is free, then
  PIN_MATCH follows D− one clock late.
- For IN, SM2 is at 25 or 26 with a matching token (ISR equals Y).
  There is zero residual delay at low speed and zero or one at full
  speed. The reply decision is stable. A complete queued DATA0 has two
  words left in TX, zero OSR count and a zero first SYNC bit at bit 17.
  Otherwise TX is empty and flag 6 chooses NAK or STALL. HOLD is clear.
  The unused FIFO data bus reads zero. No later payload bit is needed.
- SM3 is waiting at PC 0 without delay, with the driver's handshake words
  in Y and ISR. IRQ 0 and 1 start clear and follow the registered writes
  of the two participating machines. No other writer changes flags or
  pads. Both machines run continuously with the driver's ROM, divider,
  watchdog and pin settings, NRZI and stuffing after six ones. Every
  divider phase is allowed, as is the previous edge detector sample.
  There is no pending injected instruction, split instruction, coder
  half-bit, host operation or restart. Other inputs are inactive.

### What the solver and the walk found

[SBY with BTORMC](../../verif/formal/programs/usb.sby) checks two unmodified
`mimic_sm` instances, SM1 or SM2 paired with SM3. The harness implements
the needed synchronizer, line sense, IRQ and pad logic from `mimic_core`.
The [runner](../../verif/formal/programs/usb.py) checks the assembled
words against the driver's actual model memories, including the generated
full-speed receiver. Depth 142 covers even 36 + 104 clocks from the first
low sample. Depth 40 covers 9 + 30. These are bounded proofs of one
response from the stated entry states. The trigger cannot be postponed
past the end of the run.

**Low speed.** The RTL checked both the USB limit and the model's tighter
ranges. ACK took 36–78 clocks (99.79 s). The IN task (240.89 s)
checked DATA at 35–74, NAK at 52–94 and STALL at 56–98. Covers reached
all four kinds, ACK at BTOR step 71 and the IN responses at 70, 87
and 91 (39.02 and 142.19 s respectively).

**Full speed.** With the entire width range free, `fs_all` failed at step
28 in 7.74 s. The solver chose three low samples, PC 19 and previous
D− high. The jump takes one clock. WAIT at 23 stalls twice, then sees J
and wraps to 20. The watchdog needs **three consecutive stalls** to
reach PC 24. No IRQ asks for the ACK. The pads remain released at age 26.
Two additional checks pin down reachable examples against age 30.

- `fs_short` follows the same path and fails at step 32 in 0.88 s.
- `fs_seven` starts at PC 21 with previous D− high. PCs 21, 19, 20, 21
  and 22 consume five of seven samples. WAIT again stalls only twice.
  This fails at step 36 in 0.92 s.

The [whole-core replay](../../verif/formal/programs/usb_replay.py) starts
from driver setup and sends SETUP to address 0, endpoint 0, then DATA0
with GET_DESCRIPTOR bytes `80 06 00 01 00 00 12 00`. For the second
example the final K run ends one sample earlier. The model reaches the
two stated PCs with good CRC. In both examples the Verilog and model
leave both pads released for 18 bit times after SE0. Increasing the low
width from 3 to 4 or from 7 to 8 restores the first K at age 21.
These are sampled receiver stimuli. I did not model a cable or hub to
produce them. All ten replays, including the controls, agreed on pad and
host-bus behavior for 17,864 clocks.

**Conditional diagnostics only.** Restricting full-speed ACK to 8–9
samples gives 15–21 clocks (8.07 s). Restricting IN to 4–9 gives DATA
12–20, NAK 17–25 and STALL 18–26 (7.01 s). Covers reached ACK at 23
and the IN responses at 20, 25 and 26 (3.67 and 5.04 s). These restrictions
exclude inputs a real receiver must tolerate. A 26-clock sampled result
also leaves no margin for sampling phase or electrical delay.

**Independent count.** `mimic.paths.span` walks the assembled programs.
From PC 27 the IN machine needs 8 ticks to the first DATA OUT or 4 to
IRQ 0 at low speed, 16 or 8 at full speed. The good-CRC path to IRQ 0
takes 2 ticks from PC 21 at low speed or 5 from watchdog entry 24 at full
speed. From the IRQ wait, SM3 has three paths of 12 or 13 ticks. One
low-speed receiver tick is eight clocks and a handshake tick is four.
Both tick every clock at full speed. The cycle model enumerates the
entry PCs, delays, prior pin levels, divider phases, widths and response
choices to resolve waits and include registered handoff and pad timing.
It gives exactly the ranges checked above. Within 180 clocks it also
finds missing replies for some initial states at widths 3–7 for ACK and
3 for IN. Only the two ACK failures above were verified from a complete
packet prefix. The other initial states may overapproximate real packets.

**One extra instruction.** The runner inserts `nop [15]` at `go` in a
copy of `usb_hs`. The assembler relocates the jumps. The extra 16 ticks
cost 64 clocks at low speed and 16 at full speed. With PC 19, previous
match high and a two-bit SE0, the model gives 112–126 and 33–36 clocks.
Checking just the protocol window fails at step 135 (97.90 s) and
33 (0.91 s), respectively. The low-speed counterexample already has
both drivers enabled at age 104 but still drives J. In whole-core replays
with nominal SE0 the extra instruction moves the first K from 49 to 113
and from 17 to 33.

## Reproduce

From the repository root, with Python 3, SBY, Yosys, Yices and Boolector
including `btormc` on PATH, run

```sh
python3 verif/formal/programs/run.py
python3 verif/formal/programs/usb.py
```

For USB the runner expects PASS for the low-speed checks, the two
restricted full-speed checks and all four cover tasks. It requires FAIL
at the specified step for both delayed copies and all three full-speed
counterexample tasks. The SBY files mark those failures as expected.
The traces are under `verif/formal/programs/build/<task>/engine_0/`.
To reproduce the independent packet-prefix checks with pytest, Verilator,
Make and a C++ compiler, run

```sh
obj="$PWD/verif/formal/programs/build/replay"
make -C verif/replay OBJ="$obj"
PYTHONPATH=sw:verif/replay REPLAY_SIM="$obj/Vreplay_top" \
  python3 -m pytest -q -p recorder verif/formal/programs/usb_replay.py
```

### I²C and 1-Wire run details

Tested on base `60e8fc9` with SBY 0.65, Yosys 0.65+71, Yices 2.7.0 and
BTORMC 3.2.4. The two proofs and two cover tasks must pass. The four
bounded mutation tasks must return FAIL at the expected step. Their
depths are 440 for I²C and 600 for 1-Wire. See
`verif/formal/programs/build/<task>/engine_0/trace*.vcd` and `logfile.txt`
in each task directory.

The runner assembles the shipped files, runs their drivers on the model
and emits constant ROMs and configuration registers. The
[harness](../../verif/formal/programs/deadline.v) instantiates the chip's
[`mimic_sm`](../../src/mimic_sm.v) and indexes the ROM with its PC. It
specializes [the core's](../../src/mimic_core.v) two input registers and
masked pad writes to one writer, normal polarity, no bypass or loopback,
and initially released, low output latches. After one reset edge it forces
the entry jump, PULL and MOV into Y with the preload word available.
Then the machine runs continuously. No further host actions, resets,
divider restarts, FIFO traffic, coder, store or CRC activity occur.
Unused inputs are tied off. Both wires have ideal pull-ups.

The [SBY file](../../verif/formal/programs/deadline.sby) exposes divider
and watchdog counters. The helper assertions prove the register and PC
values at long waits, the relation between low time and watchdog count,
and the scheduled SET time. None is an input assumption. This is how a
16-step induction can cover a pulse lasting hundreds of clocks.

I repeated all eight tasks in a clean checkout of the staged files. The
three existing test files for the I²C target, 1-Wire device and path walker
passed 100 cases. The skipped sigrok case passed separately with the board
tools on PATH.

## What I did not check

I stopped at the full-speed USB counterexample. I did not test CAN bit
timings or SPI setup time. The USB proofs start after packet capture.
They do not prove token recognition, CRC computation, all reachable
prefix states, later bits, retries, other endpoints or concurrent host
updates. The whole-core replays cover specific packets only.

For I²C and 1-Wire I did not check START detection by the watcher,
repeated START, later bytes, stretching, ACK hold through the ninth high,
resets during a command, presence width, ROM data, other machines sharing
pins, host loading or the full core. No proof covers metastability,
glitches, pad or pull-up delays, electrical thresholds, gate timing or
hardware.

## Follow-up on the full-speed receiver

Commit `5c0f816` changes the programs loaded by the driver. The chip,
clock, instruction memory size and three-stall watchdog are unchanged.
The [original trial](program-deadlines-2026-12-17.md#usb-reply) and its
reproduction instructions describe `1503570`. Running the same commands
on this branch now requires both previously silent packets to get an ACK.

### Why two samples were not enough

At four clocks per bit SM1 spends three or four clocks sampling and
checking transitions before its next WAIT at PC 23. A falling D− edge
can skip a WAIT altogether. In the two traces below, the last WAIT
saw SE0 for two clocks. The third stall needed to branch to the CRC
check never came. SM2 also tested the line only once per four clocks
and could step over three low samples at the end of IN.

| Good SETUP DATA0, previous D− high | Starting PC | Original first K | Fixed first K |
| --- | ---: | --- | ---: |
| 7 low samples, last K one clock short | 21 | No drive in 18 bit times | 21 clocks |
| 3 low samples, last K nominal | 19 | No drive in 18 bit times | 25 clocks |

Count from the first raw J sample after SE0 to the first driven K.
The [whole-core witnesses](../../verif/formal/programs/usb_replay.py)
send a complete SETUP and GET_DESCRIPTOR data packet, check the
starting PC and good CRC, and observe the direction and level of both
lines. The original and corrected replays each agree with the model.

[Earlier full-speed tests](../../sw/tests/test_usb_full_speed.py)
changed the rate, jitter and initial phase. The [host](../../sw/mimic/peers_usb.py)
leaves the final bit boundary and the end symbols out of its jitter
loop. It sends two host bit times of SE0. Rounding that interval can
vary the sample count, but does not independently sweep width and
the receiver's position at the last edge. The nominal waveform test
explicitly expects eight samples. Even a 160 ns transmitter pulse spans
only 7.68 periods at 48 MHz.

### What the loaded machines do

* SM0 and SM2 test the line one and two clocks after each IN. The
  longest gap between tests is three clocks. An IN taken during SE0
  shifts nothing. The first K starts the four-clock token loop.
* After handing off a matching SETUP or OUT, SM0 waits for the next
  packet and watches its end every clock. Taking the first synchronized
  SE0 sample as tick 0, SM0 holds IRQ1 high on ticks 2 through 7.
  SM1 waits for IRQ1 low at PC 23. It reaches that wait during the
  pulse on ticks 2 through 5, leaving at least three stalls. SM0 uses
  22 of its 32 words, up from 17. SM1 and SM2 still use 32 each.
* The pulse alone cannot start a handshake. SM1 first checks the CRC,
  then raises IRQ0 at PC 28 and sets IRQ1 on the next clock. SM3 waits
  for IRQ0 before reading the selector. The monitor checks IRQ1 at
  the actual branch. Requesting the handshake one tick earlier keeps
  the optional interrupt endpoint within its tested turnaround time.

Reducing the watchdog to two stalls instead lost good SETUPs at some
clock offsets. Removing a delay in the interrupt sender still missed its
turnaround deadline. Neither change is in the driver.

### Checks on the corrected programs

The [bounded check](../../verif/formal/programs/usb.v) keeps the original
8–26 clock deadline and depth 40. Width is free from 3 through 9 on
both paths. For ACK it runs SM0 from its DATA end wait at PC 19,
SM1 from any PC 19–23 with either previous D−, and SM3 waiting for a
request. For IN it covers PCs 23–26 including the old 25 and 26,
each with residual delay zero or one. The model enumerates the same
choices independently.

| First driven K | Full speed, 48 MHz | Low speed, 24 MHz |
| --- | ---: | ---: |
| ACK | 16–25 | 36–78 |
| Queued DATA | 11–20 | 35–74 |
| NAK | 16–25 | 52–94 |
| STALL | 17–26 | 56–98 |

Run `python3 verif/formal/programs/usb.py` from the repository root.
The checks for all widths, each original witness and all covers must
pass. Only the deliberately delayed copies should fail. The low-speed
proof still uses the 16–36 sample receiver range and depth 142.

The [regression](../../sw/tests/test_usb_eop.py) sends complete packets
through the driver. It checks SETUP and OUT followed by DATA and checks
IN with data ready, empty and stalled. Each full-speed width gets four
start phases crossed with four final-edge positions. The tests compare
every clock of the reply to the independent peer, including release.
Another 28 damaged-CRC packets must stay unanswered. A separate run at
160 ns used 25 equally spaced phases of one sample period and five
transactions per phase. All 125 passed on the model and Verilog over
121,250 clocks.

At 24 MHz the tests send the same literal 3–9 sample widths at all 16
start phases, plus 16, 32 and 36 samples. On these waveforms the first
line test comes four clocks after SE0 starts. Widths 3 and 4 go
unanswered, while 5–9 and the three in-range values get the expected
reply. The 3–9 sample probes are outside the low-speed receiver range.

These are digital results for endpoint zero. The bounded check begins
with a correctly captured prefix, a good CRC for ACK, space in the FIFO
and the token machine already waiting for DATA to end. It does not
prove every prefix, missing DATA, concurrent driver operations, retries
or interrupt IN. The optional retry loop still tests the end of IN once
per bit and needs four samples for all phases. No electrical, pad,
hardware interoperability or compliance test was made.
