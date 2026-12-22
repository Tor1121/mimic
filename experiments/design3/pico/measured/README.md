# Pico W observations and chip comparisons

[Open the searchable table offline](../../measured/pico.html) or
[download the complete 1,036-row ledger](all.tsv). Each observation
appears once beside the earlier predictions and five RTL replays. Every
row has a source reference, provenance and an impact classification.

**E1 leads, with C2 as fallback.** The Pico asserted side-set once on
IRQ WAIT and let another machine change the latch while waiting. E1
agreed. Main, candidate-A, C2 and D2 kept asserting it. Both automatic
cases ran without the host after launch. This is a **Yes** difference
in a supported program, visible on both output and direction latches.
See the [two-machine example](../../merge/irqwait/README.md)
or [step through the writes offline](../../merge/irqwait/scope.html).

The December 22 board was an RP2040 Pico W reporting CHIP_ID
`20002927`, 125 MHz and MicroPython v1.29.0. The [main log](2026-12-22/raw.txt),
[extra log](2026-12-22/pico-2026-12-22-extra.txt) and
[D3Y capture](2026-12-22/pico-2026-12-22-d3y.txt) retain their original
bytes. All setup controls passed. On [D3Y](FOLLOWUP.md), E1 differed on
20 of 92 readings, all at unsupported side-set counts 6 and 7. The
separate shift prediction matched all 92. C2 differed on 39.

## How many rows agree?

Each score is **matched / different**. A vector counts as one row. A
timing round counts once for its calibrated relative offset. Repetitions
remain distinct readings. The last three lines are subsets of the total.
The 300 older program results rely on a published comparison. Their
individual printouts are unavailable. Repeated trials give these counts
no statistical interpretation as pass probabilities for other programs.

| Pico observations | Rows | main | candidate-A | C2 | E1 | D2 | Can a difference affect unattended code? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Dec 7 · FIFO corners | 6 | 6 / 0 | 6 / 0 | 6 / 0 | 6 / 0 | 6 / 0 | — |
| Dec 7 · IN stalled | 4 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | — |
| Dec 8 · programs, inferred | 300 | 300 / 0 | 300 / 0 | 300 / 0 | 300 / 0 | 300 / 0 | — |
| Dec 13 · reserved words | 6 | 4 / 2 | 4 / 2 | 6 / 0 | 6 / 0 | 6 / 0 | Reserved |
| Dec 22 · TXSTALL | 5 | 5 / 0 | 5 / 0 | 5 / 0 | 5 / 0 | 5 / 0 | — |
| D3 · output and other instructions | 106 | 42 / 64 | 42 / 64 | 98 / 8 | 105 / 1 | 98 / 8 | Yes, Reserved, Width, Host |
| D3S · STATUS, PULL, joins | 21 | 21 / 0 | 21 / 0 | 21 / 0 | 21 / 0 | 21 / 0 | — |
| D3E · counts, IRQ, FIFO | 289 | 256 / 33 | 256 / 33 | 256 / 33 | 287 / 2 | 256 / 33 | Reserved, Width |
| D3X · interruptions | 62 | 32 / 30 | 32 / 30 | 31 / 31 | 62 / 0 | 44 / 18 | Host |
| D3T · relative issue timing | 16 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 0 / 16 | Host |
| Restart · PC parity | 4 | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 | Host |
| Delay · injected NOP | 3 | 2 / 1 | 2 / 1 | 2 / 1 | 3 / 0 | 3 / 0 | Host |
| D3P · side-set and branches | 50 | 30 / 20 | 30 / 20 | 38 / 12 | 50 / 0 | 34 / 16 | Yes, Host |
| D3F2 · GPIO2 feedback | 72 | 60 / 12 | 60 / 12 | 72 / 0 | 72 / 0 | 72 / 0 | Yes |
| D3Y · IRQ WAIT, MOV and side-set | 92 | 53 / 39 | 53 / 39 | 53 / 39 | 72 / 20 | 53 / 39 | Yes, Reserved, Width, Host |
| **All observations** | 1036 | 833 / 203 | 833 / 203 | 910 / 126 | 1011 / 25 | 904 / 132 | Yes, Reserved, Width, Host |
| Excluding inferred program rows | 736 | 533 / 203 | 533 / 203 | 610 / 126 | 711 / 25 | 604 / 132 | Yes, Reserved, Width, Host |
| Of which the three supplied files | 715 | 514 / 201 | 514 / 201 | 589 / 126 | 690 / 25 | 583 / 132 | Yes, Reserved, Width, Host |
| Of which text printouts | 726 | 523 / 203 | 523 / 203 | 600 / 126 | 701 / 25 | 594 / 132 | Yes, Reserved, Width, Host |

