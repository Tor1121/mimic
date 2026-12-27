# Which PIO step costs one more tick?

An OUT that uses the last bits of a word may also fetch the next word.
Can another OUT use it on the very next tick? Case **40** asks exactly
that. Its first OUT shifts nine bits against a threshold of eight. The
model predicts PC 4 then 5. Seeing 4 twice would mean the next instruction
took longer. The mirror test **126** shifts nine bits into the input
register, pushes a word and immediately executes another IN.

**The Pico answered on December 26: 445. One rule, past-threshold, gives all
4,200 cases, both runs of each.** The model as it was gives all but the 84
that ask this question. So among 3,767 pairs of steps never measured before,
this was the only rule that the model did not know. The
[readings](readings-2026-12-26.txt) are kept as printed.

The first attempt that evening stopped at the start check before it measured
anything: the Pico had just been plugged in and every register was at its reset
value, but the instruction memory did not read as zeros. That part of the check
is gone, since every case writes the words that it runs. Only the first line of
[expected.tsv](expected.tsv) changed with it, the hash of the board script.
No prediction did.
The earlier Pico results motivated the test. [pio_refill.py](../pio_refill.py) settles the rest of the rule: the count
stops at 32, so a threshold of 32 cannot be passed.

## Run on a bare Pico W

Use a freshly power-cycled RP2040 Pico W with stock 125 MHz MicroPython,
no startup program, USB only and nothing on the headers. Close other
serial programs. From the checkout root in Windows Command Prompt with
Python 3.11 or newer, use a fresh output name.

```cmd
py verif\silicon\pairs\step_pairs.py run COM9 step-readings.txt
py verif\silicon\pairs\step_pairs.py compare step-readings.txt
```

The first command also compares after saving. The second works offline.
No Python packages are needed. Budget ten minutes. There are 105 batches
of 40 cases. To finish in ten minutes each batch needs to average under
5.7 seconds including USB. The host prints progress after each batch.
Real elapsed time is unknown.

The reader never configures a GPIO, pad or PIO1. It requires unused PIO0
in reset state. Before each batch it checks the registers against their
reset values. A finally block stops the
machines, resets just PIO0 and rechecks its defaults after success or an
exception. A stopped user's program could have hidden state the checks
cannot read. **Do not run this on a board with other work loaded.** The
reset is how we restore a freshly powered PIO0. Arbitrary live state
cannot be saved and restored. Loss of power or a firmware crash can
interrupt software cleanup.

## How to read a difference

Both repeats record nine PC digits, FIFO levels (RX in the high nibble,
TX in the low), IRQ flags and a full-speed result. SM0 starts at address
3. It runs one tick per divider restart, then stops before the next tick
at divider 65535. For selected profiles the processor frees a full RX
slot, feeds an empty TX and clears IRQ0 after tick two. This makes a
stalled instruction retry. Every fifth case also runs at divider one
without processor intervention. SM0 sets IRQ6 after the two operations.
SM1 waits for low at a fixed deadline, tick four plus the programmed
delay. PC 30 means it found the flag high and stayed there. PC 31 means
it got past the wait. The result is 256 times SM1 PC plus SM0 PC, or zero
when omitted. This catches a single clock crossing that deadline, even
when the final SM0 PCs agree.

[expected.tsv](expected.tsv) was frozen separately in commit
`62334f10feee7edc65bd49daaa999f08566c344d`. Its first line binds the
board script by SHA-256, renewed once when the start check changed. Each row has the case number, a star where rules
disagree, all five readings and the model's tick labels. The model column
uses unchanged PIO_COMPAT 0x50. The other columns apply the four existing
refill hypotheses in memory. No observations are used to select constants.

| Postpone the refill when… | Different cases | Different full-speed results |
|---|---:|---:|
| cumulative count exceeds threshold | 84 | 7 |
| cumulative count exceeds 32 | 4 | 1 |
| OUT takes 32 | 12 | 3 |
| destination is NULL | 36 | 3 |

The 84 starred cases distinguish all five files. Compare prints each
departure from the model, the pair around the first changed PC and rules
matching **both** repeats. For a final-state-only difference it prints
the entire stepped trace. The exit status is nonzero for any model
difference. A repeatable result outside all five columns deserves
investigation. Also check the whole-file fit. A mixture of individually
known outcomes could still exclude every single rule. Two different
repeats suggest checking the setup before attributing a cause.

## What counts as a step?

A step is one enabled divider tick on one machine. Stalls, retries, delay
ticks and IRQ waiting ticks count. Stopping between pulses keeps adjacency.
A restart of the machine breaks adjacency. Processor-forced setup and
readback instructions are excluded. A PIO EXEC child is included.

