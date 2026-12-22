# Trying a single change

**For the finished two-feature candidate, start with the
[staging commands](candidate_a/README.md)** and the
[results for candidate A](../../docs/codex-experiment-2.md#candidate-a-results).
The [handover](HANDOVER.md) gives the history and costs of the other trials.

The [notebook](../../docs/codex-experiment-2.md) has the measurements and
decisions. Every patch starts from the same frozen source. The checkout
keeps the build of record and its tests intact. The GitHub GDS job on
this branch therefore builds the control. The variant results are local.

## Read just the combined change

The [review command](review.py) gives one diff against the frozen
version at `c4a2562` with `--current`. Without that flag it uses
the earlier `adcfebc` base. The diff is identical. It includes the chip, layout code, model, proofs
and tests. No alternative trial or notebook is in the diff. Run it in
a full checkout with that revision available.

```sh
python3 experiments/design2/review.py --current
python3 experiments/design2/review.py --current --patch > ../combined.patch
```

The first command prints the revisions and the line counts for all
40 files. The second writes the patch. Both use a temporary index.
They build the chip from the individual changes, check the full tree
used for layout and apply the diff to the revision used for the most
recent software replay. The resulting tree must match the replay
record. The source under `src/` must match all three routed builds.

To examine or test that exact version, use a new detached worktree.

```sh
git worktree add --detach ../review-chip c4a2562677d45c77a56ef3bfb092e0e15b9f7ae0
git -C ../review-chip apply --index ../combined.patch
git -C ../review-chip write-tree
git -C ../review-chip diff --cached --stat
```

The tree printed here should equal the tested tree from the first
command. These commands change no branch. To rebuild at the earlier
revision used for layout, see [the routing instructions](#routing-the-combined-chip-around-the-memory).

## Scope

See the “Needs hardware” rows of
the program survey (`docs/program-limits.md`) on branch
`programs/lift-limits`, revision `4dafa92`. The file is on that branch.

## Source and tests

Run these commands at the top of this branch in a full checkout. Choose
a new directory outside it. The last line shows the exact changes ready
to review. No branch moves.

```sh
lab="$PWD/experiments/design2"
python3 "$lab/prepare.py" crc ../trial
git -C ../trial diff --cached
```

The worktree starts at `e8f5b9d`. This keeps the original document tests
and their input pages the same, even as the notebook grows.
The printed tree ID is the **staged** source used for this trial.
`HEAD:src` still names the complete build of the reference chip. The
unchanged build-of-record test checks that fact. It cannot certify a
variant. A selected variant will need its own build of record before
adoption. The patches contain their own new tests. No old test or
protocol program is replaced.

For the CRC timing trial add `--timing delay` to the first Python
command. This applies [a second patch](timing/delay.patch). It changes
the physical repair step and adds four tests. The source tree ID changes
because the Tcl script lives in `src/`. The Verilog and the software stay
byte for byte the same. Use `python3 -m unittest discover -s verif/layout`
in the new worktree to check the selection of pins and the checks on the
repaired circuit. Run the layout as below with the chip's usual settings.

To include the subsequent [pin lookup fix](timing/pins.patch), select
`--timing pins`. For `crc` this applies the delay change first. For
`queue` it only changes how the repair supplies the selected pins to
OpenROAD. Every intermediate source tree has its own recorded ID.

For `rxfast` or `queue`, use `--timing margin` for the [extra gate
sizing pass](timing/margin.patch). This includes the pin lookup fix
for the queue. It changes only `verif/layout/`. Check the full staged
tree with `git write-tree` in the prepared worktree. The full tree ID
distinguishes these builds even when their `src/` trees match.

Use `--timing bend` with `queue` to include the sizing pass and
[shorten detours through inverters](timing/bend.patch). Run the
same layout tests. The extra step works on the cells chosen by the
current build. It has no stored list of gates.

For the [CRC drive trial](timing/drive.patch), select `--timing drive`.
This includes both previous repairs. It searches the slow paths again
after changing the drive strengths. A gate with a heavy load and no
stronger version can now get a buffer close to its output.

Use `python3 "$lab/prepare.py" crcseed ../trial` for the
[shorter CRC starting path](revision/crcseed.patch). This starts with
`crc --timing pins` and applies the RTL change and its new test.
The register map and Python model stay the same. Use `crcseed` as
the trial name for the replay comparison and the proof of the old
address range. Also run `python3 "$lab/prove_seed.py"` to compare
the CRC with its previous version even when both units are enabled.

For `store` and `fifth`, select `--timing edge` to try
[guiding traffic around the SRAM](timing/edge.patch). This includes
the delay and pin changes. Before the first detailed route, the repair
step runs `Mimic.AvoidSRAM` on the current database. It computes the
grid and the obstruction from that database and prints how many guides
changed. The [dry runs](timing/guides.json) used the input to repair on
the original placement of each chip. The two new tests check the
connections at the bends and reject a guide that touches a pin layer.

Use the project's [tool environment](../../docs/check-it-yourself.md).
With that environment active, run the following in the new directory.
For the three held-out rounds use the decoder checkout at
`71f451443029322d57376214c330b518efd84f88` and its built library.
Set `JUDGE_DECODERS` to that checkout's `decoders` directory and
`JUDGE_LIB` to the directory containing the library. The system package
here lacked the infrared decoder. Enable all five slow 40 MHz cases.

```sh
export PYTEST_ADDOPTS='-p no:cacheprovider'
rounds() (
    export SIGROKDECODE_DIR="${JUDGE_DECODERS:?}"
    export LD_LIBRARY_PATH="${JUDGE_LIB:?}${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export IR_IRMP_40MHZ=1
    sigrok-cli -P ir_irmp --show || exit 1
    make -C verif/replay heldout heldout3
)
make lint
export PDK_CELLS="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog"
checks=pin_contract,test_collisions,wait_edges,long_run_finds,window_bus
for mode in ff latch
do
    make lockstep STORAGE="$mode" SEEDS=20 CYCLES=5000 || exit 1
    make -C verif/lockstep STORAGE="$mode" MODULE="$checks" COCOTB_TEST_MODULES="$checks" || exit 1
done
make formal
make chip
python3 verif/formal/programs/run.py
make -C verif/replay
(cd sw && PYTHONPATH=../verif/replay:. REPLAY_LOG=../replay.tsv python3 -m pytest -q -rs -p recorder tests)
rounds
```

Also run the new lockstep module given for that trial. For example, for
the CRC trial use both storage choices.

```sh
make -C verif/lockstep COCOTB_TEST_MODULES=dual_crc MODULE=dual_crc
make -C verif/lockstep COCOTB_TEST_MODULES=dual_crc MODULE=dual_crc STORAGE=latch
```

### Mutation proofs

The extra proof scripts open a fixed filename for the 16-bit macro.
For the wider trial give them the **32-bit PDK wrapper** under that
filename in a temporary directory. The module name inside the file
is still the 32-bit name used by the store. Both the wrapper and the
common memory model come from the PDK. The original tests stay intact.

```sh
sram="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram/verilog"
export PDK_SRAM="$sram"
small=RM_IHPSG13_1P_1024x16_c2_bm_bist.v
large=RM_IHPSG13_1P_1024x32_c2_bm_bist.v
if grep -q "1024x32_c2_bm_bist" src/mimic_store.v
then
    PDK_SRAM=$(mktemp -d)
    ln -s "$sram/RM_IHPSG13_1P_core_behavioral_bm_bist.v" "$PDK_SRAM/"
    ln -s "$sram/$large" "$PDK_SRAM/$small"
    cmp "$sram/$large" "$PDK_SRAM/$small"
fi
python3 -m unittest discover -s verif/mutation
python3 verif/mutation/unnoticed/prove.py
python3 verif/mutation/unnoticed/review.py
```

### Pico compatibility

Use the two source collections from the verification workflow. The
Pico emulator is pinned at version 1.4.4 in `verif/oracle`.

```sh
make oracle CASES=10000 SEED=1
(cd verif/oracle && python3 differential.py --examples "$PIO_EXAMPLES" --cases 3400)
(cd verif/oracle && python3 differential.py --examples "$PIO_THIRD_PARTY" --cases 3000)
(cd sw && PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q -rs tests/test_asm_vs_pioasm.py)
```

### Linux network tests

Run each command in its own private network namespace. These tests
need Linux with TAP support, `ip`, `ping` and unprivileged user
namespaces. The intervals are seconds on the computer running the
simulator. They allow other jobs to share the processor.

```sh
for args in '--count 5 --interval 7' '--count 5 --ipv6 --interval 7' \
    '--count 4 --spi 8 --interval 24' '--count 5 --udp'
do
    unshare --user --map-root-user --net --fork --kill-child --pid --mount-proc \
        python3 verif/linux/tap_ping.py $args || exit 1
done
```

## Checking compatibility

Run the software and held-out tests on the trial as above. Then test the
**original** model with both the original and the trial simulators.
This catches a change made the same way in both the model and the Verilog.
From the top of this branch, with the trial in `../trial`, use two new
directories. The simulator reads exactly the clocks the model generated
and stops on any difference in outputs, enables or register replies.

```sh
set -e
git worktree add --detach ../control e8f5b9d
git worktree add --detach ../cross e8f5b9d
for tree in ../control ../cross
do
    (
        cd "$tree"
        make -C verif/replay
        if [ "$tree" = ../cross ]
        then
            export REPLAY_SIM="$PWD/../trial/verif/replay/obj_dir/Vreplay_top"
        else
            unset REPLAY_SIM
        fi
        (cd sw && PYTHONPATH=../verif/replay:. REPLAY_LOG=../replay.tsv python3 -m pytest -q -rs -p recorder tests)
        rounds
    )
done
python3 "$lab/compare_replay.py" ../control ../trial --feature crc
python3 "$lab/compare_replay.py" ../control ../cross
```

The last two commands check the name, chip count, clock count and replay
verdict for every original test. A changed clock count fails even if a
second test makes up the difference. Only the trial's own test files may
add cases. The control must also reproduce the two published logs and
the five extra infrared cases in the first experiment. The test list
digest ignores order. These checks complement
the simulator's clock comparisons. Tests that deliberately use a model
different from the chip have the same exclusions as on the control.

### Give both chips a single recording

On Linux the [two-chip launcher](combined/replay_both.c) can do the
clock comparison in one run of the original Python tests. Use a clean
checkout of the frozen software in `../control` and the two-feature
patch applied to the same revision in `../trial`. Set up the decoders
as for the ordinary replay. Run from the experiment branch.

```sh
set -e
lab="$PWD/experiments/design2"
make -C ../control/verif/replay
make -C ../trial/verif/replay
work=$(mktemp -d)
(
    export FROZEN_SIM="$PWD/../control/verif/replay/obj_dir/Vreplay_top"
    export CANDIDATE_SIM="$PWD/../trial/verif/replay/obj_dir/Vreplay_top"
    export REPLAY_SIM="$work/both" REPLAY_LOG="$work/compared.tsv"
    cc -std=c11 -O2 -Wall -Wextra -Werror "$lab/combined/replay_both.c" -o "$REPLAY_SIM"
    python3 -B "$lab/combined/identify.py"
    cd ../control/sw
    PYTHONPATH=../verif/replay:. python3 -m pytest -q -rs -p recorder tests
)
```

Keep both executables in the build directories used above. One
self-test deliberately clears `REPLAY_SIM` and runs the local simulator
on good and bad records. A binary elsewhere can run the main replay
while that test skips. Check for zero skips.

[The control](combined/identify.py) writes and reads `MRX_CLOCK`.
After a write of zero, both chips should read zero. After a write
of two, the frozen chip still reads zero and the candidate reads
two. The control requires each simulator to report its own mismatch
on clock 1 when given the other answer. Then run the unmodified
suite with the new controls off.

The launcher stores each model's 16-byte clock records in memory and
seals them against changes. It rewinds the same file for each simulator.
Both must consume it, exit successfully and return the exact number of
matching clocks. This costs 16 bytes per recorded clock until a model
finishes, then the file goes away. The normal recorder still decides
which deliberately altered models to leave out. Test the launcher
itself with `python3 -B experiments/design2/test_replay_both.py`.

To include the new features, run the tests again with the candidate
model and simulator. Use the same shell as above. The two logs must
agree on the name, chip count and clock count of every original case.
The [table](combined/replay-files.tsv) gives each test file its own
line. The last column is a checksum of those counts and case names
in sorted order. It does not cover the values at the pins. The
simulators check those as the tests run.

```sh
(
    export REPLAY_SIM="$PWD/../trial/verif/replay/obj_dir/Vreplay_top"
    export REPLAY_LOG="$work/candidate.tsv"
    cd ../trial/sw
    PYTHONPATH=../verif/replay:. python3 -m pytest -q -rs -p recorder tests
)
python3 -B "$lab/replay_files.py" "$work/compared.tsv" "$work/candidate.tsv" > "$work/files.tsv"
cmp "$work/files.tsv" "$lab/combined/replay-files.tsv"
python3 -B "$lab/test_replay_files.py"
```

Use the same revisions and decoder setup for this comparison. If the
suite needs to run in groups, give each group a new log file. Join only
complete logs, once per group. The [record](combined/current-replay.json)
includes checksums of both simulators, their two disagreement controls
and the test totals.

### Give both chips the held-out rounds

Use the same `work` directory and the `rounds` function above. Leave
the executables in place and run from the experiment checkout.
The candidate model now supplies the inputs to both simulators.

```sh
(
    export FROZEN_SIM="$PWD/../control/verif/replay/obj_dir/Vreplay_top"
    export CANDIDATE_SIM="$PWD/../trial/verif/replay/obj_dir/Vreplay_top"
    export REPLAY_SIM="$work/both"
    python3 -B "$lab/combined/identify.py"
    cd ../trial
    rounds
)
python3 -B "$lab/test_regression_repeat.py"
```

The two replay summaries should show 543 and 190 tests and no
differences. The [current checks](combined/current-checks.json)
give the pass counts as well. The six expected failures in the
third round still contribute their clocks. Keep the results of
the tests separate from the agreement of the two circuits.
The last command checks the recorded numbers, source trees and
tables in the notebook.

## Proving compatibility on the old register map

Run one case or all six. The proof uses a temporary Git index and
reads the source trees by their IDs. It does not need a trial directory.

```sh
python3 experiments/design2/prove_legacy.py all
```

The [proof](prove_legacy.py) asks what happens at **one clock edge**.
It replaces each flip-flop with an input for its old value and an
output for its next value. The two cores get the same old values on
every shared bit. The tool checks that the bits match by name, clock
edge and reset value. This includes the falling edge of the Manchester
sampler. It gives both cores the same arbitrary 16 bits of SRAM data
and compares all the commands to the memory. In the wider version the
upper data is free and the upper write mask must stay zero.

The host can use every address from `0x00` to `0x62`. The sequencer
starts in that range and has to stay there. Some new bits must keep
their reset values, including the route mask on the CRC trial.
Others can vary. For example, writing a CRC polynomial changes both
copies and the divider of a stopped machine can still run. The
proof checks that the first group of bits stay at reset values,
all shared bits still agree after the edge and all outputs agree.
This gives the same starting conditions for the next edge.

There are two checks on the question itself. Yosys must find an
input that satisfies the conditions. Starting from reset, it must
also find a difference when the host writes 1 to the new register.
A counterexample **is required** in this last check. The script runs
with undefined values filled with zeros and again with ones.

For `crcseed` the script proves the CRC change separately before
checking the core. Both instances use the parameters in that proof.
The script checks that only the CRC file changed, then substitutes the
equivalent earlier unit in both places. To try the larger proof without
this substitution, run `python3 experiments/design2/prove_legacy.py crcseed --direct`.

## Layout

The starting point is Tiny Tapeout support tools `a329b99`, the
`ihp-sg13cmos5l` PDK at `e73adb4`, and LibreLane 3.1.0rc1 from image
`sha256:262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190`.
I used the programs from that verified image in an isolated local
filesystem. The flow discovers the three project plugins in the checkout.
Use a fresh directory for each density, with the support tools in
`tt` and the PDK root in `PDK_ROOT`. Generate the user configuration
before changing the one number in the merged copy.

```sh
./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
# Use 40, 47 or 48. Keep the checked-in configuration unchanged.
python3 - 47 <<'PY'
from pathlib import Path
import sys
density = int(sys.argv[1])
cfg = Path("src/config_merged.json")
text = cfg.read_text()
key = '"PL_TARGET_DENSITY_PCT": 40,'
assert text.count(key) == 1
cfg.write_text(text.replace(key, f'"PL_TARGET_DENSITY_PCT": {density},'))
PY
mkdir -p runs/wokwi
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
  --run-tag wokwi --force-run-dir runs/wokwi --hide-progress-bar -j 4 src/config_merged.json
python3 "$lab/measure.py" runs/wokwi
```

The smaller timing and power sweeps stop at
`--to Mimic.OpenROAD.IRDropReport`. A complete run continues to GDS,
Magic, LVS and the final checkers. Passing results use **OpenROAD.STAPostPNR**
after the final route. A temporary route cannot qualify a design.
The extractor takes the count and area of standard cells, routed wire
length, worst slack at each named corner, violation counts and the IR
metrics. It records the hashes of the final netlist and DEF when present.

### How many placements are different?

OpenROAD can raise the requested density to make room for the cells.
Equal starting percentages alone do not tell us whether the placements
match. Compare the SHA-256 hashes of the five inputs to
`Project.RepairRouting`. They cover the layout database, DEF, the two
netlists and the clock constraints. Run this in each build directory
while the original files still exist.

```sh
python3 - runs/wokwi/*-project-repairrouting/state_in.json <<'PYTHON'
import hashlib, json, sys
from pathlib import Path
state = json.loads(Path(sys.argv[1]).read_text())
for key in ("odb", "def", "nl", "pnl", "sdc"):
    with open(state[key], "rb") as f:
        print(key, hashlib.file_digest(f, "sha256").hexdigest())
PYTHON
```

Use `state_out.json` in the same step to check the inputs to the final
route. A run split just before repair has its first five files in
`*-openroad-stamidpnr-3/state_out.json`. A repeated placement can share
a repair only when all five files match and the source and settings
agree apart from the density request. A shared repair counts once.
The records mark any reuse. On this branch,
`python3 experiments/design2/test_route_records.py` checks the hashes
across requests and compares each diagnostic row with the saved
measurements from the failed step.

### When the repair stops

The flow routes the design once to decide what to repair. If it cannot
choose a repair it stops and saves `trial-metrics.json`. In that case
there is no final GDS. To measure the power grid I kept a copy of the
first routed database before fill. I resumed at
`Odb.RemoveRoutingObstructions` and ran through the IR step. This repeats
the checks and extraction on that route. The result is **diagnostic**.
The failed build keeps its failure.

If you only have the failed build, start from the state that went into
the repair. This runs the detailed router again. Keep the original
directory in place. Running on a new machine can change the layout.
The checker rejects a difference in any of the 17 measured fields,
including every reported violation count.

```sh
failed="$PWD/runs/wokwi"
initial=$(realpath "$failed"/*-project-repairrouting/state_in.json)
mkdir -p runs/diagnostic
python3 -m librelane --manual-pdk --pdk-root "$PDK_ROOT" --pdk ihp-sg13cmos5l \
    --run-tag diagnostic --force-run-dir runs/diagnostic --hide-progress-bar -j 4 \
    --from OpenROAD.DetailedRouting --with-initial-state "$initial" \
    --to Mimic.OpenROAD.IRDropReport src/config_merged.json
python3 "$lab/diagnostic.py" "$failed" runs/diagnostic
```

## Trial names

Each row names one argument to `prepare.py` and the new tests. The
module name goes in both `MODULE` and `COCOTB_TEST_MODULES` in the
lockstep commands above. The last column runs through the physical SPI
interface of the Verilog top level. For example, use
`make -C test COCOTB_TEST_MODULES=dual_crc_pins` for the CRC trial.

| Argument | Software test under `sw/tests/` | Lockstep module | Pin test module |
| --- | --- | --- | --- |
| `crc` | `test_dual_crc.py` | `dual_crc` | `dual_crc_pins` |
| `queue` | `test_packed_rx.py` | `packed_rx` | `packed_rx_pins` |
| `fifth` | `test_fifth.py` | `fifth` | `fifth_pins` |
| `match` | `test_two_matches.py` | `two_matches` | `match_pins` |
| `store` | `test_store_banks.py` | `store_banks` | `store_banks` |
| `rxfast` | `test_mrx_track.py`, `test_mrx48.py`, `test_mrx_select.py` | `mrx_track`, `mrx48` | `mrx_track_pins`, `mrx48_pins` |

Run `python3 "$lab/test_trials.py"` and `python3 "$lab/test_extensions.py"`
to apply the changes in private Git indexes. These check the exact source
tree IDs in [the first five trials](trials.json) and [the extra
trial](extension/trials.json), require the new tests and reject edits to
old tests. `python3 "$lab/test_notebook.py"` checks the
printed rows against the records under `results/`.

For the 48 MHz Ethernet receive trial, also run both proofs.

```sh
(cd verif/formal && sby -f mrx48.sby prove cover && sby -f mrx_track.sby prove cover)
```

These check how the receiver recognizes the preamble and delimiter,
delivers a bit and leaves a frame when the edges stop. The second
also checks the phase adjustment at both samples in each clock.

For the packed receiver, also run
`(cd verif/formal && sby -f -j 1 packed_rx.sby)`. It proves one bit at a
time against an eight-place shift queue and checks that the FIFO can
fill and drain.

For the wider store, use the 32-bit model from the same PDK as the
layout. This includes the old pin tests and a new check that writing one
half of a row leaves every bit of the other half alone.

```sh
sram="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_sram"
macro=RM_IHPSG13_1P_1024x32_c2_bm_bist
python3 verif/layout/macro_supply.py map --verify \
    "$sram/lef/$macro.lef" "$sram/gds/$macro.gds" "verif/layout/$macro.supply.json"
(cd test && make SIM_BUILD=sim_build/macro COCOTB_TEST_MODULES=test_store_chip,store_banks \
    MACRO_ARGS="-DMIMIC_SRAM_MACRO -DFUNCTIONAL $sram/verilog/RM_IHPSG13_1P_core_behavioral_bm_bist.v $sram/verilog/$macro.v")
```

For the layout, check the actual supply shapes, every Magic box and every
overlap entry with the same commands as the project's GDS workflow.
Use the trial's own `verif/layout/*.supply.json` files. Check that both
rails are connected in the IR report.

```sh
run=runs/wokwi
check=verif/layout/macro_supply.py
python3 "$check" check "$run"/final/def/*.def verif/layout/*.supply.json
python3 "$check" drc "$run"/final/def/*.def "$run"/*-magic-drc/reports/drc.magic.rpt verif/layout/*.supply.json
python3 "$check" overlaps "$run"/final/def/*.def "$run"/*-magic-spiceextraction/feedback.txt verif/layout/*.supply.json
nl=$(realpath "$run"/final/nl/*.nl.v)
python3 verif/netlist/check_latches.py "$nl"
lib="$PDK_ROOT/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib"
for fill in zero one
do
    FILL=$fill bash verif/equiv/run.sh "$nl" "$lib" "$(mktemp -d)"
done
cp "$nl" test/gate_level_netlist.v
# The store trial also needs the 32-bit macro above.
if grep -q '1024x32_c2_bm_bist' "$nl"
then
    export VERILOG_SOURCES="$sram/verilog/$macro.v"
fi
(cd test && make GATES=yes WAVES=0 SIM_BUILD=sim_build/gate)
```

For another pin test, include the module name from the last column in
`COCOTB_TEST_MODULES` on the gate-level command line. The original gate-level
Makefile includes only 16-bit-wide memory models by default.

## Comparing placements when routing stops

Run `python3 "$lab/congestion.py" path40/runs/wokwi path47/runs/wokwi path48/runs/wokwi`
on three builds with the same source. It reports the initial density,
grid check after extending the stripes, cell count, area and demand on
each layer. It requires the five input files of the repair step to be
identical. The fifth machine's [record](failed/fifth-placement.json)
also gives the source ID, exit status and successive violation counts
from the 40% run. Entry zero is the first pass. Entry one is the count
after the first round of repair. This record gives no timing result.

The wider [memory](failed/store-placement.json) reached the first antenna
check. To read the last violation table, wire length and via count from
that provisional route, use the same three directories plus the full
40% log and its exit status.

```sh
python3 "$lab/first_route.py" store path40/runs/wokwi path47/runs/wokwi \
    path48/runs/wokwi path40/flow.log "$(cat path40/exit.code)"
```

The `before_antenna_repair` fields exclude the second invocation of the
detailed router. The area and grid results are from the common placement.

## Running the combined trial

The [combined trial](combined/trial.json) uses the same starting hardware
with the additional software tests through `4805072`. A full clone that
includes that revision is needed. At the top of the experiment branch run

```sh
lab="$PWD/experiments/design2"
python3 "$lab/combine.py" ../joint
git -C ../joint diff --cached --stat
cd ../joint
python3 -m unittest discover -s verif/layout
(cd sw && PYTHONPATH=. python3 -m pytest -q tests/test_match_while_receiving.py)
for storage in ff latch; do
    make -C verif/lockstep STORAGE="$storage" MODULE=address_and_frame COCOTB_TEST_MODULES=address_and_frame
done
make -C test COCOTB_TEST_MODULES=combined_pins
```

The recipe combines disjoint edits to the same file and checks both
the resulting source ID and the entire staged tree. For the three
builds use the staged files in `../joint` as the design directory
and follow [Layout](#layout). Copying just the Verilog would leave out
the repair scripts. Only the density request changes between the three
builds. The script adds no list of cells to the configuration.

From the experiment checkout, run `python3 experiments/design2/prove_combined.py`
to compare the combined core with the reference. This repeats the
[old register map proof](#proving-compatibility-on-the-old-register-map)
with a negative control for each new address. It assembles the design in
a private Git index and checks its source ID before running Yosys.

The newer base also checks faults by line and column. Run the unchanged
proof with `python3 verif/mutation/unnoticed/step.py` in the staged
checkout. Each fault must preserve behaviour and its control must be
caught. In the experiment checkout, `python3 experiments/design2/prove_alignment.py`
compares the receiver before and after restoring those lines. It runs
the comparison for both settings of the hardware parameter and checks
that a wrong edge decision breaks it.

Run `python3 experiments/design2/prove_controls.py` to check both
comparisons and the receiver clock control when software uses them.
Yosys checks one edge of the combined flip-flop core with reset released.
Each register may have any value. The tool must find counterexamples
with a shared mask and with tracking selected by just the low two bits
of the word. Both edits stay in temporary copies.

## Comparing completed layouts

Run `python3 experiments/design2/scorecard.py` in the experiment checkout.
It subtracts the frozen chip at the same requested density for cells,
cell and memory area (µm²) and wire length (µm). Both slacks are in ns.
A passing row requires the complete layout checks, all pin tests and
both timing reserves before rounding. The three rows must describe
the same design. The two weakest margins can come from different rows.
The script checks the saved records. Use the commands above to repeat
the regression and the builds.

### Routing the combined chip around the memory

Use `python3 experiments/design2/guided.py ../guided` for the combined
trial with the memory guide step. This creates a fresh checkout, just
as `combine.py` does. Use that checkout in the [layout instructions](#layout).
The guide step runs inside `Project.RepairRouting`. It reads the
current placement and nets from OpenROAD. It runs before the first
detailed route, so both the timing repair and the final routing see
its effect. To check which files can differ, run
`python3 experiments/design2/test_guided.py` in the experiment checkout.

Use `python3 experiments/design2/routed.py ../bus --through memory-pin`
to include the check for individual memory inputs. In that checkout,
run `python3 -m unittest discover -s verif/layout`. The timing report
names a pin. The netlist shows how the address and data wires reach
it. The tests swap two bits to check that the comparison can detect
a wiring error on the bus.

For both routing fixes use `python3 experiments/design2/routed.py ../routed`.
This adds the short horizontal guides before the first route. The same
script works at all three requests. The second fix changes files under
`verif/layout/` only, so compare the full staged tree as well as `src/`
when matching a layout with its source. Run
`python3 experiments/design2/test_near_pins.py` to check that the
scorecard rejects an earlier version with the same source ID.

### Replaying the new concurrency tests

Commit `528f20e` adds ten cases to the software suite. Fetch the main
branch before running the experiment tests so Git can read both
`4805072` and `528f20e`. To apply the combined changes to the newer
tests without editing either checkout's existing tests, start in the
experiment checkout.

```sh
python3 experiments/design2/routed.py ../pair
git worktree add --detach ../pair-new-tests 528f20e
git -C ../pair diff --cached --full-index --binary HEAD | git -C ../pair-new-tests apply --index --whitespace=error
git -C ../pair-new-tests write-tree --prefix=src/
cd ../pair-new-tests
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_together.py
```

The source ID must match [the routing record](combined/near-pins.json).
The test uses the drivers from the newer checkout. For a single trial,
the only changes needed in the Python package are its modified files
under `sw/mimic`. Each of those files has the same original contents on
both bases. Build the simulator with the matching trial's RTL.

### Checking the timing reports

Run `python3 experiments/design2/corners.py path/to/runs/wokwi` on a
combined layout. It checks all three pairs of worst slack reports
against the timing step and the final metrics file. It checks the timed
netlist against the one sent to the pin tests. If the build reports
a driver without an extracted wire delay, the script looks for it in
the netlist. It accepts the unused enable and the unconnected outputs
of clock tree loads. Adding a wire to one of those outputs without
accounting for its delay fails the check.

### Trying the same routing repair on one feature

To repeat just the routing changes on an individual design, use one
of the [recorded trials](timing/individual.json). For example, to try
the revised CRC, start at the top of the experiment checkout.

```sh
python3 experiments/design2/repair_trial.py crcroute ../two-crcs
git -C ../two-crcs diff --cached --stat
(cd ../two-crcs && python3 -m unittest discover -s verif/layout)
```

The other choices are `fifthroute`, `storeroute`, `queueroute` and
`rxroute`. Follow [Layout](#layout) in the new directory. This script
stages the repair plugin, its Tcl script and layout helpers from the
combined chip. The original trial keeps its own RTL, configuration and
tests. In particular, it keeps its own placement settings. The step
that changes is `Project.RepairRouting`, after the clock tree and
global route. The script reads no placement, wires or list of nets.

For the [guide comparison](timing/first_guides.json) use the ODB input
listed in the repair step's `state_in.json`. In a fresh directory put
a copy of that input at `placed.odb` and a copy of the trial's
`verif/layout/obstacle.py` beside it. Save this as `compare.py`.

```python
import openroad
from obstacle import detour

tech = openroad.Tech()
design = openroad.Design(tech)
design.readDb("placed.odb")
design.writeDb("before.odb")
design.writeDef("before.def")
for name in ("after", "repeat"):
    detour(design.getBlock())
    design.writeDb(name + ".odb")
design.writeDef("after.def")
```

Use the same version of OpenROAD as for layout. The first two ODB
hashes must agree. Compare the last two to see if a second pass
would change any guides.

```sh
openroad -no_init -no_splash -python -exit compare.py
sha256sum placed.odb before.odb after.odb repeat.odb before.def after.def
```

### A bad frame followed by a maximum-size frame

With the combined chip staged in `../routed` and the tool environment
active, keep the shell variable `lab` set to the absolute path of
`experiments/design2` in the experiment checkout. Run the software
case with replay, then drive the pins. The second command runs the
existing 40 MHz receive test and the new 48 MHz one.

```sh
make -C ../routed/verif/replay
(cd ../routed/sw && PYTHONPATH=../verif/replay:.:tests python3 -m pytest -q -p recorder "$lab/combined/long_frame.py")
(cd ../routed/test && PYTHONPATH="$lab/combined:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=test_ethernet_store_chip,long_pins)
```

To test a routed chip use its final netlist in `test/gate_level_netlist.v`
and pass `GATES=yes` to the last Make command. The tests scale the
sender's edge times to the clock of the test bench.

### Logging addresses while receiving a frame

Use this separate worktree to try the eight-slot receive queue with
both address registers and the receiver at 48 MHz. The same repair
runs on this chip. Its routes need their own measurements.

```sh
lab="$PWD/experiments/design2"
python3 "$lab/packing.py" ../packed
cd ../packed
python3 -m unittest discover -s verif/layout
make -C verif/replay
(
    cd sw
    PYTHONPATH=../verif/replay:. python3 -m pytest -p recorder -q \
        tests/test_address_log.py tests/test_packed_rx.py \
        tests/test_match_while_receiving.py tests/test_two_matches.py \
        tests/test_mrx48.py tests/test_mrx_track.py tests/test_mrx_select.py
)
for storage in ff latch
do
    for module in packed_rx address_and_frame two_matches mrx48 mrx_track
    do
        make -C verif/lockstep STORAGE="$storage" MODULE="$module" COCOTB_TEST_MODULES="$module"
    done
done
```

The [integration patch](combined/packing.patch) keeps the other two
registers in the host driver and sets up the three-feature test. It also
keeps all 30 fault sites and their controls on the lines the existing
proofs use. The queue model, queue tests and queue proof come from the
[single-feature patch](queue.patch).

Run `python3 experiments/design2/prove_packing.py` at the top of this
branch to compare the circuits with two and three features. This proof
leaves both address matches and all receiver settings free. It checks
each bit of the next state, the SRAM commands and every output while
packing is off. It also checks a write that must switch packing on.

The [pin test](combined/log_pins.py) runs the address log with the
ordinary and packed queues in turn. The proof compares one data bit
at a time with an independent queue while the transmit side stays busy
or idle. Run both on the three-feature chip from the experiment checkout.

```sh
lab="$PWD/experiments/design2"
(cd ../packed/test && PYTHONPATH="$lab/combined:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=log_pins)
(cd ../packed/verif/formal && sby -f -j 1 packed_rx.sby)
```

### Switching protocols on one clock

Start from the two-feature worktree at `../routed`. Run the replay and
the whole-chip test from the experiment checkout.

```sh
lab="$PWD/experiments/design2"
make -C ../routed/verif/replay
(cd ../routed/sw && PYTHONPATH=../verif/replay:.:tests python3 -m pytest -q -p recorder "$lab/combined/reuse_clock.py")
(cd ../routed/test && PYTHONPATH="$lab/combined:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=reuse_clock_pins)
```

For a routed chip put its final netlist in `test/gate_level_netlist.v`
and pass `GATES=yes` to the second `make`. The simulated clock runs at
20,834 ps throughout. That is the closest even number of picoseconds to
the 48 MHz period. The Ethernet peer times its own transitions in
nanoseconds. No machine divider changes the chip clock.

### How far may each Ethernet edge move?

Run these from the experiment checkout with the two-feature chip
staged in `../routed`. Keep Python assertions enabled. The first
command checks the receiver's transition function against Verilog
and proves a bound for the sampled input. The next commands send
three complete frames with a sudden change in edge timing.

```sh
lab="$PWD/experiments/design2"
(cd ../routed && PYTHONPATH=sw python3 "$lab/combined/edge_bounds.py")
make -C ../routed/verif/replay
(cd ../routed/sw && PYTHONPATH=../verif/replay:.:tests python3 -m pytest -q -p recorder "$lab/combined/edge_cases.py")
(cd ../routed/test && PYTHONPATH="$lab/combined:../sw/tests" make WAVES=0 COCOTB_TEST_MODULES=edge_pins)
```

Pass `GATES=yes` to the last command with the final netlist in
`test/gate_level_netlist.v`. The pin test scales all event times to
the clock of the test bench. It checks the received bytes and the
checksum verdict through SPI, including the one expected bad frame.

### How fast can a receive fill memory?

[The bit rate check](arrivals/README.md) finds the fastest sequence of
reads from the tracking receiver, even on an invalid signal. The
[program and controller checks](arrivals/stream/README.md) bound the
resulting queue traffic and waiting time for both streams. They
use the same receive program as the frozen chip.

### Sending full Ethernet frames at 48 MHz

[The sender](paced48/README.md) uses two existing machines and
timing marks every twelve clocks. It works on the frozen and
two-feature chips. The tests include a maximum-size ping through
SPI, a sweep of frame lengths and proofs of the timing of each
half bit and of memory service.

[The shared memory checks](schedule/README.md) time every read and
bound the earliest write at every address that a simultaneous
receive could overwrite.

### Five or more UART transmitters on the existing chip

[The parallel sender](parallel/README.md) runs both five-line
demonstrations with one machine. Up to 15 lines can send different
bytes as long as their baud rate and character boundaries are the same.

### Two Modbus receivers at once

[This program](line_crc/README.md) checks two independent messages and
keeps the bytes of both. It uses three machines and one hardware CRC.

### Twenty bytes each way on one SPI target

[The burst target](spi_exchange/README.md) uses both shift registers
and both queues of one machine. The host arms it for each exchange.
The tests include every length from zero through 160 bits.

### Record the verdicts on four Modbus lines

[The monitor](monitor/README.md) keeps eight checksums on each of
four independent lines. It discards the message bytes.

### Record requests on the two-bit address bus

[The recorder](addresses/README.md) keeps 80 requests with the transmit
queue available and 144 with both queues joined. The test runs both
responders and the 48 MHz Ethernet receiver at the same time.

### Two full frames in flight

[The paired driver](paired/README.md) starts a prepared reply and
arms the receiver at the same time. Each may be 1,514 bytes long
before the Ethernet checksum. The test measures when the receiver
first reuses each word of the reply.
