# Saved CRC verdicts with routed delays

Send three Ethernet frames and read each payload and its saved CRC
verdict through package SPI. For the two odd-length frames, reuse
the CRC unit before reading the verdict. This tests whether the
stored bit survives a later operation on the same hardware.

| Frame | Bytes | Expected saved verdict | SRAM writes | SRAM read responses |
| --- | ---: | --- | ---: | ---: |
| First | 65 | good | 34 | 35 |
| Second | 64 | good | 34 | 34 |
| Last, with one changed FCS bit | 65 | bad | 34 | 35 |

The runner extracts the original generator, Verilog bench, monitor
and annotation readers with `git archive` from commit
`773f7fb7de14f41ede6586c1e976e08766734a80`. Two temporary copies
specialize only the storage count and upper index. All variants
must generate the exact original stimulus hash, including SPI read
masks, the changed FCS bit and edge times. The staged chip supplies
the driver software, SDF preparation and VPI readback code.

## Run one corner

For new jobs the [runner](../layout/timing.sh) checks the original
route manifest, toolchain, verified power evidence and exact SDF
before starting the simulator. It repeats the comparison after
simulation, including all four dev4 model hashes. Independent
[receipt recomputation](../layout/timed_receipt.py) checks each
model against the fixed kit and requires the same verified route
at both corners. Two matching copies of the wrong library fail.
The older archive format remains readable for historical results.

From `experiments/design3`, set `CHIP` to the staged tree, `V` to
`e1` for the lead circuit, `c2` for the fallback or `d2` for historical
replay. Set `NL` and `SDF` to the **matching** route netlist
and corner delays. Either file can be gzipped. Use `CORNER=fast`
for the minimum triplet values or `CORNER=slow` for the maximum.
Use a new directory for each variant, route and corner.

```sh
python3 -B timed/run.py "$CHIP" "$V" "$NL" "$SDF" "$CORNER" --keep measured
python3 -B timed/run.py "$CHIP" "$V" "$NL" "$SDF" "$CORNER" --audit measured
```

Use Python 3.11 or newer with pytest for the original stimulus
imports, Git with the archived commit present, tar and the installed
PDK under `$PDK_ROOT/ihp-sg13cmos5l`. To simulate, use Icarus with
`-gspecify -ginterconnect`, its matching `vvp` and `iverilog-vpi`
and the C compiler used by the VPI wrapper. The packaged Icarus
14 development build passed a small min/max path test here.

Check the process exit status. The last stdout line after success
is the JSON receipt. Without `--keep` the scratch directory is
temporary. With it, retain at least these four files together.

* `result.json` contains the receipt, including input hashes.
* `run.log` contains complete stdout followed by stderr, combined
  after the simulator exits.
* `paths.txt` holds the cell delays read back from the simulator.
* `vvp.exit` records the exit status.

`--audit` takes those files or the entire original directory. It
regenerates the stimulus, monitor, prepared netlist and SDF in fresh
scratch space, compares retained inputs when present and checks the
raw evidence and receipt. It requires the original chip, installed
models and raw timing inputs. It does not rerun Icarus. Compare both
uncompressed input hashes against the independent route manifest
before crediting any result to a layout.

## Check the route and simulator versions

For new results use the kit selected by LibreLane `3.1.0.dev4`.
The [flow pins](../layout/dev4.py) select PDK commit
`89d42ee6d2fd9b50b86a1aada6fee6673c3e6008` and retain the exact
image, manifest and SRAM LEF digests. The [route reader](binding.py)
independently checks those identifiers in a restored dev4 record.
It requires the staged source and tree from the [frozen design
identities](../identity.json), a successful power check, and the same
STA state, database and constraints in the grid and timing evidence.
A repaired route must also have a dev4 original from the same design.

For a job using the original delay file, set `OUT` to its unpacked
results directory and `MANIFEST` to the route's independent
`final-hashes.json`. Set `SDF` to the raw or gzip-compressed delay
file for the selected corner.

```sh
python3 -B timed/binding.py "$OUT" "$CORNER" --require-dev4 --manifest "$MANIFEST" --sdf "$SDF"
```

For a [regenerated delay file](binding.md) omit `--sdf` to check
the archived `corner.sdf.gz` and both repeated STA states. The
simulator result must agree on the model hashes, frozen stimulus,
state count, inputs and selected corner. The reader does not
recreate a simulation. Use `run.py --audit` for the raw logs and
the [independent inventory](inventory.md) for delay coverage.

* `--timing-only` accepts completed STA evidence before simulation.
  Both `simulator_bound` and `models_checked` are then false.