In column order (main, candidate-A, C2, E1, D2), **83, 83, 16, 0 and 16** of the differing rows
could affect a supported program with an idle host. Reserved words account
for 42, 42, 39, 0 and 39 rows, oversized widths for 23, 23, 23, 23 and 23, and
host intervention or observation alone for 55, 55, 48, 2 and 54.

<details>
<summary>Earlier 944 observations before D3Y</summary>

The [earlier ledger](rows.tsv) remains the exact prefix of the current
one. The [earlier reader](../../measured/readings.html) covers just that
snapshot.

| Pico observations | Rows | main | candidate-A | C2 | E1 | D2 | Can a difference affect unattended code? |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Dec 7 · FIFO corners | 6 | 6 / 0 | 6 / 0 | 6 / 0 | 6 / 0 | 6 / 0 | — |
| Dec 7 · IN stalled | 4 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | 4 / 0 | — |
| Dec 8 · programs, inferred | 300 | 300 / 0 | 300 / 0 | 300 / 0 | 300 / 0 | 300 / 0 | — |
| Dec 13 · reserved words | 6 | 4 / 2 | 4 / 2 | 6 / 0 | 6 / 0 | 6 / 0 | Reserved |
| Dec 22 · TXSTALL | 5 | 5 / 0 | 5 / 0 | 5 / 0 | 5 / 0 | 5 / 0 | — |
| D3 · output and other instructions | 106 | 42 / 64 | 42 / 64 | 98 / 8 | 105 / 1 | 98 / 8 | Yes, Reserved, Width, Host |
| D3S · STATUS, PULL, joins | 21 | 21 / 0 | 21 / 0 | 21 / 0 | 21 / 0 | 21 / 0 | — |
| D3E · counts, IRQ, FIFO | 289 | 256 / 33 | 256 / 33 | 256 / 33 | 287 / 2 | 256 / 33 | Reserved, Width |
| D3X · interruptions | 62 | 32 / 30 | 32 / 30 | 31 / 31 | 62 / 0 | 44 / 18 | Host |
| D3T · relative issue timing | 16 | 16 / 0 | 16 / 0 | 16 / 0 | 16 / 0 | 0 / 16 | Host |
| Restart · PC parity | 4 | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 | 2 / 2 | Host |
| Delay · injected NOP | 3 | 2 / 1 | 2 / 1 | 2 / 1 | 3 / 0 | 3 / 0 | Host |
| D3P · side-set and branches | 50 | 30 / 20 | 30 / 20 | 38 / 12 | 50 / 0 | 34 / 16 | Yes, Host |
| D3F2 · GPIO2 feedback | 72 | 60 / 12 | 60 / 12 | 72 / 0 | 72 / 0 | 72 / 0 | Yes |
| **All observations** | 944 | 780 / 164 | 780 / 164 | 857 / 87 | 939 / 5 | 851 / 93 | Yes, Reserved, Width, Host |
| Excluding inferred program rows | 644 | 480 / 164 | 480 / 164 | 557 / 87 | 639 / 5 | 551 / 93 | Yes, Reserved, Width, Host |
| Of which the two supplied files | 623 | 461 / 162 | 461 / 162 | 536 / 87 | 618 / 5 | 530 / 93 | Yes, Reserved, Width, Host |
| Of which text printouts | 634 | 470 / 164 | 470 / 164 | 547 / 87 | 629 / 5 | 541 / 93 | Yes, Reserved, Width, Host |

