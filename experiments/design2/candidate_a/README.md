# Check candidate A

**Use the staged files to build the two-feature chip.** The project
checkout keeps the control under `src/`. The experiment stores the
changes as patches so each can be tried alone. Use a full clone with
`e25d5a3` available and new directories outside the checkout.

```sh
lab="$PWD/experiments/design2"
a="$lab/candidate_a"
control="$PWD/../control"
trial="$PWD/../trial"
python3 "$a/stage.py" --control "$control"
python3 "$a/stage.py" "$trial"
git -C "$trial" diff --cached --stat
git -C "$trial" write-tree --prefix=src/
```

The last line must give `9ee3be291a15e3c1265f8ba729b41dde86263eca`.
[The manifest](identity.json) pins both complete trees and the
SHA-256 of the checked patch. These commands create detached worktrees.
They move no branch. Run the software tests in the trial worktree.
The existing build-of-record test reads `HEAD:src` there, which is the
control. It cannot certify the physical build of the candidate.

For the physical results, reproduce the [two passes](../reserve/README.md#routing-the-two-feature-candidate-with-the-same-hold-target)
at each density. The second uses the output of the first to choose
delay cells. A single ordinary build stops after the first pass.

## Check the saved results first

From the experiment checkout, use a full clone with `main` fetched,
Python, Git and the Verilog simulator used for the gate tests.
The commands below use saved observations. They check consistency,
the fault and layout records, the pin signatures and the expected
packet bytes. They do not run a new layout or a full replay.

```sh
lab="$PWD/experiments/design2"
python3 -B "$lab/faults/report.py"
python3 -B "$lab/reserve/decision.py" "$lab"/reserve/combined/*.json
python3 -B -m unittest discover -s "$lab/faults"
python3 -B -m unittest discover -s "$lab/candidate_a"
python3 -B -m unittest discover -s "$lab"
```

To repeat the measurements, use the [source and tools](../HANDOVER.md#get-the-actual-circuit)
and the [five checks](../HANDOVER.md#repeat-the-five-candidate-checks).
The [final results](../../../docs/codex-experiment-2.md#candidate-a-results)
supersede the handover's progress table. Run the
[driven receive tests](../startup/README.md) with both the ordinary and
extra hold netlists. For the [delay checks](../startup/README.md#read-three-frames-with-extracted-delays)
use the two timing files extracted from that exact netlist.

## Check the archived cable trial

The [receipt](cable.json) ties the hardware source to the 13 file
fingerprints in the trial log added at `e25d5a3`. The log kept only
the first 16 hexadecimal digits for each file. Count a line ending
on the machine that loaded the files as two bytes, CR then LF.

```sh
python3 "$a/cable.py"
python3 "$lab/test_cable.py"
```

To read each original file again, also fetch the board commit if it
is absent. Run the staging commands first. The script compares all ten
shared files with the tested candidate and all thirteen with the
log. The remaining three are board scripts.

```sh
git cat-file -e '33cdce2e^{commit}' || git fetch origin exp/design2-fpga
python3 "$a/cable.py" --collect | diff -u "$a/cable.json" -
```

**What I did not check.** The recording gives only a sample of the
individual replies in the long run. The board test used a cable for
Ethernet and a separate run for USB. It says nothing about two buses
running at once or the electrical behaviour of a manufactured chip.

## Change the receiver setting during a packet

Use the paths and the shell function `run_receiver_test` from the
[handover](../HANDOVER.md#repeat-the-five-candidate-checks) and a
fresh output directory. The two software cases use the
[saved verdict](../startup/last_read.py). One tries to change the
setting before each packet arrives. The other tries during the
packet. Both leave the receiver enabled for the forbidden writes.

```sh
run_receiver_test follow48 live "$a/check_mid_frame.py" "$a/check_saved_switch.py"
python3 -B "$a/saved_switch.py" "$trial" > "$work/live-rtl.log"
```

For the gate checks, set `g40`, `g47` and `g48` to the functional
netlist files from the three extra hold runs. Each file can be plain
text or compressed with gzip. Keep the logs separate.

```sh
python3 -B "$a/saved_switch.py" "$trial" --gates "$g40" > "$work/live-40.log"
python3 -B "$a/saved_switch.py" "$trial" --gates "$g47" > "$work/live-47.log"
python3 -B "$a/saved_switch.py" "$trial" --gates "$g48" > "$work/live-48.log"
python3 -B "$a/switch_records.py" "$trial" "$work/live" "$work/live-rtl.log" \
  "$work/live-40.log" "$work/live-47.log" "$work/live-48.log" | diff -u "$a/switch.json" -
```

The pin test starts four SPI commands 10 µs into each packet.
Two writes try the other two register settings. Each has a read
immediately afterwards. The expected replies come from a separate
list in the test. At 5 MHz the four commands and gaps take 33.6 µs.
The 64-byte frame and its preamble take about 57.6 µs, so even the
last read finishes before the frame ends.

**What I did not check.** The pin test holds the chip clock near
48 MHz throughout. It reads zero between frames with decoding
disabled. The separate software tests check reception at 40 MHz.
The functional gate run applies no wire delays.

## Alternate long and short packets on one chip

A receiver that starts fresh at each length might miss an error
when the last read pointer survives into a much shorter packet.
[Run the saved-bit program](check_live.py) on one chip without a reset
between frames. Use the staged candidate, a new directory and the
control packet file from the [handover](../HANDOVER.md#repeat-the-five-candidate-checks).

```sh
bash "$a/live_replay.sh" "$trial" "$work/live-store"
python3 -B "$a/live_store.py" "$work/live-store" "$work/main40.bin" | diff -u "$a/live.json" -
```

The first job **must** fail at word 34 in frame 1. The script looks
for that specific complaint from the Verilog [port monitor](watch_reads.sv)
on the original reader. Then it uses the saved-bit reader for a
16-frame trial before running every size. Only the simulator has
the monitor. It taps the address and enables going to SRAM. It
also sees when the driver arms a new receive. Every arm invalidates
all old words, even words containing known data from an earlier frame.
The monitor requires writes in order starting at zero. Every read
must stay inside the written part.

Send two copies of each length, first damaged and then intact,
with setting 1. Read zero with decoding off, repeat with setting 2,
then return to zero before the next length. The clock stays at
48 MHz. Alternate between the shortest and longest sizes left.
The first four lengths are 64, 1,518, 65 and 1,517 bytes. The last
is 791. The host reads each packet and rearms the receiver. The test
keeps no second waveform in memory. The replay plug-in still passes
each clock to the Verilog.

The [checker](live_store.py) puts each window's packets back in
ascending order. It compares them with the original receiver's
data and flags and checks the CRC independently. For every frame
it predicts the number of reads. Count the words holding bytes,
one read ahead, and one refresh if the writes reached the pointer
left by the last packet. The [complete run](live.json) took
184,120,222 clocks. On the test machine the sweep alone took
about four hours. Exact times depend on the machine.

**What I did not check.** This uses the core bus directly with
the usual two-state RTL replay. The monitor catches invalid
addresses even when the simulated RAM begins full of zeroes.
It cannot detect electrical unknowns. The separate four-state
pin tests use a smaller set of frames.

## Compare the two live endpoints on the pins

First run the endpoint replays and the two RTL pin commands in
[the handover](../HANDOVER.md#repeat-the-five-candidate-checks).
Set `old40`, `old47` and `old48` to the three control netlists and
`g40`, `g47` and `g48` to the corresponding candidate netlists
with the extra hold pass. Use the same clock and inputs for all
three pairs.

```sh
run_pair() {
  python3 -B "$a/address_pins.py" "$control" poll three --gates "$2" > "$work/base-$1.log" &&
  python3 -B "$a/address_pins.py" "$trial" two --gates "$3" > "$work/new-$1.log"
}
run_pair 40 "$old40" "$g40"
run_pair 47 "$old47" "$g47"
run_pair 48 "$old48" "$g48"
python3 -B "$a/address_records.py" "$work/main40-bus.tsv" "$work/follow48-bus.tsv" \
  "$work/base-rtl.log" "$work/new-rtl.log" \
  --route 40 "$work/base-40.log" "$work/new-40.log" \
  --route 47 "$work/base-47.log" "$work/new-47.log" \
  --route 48 "$work/base-48.log" "$work/new-48.log" | diff -u "$a/endpoints.json" -
```

[Each result](endpoints.json) records the hash of the SPI setup,
the complete response signature and the three pairs of netlist
identities. The [checker](bus_oracle.py) lists the eight matching
addresses directly. It computes the expected data and acknowledge
values for every sample, without executing either machine program.
For the polling case it allows one sampling phase for the entire
run. If the phase changes during the run, the comparison fails.

**What I did not check.** The sensor outputs remain stable during
a request. This checks a synchronous bus without wire delays or an
external device.

## Check the two full software suites

Run the [paired software tests](../HANDOVER.md#check-the-digital-circuit)
on the two worktrees above. Use fresh log files. A second run
appended to a log counts as duplicate tests.

```sh
python3 -B "$a/suite_delta.py" "$work/control.tsv" "$work/trial.tsv"
```

[The results](software.json) cover all cases on the pinned base,
including the six added board-log checks. The order of files can
vary. Every case and its clock count must still be present, with
the same number of chip instances. A recorder mismatch or timeout
fails the check.

**What I did not check.** The comparison cannot replay a test that
calls no model or deliberately changes the hardware inside a model.
The full suites ran with all decoders installed.

## Repeat the additional checks from main

The pinned suite at `e25d5a3` predates the program checks at
`21c88f7`. The [notebook](../../../docs/codex-experiment-2.md#what-did-the-later-checks-on-main-find)
explains two failures when running the later core job directly.
Use a full clone with that later commit available. Export the PDK
variables in [the fault guide](../faults/README.md). The proof
command makes and discards a temporary copy. It never changes
either worktree.

```sh
python3 -B "$a/proof_view.py" > "$work/proof-view.json"
diff -u "$a/proof-view.json" "$work/proof-view.json"
```

The command checks all real connections for exact equality, including
the consumer of every virtual input. It compares the waveform from
the original and temporary sources and checks that just the five
unused variables changed. It also proves the actual new pin mapping
and reads on the measured source. Only then does it run the later
core job on the copy. The original pin assertion alone would say
nothing about input 30 while the second comparator is enabled.

To reproduce the direct runs, add the unchanged tests to a separate
checkout. The first two command groups below should pass. The last
two invocations show the raw failures separately.

```sh
recent=21c88f7e7f1ed4f8cab09aa5172944507686d4cf
git worktree add --detach "$work/recent" "$recent"
python3 -B "$lab/review.py" --current --patch | git -C "$work/recent" apply --index -
git -C "$work/recent" write-tree --prefix=src/
(
  cd "$work/recent/verif/formal"
  sh program/run.sh covers sm0 sm1 sm2 sm3 faults
  yosys -Q -T -s program/store.ys
)
```

```sh
(cd "$work/recent/verif/formal" && python3 program/starvation.py)
```

```sh
(cd "$work/recent/verif/formal" && python3 program/isolate.py --faults)
```

**What I did not check.** This verification copy has no layout
of its own. The newer job needs the two explicit observations
above to check this candidate. The tag keeps the measured source.

## Check the later software without moving the base

Use the same exported simulator paths as for the pinned replay
and have `21c88f7` in the local clone. Keep the assembler and both
example directories set as in [the original tests](../README.md#pico-compatibility).
[This command](after_freeze.py) makes two temporary checkouts. It
requires the old and new hardware source IDs and checks for changes
to the original drivers before using the existing binaries.

```sh
REPLAY_SIM="$work/both" python3 -B "$a/after_freeze.py" > "$work/after-freeze.json"
diff -u "$a/after-freeze.json" "$work/after-freeze.json"
```

Use `--exact` to require the local executable hashes too. The
launcher deliberately makes each simulator fail once at register
`0x69` before the real tests, to make sure they are different and
failures are visible. It then runs the new test files, the expanded
page checks and the paired-board simulation in both checkouts.
These comparisons use both circuits for every recording.

**What I did not check.** This is a supplement to the full suite
on the pinned chip. It does not repeat every unchanged test on
the later checkout. It uses simulated boards.
