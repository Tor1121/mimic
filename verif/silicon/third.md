# Third bare Pico W experiment

The [single prediction](third_expected.txt) comes from the trial branch's
unmodified model at PIO_COMPAT = 0x50 (MEASURED and INPUT_STAGE).
**The Pico W gave exactly what was predicted: 0 of 2,048 pairs differ.** The
[readings](third-2026-12-26.txt) are from December 26, both runs of every
pair agree, and nothing was changed after them. The compatibility register
belongs to the model and trial RTL. The Pico script never accesses it.

## Gaps in the first two sets

Run `python verif/silicon/third_coverage.py` to enumerate the generated
writers before execution. Counts below exclude initialization, halts,
the sampler and dynamic repeats. Divider counts are distinct fields.
FIFO settings count writers. Instruction counts include the indicated
parent or child once per program occurrence.

| Feature | First | Second | Third |
|---|---:|---:|---:|
| MOV Y, STATUS | 0 | 0 | 1024 |
| OUT PC | 0 | 0 | 256 |
| JMP PIN | 0 | 0 | 2048 |
| JMP Y-- | 0 | 0 | 256 |
| Joined writer RX | 0 | 0 | 256 |
| Joined writer TX | 0 | 0 | 256 |
| Left-shifting OUT | 0 | 0 | 128 |
| Autopush | 2041 | 512 | 512 |
| Autopull | 2051 | 512 | 512 |
| Both automatic | 1019 | 512 | 256 |
| Side-set with nonzero delay | 9523 | 0 | 7680 |
| Side-set and delay on EXEC | 1024 | 0 | 1024 |
| MOV EXEC | 4096 | 1024 | 512 |
| OUT EXEC | 0 | 1024 | 512 |
| WAIT GPIO child | 0 | 256 | 129 |
| WAIT PIN child | 0 | 0 | 127 |
| WAIT 1 IRQ child | 0 | 0 | 256 |
| IRQ WAIT | 2048 | 256 | 256 |
| Fractional fields including zero | 3 | 252 | 256 |

Both earlier writer sets wrap once into a halt. Neither fills a joined
writer queue, runs automatic transfers to exhaustion or samples STATUS
while a FIFO changes depth. The second set adds blocking children but
only WAIT GPIO. It introduces many fractions but drops side-set. The
first has side-set but only three fractional fields and no OUT EXEC.
Neither combines side-set and OUT PC, a delayed OUT EXEC and a relative
IRQ child, or a direct JMP PIN with an IN_BASE read in the same writer.

## New programs

The independent seeds are 0x36470000 through 0x364707ff. The low three
bits select one of eight equally represented paths. The generator varies
divider phase progression, FIFO thresholds, data, flags and instruction
delays. SM1 always reads GPIO2 with IN and branches on GPIO2 with JMP PIN.
It pushes one result and drives GPIO3. SM0 drives GPIO2 and uses GPIO3 as
its input base. Each writer has a separate pin. The first set remains
the shared-pin test.

| Case modulo 8 | What SM0 probes |
|---:|---|
| 0 | Join RX, read STATUS halfway through eight automatic pushes, stall the ninth IN with delayed side-set |
| 1 | Join TX, read STATUS during eight automatic pulls, stall on empty OUT with side-set |
| 2 | OUT PC takes a known target from TX while side-set drives a pin, skipping two SETs |
| 3 | Decrement Y and wrap back into a delayed pulse train until JMP !Y exits |
| 4 | MOV EXEC issues a WAIT PIN or WAIT GPIO child before SM1 raises GPIO3 |
| 5 | OUT EXEC issues a WAIT 1 IRQ child before SM1 sets the same relative flag |
| 6 | IRQ WAIT releases on SM1's acknowledgement, followed by delayed MOV EXEC |
| 7 | Autopush and autopull with delayed OUT EXEC, a second OUT and MOV STATUS |

The writers use slots 1–14 and 16–29 at most, including halt words.
The reused sampler reserves 0, 30 and 31. This set uses just the first
128-clock window. The dividers are below four and the longer wrap and
RX trains use dividers below 2.5. A single CTRL write restarts the
dividers and starts the three machines. The processor sleeps for 20
microseconds without accessing PIO. The two queue-exhaustion cases
remain stalled until stopped. SM0 ends at PC 12 or 13 respectively.
The others end at 1. SM1 ends at 16. Joined RX is drained before
unjoining. Joined TX has already been consumed before unjoining.