In column order (main, candidate-A, C2, E1, D2), **70, 70, 3, 0 and 3** of the differing rows
could affect a supported program with an idle host. Reserved words account
for 38, 38, 35, 0 and 35 rows, oversized widths for 3, 3, 3, 3 and 3, and
host intervention or observation alone for 53, 53, 46, 2 and 52.

</details>

**Host idle** means the program runs after setup and start without register
rewrites, injected instructions or restarts. The last column lists the kinds
of discrepancy present in each group. Each individual discrepancy in
`all.tsv` has one of these codes.

* **Y · Yes.** Ordinary instructions or feedback can behave differently.
  Several probes use forced words to isolate a rule that can also occur in
  running code. The `live-mov` and both `irqwait-auto` rows demonstrate
  that case directly.
* **R · Reserved.** An autonomous program can observe the difference if it
  executes those raw words. Portable RP2040 assembly does not depend on
  these encodings.
* **W · Width.** An autonomous program can expose the difference with
  side-set count 6 or 7. Both are outside the supported 0–5 range.
* **H · No.** The difference needs host intervention or is confined to
  a register observation in the tested case. A different host action
  before resuming can change subsequent program execution. For example,
  the earlier paused IRQ WAIT and D3Y's first IRQ WAIT samples show a
  PC difference alone. D3Y's competing writer and release samples also
  differ on the latch. They are marked **Y** because the autonomous
  version reproduces that effect.

A dash means there was no disagreement to classify. Agreement on one
value can be accidental. For example, main exposes the lower writer's 3
on `live-mov` because it lacks sticky output. The Pico exposes 3 because
the enable bit suppresses MOV PINS. The other output controls separate
these behaviours.

## What changed

* **Two machines on IRQ WAIT.** Both `levels-irqwait-auto` and
  `dirs-irqwait-auto` gave `35000000` on the Pico and E1. Main, candidate-A,
  C2 and D2 gave `35000001` and `35000100` respectively. The first
  sample in each separate stepped trial showed a high latch, PC 2 and
  IRQ 4 set. After a competing write the latch was low and stayed low
  on release. WAIT 1 IRQ and IRQ SET controls matched across all chips.
  These readings distinguish a wait after retirement from a stalled
  instruction that reasserts side-set. [All probes and packed words](FOLLOWUP.md).
* **MOV, OUT and SET.** For `mov`, `hold-mov` and `live-mov`, C2
  predicted `2 2 00030002`. The Pico gave `1 1 00030003`. E1 gates
  MOV PINS with INLINE_OUT_EN. SET remains unconditional. The selectors
  0–31, OUT PINDIRS, separate level and direction priority, sticky
  retention, suppression and restart release agreed with C2. All 20
  side-set/direction interactions matched. The separate raw MOV PINDIRS
  word gave zero directions. E1's version-0 mode ignores that destination
  and the probed WAIT source 3. Its optional extension mode is distinct.
  D3Y also confirms that the selected bit comes from the transformed
  MOV value, including inversion, reversal and selector 31. Main and
  candidate-A let SM0 win all ten lower-writer trials. C2 and D2
  kept SM1's claims. This changes ten values even though both groups
  have 39 disagreements on D3Y.
* **FIFO and special words.** Nonzero low bits in the tested ordinary
  PUSH and PULL words behaved like index 0. All 32 rows gave `00101031`.
  The independent pair `indexed` / `indexed-data` gave `10 33` in hex.
  E1 follows this with TX_PEEK off. The sweep used nonblocking words.
  IN source 5 tracked MOV STATUS, even
  through the eight-bit autopush. MOV operation 3 again gave `57ffffff`
  with X = 21. These findings apply to the tested inputs.
