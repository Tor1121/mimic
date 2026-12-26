# Second Pico W experiment

**The Pico W ran this set on December 26, 2026.** The [printed
comparison](second-summary-2026-12-26.txt) gives 361 of 2,048 different for
late-spend, 939, 1,870 and 1,946 for the others. So late-spend was right in
1,687 new pairs, and these rules hold on programs they were not fitted to:

* a cleared flag ends `irq wait` on any clock
* a delay on `mov exec` and on `out exec` is spent before the child runs
* a fractional divider applies its carry one tick later

All 361 are in the two groups that wait for GPIO3. There the Pico goes on
one clock sooner. If `wait gpio` sees a pin one clock before `in` does, the
model gives all four totals and all 350 readings in the printout. That rule
was found from this run. [A test of its own](pio_input_age.py) then
[confirmed it](pio_input_age-2026-12-26.txt): `jmp pin` and `wait gpio` see a
pin one clock before `in`, `mov` and `wait pin`. With every rule the model
gives [all 2,048 readings](second-2026-12-26.txt).

The rest of this page was written before the run.

## After review, on a bare Pico W

Start with freshly powered RP2040 MicroPython, USB only, nothing on
the headers and PIO0 unused. Run from the repository root in Windows
Command Prompt with Python 3 and mpremote installed. Use a new filename.

```bat
py verif\silicon\random_second.py run COM9 second-readings.txt
```

The host uploads one script, shows progress every 100 cases, records
both trials in one local file, then compares each complete hypothesis
with that same file. A partial file or a changed control fails the run.
The command also exits nonzero if no single hypothesis explains every
pair. To compare the saved file again without accessing a board run

```bat
py verif\silicon\random_second.py compare second-readings.txt
```

The board prints only readings and clock/completion markers. It overwrites
PIO0 program memory and settings, drives GPIO2 and GPIO3, stops PIO0 and
restores the pin functions in a finally block. No PIO access occurs during
the 20 microsecond settling interval. The five-minute target is unverified.

## Four predictions

The [first experiment](machines.md) motivated two changes. We spend the
MOV EXEC delay before the child and use either divider update from
[machines_rules.py](machines_rules.py). Late applies a carry one tick later.
Strict carries only above 256, retaining exactly 256. Both use the existing
MEASURED IRQ WAIT release rule. The first experiment did not establish
whether OUT EXEC spends its parent delay. For each divider we predict both
spending it before the child and ignoring it. All other behavior, including
how a stalled child resumes, follows the model. A child that waits for a
pin can mask its parent's delay. Neither the child nor its stall behavior
was independently established by the first set.

The first control showed one additional clock between output and input.
We apply it inside the simulated feedback path, including pin waits. The
new control must show both pins rising at sample 4 (zero-based) and match
the entire expected row. There is no alignment search or per-case choice.

## Programs and capture

Seeds 0x92510000 through 0x925107ff select 2,048 pairs independently
of the first set. SM0 runs at addresses 1–14 and SM1 at 16–29, with
self-jumps at 1 and 16 reached by wrap. SM2 uses 0, 30 and 31. The first
window starts at 0 and samples both pins on each of 128 clocks. For the
512 slow pairs, each trial also replays the writers with a fresh divider
restart and starts SM2 at 30. A four-clock SET and four 31-clock jumps
put the first IN at clock 128, capturing through clock 255. This adds
512 windows per trial. It assumes deterministic replay. The two complete
trials must be identical.

Each raw row starts with case and trial, followed by one or two consecutive
[first-format](machines.md) records including final state for each window.
The predictions omit the trial number and keep one row per case. During
rehearsal we separately record each driven bit on every clock through 269,
check halt addresses, compare the joined samples against that history and
count transitions on each pin separately. A simultaneous pair counts twice.

## Pre-run counts

All four variants captured 17,218 of 17,218 predicted pin changes. The
number caught in the later window (including its first sample) was

| Prediction file | Edges at clocks 128–255 |
|---|---:|
| [Late, spend](second_late-spend.txt) | 573 |
| [Late, ignore](second_late-ignore.txt) | 542 |
| [Strict, spend](second_strict-spend.txt) | 591 |
| [Strict, ignore](second_strict-ignore.txt) | 560 |

Holding OUT behavior fixed, 1,699 cases distinguish late from strict in
either comparison. For 1,691 pairs the sets of possible readings under
the two divider rules are disjoint even with OUT behavior unknown.
626 cases distinguish spend from ignore under either fixed divider rule.
531 pairs have four distinct predicted records.

* MOV EXEC has 741 delayed and 283 undelayed parents. OUT EXEC has 722
  delayed and 302 undelayed parents. Each has 128 stalled WAIT children.
  Another 256 pairs use a normal WAIT on GPIO3. 256 use IRQ WAIT.
* The 512 conditional JMP !Y instructions split into 260 taken and 252
  untaken. The branch, pulse and EXEC blocks occur in shuffled orders.
  13 instructions have delay 31.
* Autopush thresholds 2, 5, 8, 16, 24 and 32 occur 89, 79, 77, 81, 89
  and 97 times. Autopull thresholds 3, 7, 12, 16, 31 and 32 occur 80,
  88, 90, 88, 89 and 77 times.
* Every whole part from 1 through 20 occurs. Among 4,096 writer dividers
  there are 252 distinct fractional fields including zero. Counts for
  0, 1/256, 3/8, 5/8, 3/4 and 255/256 are 743, 483, 496, 476, 504
  and 471 respectively. Other fractions come from uniform draws.

Against late-spend on cases 0–63, checking IRQ release only on divider
ticks changed 6 pairs (first 3), ignoring MOV EXEC delay changed 19
(first 0), and restoring the original divider changed 54 (first 0).
Ignoring OUT EXEC delay changed 21 (first 8). All changes were in memory.
These counts show sensitivity. Only a new hardware run can test the rules.

## Offline checks

The host combines [the new board code](pio_second.py) with the first
reader's read_sm and main functions. Compile the complete upload.
The predict command generates all four files exclusively in a scratch
copy where they are absent. It refuses to overwrite existing predictions.

```sh
python verif/silicon/random_second.py emit /tmp/second-upload.py
mpy-cross -o /tmp/second-upload.mpy /tmp/second-upload.py
python verif/silicon/random_second.py coverage
python verif/silicon/random_second.py faults
python verif/silicon/random_second.py rehearse
```
