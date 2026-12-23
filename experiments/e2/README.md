# E2 reproduction

See the [dated notebook](../../docs/e2.md) for the scope of each result.
Use a complete checkout. Keep work directories outside the checkout.
The two base patches preserve their original bytes, including blank diff
context lines. The optional software layers preserve the first command
image, its two-clock reply correction, the board readback routine
and an image that tracks the sender clock.
The older design3 variant called e2 is unrelated.

## Replay one job first

From the repository root, use Git, Python 3 and Icarus. The command
creates two detached worktrees in a new directory and compiles three
simulations. Use a fresh path for another run. Omit `--latch` for
the flip-flop version.

```sh
python3 -B experiments/e2/demo.py /tmp/e2-job --latch
```

The two compressed jobs are [here](evidence/silent). The single-unit
control addresses the available OK input. The dual program changes
that one instruction and the route register. The simulator checks
identical incoming USB and Ethernet pins on both halves of every job
clock. All buses remain idle for the same 8,788 clocks. The extra 24
clocks in the simulator's idle count let inputs settle after setup.

E1 and disabled E2 should report 544 Ethernet shifts, no ACK and
no serial data. Enabled E2 should show 99 edges with both units
shifting and send 64 bytes. Inspect `enabled/shifts.txt` for the
per-edge operands and both running remainders. The reader recomputes
both final residues and checks every serial sample against the USB
bytes. Each trace includes the bus setup and readback. The job is
simulated at the core ports, with separate cold-start tests through
the actual SPI pads in the full suite.

## Digital

Supply the same HDL tools, Python test dependencies, assemblers, board
interpreter and offline decoders as the frozen tests. Set PDK_ROOT to
the dev4 kit, DECODERS to the pinned decoder install prefix, and
PIOASM, PIO_EXAMPLES and PIO_THIRD_PARTY to the original tool and
example sets. Use a new output directory for each command below.

```sh
set -eu
lab=$PWD/experiments/e2
work=$(mktemp -d)
bash "$lab/checks.sh" "$work/tests"
bash "$lab/area.sh" "$work/tests" "$work/mapped"
```

For only the circuit and proof, run the following from the repository root.

```sh
python3 -B experiments/e2/stage.py "$work/dual"
python3 -B experiments/e2/prove.py
python3 -B experiments/e2/partition.py
```

The proof reads git objects from staging. The activation witness excludes
a permanently disabled circuit. The second proof checks owner steering
against two copies of the original CRC. Its negative controls require a
counterexample on each of two changes to the harness inputs.
The random off-domain bench imports the
E1 model and drives E2 sources, including the two new addresses. Run the
unrestricted suite with the E2 model since its random writes can turn the
new hardware on. The full software regression drives the same E2 executable
with E1 expectations and then with the E2 host library and model. The
comparison checks the ordered test IDs, chip and clock counts, recorder
verdicts and simulator digest. It accounts for the 60 extra E2 cases
separately. Some tests never create a replayable chip, so use the
recorder totals for RTL coverage.

The original E1 core list is `order lockstep edges two outputs measured`.
It has 58 cases for each storage type. The separate `issue` test targets
immediate issue on D2. Keep its XML apart from the E1 count. The reader
requires D2 to pass and both E1 and E2 to reach the same failing opcode
coverage assertion on 1,536 queued requests. An earlier assertion, a
skipped test or an unexpected pass fails the comparison.

For an additional comparison, run the entire E1 software directory
with its ordinary decoder environment on the E2 simulator. After
the pinned common and device runs, check the union by test ID. This
counts repeated cases once. Use the same board interpreter environment
as for the pin tests.

```sh
root=$work/tests
(
    cd "$root/e1/sw"
    PYTHONPATH=../verif/replay:.:tests REPLAY_LOG="$root/programs.tsv" \
        REPLAY_SIM="$root/base/verif/replay/obj_dir/Vreplay_top" \
        python3 -B -m pytest -q -ra -p recorder tests >"$root/programs.log"
)
python3 -B "$lab/stock_programs.py" "$root" "$root/pinned/device" --confirm
```

Four further comparisons use workloads that E1 archived separately.
The page tests capture unchanged bus transactions on E1 and replay each
on E2 with three page policies. The other three extract pinned sets of
additional test files into private copies of E2. They check program fit,
48 MHz reply deadlines, and two 40 MHz waveforms after host disconnect.
The last comparison checks the change-only CSV byte for byte. It then
verifies the hash of the expanded 13-byte record for every clock.
The unmodified E1 receipts supply the reference values for all four.
After `legacy.py quiet`, `quiet.sh` reruns both pin examples on E1 and
executes the archived SPI monitor on E2, including its four damaged
output controls. For a fresh output, use the same `work` as the other
programs and run the full digital script once.

