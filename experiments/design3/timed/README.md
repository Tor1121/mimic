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
specialize only the storage count and upper index. Both variants
must generate the exact original stimulus hash, including SPI read
masks, the changed FCS bit and edge times. The staged chip supplies
the driver software, SDF preparation and VPI readback code.

## Run one corner

From `experiments/design3`, set `CHIP` to the staged tree, `V` to
`c2` or `d2`, and `NL` and `SDF` to the **matching** route netlist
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

## What a pass establishes

* C2 requires 5,724 state outputs and D2 requires 5,726. Both
  require 2,963 latches. Each Q and RESET_B is matched by index and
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
  must have exactly one matching warning at its SDF line. Other
  diagnostics fail the check.

This is a timed digital workload at a 20,834 ps period. Icarus
ignores conditional paths and timing-check blocks. The memory
model uses one corner-specific delay envelope for all output bits.
The preprocessor removes unsupported SRAM timing checks. Timing
closure still requires static setup and hold analysis. The reset
lead time gives the models time to settle. It does not establish a
minimum pulse width or board-level margin.

## Reader controls

```sh
python3 -B timed/check_timed.py "$CHIP" "$V"
```

These controls use the real SPI generator and disposable synthetic
monitor and log fixtures. They exercise rejection paths without
running or certifying a routed circuit. See [attempts](attempts.md).
