# Design 2 handover

**The five candidate checks are now complete.** Start at
[the tagged results](../../docs/codex-experiment-2.md#candidate-a-results)
and [how to reproduce them](candidate_a/README.md). They include
the later checks on main and their limits. The rest of this page
records the earlier handover at `46ad7cf`.

**Start with the two-feature chip.** It has a second masked address
comparison and can receive 10 Mbit/s Ethernet at 48 MHz. It still has
four machines, one CRC unit, one shared line coder and a 1,024 × 16
store. Both options are off after reset. No other hardware trial has
qualified.

This is the December 22 handover from `46ad7cf` on `exp/codex-design-2`,
draft PR #147. The [notebook](../../docs/codex-experiment-2.md) is the
lab book. Use its latest dated entry for later results. The chat
finishing candidate A owns that branch and tag. **Do not move the tag,
merge the PR, push to the board branch or change main.** Use a new
worktree on `exp/design2-<idea>` for another trial. Check for the tag
before starting. The checkout's top-level `src/` is deliberately the
control. Use the staged candidate below.

Go straight to the [source](#get-the-actual-circuit), [digital
checks](#check-the-digital-circuit), [five acceptance
checks](#repeat-the-five-candidate-checks), [measurements](#all-physical-trials),
[programs](#programs-worth-taking-forward), [mistakes](#where-time-went)
or [next ideas](#where-i-would-start-in-a-new-chat).

## What is finished at the handover

| Question | Evidence | Work left at this checkpoint |
| --- | --- | --- |
| Does the combined chip pass at 48 MHz? | All three ordinary layouts passed. With the extra hold pass, 47% and 48% passed the full flow. | Rebuild the 40% route, apply the same rule and finish checks. Prefer 47% provisionally for its +0.330563 ns hold. |
| Could the new hardware change old programs? | On `c4a2562`, 108,602,708 original clocks matched both circuits. All 733 held-out cases matched in 128,455,369 clocks. There are proofs with the options off. | The newer `e25d5a3` adds six board-log tests. Its program, RTL and proof sources are unchanged. The new replay is in progress. |
| What escaped the tests? | [All 161 edits and the 72 old proofs](faults/results.md) have verdicts. Two new tests were necessary. | Retain all controls, especially failed assertions on deliberately broken copies. |
| Was the undefined input internal? | An open test input contaminated a running receiver. A separate speculative read of unwritten memory could reach an output after sampling ended. Both have reproductions below. | Complete the additional driven runs on the extra-margin layouts. |
| What does the second comparator buy? | [Same requests](candidate_a/endpoints.py), all hits in two machines. One control missed 96. The other used four machines to catch all. | The SPI pin runs and comparisons with routed gates are in progress. |
| Does 48 MHz receive the same bytes as 40 MHz? | The switch test and four damage cases passed. Through 511 bytes, 448 pairs gave identical bytes and verdicts. | Finish through 1,518 bytes and check all replay logs. |
| Did it work on hardware? | The [cable record](candidate_a/cable.json) has 5/5 then 300/300 pings at 48 MHz, against 5/5 then 299/300 for the control at 40 MHz. All 13 printed file hashes agree. | Separate FPGA runs. The log has totals for the long run. No simultaneous USB and Ethernet board test. |

## Get the actual circuit

Use a full clone with history. Commands start in the experiment checkout.
Use new directories. The two worktrees will be detached. They need no
changes to existing tests. If a later handover points here, use the
tagged snapshot for exact comparisons.

```sh
set -e
git fetch origin main exp/codex-design-2
git tag -l candidate-A
lab="$PWD/experiments/design2"
a="$lab/candidate_a"
control="$PWD/../control"
trial="$PWD/../trial"
work=$(mktemp -d)
python3 -B "$a/stage.py" --control "$control"
python3 -B "$a/stage.py" "$trial"
git -C "$trial" write-tree
git -C "$trial" write-tree --prefix=src/
git -C "$trial" diff --cached --stat
python3 -B "$lab/review.py" --current --patch | sha256sum
```

| Object | Identity |
| --- | --- |
| Frozen source under `src/` | `63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb` |
| Current [base and control](candidate_a/identity.json) | `e25d5a3b407777420b64b6606996e36e449bc5b6` |
| Trial index on that base | `755596fd9da7623f3a3e5fd3a619686ec52c9dfc` |
| Earlier [full comparison](combined/current-replay.json) on `c4a2562` | `a891c6decc88d7237b6218c7315a8ce106e9d85c` |
| Full [layout tree](combined/near-pins.json), based on `4805072` | `b06032fa2defc2b9c8e01ffc9579eb1ba22b654e` |
| Candidate `src/` in all three and in board commit `33cdce2e` | `9ee3be291a15e3c1265f8ba729b41dde86263eca` |
| Single 40-file patch, SHA-256 | `261a74ac54a807464d7d01bf2345c7fd821d7f097482f6e4cef1df0623ce3203` |

`review.py --current` reconstructs the patch on `c4a2562`.
`candidate_a/stage.py` applies those **same bytes** to `e25d5a3` and
checks the two tree IDs. A Git tree names the contents, not a commit
you can fetch by itself. Recreate the synthetic objects with these
scripts in each new clone. `git diff` alone can be empty because the
files are staged. Copying only the RTL loses the model and layout fixes.

**Build-of-record caveat.** The unchanged software test checks
`HEAD:src` against the old GDS record. In the staged trial that test
checks the reference revision. A commit with the candidate directly
under `src/` fails that one historical assertion. This actually happened
on the board branch. GDS run `50691903293` attempt 2 reproduced the
ordinary 40% route. It did not run the extra hold pass. A future adoption
needs its own build record and an explicit decision on that test.

## What the two options do

* `PIN_MATCH_B` at `0x67` takes the desired levels in bits 15–0 and
  the mask in 31–16. Its registered result is virtual input 30.
  The first comparator still drives input 26. A zero mask disables
  a comparison. Two machines can wait for different masked addresses
  on the same clock and reply without asking the host.
* Write `MRX_CLOCK` at `0x69` with the receiver off, then read it back.
  Zero uses the original 40 MHz window. One is fixed 48 MHz. Exactly
  two enables 48 MHz tracking. For other words bit 0 selects fixed or
  original. Writes while receiving do nothing. This changes the sample
  window, not the board clock. Use `host.manchester_rx_clock(48, follow=True)`.
  At 48 MHz disable the old link pulses and use a compatible sender.

## Check the digital circuit

The [setup instructions](README.md#source-and-tests) list the software
dependencies. The layout kit in this workspace is under
`/workspace/mimic-tools/layout`. Set `PDK_ROOT` to the directory
containing `ihp-sg13cmos5l`. Install the expected protocol decoders
before running the software suite. Check the extended digital tests
in addition to the default make targets.

```sh
export PDK_CELLS="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
export PDK_SRAM="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/verilog"
export PYTHONDONTWRITEBYTECODE=1
(
  cd "$trial"
  make lint
  python3 -m unittest discover -s verif/layout
  for storage in ff latch; do
    make lockstep STORAGE="$storage" SEEDS=20 CYCLES=5000
    for modules in pin_contract,test_collisions,wait_edges,long_run_finds,window_bus two_matches,mrx48,mrx_track,address_and_frame; do
      make -C verif/lockstep STORAGE="$storage" MODULE="$modules" COCOTB_TEST_MODULES="$modules"
    done
  done
  make formal
  (cd verif/formal && for m in mrx48 mrx_track; do sby -f "$m.sby" prove cover; done)
  python3 verif/formal/programs/run.py
  make chip
  for m in window_pins wait_bursts test_ethernet_store_chip; do
    PYTHONPATH="$trial/sw/tests" make -C test COCOTB_TEST_MODULES="$m"
  done
  PYTHONPATH="$lab/ethernet48:$lab/burst" BURST_MHZ=48 make -C test \
    COCOTB_TEST_MODULES=combined_pins,match_pins,mrx48_pins,mrx_track_pins,exchange_pins,burst_pins
)
make -C "$control/verif/replay"
make -C "$trial/verif/replay"
export FROZEN_SIM="$control/verif/replay/obj_dir/Vreplay_top"
export CANDIDATE_SIM="$trial/verif/replay/obj_dir/Vreplay_top"
cc -std=c11 -O2 -Wall -Wextra -Werror "$lab/combined/replay_both.c" -o "$work/both"
REPLAY_SIM="$work/both" python3 -B "$lab/combined/identify.py"
(
  cd "$control/sw"
  REPLAY_SIM="$work/both" REPLAY_LOG="$work/control.tsv" PYTHONPATH=../verif/replay:. \
    python3 -m pytest -q -rs -p recorder tests
)
(
  cd "$trial/sw"
  REPLAY_SIM="$CANDIDATE_SIM" REPLAY_LOG="$work/trial.tsv" PYTHONPATH=../verif/replay:. \
    python3 -m pytest -q -rs -p recorder tests
)
```

The comparison launcher seals each original recording and replays it
twice. The trial suite includes the new features, so run that one on
the trial circuit only. Check for no skips and no unplanned failures.
See [paired replay](README.md#give-both-chips-a-single-recording),
[held-out rounds](README.md#give-both-chips-the-held-out-rounds) and
[Pico checks](README.md#pico-compatibility). Include `IR_IRMP_40MHZ=1`
and check for the infrared decoder. At `c4a2562` the control had
2,902 passes, the trial 2,937. Both had 32 expected failures, zero skips
and 43 intentionally altered model instances excluded by the recorder.
The trial matched 109,331,452 clocks. See [the detailed checks](combined/current-checks.json)
for 55 lockstep cases per storage choice, 71 RTL pin tests, 46 standing
formal passes plus three expected counterexamples, two extra proofs
and covers, and 11 program cases with 11 broken controls. The Pico
comparison covered 16,400 cases and 2,303,768 instructions within the
existing harness's limits.

## Repeat the five candidate checks

**1. Layout.** The clock is 20.833333 ns. Start from a clean build
per requested density. Use the tool and PDK revisions in
[Layout](README.md#layout), including support revision `a329b99`,
PDK `e73adb4` and flow version `3.1.0rc1`. Follow the exact configuration
commands there in each layout root. For example, for 47% create the
ordinary build with `python3 -B "$lab/routed.py" ../layout47`,
set up `tt` in that worktree, generate the merged configuration and
change only its placement density to 47. Build to completion. Keep the
run directory, merged configuration and timing reports. Repeat at
40 and 48. Use fresh paths for every attempt.

For each finished ordinary route set `base` to its absolute build
root and `next` to a new directory. Run from the experiment checkout.

```sh
python3 -B "$lab/review.py" --current
mkdir "$next"
git archive b06032fa2defc2b9c8e01ffc9579eb1ba22b654e | tar -x -C "$next"
cp -a "$base/tt" "$next/tt"
python3 "$lab/reserve/stage.py" "$base" "$next" \
  --threshold 0.330 --reset-threshold 0.400 --combined
(
  cd "$next"
  mkdir -p runs/wokwi
  python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 \
    reserve.json --from Project.RestoreObstructions --with-initial-state "$PWD/initial.json"
  python3 "$lab/reserve/verify.py" "$next" "$next/runs/wokwi"
  python3 "$lab/measure.py" runs/wokwi --placement-run "$base/runs/wokwi"
  python3 "$lab/corners.py" runs/wokwi
)
```

This is a **local second layout pass**. Select fresh delay cells
from that route's own reports. Never import a list of nets. Do
[the final grid check](reserve/README.md#checking-the-finished-grid-from-scratch)
with a fresh state. Also run the [supply geometry, memory exception,
latch, equivalence and gate checks](README.md#trial-names), precheck,
LVS, the negative logic control and all 64 routed tests. Require all ten
prechecks, 22 memory stripes, both rails connected, no overlaps, no
rule markers outside the macro and confirmation the rule checker
actually finished. Keep the routed netlist, timing files, reports and
hashes. `reserve/decision.py` checks all three records before ranking by
hold. Require slow setup ≥ +0.50 ns and fast hold ≥ +0.30 ns for A.
Use full precision to decide. Small setup changes below 0.5 ns are
not evidence of a speed improvement.

**2. Faults.** The [inventory and rerun instructions](faults/README.md)
cover changed hardware lines including spacing-only edits and the
header. There are 56 core, 103 receiver and two register edits. Of
161, one cannot build (#41), 154 fail standing checks and two more
fail the new tests. That is 156 caught. Four (#99, #108, #122, #159)
have machine proofs, zero rest on reading the code, zero unresolved.
All 72 earlier harmless proofs still hold. Check the [individual rows](faults/results.md).
Fault #2 needs a bus read before the first active cycle hides the
error. Fault #91 admits a false frame after a damaged preamble. Give
no credit for a timeout. Keep the original line-sensitive sites intact.

```sh
python3 -B "$lab/faults/report.py"
python3 -B -m unittest discover -s "$lab/faults"
python3 -B -m unittest discover -s "$lab"
python3 -B -m unittest discover -s "$a"
```

Those commands check the receipts. For a fresh campaign use
`python3 "$lab/faults/campaign.py" "$work/faults"` and the follow-up
proofs, longer tests and historical checks in [the fault guide](faults/README.md).
The original counts came from the same hardware as the current patch.

**3. Unknown values.** The bench left header position 10,
`uio_in[0]`, at Z before rising edge 1. The receiver initially selects
pad 0 even if it will later use pad 6. Its line was X at rise 1.
Internal reset ended on rise 98. The first affected register was `n0`
on the following falling edge at 2,041.732 ns. `n1` followed on rise
99, `prev` and `seen` on 100. MISO first went unknown on rise 187,999.
The first bad SPI sample, after rise 188,020, was a read of floating
pad 7 in transfer 94. The receiver fault reached `mrx_frame` on
554,304 and `rx_run` on 645,035. Reading X as zero hid the run bit
in transfer 349. One rerun added weak lows to 10–15, 17 and 20–24.
The other added just a weak high to 10. Both gave `0x82f90000` with
identical timing and the same 349 requests. Only driving all spare
inputs removed the unrelated unknown pin readings.

There is also a **different**, inherited read-ahead issue. Word 33
held the verdict of a 65-byte frame. The next read fetched unwritten
word 34 at rise 144,930. MISO was X on rises 145,179–145,183, after
the last SPI sample. This is not a missing receiver reset. Do not
assume the SRAM starts at zero. The [saved verdict](startup/README.md#keep-the-verdict-without-another-instruction)
changes PC 18 from `IN PINS, 2` to `MOV OSR, PINS`, keeps 21 instructions
and 761 words and avoids the read. The guarded alternative needs
22 instructions, 762 words and a status check. Clearing the store
takes two streams of 512 writes and destroys previous data. These
are opt-in programs. There is no new gate or register cost.

With `netlist` set to the matching final routed netlist use the
[startup guide](startup/README.md) for the clock-by-clock experiment.

```sh
s="$lab/startup"
python3 -B "$s/check.py" "$trial" "$netlist" > "$work/driven.log"
python3 -B "$s/board_prefix.py" "$netlist" > "$work/header.log"
python3 -B "$s/board_prefix.py" "$netlist" --audit "$work/header.log"
python3 -B "$s/last_pins.py" "$trial" "$netlist"
python3 -B "$s/prove_saved.py" "$trial"
python3 -B "$s/prove_addresses.py" "$trial"
```

The driven run covers 56,422 rises per input choice. Check all
5,534 state bits and every output, including disabled outputs.
An injected X must fail. With extracted delays allow time for
the reset tree to settle before the first clock. The extra
`startup/reset_edge.py` probe investigates a difference of a few ps
between time-zero and later assertion. It is not a timing sign-off.

**4 and 5. Addresses and Ethernet.** Use the two worktrees and
executables from above. Start with an empty output directory.
The model uses the original receiver and store driver. At 40 MHz
each sealed recording goes to both circuits. At 48 MHz the candidate
must agree with its model. Compare the delivered data and flag from
the two clock rates. Their clock counts necessarily differ.

```sh
run_receiver_test() (
  mode=$1
  label=$2
  shift 2
  root="$trial"
  export REPLAY_SIM="$CANDIDATE_SIM"
  if [ "$mode" = main40 ]; then
    root="$control"
    export REPLAY_SIM="$work/both"
  fi
  export PYTHONPATH="$a:$root/sw:$root/sw/tests:$root/verif/replay"
  export RECEIVE_BUILD="$mode" RECEIVE_OUTPUT="$work/$label.bin" REPLAY_LOG="$work/$label.tsv"
  cd "$root/sw"
  python3 -B -m pytest -q -x -p no:cacheprovider -p recorder "$@" > "$work/$label.log"
)
for m in main40 follow48; do
  run_receiver_test "$m" "$m-bus" "$a/check_endpoints.py"
  run_receiver_test "$m" "$m" "$a/check_lengths.py::test_each_length"
done
case_spi="$a/check_lengths.py::test_spi_recovery"
run_receiver_test main40 control_spi "$case_spi"
run_receiver_test follow48 trial_spi "$case_spi" "$a/check_switch.py"
for m in off40 fixed48; do
  run_receiver_test "$m" "$m-spi" "$case_spi" \
    "$a/check_lengths.py::test_each_length[64]" "$a/check_lengths.py::test_each_length[65]" \
    "$a/check_lengths.py::test_each_length[1517]" "$a/check_lengths.py::test_each_length[1518]"
done
python3 -B "$a/compare.py" "$work/main40" "$work/follow48" "$work/control_spi" \
  "$work/trial_spi" "$work/off40-spi" "$work/fixed48-spi"
python3 -B "$a/address_pins.py" "$control" poll three > "$work/base-rtl.log"
python3 -B "$a/address_pins.py" "$trial" two > "$work/new-rtl.log"
```

For a 47% pair set `oldnl` to that density's frozen netlist and
`newnl` to its extra-hold candidate netlist. Repeat with the matching
density and filenames for any other pair.

```sh
python3 -B "$a/address_pins.py" "$control" poll three --gates "$oldnl" > "$work/base-gates.log"
python3 -B "$a/address_pins.py" "$trial" two --gates "$newnl" > "$work/new-gates.log"
python3 -B "$a/address_records.py" "$work/main40-bus.tsv" "$work/follow48-bus.tsv" \
  "$work/base-rtl.log" "$work/new-rtl.log" --route 47 "$work/base-gates.log" "$work/new-gates.log"
```

The address trial uses 128 addresses × six widths × 24 phases.
The readings stay stable throughout a slot. Both sensors use the
same data outputs, each with its own acknowledge line. Requests
start on the same numbered edges after SPI setup. Edge 1 samples
the first address. Both candidate endpoints reply on edge 5 with
two machines and eight instructions total. The two-machine control
uses 11 words and misses 64 one-clock and 32 two-clock requests on
the second endpoint. With 25 words on four machines it catches
every request there on edge 7. This compares three specific programs.

The length sweep sends one bad and one good frame at each length
64–1,518 including FCS. Expect 2,910 verdicts and 2,301,810 bytes per
receiver. Also test 63 bytes, a partial byte, 1,519 bytes and a
damaged FCS. The host rearms between frames. The separate switch test
passed 1,860,984 clocks including rejected writes while enabled.

## All physical trials

Every linked row is a measurement at 48 MHz. Density is request → start.
Cell area excludes memory. Setup is slow at 1.08 V and 125 °C. Hold
is fast at 1.32 V and −40 °C. The memory's fast model uses −55 °C.
Supply drops are power/ground in mV at the typical corner. Grid errors
are zero on these rows. An early or failed route is diagnostic only.

| Change | Density (%) | Cells | Area (µm²) | Wire (µm) | Setup (ns) | Hold (ns) | Drop (mV) | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| [Control](results/base-40.json) | 40 → 46 | 41,224 | 602,818 | 2,993,470 | +0.833579 | +0.177135 | 0.297/0.154 | reference |
| [Control](results/base-47.json) | 47 → 47 | 41,260 | 603,275 | 3,016,117 | +0.622304 | +0.036337 | 0.259/0.214 | reference |
| [Control](results/base-48.json) | 48 → 48 | 41,325 | 600,770 | 3,020,752 | +0.638076 | +0.029082 | 0.270/0.205 | reference |
| [Control + delay](reserve/results/guard330-40.json) | 40 → 46 | 41,319 | 604,206 | 2,995,214 | +0.833399 | +0.311212 | 0.297/0.154 | pass |
| [Control + delay](reserve/results/guard330-47.json) | 47 → 47 | 41,435 | 605,948 | 3,018,329 | +0.613985 | +0.317381 | 0.259/0.214 | pass |
| [Control + delay](reserve/results/guard330-48.json) | 48 → 48 | 41,638 | 605,483 | 3,025,505 | +0.632321 | +0.261868 | 0.268/0.204 | reset, fanout |
| [Control + reset](reserve/results/reset400-48.json) | 48 → 48 | 41,640 | 605,516 | 3,025,564 | +0.632442 | +0.308418 | 0.268/0.204 | fanout |
| [Control + split](reserve/results/split-48.json) | 48 → 48 | 41,636 | 605,498 | 3,025,521 | +0.634982 | +0.317873 | 0.268/0.204 | pass |
| [Second match](results/match-40.json) | 40 → 46 | 41,499 | 604,854 | 3,191,001 | +0.118655 | +0.192398 | 0.203/0.216 | short margins |
| [Second match](results/match-47.json) | 47 → 47 | 41,474 | 603,809 | 3,196,173 | +0.786665 | +0.172178 | 0.252/0.202 | short margins |
| [Second match](results/match-48.json) | 48 → 48 | 41,474 | 604,602 | 3,188,112 | +1.124466 | +0.023959 | 0.226/0.200 | short margins |
| [48 MHz RX](failed/rxfast-40.json) | 40 → 46 | 41,553 | 606,944 | 3,214,051 | -0.103187 | +0.067904 | 0.284/0.230 | setup |
| [RX + sizing](failed/rxmargin-preview-40.json) | 40 → 46 | 41,553 | 607,020 | 3,213,621 | +0.136543 | +0.068102 | 0.284/0.230 | short margins |
| [Both](results/routed-40.json) | 40 → 46 | 42,345 | 615,063 | 3,121,115 | +0.836076 | +0.190503 | 0.209/0.193 | ordinary pass |
| [Both](results/routed-47.json) | 47 → 47 | 42,906 | 624,063 | 3,146,900 | +0.973198 | +0.188119 | 0.196/0.207 | ordinary pass |
| [Both](results/routed-48.json) | 48 → 48 | 42,600 | 618,906 | 3,111,089 | +0.865597 | +0.179285 | 0.304/0.308 | ordinary pass |
| [Both + delay](reserve/combined/joined-47.json) | 47 → 47 | 42,957 | 624,816 | 3,147,559 | +0.974731 | +0.330563 | 0.196/0.207 | pass |
| [Both + delay](reserve/combined/joined-48.json) | 48 → 48 | 42,756 | 621,214 | 3,113,960 | +0.762844 | +0.302820 | 0.304/0.308 | pass |
| [Second CRC](results/crc-40.json) | 40 → 47 | 42,446 | 620,234 | 3,222,124 | -3.988406 | -0.062394 | 0.259/0.175 | missed timing |
| [Second CRC](results/crc-47.json) | 47 → 47 | 42,446 | 620,234 | 3,222,124 | -3.988406 | -0.062394 | 0.259/0.175 | missed timing |
| [Second CRC](results/crc-48.json) | 48 → 48 | 42,471 | 619,955 | 3,190,714 | -2.947275 | -0.179440 | 0.193/0.204 | missed timing |
| [CRC pins](failed/crc-pins-40.json) | 40 → 47 | 42,469 | 620,666 | 3,216,967 | -1.358893 | +0.027800 | 0.259/0.175 | 69 late paths |
| [CRC drive](failed/crc-drive-40.json) | 40 → 47 | 42,474 | 620,739 | 3,214,958 | -1.076483 | +0.027712 | 0.259/0.174 | 60 late paths |
| [CRC seed + reroute](timing/crcroute-40.json) | 40 → 48 | 42,724 | 627,924 | 3,239,176 | +1.660450 | +0.173602 | 0.310/0.238 | IR stage only |
| [Half words](failed/queue-40.json) | 40 → 46 | 41,770 | 607,708 | 3,064,474 | -1.824740 | +0.064668 | 0.311/0.252 | pin lookup |
| [Half words + sizing](failed/queuemargin-preview-40.json) | 40 → 46 | 41,789 | 608,085 | 3,047,482 | -0.660686 | +0.064171 | 0.311/0.253 | one late path |
| [Half words + move](failed/queuebend-preview-40.json) | 40 → 46 | 41,789 | 608,085 | 3,047,022 | +0.089498 | +0.063403 | 0.311/0.253 | short margins |

### Why each trial stopped or changed

* **Control.** Select data paths below 0.330 ns. At 48% the short
  reset paths needed 0.400 ns selection. Four antenna diodes then
  raised one fanout to ten. Splitting off four remote loads fixed it.
  Full-flow area cost at 40/47/48 was 1,388/2,673/4,728 µm² and wire
  cost was 1,744/2,212/4,769 µm. No hardware source changed.
* **Second match alone.** The 40% setup and 48% hold are too thin.
  It survives in the combination, which has a different placement.
* **Receiver alone.** The first repair raised setup from −2.3665
  to −0.1032 ns and hold from −0.0560 to +0.0679 ns. Trying 38
  resizes instead of 23 still missed both targets. Tracking is worth
  keeping. In 100 model frames at each jitter setting, fixed and tracking
  both read 100 at 6 ns. At 8 ns they read 26 and 100. At 12.5 ns they
  read zero and 100. Those are samples, not guaranteed tolerances.
* **Both.** The first combined route ended with 39 shorts and four
  spacing errors before antenna repair. Diverting eight guides around
  the memory brought both counts to zero and cost 504 µm of wire.
  At 47% the repair needed the right SRAM bus pin. At 48% two short
  horizontal connections also needed new guides. The ordinary build
  then passed at all three densities. The higher hold target needed
  the separate pass above. At 47% it cost 51 cells, 753 µm² and
  659 µm of wire, with +0.001533 ns setup change. At 48% the costs
  were 156 cells, 2,308 µm² and 2,871 µm with −0.102753 ns setup
  change. The tightest path there clears the target by only 2.820 ps.
* **Second CRC.** `CRC_ROUTE`/`CRC_AUX` at `0x63–0x64` let two
  checks advance on the same clock. Two of the first placements
  were identical. Repairing loads and drive strength did not cure
  the long path through the starting remainder. The [new start logic](revision/crcseed.patch)
  computes it in five stages. A proof compared all 236 state bits
  and outputs. The revised route took 40 h 23 min through IR and
  reached +1.660450/+0.173602 ns on one placement. This was below
  the then-current hold target. It clears the later +0.15 ns floor
  **at that one point only**. There is no complete GDS or other two
  placements for it. The stronger delay rule would select 513 pins.
* **Eight half words.** `PACK_RX` at `0x65` takes a machine mask.
  Keep four full TX words while receiving eight 16-bit words.
  Correcting escaped pin names unblocked the repair. Moving the
  inverter removed the last failing path but left just +0.089498
  ns setup and +0.063403 ns hold. The [three-option trial](combined/packing-checks.json)
  logged eight requests during a 128-byte frame where the ordinary
  queue stalled at five. It matched 108,594,361 old clocks. That
  combination is simulation and proof evidence only.
* **[Fifth machine](failed/fifth-placement.json).** Five independent
  UART programs worked in simulation. `FIFTH` at `0x68` exposes
  `0x70–0x7F`. All three requests started at 56%. The single placement
  had 49,971 cells, 727,478 µm² plus 79,673.7 µm² SRAM. Both rails
  connected with zero grid errors. Metal3 needed 244,222 places and
  had 243,591. Violations fell from 93,361 to 1,187 in 29 rounds.
  Memory ran out in round 30. A guide dry run diverted 22 signals.
  No final wire, timing or voltage drop was measured.
* **[Twice the store](failed/store-placement.json).** `STORE_BANK` at
  `0x66` selects halves of one 1,024 × 32 macro per user. The port
  is still shared. Two 1,518-byte receives fit after rearming.
  All requests started at 49%, 41,354 cells and 604,141 µm² plus
  140,183 µm² SRAM. The early grid passed. Moving 31 guides cut
  2,233 routing errors to zero before antenna repair. Wire increased
  from 3,099,909 to 3,103,162 µm. The new route still needed 16
  diodes. No final setup, hold, IR or GDS result. Do not count the
  pre-diode route as a pass.

The [individual guide trials](timing/first_guides.json) explain
which saved routes can be reused. A guide-only result never qualifies
a feature. The [notebook](../../docs/codex-experiment-2.md) records
the intermediate checks, interrupted runs and unsuccessful retries.

## Programs worth taking forward

These programs add no cells, wires or registers. Each uses the timing
of its underlying circuit. The limits in the last column matter.

| Idea | What the test showed | Cost or limit |
| --- | --- | --- |
| [Short Ethernet sender](ethernet48/README.md) | 117 bytes before FCS while receiving at 48 MHz. Eight tests, 1,427,137 clocks. | Machine 3, 21 instructions, 260 of 263 spare words, host computes FCS. |
| [Burst receive](burst/README.md) | 30 frames of 64 bytes with 96 bit times between frames. Also two of 1,018. | 21 instructions, 1,020 words for 30. Stops at requested count. |
| [Long sender](paced48/README.md) | 0–1,514 bytes, 47,813,818 replay clocks. All three ordinary routes returned a 1,472-byte ping payload. | Machines 1 and 3, 2 + 19 words, flag 7. Host supplies checksum. With a separate full RX reservation, TX fits 514 bytes. |
| [Overlapping buffers](paired/README.md) | Send and receive different 1,514-byte bodies together. At 500 shared addresses the lower bound was 18,608 clocks clear. | Preload the reply and launch together. Starting RX 24,000 clocks early corrupted TX. Cannot keep both frames. |
| [Two address replies plus Ethernet](combined/simultaneous.patch) | Two address responders ran during Ethernet. The pin case recovered 73 payload bytes. | Three machines. A fourth can record requests. |
| [One image, one clock](combined/reuse_clock.py) | Digital full-speed USB read and NAK, a 65-byte Ethernet frame, then USB at a new address. 249,582 replay clocks. | USB uses all four machines. The host changes programs and reuses pad 6. **The protocols take turns.** |
| [Transmitting 15 serial messages](parallel/README.md) | One machine sent 15 different UART streams. | 14 words, joined TX, one bit rate and common byte boundaries. |
| [Two Modbus checks](line_crc/README.md) | Keep bytes and verdicts on two lines. Exhausted 131,072 one-bit CRC updates. | Three machines. Second CRC and capture use 31 + 9 instructions, 32 ticks per bit. |
| [Four Modbus monitors](monitor/README.md) | Four simultaneous 256-byte frames and eight verdicts per line. 339,720 clocks per design. | All four machines. The ninth unread result flags loss. Does not save each body. |
| [Burst SPI target](spi_exchange/README.md) | 20 bytes in each direction in one selection. | 27 instructions and a preloaded response. Bit 161 is an error. |
| [Two-bit address recorder](addresses/README.md) | 80 requests, or 144 with joined RX. 676,760 clocks per design. | Ten instructions. Two low clocks, at least six high. Stop to read. |
| [Trace transfer](pin_replay/manifest.json) | 67 intervals from 50 files, 605,456 compared cycles out of 3,178,560. | Only compared intervals count. Inspect both data and enables. |
| [Gate delays](delays/README.md) | All three ordinary layouts at both corners matched the long switch over 350,840 half edges and 20,280 SPI samples. A 10 ps extra pulse was detected. | The simulator ignores some conditions and timing checks. Static timing remains necessary. |
| [Arrival limits](sampling/results.json) | Tracking bound ±7.27 ns in ideal digital sampling. An edge at 7.28 ns broke it. Ordinary routed input 6 allows ±6.02 ns at equal half cycles. | Requires the documented preamble and edge assumptions. The 45–55% duty-cycle sweep is separate. |
| [Memory service](paced48/service.json) | Up to ten incoming bits per 47 clocks. The receiver can issue three pushes in 16 clocks. TX can get a word in 16 and uses at least 76 clocks per word. | The proof limits host status reads to one per four clocks. |
| [Saved verdict](startup/README.md) | Three packets with extracted delays in 99,822 clocks. Reads avoid the speculative tail word. | Use the exact program and reader pair. The ordinary program still exists. |

## Where time went

1. **Starting the wrong chip.** Verify the full staged tree and
   `src/`. Two layout fixes can share an RTL hash. A passing default
   hosted build here can be the control. The 40% request is usually a
   46% start. For some larger trials three requests were one placement.
2. **Losing a route.** Keep the ten placement inputs and seven views
   for the timing restart, hashes, merged configuration, full corner
   reports, netlist and SDF. A session loss forced a repeat. Match
   26 fields and all corners before reusing a run. Retain raw evidence
   outside volatile storage. Run one heavy layout at a time. Rule
   checking, extraction and gate simulation can exhaust RAM together.
3. **Believing an empty report.** A rule checker killed by a memory
   limit left an empty report. Require a finished log, matching DEF,
   expected memory markers and no outside errors. Recheck the grid
   from the final database. A green number can have come from an
   earlier step. Do not confuse missing router iterations with zeros.
4. **Fitting an old list of nets.** Wire names with brackets were
   escaped twice. One lookup invented a twentieth net where there
   were 19. Resolve actual pins once and verify their identity.
   Check memory bits individually. At 48% delaying address bit 6
   sharpened the input edge and increased the SRAM hold requirement.
   Re-extract after every physical change.
5. **Weak tests.** A selector implemented with the low two bits let
   `0xFFFFFFFE` choose tracking. Lockstep caught it. A rename moved
   a live fault site. Preserve all fixed line and column targets.
   Split expensive variable-bit proofs into fixed-bit proofs.
   Apply timeouts separately from verdicts. Test a broken copy too.
6. **Miscounting events.** Number the first sampled edge 1. Check
   all pin transitions, even between SPI samples. Count actual outgoing
   stream reads when proving no overwrite. Loading memory from the
   host is a different access. The first test missed an early overwrite.
7. **Losing coverage to the environment.** Keep both replay executables
   in their build directories. Check decoder versions and skipped cases.
   Run the suite in batches if fixtures accumulate. Compare sorted test
   IDs, chip counts and clocks across the union. Count expected failures
   explicitly. Do not rerun only the tests that completed on the first try.

## Where I would start in a new chat

1. **A useful transfer on one image at 48 MHz.** First use the existing
   turn-taking demonstration. Carry a real report from one side into a
   network frame and say who moves the bytes. Then try a tightly bounded
   USB response during Ethernet reception. Budget four machines and one
   shared coder and CRC. Give both buses independent reference runs.
   Damage each peer in turn. Reject even a one-clock movement of the
   good peer's response. Show the exact overlap at the routed pins.
   Claim only the transaction actually implemented. Never infer pad
   compliance from digital tests.
2. **Less host work.** Begin with one known request and a reply template
   already in memory. Measure which bytes, checksums and deadlines still
   need the host. Use the shared-buffer proof before overlapping reads
   and writes. Follow with unknown-rate measurement or a two-bus
   diagnostic if a program alone can do something new.
3. **Hardware only for a different capability.** The revised CRC is
   the best starting measurement. Try two saved contexts if the requests
   cannot coincide. Count a same-clock collision as a failure of
   independent service. A genuinely new queue or store proposal should
   beat the limits above on a useful task. See the [ranked plan](../../docs/codex-experiment-2.md#plan-to-january-2--ranked-before-the-next-builds).

Test the idea first. Model first, then RTL, one feature and its tests
per commit. Keep old tests unchanged. Check every old clock with the
option off. Later hardware needs clean full builds at all three densities
with ≥ +0.50 ns setup and ≥ +0.15 ns hold, preferably +0.30 ns.
Keep only the ideas, write all code independently, name no individual
or competing design and follow the notebook's attribution rule.

**What I did not check.** This is a handover at `46ad7cf`. I have not
claimed a final three-density higher-hold result, complete length
sweep or routed two-endpoint verdict here. I did not rerun the cable
session, measure pads or run full-speed USB concurrently with Ethernet.
No future proposal in the last section has qualified.