The simultaneous check replays one complete binary trace twice. The
second bench reads the RTL enables, owners and shift signals on every
rising edge. Clocks include setup and readout. Columns in forward.txt
count model register changes, not strobes. Even a shift can leave a
remainder unchanged. The independent RTL strobe count is in coincident.txt.

The other job starts at the SPI pins. After loading both programs, the
host leaves chip select, clock and data fixed for 2,568 clocks. A peer
sends three frames on channel B while the transmitter drives channel A.
The receiver must report good, bad, good on B, even in the two controls.
Only E2 with mask 1 should send three valid trailers. The bench checks
the transmitted data before testing the trailer so an idle output cannot
count as the expected single-unit failure.

Use a fresh pair of staged trees to run just this experiment. Both
commands use the independent decoder with the held-out FlexRay driver.
The second command reads the archived wire samples and receiver data.
Only the live comparison checks simulator inputs, durations and test XML.

```sh
folder=$(mktemp -d)
python3 -B experiments/design3/stage.py --variant e1 "$folder/e1"
python3 -B "$lab/stage.py" "$folder/base"
bash "$lab/channels.sh" "$folder"
PYTHONPATH="$folder/base/sw:$folder/base/sw/tests" \
    python3 -B "$lab/channel_review.py" "$lab/evidence" --samples
```

To replay just the four saved command traces, use a fresh dual tree.
Both simulations compare every shift record byte for byte. The Python
checker reads the two register states around each rising edge. It uses
reflected polynomials and compares each data bit and its precise clock.
The figure uses only the captured inputs, pad outputs and RTL strobe logs.

Two direct compiled-RTL sweeps use the same four traces. In job_offsets.py
only the incoming USB packet and its expected ACK slide. The whole UART
waveform, Ethernet traffic, bus reads, writes and time limit stay fixed.
In every_bit.py a new logical error is applied before regenerating the
wire coding. An independent calculation uses the final Manchester
transition and reflected Ethernet remainder to predict two debug values.
Every output and read is checked. The skew test separately resamples the
USB sender on a rational time grid and counts valid commands lost at
each tested rate and phase.

The saved waveforms use the original firmware. For the guarded reply
`guarded.py` changes just one instruction and the two USB output
timelines. It repeats both sweeps and compares coverage and the times
of all planted failures. `turnaround.py` compares two full clock sweeps.
The first enabled J is not the start of the ACK. The timestamps run from
the peer's final SE0 to J transition to the first driven K.

```sh
root=$lab/evidence/traces
for form in flop latch; do
    bash "$lab/replay_capture.sh" "$work/dual" "$root" "$work/replay-$form" "$form"
done
PYTHONPATH="$lab/../design3/overlap:$PWD:$work/dual/sw:$work/dual/sw/tests" \
    python3 -B "$lab/capture.py" "$root"
python3 -B "$lab/scope.py" "$root" "$work/scope.svg"
cmp "$work/scope.svg" "$lab/evidence/scope.svg"
```

Each decompressed job.bin has the 16-byte little-endian records used by
the existing recorder. Each line of shifts.txt holds the zero-based clock
from the start of that file, two strobes, two bits, the two active
remainders before the edge, both stored remainders after the edge and
both OK bits. Pairs always put Ethernet first. Only a set strobe makes its
lane's data bit meaningful. The diagram subtracts the 516 setup clocks.

The later held-out deliveries are on the fetched main revision, outside
the frozen test suite. Use the test interpreter, registered wire decoder,
and checked infrared jar from the round-four reproduction notes.
Give the wire run its own DECODERS path. CAPTURE points to the local
capture4 executable. IRP_JAR points to the pinned jar.

```sh
python3 -B "$lab/later.py" "$work/tests" "$work/wire" wire --capture "$CAPTURE"
python3 -B "$lab/later.py" "$work/tests" "$work/wire-e1" wire --capture "$CAPTURE" --circuit e1
python3 -B "$lab/later.py" "$work/tests" "$work/infrared" infrared
python3 -B "$lab/later.py" "$work/tests" "$work/infrared-e1" infrared --circuit e1
for group in wire infrared; do
    python3 -B "$lab/paired_later.py" "$work/tests" "$group" "$work/$group-e1" "$work/$group"
done
```

These compare the recorder logs to the archived rows byte for byte,
including the original test order where relevant. Test exit codes,
failed node IDs and sample digests are checked separately. An identical
failed judge is recorded as a failure. The continuous receiver replay
and the original split-fixture order have different expected results.
The last comparison requires distinct compiled simulators. It checks
the delivered test files, the captured data and the assertion text
from both runs, including lines which describe the expected values.