Read `out/null/-/past/F0/RAU` as OUT to NULL, no condition, past the
threshold, TX full and RX empty, a pull this tick and both automatic
modes enabled. In order the fields are

1. Operation, including separate PUSH and PULL, delay and IRQ hold.
2. Operand, source, destination or condition. MOV gives destination.source.
3. Condition outcome (1 true, 0 false, dash when absent). WAIT uses
   satisfaction, conditional FIFO operations use the threshold test.
4. Before-count plus requested width relative to the threshold, before
   saturation. A suffix 32 records a width of 32. On a stall this is the
   attempted shift.
5. TX then RX before the step. 0 means empty, m intermediate, F full.
   A disabled queue counts as empty.
6. Flags S stall, P push, R pull, D encoded delay, X active side-set,
   E EXEC child, W wrap taken, A autopush and U autopull.

### What was missing?

[prior.tsv](prior.tsv) lists 6,416 distinct ordered pairs with their
source suites. The three 2,048-pair sets and 270 public cases use the
original readers. The 300 single-machine programs use the batch rehearsal.
The input-age and IRQ-release scripts use their register fixtures.
[legacy.py](legacy.py) maps the smaller decorator programs to equivalent
instructions, including reserved words, TX stall, restart, injected delay,
corner cases and the earlier stalled-IN regression. The short loops use
enough ticks to repeat their steady states. The pending refill run is
excluded. The older logs do not record every internal instruction. These
are **inferences from replay**, including the disputed public program.
The model and old Pico may have taken different paths.

Reachability here means a concrete execution in a bounded experiment.
[board.py](board.py) crosses 21 first words (including OUT EXEC), 20
second words and 10 starting profiles. The profiles vary both automatic
modes, FIFO edges, previous shift count, wrap, delay, side-set, EXEC
child and stall release. Y holds the child. OUT EXEC only runs first
with a known OSR. We run all 4,200 candidates, retaining only consecutive
steps that actually execute. A stall can prevent the nominal second word
from ever running. No Cartesian product of independent flag labels is
assumed reachable.

| Window | Distinct pairs | Missing before | Without a new witness |
|---|---:|---:|---:|
| Nine stepped ticks | 3,735 | 3,716 | 0 |
| Additional full-speed pairs including SM1 | 55 | 51 | 0 |
| Combined | 3,790 | 3,767 | 0 |

[missing.tsv](missing.tsv) gives each missing stepped pair, a case and
the first tick of that pair (one-based). [fast-extra.tsv](fast-extra.tsv)
gives additional pairs, case and prior status. The bounded set includes
84 cases of a past-threshold OUT with a pull followed by OUT, and 56 of
a past-threshold IN with a push followed by IN. Zero remaining means
every gap in this matrix has a planned test. Hardware coverage is pending.

The matrix uses threshold eight, right shifts, separate four-word queues,
no external signals and a limited instruction vocabulary. It does not
exhaust divider phases, thresholds, pin timing, arbitrary child programs
or longer histories. A PC trace cannot see data-only corruption, distinguish
all self-loops from stalls or prove exactly where an earlier error began.

## Offline reproduction

From the checkout root in the repository's Linux test environment with
Verilator available, use a scratch directory. Public replay fetches
SHA-256 checked sources if missing. The last command checks existing
frozen files byte for byte after normalizing line endings.

```sh
d="$PWD/verif/silicon/pairs"
sh verif/silicon/third-build.sh
work=$(mktemp -d)
cd "$work"
for s in machines second third public pico_random corner_cases in_stall inject_delay input_age irq_release reserved restart_edge txstall
do
    python "$d/prior.py" "$s" /tmp/pubcache || exit 1
done
python "$d/report.py" history .
python "$d/check.py" model /tmp/third-core/third.so
for r in past-threshold count-past-32 takes-32 to-null
do
    python "$d/check.py" "$r" || exit 1
done
python "$d/fault.py" model.rows | diff - "$d/faults.txt"
python "$d/report.py" combine .
```

The third experiment's bridge compared all 1,829,329 simulated clocks of
both trials, including setup and register accesses. Zero differences.
It checks bus reads, pins, IRQ, configuration, state of every machine,
divider and logical FIFO contents. The board reset controller and USB
are outside this core. The full-speed simulation uses 32 clocks to reach
a halt or permanent stall. The board allows 10 microseconds.

[faults.txt](faults.txt) gives a witness for each opcode family, both
EXEC paths, child, delay, hold, FIFO transfer, wrap, side-set and stall.
Each line gives category, case, one-based tick, normal PC trace and
faulty PC trace. [fault.py](fault.py) adds one delay tick to that step
in an isolated model instance. This shows the sensitivity of the
recording for each category. A delay in a permanent halt can remain
invisible.
