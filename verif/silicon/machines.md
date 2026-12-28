# Two writers and a sampler on a bare Pico W

**A Pico W ran all 2,048 pairs on December 26, 2026.** Both runs of every
pair gave the same readings, and the pin control was one clock late, as
before. The [readings](machines-2026-12-26.txt) differ from the
[predictions](machines_expected.txt) in 1,669 pairs. In all but 11 the
final registers, data and flags are right and only the moment of a pin
change is wrong. Two rules explain every difference:

* **A delay on `mov exec` counts.** The Pico waits that long, then runs the
  executed instruction. The datasheet says the delay is ignored, and the
  model followed it.
* **A fractional divider starts more evenly.** At 1.5 the ticks come at
  clocks 0, 1, 2, 4, 5, 7. The model had 0, 1, 3, 4, 6, 7. The average speed
  is the same. No tick is off by more than one clock.

With both rules [all 2,048 pairs agree](machines_rules.py) on every sampled
clock. The rules were found from these readings, so new programs must still
confirm them. Halves and quarters cannot tell two versions of the second
rule apart.

The rest of this page was written before the run.

## Later, after review

Use a freshly powered RP2040 Pico W with MicroPython, USB only, nothing
on the headers, no other program using PIO0. The script overwrites PIO0
program memory and machine settings. It checks for enabled machines,
stops PIO0 in a finally block and restores both GPIO function registers.
Use a new output filename. From the repository root in Windows CMD run

```bat
py -m pip install mpremote
py verif\silicon\random_machines.py run COM9 machines-readings.txt
```

One upload runs the control then 2,048 pairs twice. The host displays
progress every 100 cases, saves both trials even on disagreements, then
compares offline. The five-minute target remains to be tested. To repeat
the comparison without a board use

```bat
py verif\silicon\random_machines.py compare machines-readings.txt
```

For a stable failure, substitute its number for 12 below. This optional
command **uses the board again**. It records every trial script and its
readings in a new directory. It tries replacing instructions by NOPs
while preserving addresses, handshake and direction changes. It keeps
the same broad symptom (state or trace), which may have a different
cause. Inspect reduced.py and the raw readings before drawing conclusions.

```bat
py verif\silicon\random_machines.py shrink COM9 12 reduction-12
```

## Experiment

Each case number independently seeds the generator in [pio_machines.py](pio_machines.py).
The control (-1) drives both pins high on the first tick. SM0 (slots
1–15) raises a request with IRQ WAIT. SM1 (16–30) acknowledges with
WAIT 1 IRQ. Both also set and clear private flags. A random permutation
places FIFO, pin, flag and MOV EXEC blocks after the handshake. The only
EXEC children are SET PINS and SET Y loaded into X before launch.
Each writer enters above its halt, wraps back to it and jumps to itself.
SM2 wraps at slot 0, sampling GPIO2 and GPIO3 every system clock.
The joined FIFO holds the first 128 clocks. The sampler then stalls.
Later transitions are outside this window. For 15 predicted pairs the
last sample differs from the final driven levels.

A single CTRL write launches and restarts the dividers together. No PIO
access occurs for 20 microseconds (at least 960 clocks). Each writer
takes at most 14 instructions plus one child, each with at most two
delay ticks at divider at most five. Even serialized across the handshake
these need under 500 clocks including release. All TX data is available
before launch and each writer produces only one RX word. The model waits
320 clocks and checks both halt PCs. Direction changes release only a low
pin. The simulation assumes an undriven input reads low.

After the clock header each line holds decimal case, trial, FLEVEL,
IRQ, masked output and enable, sampler PC, eight sample words (earliest
pair in bits 31–30), then each writer's PC, RX words, ISR, X, Y, OSR
and remaining TX words. FLEVEL gives queue lengths before destructive
readback. The host subtracts the model control edge from the measured
control edge once, accepting only a clean simultaneous step with 0–8
additional clocks. It prefixes the predicted traces with that many zeros
and compares all 128 samples without any further alignment. State and
repeat comparisons use exact values.

## Offline reproduction

Run from the repository root. The predict command writes only to a
missing predictions file, so use a separate scratch checkout to regenerate.
The other commands leave predictions intact.

```sh
python verif/silicon/random_machines.py coverage
python verif/silicon/random_machines.py rehearse
python verif/silicon/random_machines.py mutants
mpy-cross -o /tmp/machines.mpy verif/silicon/pio_machines.py
```

Counts are generated instructions including the EXEC child and one
halt per writer, excluding setup, sampler and repeated stall or halt
cycles. All 4,096 programs reached their wrap and halt in rehearsal.

| Instruction | Count | Relative subset |
|---|---:|---:|
| IRQ WAIT | 2048 | 1011 |
| WAIT 1 IRQ | 2048 | 1037 |
| IRQ SET | 4096 | 2058 |
| IRQ CLEAR | 4096 | 2058 |
| SET PINS | 6797 | |
| SET Y | 5754 | |
| MOV PINS | 4096 | |
| MOV EXEC | 4096 | |
| OUT PINS | 4096 | |
| IN Y | 4096 | |
| PUSH | 2055 | |
| PULL | 2045 | |
| JMP | 4096 | |
| NOP | 4449 | |

Of the writers, 2,041 use autopush and 2,051 use autopull.
13,742 instructions use level side-set and 2,914 use direction side-set.
27,276 encode nonzero delay, including ignored parent delays on EXEC.
1,025 pairs share GPIO2. All share an IRQ flag.

| Divider | Writers | Shared IRQ | Pairs |
|---:|---:|---:|---:|
| 1 | 569 | 0 | 250 |
| 1.5 | 558 | 1 | 258 |
| 2 | 617 | 2 | 259 |
| 2.25 | 567 | 3 | 249 |
| 3 | 631 | 4 | 262 |
| 4 | 561 | 5 | 254 |
| 5 | 593 | 6 | 254 |
| | | 7 | 262 |

The first 32 pairs exercise four disposable in-memory model copies.
Polling only on divider ticks changes 21 pairs, repeating the IRQ WAIT
side-set changes 17, reversing writer priority changes 3 and shortening
nonzero delays by one tick changes 32. These checks exercise sensitivity
of the experiment. Silicon agreement remains open.