## Running the one-shot job

Stage the example outside the branch. `--tracking` applies all four
software layers in order. Generate the five programs for the board
interpreter from the same source used in the RTL tests.

```sh
python3 -B "$lab/stage.py" --tracking "$work/board"
(cd "$work/board/sw" && python3 -B -m mimic.asm examples/e2_command.pio -f py) >"$work/image.py"
```

Use the staged host library and generated image with a fresh E2.
Reserve the scratch store. With the 48 MHz clock
running, present idle J on pins 2/3 (D− low and D+ high) and low on
pin 6. Leave output 8 unloaded or connected to a digital serial
receiver. Use the appropriate physical interfaces for both links.
Supply the board's mode-0 SPI exchange routine as `xfer`.

```python
import image
from mimic.drivers import e2_command
from mimic.host import Host
from mimic.spi import SpiBus

host = Host(SpiBus(xfer))
e2_command.arm(host, image)
```

Wait at least 24 chip clocks. Send one 68-byte Ethernet frame including
FCS on pin 6 and a full-speed OUT to address 44 endpoint 1 followed
by a 64-byte DATA0 on pins 2/3. Leave SPI idle for the whole exchange.
See `check_tracking.py` and `check_track_offsets.py` for tested sizes
and relative start clocks. The fifth program occupies scratch page 6
(words 192–223). SM3 loads it automatically after checking the token.
After both checks pass, output 8 transmits the USB bytes at 6 Mbaud,
8N1. A gap after every four bytes is expected. Only after the transfer,
`e2_command.accepted_frame(host)` reads back an accepted Ethernet
frame once. The USB ACK alone does not signal serial release. The design
uses a single packet, no authentication and no retry. Reset before
another job. It does not implement enumeration or a full USB stack.

The [tracking sweep](evidence/tracking-clocks.json) covers 15 constant
sender rates through ±2,500 ppm at 16 starting phases. A separate
test moves individual symbol boundaries by ±3/16 chip clock. Both
use ideal digital samples. Neither simulates metastability or the PHY.
For the earlier firmware, use closely matched clocks. See its
[measured window](evidence/turnaround.json). The archived `--command`
image starts some replies too early. `--reply` corrects that timing
and retains the simulator's store interface. `--board` has the same
four programs and reads through the plain host bus. The board
interpreter test uses a recorded SPI peer. No board hardware is needed.

## Local layout only

Use the pinned support checkout and the unmodified dev4 kit specified
in [the layout notes](../design3/layout/README.md). The build stages
the edge guide patch, uses the [dev4 database accessor](guide_api.patch)
and calls the existing adapter on the build copy. The accessor patch
changes one call in the guide script. The source check compares the
complete staged trees and the script bytes before accepting it.
For the first 50% run only, [the recovery record](evidence/n50-recovery.json)
binds the failed step to its restart. To independently count guide boxes
inside a dev4 worker with the chip directory mounted, copy
`audit_guides.py` there and run the following from that directory.

```sh
openroad -exit -no_splash -threads 1 -python audit_guides.py runs/wokwi guides.json
```

The density parameter changes only the initial placement target. New
builds use `CTS_APPLY_NDR="none"` with the default 50 overflow iterations.
The only alternate mode, `half5` as the fourth argument, is for a timing
regression. It keeps the default `"half"` rule and changes just
`GRT_OVERFLOW_ITERS` to 5. Compare overflow only with the same settings.

```sh
bash "$lab/build.sh" "$work/pilot" "$support" 50
PREPARE_ONLY=1 bash "$lab/build.sh" "$work/d51" "$support" 51
PREPARE_ONLY=1 bash "$lab/build.sh" "$work/d52" "$support" 52
```

Before interpreting timing, compare the clock rule, the actual
iteration limit and the other 427 resolved fields against the pilot.
The comparison normalizes only the design and PDK path prefixes and
accounts separately for target density. The recorded skew values are
signed worst-path skew per corner. The latency report gives a separate
network spread by clock edge.

For the independent final grid and prechecks, use a local Python
environment with the support tools' dependencies. A single offline
worker can keep the pinned image open if the local storage driver
copies its full contents at every launch. The kit is read-only.
Use the same absolute paths in the worker and shell. Check free
space and memory between trials.