* Always use `--require-dev4` for current work. Without it, older
  C2 and D2 records that lack a toolchain may be read as historical
  only. E1 always requires dev4. No collection of these digests can
  authenticate an entire archive against coordinated replacement.
* The standard-cell and SRAM Verilog model files are byte-identical
  in the two inspected kits. These four digests check the actual
  simulation inputs. Their equality alone cannot identify the layout
  toolchain. The earlier kit and layouts remain separate.

## What a pass establishes

* E1 requires 5,742 state outputs, C2 requires 5,724 and D2 requires
  5,726. Each requires 2,963 latches. Each Q and RESET_B is matched by index and
  instance against an independent cell scan. Clock gates have
  timing checks, but their internal nodes are outside the Q count.
* The first reset probe at 10,416 ps records any late reset or
  unknown bit. At 110,416 ps, one picosecond before the first clock
  rise, every reset must be asserted and every observed value known.
  From that point unknown pins or stored bits fail the normal run.
* The original 243 commands have 8,920 rising SCK samples. Ordinary
  traffic ends after 99,822 core rises and exactly 104 checked SRAM
  responses, including prefetches. Only then may two 100 ps unknown
  pulses trigger the pin and state detectors at the specified times.
  Both must recover.
* The reader checks cell delay readback, every routed-wire log
  assignment, the 16 SRAM output bits and the disabled SRAM test
  clock. Every unsupported conditional path and timing-check block
  must have exactly one matching warning at its SDF line. The
  original reader rejects other warnings, errors and fatal messages.
  Icarus also emits two-line `sorry` notices when bits of a vector
  need different delays. A [separate audit](word_probe/README.md)
  counts them from the original error stream and checks the exact
  text against the combined log.

This is a timed digital workload at a 20,834 ps period. Icarus
ignores conditional paths and timing-check blocks. The memory
model uses one delay for all output bits. For known words the old
least significant bit can select rise or fall for a whole read, even
when that bit stays unchanged. Individual bit times can lie on either
side of the corresponding SDF delay.
The preprocessor removes unsupported SRAM timing checks. Timing
closure still requires static setup and hold analysis. The reset
lead time gives the models time to settle. It does not establish a
minimum pulse width or board-level margin.

## Reader controls

```sh
python3 -B timed/check_timed.py "$CHIP" "$V"
python3 -B timed/check_binding.py
D3_DEV4_PDK="$PDK_ROOT" python3 -B timed/check_dev4_binding.py
```

These controls use the real SPI generator and disposable synthetic
monitor and log fixtures. They exercise rejection paths without
running or certifying a routed circuit. The new binding tests include
an installed-model and LEF check when `D3_DEV4_PDK` names the dev4
kit root. See [attempts](attempts.md).

## E1 archive verification log

22 December 2026, 22:21 UTC. Ranked before implementation.

1. Fix the independent archive reader's C2/D2 restriction and bind E1
   to the frozen staged tree, source, full dev4 profile and original
   timing state. Preserve legacy records as historical only. Cost is
   parsing the existing verified receipt and local design identity.
2. Check the four simulation model digests and state inventory for
   dev4 against the pinned files. Check agreement on any repeated
   run and its original layout. No change to the saved workload.
3. Exercise both original and regenerated delay archives, altered
   evidence and both real D2 static timing records. Use synthetic E1
   records until an actual dev4 timing job exists. Cost is local file
   reads, with no compilation, layout or simulator run.

22:19–22:21 UTC. The earlier independent reader rejected every E1
record at a two-variant allow-list. It did not check the model file
digests. The dev4 and earlier installed Verilog models and all three
standard-cell Liberty files compared byte for byte equal. Verified
the staged E1 preparer and VPI sources against the runner's existing
hashes. The attached dev4 identity still needs a real routed job
before making an E1 timing claim.

22:22–22:23 UTC. The first run passed all four unchanged archive
control groups and [five new groups](check_dev4_binding.py), including
the actual selected dev4 SRAM LEF and all four simulation models.
The synthetic cases covered direct and repeated jobs for slow and
fast corners on E1 and C2. The changed-record checks rejected 26
single changes and a joint substitution of both source fields.
Omission of the profile also failed for E1 and in strict mode.
No test code in the earlier archive suite changed. No simulator
or layout ran for these checks.

The two [D2 50% timing reconstructions](binding.md#plan-and-attempts)
again passed the independent manifest check with `--timing-only`.
Both now report `historical=true` and `models_checked=false`.
Their input hashes agree with the original reconstruction notes.
The complete run used 6.81 CPU seconds here.