## After review, Windows Command Prompt

Use a freshly powered RP2040 Pico W with MicroPython, only USB connected,
nothing on the headers, PIO0 unused. The script takes over PIO0 program
memory and settings. It refuses an active PIO0, stops it in a finally
block, clears IRQ flags and restores the GPIO2 and GPIO3 function registers.
Run at the repository root with Python 3 and mpremote installed. Choose
a fresh output filename.

```bat
py verif\silicon\random_third.py run COM9 third-readings.txt
py verif\silicon\random_third.py compare third-readings.txt
```

The first command uploads one program, saves both raw trials of every
case and checks them. The host shows progress every 100 pairs. The second
command repeats the comparison offline. The ten-minute target has not
been measured. The board emits the same [raw format](machines.md) as
the first set. Predictions omit the trial number. No delay fitting is
performed. The initial control must match exactly, including the rising
edge at index 4. Missing, extra, unstable or differing rows fail.

## Reproduction

Use the repository's Verilator and C++ toolchain on Linux. The build uses
the existing lockstep shell and accesses the generated Verilator root
signals. A Verilator version with different signal naming may require
a bridge update. The prediction writer uses exclusive creation.
An existing file is compared in full. For fresh generation use a scratch checkout without third_expected.txt.

```sh
cd verif/silicon
sh third-build.sh
python third_check.py 1 /tmp/third-core/third.so
python third_check.py 2 /tmp/third-core/third.so
python third_check.py 3 /tmp/third-core/third.so
python third_faults.py
python random_third.py emit /tmp/third-upload.py
mpy-cross -o /tmp/third-upload.mpy /tmp/third-upload.py
```

The bridge sends the same bus and pad inputs to the unmodified model and
the Verilated core, including setup and destructive readback. Each model
bus access follows two idle clocks. The sleep is represented by 270
clocks, long enough for all programmed activity including the second
set's later window. On each clock it checks the read response on reads,
pad levels and enables, IRQ, debug flags, SM enables, compatibility,
input stage, instruction memory pointer, and all four machines' PCs,
X/Y, shift registers and counts, delays, pending instructions, forced
and blocked state, wait phase and index, divider count, fraction and
pending carry, configuration and both logical FIFO contents in order.
The first disagreement writes third-mismatch.txt with the suite, case,
program tuples, clock, pads, bus and field differences (model then RTL)
and aborts. This compares the PIO core. It does not simulate the physical
pads, serial transport or board processor.

The fault tests each change one rule in a separate in-memory copy of the
model and run one reading of every pair against the frozen file. They never
write predictions. The input-age fault routes JMP PIN and WAIT GPIO through
the extra stage, keeping the sampler and control unchanged. The other faults
poll the release flag only on divider ticks, ignore both EXEC parent delays,
or apply divider carry immediately. The original files remain unchanged.

## Offline evidence

An independent output history through clock 269, checked against the
samples with the fixed four-clock path, put all 14,159 predicted pin
transitions in the first window (counted per pin, excluding the control
and duplicate trials). The model recorded 512 blocked children, 256
full-RX IN stalls and 256 empty-TX OUT stalls. To repeat the check with
one trial per case use `python third_coverage.py --audit`.

The assembled upload compiled with mpy-cross. CPython and desktop
MicroPython produced byte-identical program tuples for the control and
all 2,048 seeds. Offline replay through the host run command preserved
the complete 4,100-line model output byte for byte and the separate
compare command accepted it.

| Fault, one at a time | Pairs differing out of 2048 | First case |
|---|---:|---:|
| IRQ release only on ticks | 177 | 6 |
| Ignore EXEC parent delay | 512 | 6 |
| Apply divider carry immediately | 1764 | 0 |
| Delay direct pin path by one clock | 316 | 3 |

The two WAIT-child groups can hide the parent's delay because the child
must wait for a later event in either case. Counts compare complete
readings and exclude the control.

| Suite | Pairs | Simulated clocks | Model vs RTL differences | Model vs saved Pico pairs differing |
|---|---:|---:|---:|---:|
| First | 2048 | 3006754 | 0 | 0 |
| Second | 2048 | 3215968 | 0 | 0 |
| Third | 2048 | 2652256 | 0 | 0 |

Total 8,874,978 clocks, including the control and both trials in each
suite. The second suite also replays its delayed windows. There were
no unstable model repeats. Hardware agreement for the earlier sets is
a regression check on the existing measurements.