```sh
source "$lab/../design3/layout/toolchain.sh"
worker=$(docker run -d --rm --network none -v "$PDK_ROOT:$PDK_ROOT:ro" \
    -v "$work/pilot/chip:$work/pilot/chip" -v "$work/d51/chip:$work/d51/chip" \
    -v "$work/d52/chip:$work/d52/chip" "$image_id" sleep infinity)
bash "$lab/post.sh" "$work/pilot" "$worker"
for trial in d51 d52; do
    bash "$lab/run_prepared.sh" "$work/$trial" "$worker"
    bash "$lab/post.sh" "$work/$trial" "$worker"
done
docker stop "$worker"
python3 -B "$lab/qualify.py" "$work/pilot" "$work/d51" "$work/d52"
```

The dev4 geometry policy retains every raw obstruction marker. It
requires the mandatory per-box supply and metal tests, a second
independent reader and matching counts. The E2 latch census checks
the original 2,963 and the 198 named copies against synthesis.
The independent extraction reader also needs the two-crc commit pinned
in identity.json available locally. It checks that the timed DEF and
extraction DEF match, including the original inputs. The GDS comparison
also runs the original stream reader. If the HDL environment lacks the
KLayout Python bindings, set E2_GEOMETRY_PYTHON to the absolute path of
the precheck environment's Python. All three runs must clear both timing
floors at every corner.

The footprint reader independently checks the occupied standard-cell
sites, including spacers, against both LEFs and the DEF rows. It also
checks the SRAM bounds and all 3,161 latch identities. To draw a
particular result, run the following after its physical review.

```sh
python3 -B "$lab/placement.py" "$work/pilot" "$work/placement.svg"
```

The figure shows physical cell extents and the SRAM supply stripes.
The two colors highlight only the named configuration latches. The
rest of each CRC is part of the synthesized logic. The dashed window
uses the location of the two banks in that particular layout.

If a completed placement needs more hold, keep its directory and use a
separate new work directory mounted on the same worker. Prepare that
directory using build.sh with PREPARE_ONLY=1 and the same density. Run
`python3 -B "$lab/hold_pass.py" "$base" "$held"` before run_prepared.sh
and post.sh on the new directory. The default data and reset selection
thresholds are 355 and 400 ps. The check reads the six endpoint reports,
checks each original view and preserves the original placement. It
compares every original placement and connection after the new route.
This is an optional attempt. Only measured, independently checked
outputs may enter qualify.py.

To retain a reviewed layout, package the four prechecked files, the
timed database and parasitics, the final views and the supporting reports.
Keep the output ZIP in the local workspace. The second command checks
every member against its manifest and verifies the ZIP's external digest.

```sh
python3 -B "$lab/bundle.py" "$work/pilot.zip" --work "$work/pilot" > "$work/pilot.json"
hash=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["zip_sha256"])' "$work/pilot.json")
python3 -B "$lab/bundle.py" "$work/pilot.zip" --sha256 "$hash"
```
Packaging a single route does not qualify a three-density set. The ZIP
is a local build record. It does not initiate submission or external checks.

For supplemental checks on the reviewed nets, stage the tracking tree
once and use the same PDK_ROOT and HDL tool paths as in the digital run.
The logic suite compares both fills and requires a changed gate to fail.
The gate suite verifies 64 original cases. The commands suite checks two
simultaneous words, a busy reset and four cold-loaded command jobs.
The reply suite measures the first K at the output with the board driver.
The tracking suite exercises the rate extremes and reset during a swap.
Each suite checks the routed netlist digest and rereads its own outputs.

```sh
for suite in logic gate commands reply tracking; do
    bash "$lab/routed.sh" "$work/pilot" "$suite"
done
```

During a long step, for example 41, save the input state and every
referenced view, with the prior output and resolved configuration.

```sh
python3 -B experiments/e2/checkpoint.py "$work/pilot" 41 "$work/at41"
```

The archive is relative to the trial directory. Restore to the identical
absolute location with the same staged chip, kit and image. Check the
manifest before resuming. A checkpoint is never a completed build.

To preserve the provisional route inside step 47, wait for its nested
`01-openroad-detailedrouting/state_out.json`. Before the temporary
directory is removed, stream the files from inside the existing local
worker and verify the compressed archive outside it.

```sh
set -eo pipefail
trial=$(realpath "$work/pilot")
docker exec -i -w "$trial/chip" "$worker" python3 -B - --capture \
    <"$lab/probe_archive.py" | zstd -T1 -4 -q -o "$trial-probe.tar.zst"
python3 -B "$lab/probe_archive.py" --verify "$trial" "$trial-probe.tar.zst"
```

The probe captures the routed database before repair and fill, including
any routing reports and guide coverage files. The route, timing and
violation counts at this step are provisional.
The independent precheck and physical reviews are still required.
No command here starts a hosted run.