* **Interruption and branches.** The [interruption analysis](../../interruption/README.md)
  covers the pending instruction and post-retirement wait rules. The host
  saw the word at PC through INSTR. A waiting MOV EXEC or OUT EXEC child
  raised EXEC_STALLED. This bit alone explains 12 differences from C2 on
  D3P. Both parents lost the pending child on a forced untaken JMP.
  All four observations separating the branch hypotheses agree with C2.
  A forced EXEC child wrote 9 while disabled. The paused IRQ WAIT was at
  PC 1 and reached PC 2 after a forced NOP and host clear. Its sampled
  results fit a retained wait phase. Because the host cleared the flag
  before resuming, this sequence alone cannot exclude an already retired
  wait whose pending phase was silently dropped. The counter and old
  delay are independent observations.
* **Issue and delay.** In all 16 D3T rounds the decimal vector was
  `0 10 11 9 10` for idle, IRQ_FORCE, IRQ_FORCE + one NOP, SM0_INSTR,
  SM0_INSTR + one NOP. Each extra NOP added one count. SM0_INSTR released
  the counter **one clock later**. The fixed digital bench spacing gave
  `0 8 9 7 8` on main, candidate-A, C2 and E1, and `0 8 9 8 9` on D2. Only the
  relative release offset is comparable. Absolute counts were different
  in all 16 rounds on every model. No CPU store timing was tuned
  to the reading. The three delay races ended at `050202`. The separate
  stopped-PC trial showed a forced NOP left enough delay to prevent issue
  on the next tick. Neither trial measures its exact remaining count.
* **Feedback.** All 72 GPIO2 readings fit a two-clock path with bypass
  and four clocks with synchronization. The one-/three-clock path
  differed on all twelve divider-1 transitions. Both steady levels and
  the slower sampled edges agreed. The digital replay uses internal
  loopback. The board reading included a pad.
* **Remaining E1 differences.** Both independent restarts left the two
  stopped PCs one address apart. The [two-word control](../TIMING.md)
  detects an **odd number** of missed issues. It cannot establish one
  lost instruction or whether a FIFO word was consumed. E1 advances
  both machines on that edge. The other 23 differences concern
  oversized side-set. For `side7`, `small-6`, `small-7` the predictions
  were `e0 e0e0f0 e0e0f0`. The board gave `83 e0c1e1 e083c3`.
  These three earlier samples alone could not distinguish retained low
  bits from ones. D3Y varied the initial latch and data. The board kept
  the low bits, starting the write at offset `count − 5` with five
  data bits, or four in optional mode. Optional side-set with enable
  clear preserved the entire latch. D3Y's 16 supported count-5 controls
  agreed. E1 clips oversized counts and differs on 10 of 16 at each of
  counts 6 and 7. Its circuit remains unchanged.

### D3E counts and IRQ ties

