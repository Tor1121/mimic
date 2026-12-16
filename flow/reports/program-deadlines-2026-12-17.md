# Two program deadlines on the chip's Verilog · 17 December 2026

**Both proved by k-induction for every input satisfying the assumptions below.**
The Python model found the same worst cases. One extra instruction in each
program made the check fail.

| Pin event and response | Proved, in chip clocks | Protocol window | SBY depth | Wall time |
|---|---:|---:|---:|---:|
| I²C, SCL falls after a matching address and R/W bit → target pulls SDA low | 12 for read, 15 for write | ≤21 whole clocks at 48 MHz | 34 | 10.62 s |
| 1-Wire, master releases DQ after reset → device pulls DQ low for presence | 37–40 | 15–60 at 1 MHz | 16 | 1.46 s |

Depth is the configured base and induction depth. Both base cases and
induction steps passed with `smtbmc yices`. The results hold even if the
trigger comes much later than that depth. The times include SBY and Yosys
startup for each proof, excluding the Python walk, covers and mutations.

**Counting clocks.** Count the edge that first samples the changed raw pin
as clock one. Observe the registered output after each edge. For example,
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

## How the check can fail

The [runner](../../verif/formal/programs/run.py) inserts one NOP in memory
before `jmp ours` or before the presence SET and reassembles the copy.
A plain NOP breaks the tight program bound but leaves protocol margin.
A separate copy uses the delay field of that one instruction to exceed
the specification. For those runs `LIMIT_ONLY` removes the tighter check.

| Copy | Model response in clocks | Failed check, with output still disabled | BTOR bound | Wall time |
|---|---:|---:|---:|---:|
| I²C write, NOP | 16 | 15 | 421 | 1.28 s |
| I²C write, NOP [7] | 23 | 21 | 427 | 1.23 s |
| 1-Wire, NOP | 39–42 | 40 | 565 | 2.30 s |
| 1-Wire, NOP [11] | 61–64 | 60 | 585 | 2.41 s |

For covers and counterexamples only, I²C uses address `0x3A`, 16 clocks of
START hold, 30 low and 18 high. SDA may change five clocks into low and
the master releases it then for ACK. The 1-Wire master starts immediately
and holds low for 519 clocks, putting release across a repeat watchdog
trip. With the shipped images, covers reached the first low at ages 12
and 15 (bounds 418 and 421, 1.28 s together) and 40 (565, 2.19 s).
I checked the traces at the listed ages. BTOR reports the failing or
covered property one step after the monitor sample.

## Reproduce

From the repository root, with Python 3, SBY, Yosys, Yices and Boolector
including `btormc` on PATH, run

```sh
python3 verif/formal/programs/run.py
```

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

START detection by the watcher, repeated START, later bytes, stretching,
ACK hold through the ninth high, resets during a command, presence width,
ROM data, other machines sharing pins, host loading and the full core
are outside these proofs. I did not check metastability, glitches, pad
or pull-up delays, electrical thresholds, gate timing or hardware.