The [289-row probe](../README.md#irq-ties-count-limits-and-unofficial-encodings)
used disconnected PIO output latches. All five chips agreed with the
Pico on every OUT_COUNT, IRQ index and race observation.

| D3E group | Rows | What was observed |
| --- | ---: | --- |
| OUT_COUNT | 64 | At OUT_BASE 6, MOV PINS, !NULL set levels and OUT PINDIRS, 32 set directions. The packed low bytes were `dfdf` at 31 and `ffff` at 32 and all 31 larger settings. |
| SET and side-set | 8 | Three low bytes per count. The two oversized cases differed on side-set. |
| IRQ indices | 32 | SM1 set and consumed the same flag. Bit 3 was ignored and relative indices rotated within groups of four. |
| GPIO 30 and 31 | 5 | A two-bit IN and four polarity checks. |
| FIFO | 32 | All indices behaved like zero on the tested PUSH and PULL. |
| SET versus CLEAR | 24 | Twelve ordered SM pairs, both initial levels. All ended in `ff`. |
| SET versus WAIT 1 IRQ | 24 | Twelve pairs started high and ended in `ff`. Starting low, the other twelve ended in `00`, consistent with WAIT consuming each earlier SET one tick later. |
| Pair controls | 36 | Twelve pairs each for SET, CLEAR and WAIT alone. Final masks were `ff`, `00` and `00`. |
| Host races | 16 | Host clear against continuous SET left the observer at PC 1. Host force against continuous CLEAR took it to PC 3. Each covered all eight flags. |
| Host controls | 32 | With no host action the observer stayed at PC 1. The host alone took it to PC 3. |
| Side-set delay | 16 | Eight widths in mandatory and optional modes. |

All 84 machine-pair rows cover flags 0 through 7 in one program.
Each row reports one final mask and the two parked PCs, 17 and 8.
Only the twelve high-start WAIT trials exercise simultaneous successful
consumption. The low-start trials check the initial stall. These
observations do not sample every edge or exhaust other collisions.

OUT_COUNT is the six-bit configuration field. The OUT instruction always
asked for 32 bits. Counts 33 through 63 are outside the specified range.
Ones in both observed bytes cannot distinguish clamping to 32 from other
ways to produce the same mask. The test sees neither high pins nor
individual bits of the word that would be retained for other data.

## Sources and counting

The labels `prior` and `alternative` in the ledger preserve both earlier
hypotheses where two exist. Unavailable values use a dash. The D3
scripts come from `d92ecf66599a60b573ec6bbbf2ca7157311e98f3`.
The first log has 106 D3, 21 D3S, 289 D3E, 62 D3X and 16 D3T rows.
The second adds four restart, three delay, 50 D3P and 72 D3F2 rows.
D3Y adds 24 IRQ and side-set observations, 20 MOV and 48 side-set
width observations. In its first 44 rows `prior` and `alternative`
use the C2 and E1 predictions. For the last 48 they use E1's original
clip prediction and the separate shift hypothesis respectively. The
E1 column always records the actual circuit. The shift hypothesis
changes no RTL score. [The D3Y comparison](combined.py) checks the
original generator and emitted script by digest before reading the file.
The four restart and delay calibration checks, 36 steady feedback
controls and all observer controls are included once each. Re-running a
profile or changing the model's divider never adds a Pico reading.

* D3X, D3P, D3T, restart and delay compare the original queued hypothesis
  with the direct one. D3F2 compares 2/4 with 1/3. D3T, restart, delay,
  IN and TXSTALL are decimal. Other scalar and vector fields are hex.
  The original launchers still compare the original predictions, so a
  mismatch is expected. They have not been adjusted to pass this board.
* The [separate five TXSTALL rows](2026-12-22/pio_txstall-2026-12-22.txt)
  reproduce the log at `21c88f7e7f1ed4f8cab09aa5172944507686d4cf`,
  `verif/silicon/pio_txstall-2026-12-22.txt`. The board program in that
  commit is a reconstruction of a manual test. Empty blocking and
  nonblocking pulls set the flag. The no-pull and ready controls stayed
  clear. Replay uses 80 enabled ticks for stable flag observations.
  The later 26-row D3Q script is a different test.
* The [December 13 printout](../../../../verif/silicon/pio_reserved-2026-12-13.txt)
  includes both the model and no-op hypotheses. The [earlier six
  questions](../../../../verif/silicon/pio_corner_cases.py) have a
  [published account](../../../../docs/verification.md#3-model-against-rp2040js-make-oracle-and-against-a-real-rp2040).
  That account gives five agreements and the differing fifth IN bit.
  The old first-sample rule is shown for D and the four follow-up
  [transcribed IN vectors](../../../../sw/tests/test_silicon.py).
  Each transcribed observation is six GPIO15 bits. The replay also
  checks dividers 3, 4 and 5 with both input bypass settings.
* The [December 8 result](../../../../docs/verification-log.md)
  reports 300 of 300 programs equal. For those **inferred** rows the
  observed field is the corresponding archived expected JSON value,
  conditional on that report. It covers RX words, TX occupancy, ISR,
  OSR, X and Y. The replay assembles the actual
  [15 batches](../../../../verif/silicon/random) using the
  [repository decoder](../../../../verif/silicon/pico_random.py).
  Each program has at most 13 forward instructions plus its final jump,
  with at most three delay ticks per instruction. The bench allows 80
  ticks to settle, and another 80 after each receive. It reads the four
  registers by forced instructions, like the original runner.

## Reproduce

From the repository root the offline check uses Python 3.10+ and pytest.
It reads all three archived files, rejects malformed captures, preserves the
old predictions, checks every ledger value against the inputs and checks
the summary against the row counts.

```sh
m=experiments/design3/pico/measured
python3 -B -m pytest -q -p no:cacheprovider "$m/test_evidence.py" "$m/test_d3y.py"
```

To repeat all native runs, install the repository build tools, Verilator,
a C++ compiler, Python and pytest. Use a checkout with main commit
`6034bc5cc17e9226092f7fc50cb24db48e83c659` and the base commit needed
by the [stager](../../stage.py). Give the command a new scratch path.
It exports main, stages four detached chips, builds each replay engine,
runs the observations and compares the regenerated ledger to this copy.
It also runs a separate regression against the original C2 model.
It leaves the logs, generated files and detached worktrees in that path.

```sh
m=experiments/design3/pico/measured
old=/tmp/pico-review-01
d3y=/tmp/pico-review-02
python3 -B "$m/reproduce.py" "$old"
python3 -B "$m/run_d3y.py" "$d3y" "$old/source-main" "$old/source-candidate-A" \
    "$old/source-C2" "$old/source-E1" "$old/source-D2"
python3 -B "$m/combined.py" "$d3y"
cmp "$d3y/all.tsv" "$m/all.tsv"
cmp "$d3y/d3y-native.tsv" "$m/d3y-native.tsv"
```

[The replay driver](replay_pico.py) maps PIO register addresses onto
the chip bus and uses the original probe bodies. Ordinary writes have
three idle clocks after the model bus transaction. A pause takes 64
clocks. The launch counter uses its own short trigger intervals, and
the PC pair has independent matching loops. [Earlier cases](replay_older.py)
use fixed words or the archived decoder and sample stable endpoints.
These digital schedules preserve the relevant order without trying to
model the processor or the wall-clock duration of MicroPython calls.

The tested main source tree is `63bf4aca`. The [candidate-A manifest](../../../design2/candidate_a/identity.json)
in peeled tag commit `773f7fb7de14f41ede6586c1e976e08766734a80` identifies
tree `755596fd`, source `9ee3be29`. The local manifest, staging method
and reviewed patch reproduce those exact identities. The tag records the
procedure and hashes. Running the unmodified repository top level at that
commit would miss the candidate's changes. The independently replayed
candidate gave exactly the same values as main on all 1,036 observations.
This does not exercise the features that distinguish those designs.

C2 `5aa1621c`, E1
`7239f6f4` and D2 `3e76f183` refer to [source tree IDs](../../identity.json).
The fixed PIO_COMPAT settings are 0x1f, 0xdf and 0x3f respectively.
Main and candidate-A have no such register. All extension fields, including TX_PEEK,
start off. The replay plugin compares every pad value, output enable
and returned bus word against the compiled RTL on every clock.

The [first 944 rows' per-test receipts](native.tsv) retain every test name, machine
instance count, clock count and replay verdict. The repeat command
compares those files too.

Before D3Y each profile passed **318 tests on 352 chip instances**. The replay clock
counts were main 155,965, candidate-A 155,965, C2 156,669, E1 156,669, D2 156,669.
Together they covered **781,937 clocks**. Repeated schedules and digital
controls count here only.

[The D3Y receipts](d3y-native.tsv) add a single test per profile.
Main and candidate-A took 6,932 clocks each. C2, E1 and D2 each
took 6,934. The [new driver](replay_d3y.py) runs the original probe
operations without reading the physical answers. With those 34,666
clocks, the complete ledger covers **1,595 tests on 1,765 chip
instances over 816,603 clocks**. Extra controls below are separate.

### Control with both new options off

[The independent driver](control.py) uses the **C2 Python implementation**
and the **E1 Verilator executable** for the first 623 supplied observations.
It selects 0x1f, keeping bits 6 and 7 clear. All 623 predicted
values and all 71,312 clock-by-clock bus and pad comparisons agreed
with the original C2 run. A blind write then requests all four combinations of
bits 6 and 7, with no register readback. A MOV PINS with a low selector
should be suppressed on E1 only when bit 6 is set. MOV PINDIRS should be
ignored on E1 only when bit 7 is set. The old C2 model caught exactly
four differences at the output on zero-based clock 17. Twelve short
controls passed across the two versions. This is
a finite replay check. It cannot establish equivalence for all programs.
None of these controls adds an observation to the table.

To rerun just this check with the compiled trees, specify their paths
and a new results directory.

```sh
python3 -B experiments/design3/pico/measured/control.py "$c2" "$e1" /tmp/pico-control-01
```

For the D3Y control, use the absolute paths from the native run above.
The additional 92 readings and the 6,934-clock receipt matched the
independent C2 run byte for byte. Both new bits stayed off. Together
these direct software-against-RTL checks cover all 715 supplied
readings in 78,246 clocks.

```sh
set -e
m="$PWD/experiments/design3/pico/measured"
c2="$old/source-C2"
e1="$old/source-E1"
mkdir "$d3y/control"
PYTHONPATH="$c2/sw:$e1/verif/replay" \
  REPLAY_SIM="$e1/verif/replay/obj_dir/Vreplay_top" PICO_CHIP=C2 \
  NEW_TRACE="$d3y/control/output" REPLAY_LOG="$d3y/control/log.tsv" \
  python3 -B -m pytest --noconftest --rootdir "$m" -q -s \
    -p no:cacheprovider -p recorder "$m/replay_d3y.py"
cmp "$d3y/C2.tsv" "$d3y/control/log.tsv"
cmp "$d3y/C2/D3Y.json" "$d3y/control/output/D3Y.json"
```

### Cross-check with the emulator

The [pinned emulator](../emulator.js) ran the register transactions for
**229 stopped-machine observations** from the first two supplied files.
The [emulator results](emulator.json) differ from the Pico on **110**
of those rows. For D3, D3S, D3E, D3X and D3P respectively, the old
predictions differ from the emulator on 23, 0, 41, 12 and 10 rows.
The Pico differs from it on 23, 0, 72, 5 and 10.

Equal counts can hide different disagreements. The emulator gave
`2 1` on `mov` and `hold-mov`. C2 predicted `2 2` and the board
gave `1 1`. Only the emulator and Pico agreed on the MOV PINDIRS
and WAIT source 3 observations among those three. The emulator
missed all 31 nonzero FIFO indices. Its INSTR readbacks and disabled
EXEC children agreed with the Pico in these stopped cases. The five
D3X differences concerned completion, replacement or restart of a
stalled command. No emulator result is counted as a board measurement.
The adapter refuses to run a machine. It cannot measure instruction
spacing, feedback or a race between enabled machines.

D3Y adds [68 stopped-machine results](d3y-emulator.json) from the
same adapter. The emulator differed from the board on 9 of 20 MOV
readings and 12 each at counts 6 and 7. All 16 count-5 controls
agreed. The 24 IRQ rows require enabling a machine and are excluded.

From the repository root, use the saved receipts without `--run` or
install the locked Node package and repeat the comparison live.

```sh
npm ci --prefix verif/oracle
python3 -B experiments/design3/pico/measured/emulator_compare.py --run --rows
python3 -B experiments/design3/pico/measured/d3y_emulator.py --run
```

## What was not checked

No new hardware was run here. Checksums detect changed bytes and cannot
authenticate the acquisition. The supplied files contain no independent
serial diagnostics. The December 8 serial log is absent. This comparison
covers PIO execution. Tests with a Pico serving only as another chip's
host fall outside the comparison. It does not settle exact restart issue
count, bus collisions at arbitrary sub-cycle offsets, transients
between IRQ WAIT samples, the full truth table for reserved encodings or excessive widths, absolute pad timing,
other loads or devices, or the layered-video and D3Q follow-ups. Native
replay observes the bus and pads. It gives no physical timing result.
