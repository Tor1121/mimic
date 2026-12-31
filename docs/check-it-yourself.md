# Check it yourself

*New here? [start-here.md](start-here.md) explains what the chip is, and
the [glossary](glossary.md) defines the terms.*

> **In short.** One command checks the most important claims in a few minutes. The full set takes hours. A check whose tools
> are missing is reported as left out, never as passed.

## Three ways, by how much time you have

| Time | What you need | Do this |
| --- | --- | --- |
| None | A browser that can reach the page | Open the [page that runs the chip's model in your browser](https://tor1121.github.io/mimic/play/), pick an example and press Run. The model runs locally after loading. [The web checks](#web-examples) do not monitor live traffic |
| A minute | Python 3.9 or later and `pytest`. Allow 1–3 minutes after installation | `git clone https://github.com/Tor1121/mimic && cd mimic && python3 check.py quick` ([step by step](#quick-check)) |
| Several hours | An x86-64 Linux machine, 3.2 GB for setup plus build space. Budget about 11 hours for the measured checks plus setup and separate runs | `tools/setup_env.sh`, `source ~/mimic-tools/env.sh`, `make -C verif/replay` and `python3 check.py` ([step by step](#more-checks)) |

Pick one route. The table assumes a fresh clone for the quick command.
If you already have a copy, start at its root (`cd ..` from `sw/`).
If cloning fails, check access to the repository and retry only the clone
from the parent directory. After a successful clone, run the group from
its root. The first two quick groups took 18 and 27 seconds on a fresh four-core run.
The runner budgets 45 and 102 seconds, plus 8 for compatibility.
The sample below shows another run with all three groups available.

`python3 check.py --list` says what each check needs and about how long it
takes. A check whose tools are missing is reported as **left out**, never
as passed, and the script ends with an error if any check fails.

```
$ python3 check.py quick
...
check     result      time  what it shows
demos     pass         18s  Six protocols run against a model of the other end of the wire
docs      pass         24s  Document checks include links, program sizes and protocol family counts
pico      pass          4s  Raspberry Pi's own programs run unmodified, and assemble to the same words as with its assembler

3 passed, 0 failed, 0 left out
```

(`pico` needs Raspberry Pi's assembler and examples, which
`tools/setup_env.sh` fetches; without them it is left out. On a machine
with nothing but Python and pytest the table therefore ends
`2 passed, 0 failed, 1 left out`.)

<details>
<summary>Where the longer time estimates come from</summary>

**The longer estimates are historical.** This page was followed as it stood, by
a session that had not seen the repository before, on an empty Debian 13
machine with four shared CPU cores, and what happened was written down:
the [fresh Linux run](../flow/reports/fresh-machine-2026-12-14.md). There
the checks other than `gates` took about four hours together, and `gates`
almost seven more (6 h 53 min). Software alone accounted for 102
minutes of the first four hours. The times `--list` prints are from that run, and
yours depend on your computer and on which tests run. The report has
no timing for the Linux ping, which that machine could not run. This
page was corrected from that report. The one failure it met, the CAN
test on locally built gates, was a fault of the test bench and not of
the chip, and has been corrected since
([what it was](../flow/reports/can-node-on-gates-2026-12-14.md)). With
the correction all 38 tests pass on gates built on that machine in the
[December 14 rerun](../flow/reports/gates-after-host-fix-2026-12-14.md).
The [current 68 pin tests](verification.md) passed on RTL and on the
[routed build](#routed-circuit).

</details>

## Step by step

Clone once if you have no checkout. Get the full history. A shallow copy can leave out a commit that the
[board tests](../sw/tests/test_witness.py) need to check saved results.

```sh
git clone https://github.com/Tor1121/mimic
cd mimic
```

Run the remaining blocks from the repository root in the same Bash session.
Stop at the first error unless a block explicitly tests for failure.

### Quick check

The [Python package](../sw/pyproject.toml) lists Python 3.9 or later.
Install Git and Python with virtual environment support first (on Debian,
`git python3 python3-venv`). Use Bash to make a private environment for packages.
The shortcut at the top assumes pytest is already installed.

[Quick](../check.py#L75-L88) runs six demos and selected document checks
including picture regeneration, local links and counts. With the assembler
and example paths set, it adds the compatibility subset described below.
It does not run the outside decoders, blind trials or circuit suite.

```bash
python3 -m venv ../mimic-venv
source ../mimic-venv/bin/activate
python3 -m pip install pytest
python3 check.py quick
```

With just Python and pytest, expect the demos and document checks to run
and `pico` to be left out. The next option gets the Pico tools.

### More checks

Use x86-64 Linux. Allow at least 3.2 GB for setup, plus space for
builds. Check that you can reach GitHub and its release downloads. Use Git
with sparse checkout, which lets setup fetch selected directories.

On Debian, install `git curl tar gzip build-essential cmake coreutils findutils python3 python3-venv`.
These supply make, a C++ compiler, `nproc` and `find`.
Add `sigrok-cli` for signal decoders, `micropython` for board scripts
and `tcl` for `tclsh`. For the pinned decoder build also install
`autoconf automake libtool pkg-config libglib2.0-dev libsigrok-dev python3-dev`.
In particular, `autoconf` supplies `autoreconf`. Check it with
`autoreconf --version` before starting the build.

For `emulator` and the web build, use Node 22 and npm with access to the
npm registry. For `linux`, you need `ip`, `ping`, a usable `/dev/net/tun`
and permission to create a TAP device (a virtual network card).
The script tries `sudo -n true` first. It must work without a password prompt.

Run these commands in Bash. For the complete software suite below,
stop after the replay build to avoid running the software group twice.
The last line starts the multi-hour check, including local gates.
If you gave `setup_env.sh` another directory, source `env.sh` from there.

```bash
tools/setup_env.sh
source ~/mimic-tools/env.sh
python3 -m pytest --version
make -C verif/replay
python3 check.py
```

Run the `source` line in each new Bash session. It puts the tool suite
first. Expect a version number. The interpreter can change even in
an active environment (3.12.14 to 3.11.6 and pytest 9.2.0 to 9.0.0
in one run). Check `command -v python3` if it surprises you. If you give `tools/setup_env.sh` a
directory, use an absolute path without spaces and source its `env.sh`.
The `make` line builds the simulation for the replay test.

### Read the result

**LEFT OUT** means the check did no work. If nothing runs or a check
fails, the script exits with code 1. A group can exit with code 0 when
some checks passed and the rest were left out.

A check that passes can still have skipped a part for which a tool is
missing: the 22 programs by other people need the directory that
`tools/setup_env.sh` fetches (`PIO_THIRD_PARTY`), the sigrok comparison
needs `sigrok-cli`, the board scripts need `micropython`, a test of the
build's scripts needs `tclsh`, and the replay test needs the
`make -C verif/replay` line above. pytest prints the
number it skipped. This diagnostic **repeats the whole suite** with
one active environment and shows why tests skipped. It cannot reproduce
the two decoder passes below. Use
`(cd sw && python3 -m pytest -q -rs tests)`. The `software` job fetches the
full history and third-party programs and builds the replay simulator.
It runs the device tests with `MIMIC_DECODERS` set to the
[pinned decoders](protocols.md#repeat-the-device-tests) and uses the
packaged sigrok tools for the rest of the suite. Any skip fails the job,
including a skipped decoder test outside `test_sigrok.py`.
The `replay` job repeats the device checks with the pinned decoders and
Verilog replay and rejects skips there too.

### Complete software suite with both sets of decoders

After setup and `make -C verif/replay`, run this block from the root.
It builds the pinned tools **before either pass**. A failed build stops
the block. The first pass uses packaged tools and excludes the files in
the Bash array `devices`. The second runs just those files. `PATH` chooses
the command, `LD_LIBRARY_PATH` its library and `MIMIC_DECODERS` its scripts.
The parentheses keep these settings inside the block. Like the [automatic job](../.github/workflows/verify.yaml),
it requires both successful exits and zero skips. Expected failures
(`xfail`) are reported separately. Disabling bytecode writes keeps
archived trial directories free of generated files.

```bash
(
  set -eo pipefail
  export PYTHONDONTWRITEBYTECODE=1
  work=$(mktemp -d)
  tools/setup_device_decoders.sh "$work/judge"
  cd sw
  grep -lE 'MIMIC_DECODERS|^from test_device_protocols import .*\bpinned\b' tests/test_*.py > "$work/files"
  mapfile -t devices < "$work/files"
  unset MIMIC_DECODERS
  python3 -m pytest -q -rs --color=no tests "${devices[@]/#/--ignore=}" | tee "$work/results"
  unset SIGROKDECODE_DIR
  export PATH="$work/judge/bin:$PATH"
  export LD_LIBRARY_PATH="$work/judge/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
  export MIMIC_DECODERS="$work/judge/libsigrokdecode/decoders"
  python3 -m pytest -q -rs --color=no "${devices[@]}" | tee -a "$work/results"
  if grep '^SKIPPED ' "$work/results"; then exit 1; fi
)
```

## Each claim, what shows it, and how to run it again

The middle column lists the automatic jobs. The links show main.
Give names in the last column to `check.py`, for example
`python3 check.py pico`. Links lead to additional commands.

| Claim | Automatic job | Here |
| --- | --- | --- |
| Programs written for the Raspberry Pi Pico run as they are: 34 of Raspberry Pi's own and 22 by other people, and the assembler gives the same words as Raspberry Pi's | [`verify`, job software](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml?query=branch%3Amain) | `pico`. [Add the I2C controller and the separate word comparison for the 22](#pico-programs) |
| The model agrees with a separate emulator on the compared steps of the random and example runs | `verify`, job software: `make oracle CASES=10000 SEED=1`, and runs of all the examples | `emulator`, which tries 3,000 random cases by default and not the examples |
| The core and model agree at the register bus on the tested clocks. Architectural registers are compared each cycle under random programs and host traffic, with flip-flops and with the process's latch cell | `verify`, job lockstep: 20 seeds of 5,000 cycles each (a seed starts a repeatable random sequence) | `lockstep` (with flip-flops; `make -C verif/lockstep STORAGE=latch` for the latch cell). Both default to 20 seeds of 4,000 cycles before the extra checks |
| Ten blocks satisfy the stated properties for every sequence of inputs their assumptions allow | `verify`, job formal | `formal`. It also proves deliberately broken copies wrong, so lines with `FATAL` are printed on a successful run too: read the final result |
| The Verilog has nothing Verilator's lint objects to | `verify`, job formal | `lint` |
| The whole chip passes the pin tests through its SPI port | [`test`](https://github.com/Tor1121/mimic/actions/workflows/test.yaml?query=branch%3Amain) | `chip` |
| **64 wire families**, 24 of them also read by sigrok's decoders. Sigrok also reads all **39** [device protocols](protocols.md#device-trials-on-december-18). We chose these devices and the [latest wire trials](protocols.md#wire-trials-on-december-19) here, unlike the held-out rounds. Try the [original wire tables](protocols.md#the-first-35-families-through-december-14). | `verify`, jobs software and replay | `software` and [the pinned decoder run](protocols.md#repeat-the-device-tests) |
| The host composes Ethernet replies. The register-bus test requires all pings. The SPI test allows only the first to be lost. A separate check receives UDP datagrams | `verify`, job linux | `linux` runs five ordinary pings. [Run the other three cases](#network-checks) separately |
| The routed design passed layout rules, layout against circuit, timing at three corners and Tiny Tapeout's precheck. The layout check covers the whole chip. Its automatic stop is disabled globally. The [replacement check](memory-waiver.md) found all 229,417 boxes inside SRAM and none naming Metal4. Only power connectivity, voltage drop and extraction use a temporary outline. | [`gds`](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml?query=branch%3Amain), jobs gds, supply, magic, dev4, pins and precheck | not in one command: it takes hours and Tiny Tapeout's flow. The link in the middle column has every build and its reports |
| The placed and routed chip passes the 68 whole-chip pin tests, cell by cell, and [the structural check](../verif/netlist/check_latches.py) covers the enables of all 3,161 latches | `gds`, jobs gl_test and latches | `gates` (on a netlist your machine synthesises, not the routed one) |
| With the delays of its wires, the submitted chip passes 67 of 68 pin tests at each corner. The other has a 1 ns limit made for simulation without delays ([report](../flow/reports/final-chip-52417529541.md)) | `Final chip evidence`, started by hand | not in one command: it takes six hours and a build's files. [How](final-chip.md) |
| The cut circuits agree for every input and every state under [the comparison rules](verification.md). Changing one gate makes the comparison fail | `gds`, job equiv | [comparison and control](#routed-circuit) on the routed netlist of a build |
| The FPGA wrapper passes the board scripts in simulation | `verify`, job fpga | `fpga` |
| [The six demonstrations](../sw/tests/test_demos.py) print what [demo.md](demo.md) shows, and their pictures are drawn from those runs | `verify`, job software | `demos`, `docs` |
| Selected checks cover links inside the repository, files named, program sizes, counts of tests and of protocol families ([test_docs.py](../sw/tests/test_docs.py), [test_protocol_count.py](../sw/tests/test_protocol_count.py), [test_protocol_totals.py](../sw/tests/test_protocol_totals.py), [test_device_counts.py](../sw/tests/test_device_counts.py), [test_target_counts.py](../sw/tests/test_target_counts.py), [test_batch_counts.py](../sw/tests/test_batch_counts.py) and [test_reserve_counts.py](../sw/tests/test_reserve_counts.py) give the checks. Links to other sites are not followed) | `verify`, job software | `docs` |
| The web build runs the bundled examples outside the browser | `gds`, job play on main only. Failure is allowed | [four commands](#web-examples) |

<details>
<summary>Replay the earlier milestones</summary>

Try the original 35 [protocol families](protocols.md) and the
[seven added on December 15](protocols.md#seven-families-added-on-december-15).
Wire protocols span **42 protocol families** in those tables.
The first two device batches covered **19 distinct device protocols**,
up from **15 device protocols** in the first. The December 17 trials
brought that to **34** device protocols.

</details>

### Pico programs

Setup sets `PIOASM` to the assembler, `PIO_EXAMPLES` to the official
examples and `PIO_THIRD_PARTY` to programs from other projects.
`pico` includes [official examples](../sw/tests/test_official_examples.py),
[more examples](../sw/tests/test_official_examples_more.py), [the extra
programs](../sw/tests/test_third_party.py) when available and [word comparisons](../sw/tests/test_asm_vs_pioasm.py)
for local examples and the official tree. Run the [I2C controller](../sw/tests/test_i2c.py)
separately. Then point the comparison at the 22 extra programs.
For instruction-by-instruction execution of the complete example sets,
also run the two [example comparisons](../.github/workflows/verify.yaml#L71-L77)
after `make oracle` has installed the emulator.

```sh
(cd sw && python3 -m pytest -q tests/test_i2c.py)
(cd sw && PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py)
```

```sh
(cd verif/oracle && python3 differential.py --examples "$PIO_EXAMPLES" --cases 3400)
(cd verif/oracle && python3 differential.py --examples "$PIO_THIRD_PARTY" --cases 3000)
```

### Network checks

With the [network prerequisites](#more-checks), run the four cases in
[the job](../.github/workflows/verify.yaml#L181-L187). Only the first runs
under `python3 check.py linux`. The second allows background IPv6 traffic.

```sh
sudo env "PATH=$PATH" python3 verif/linux/tap_ping.py --count 5
sudo env "PATH=$PATH" python3 verif/linux/tap_ping.py --count 5 --ipv6
sudo env "PATH=$PATH" python3 verif/linux/tap_ping.py --count 4 --spi 8
sudo env "PATH=$PATH" python3 verif/linux/tap_ping.py --count 5 --udp
```

### Routed circuit

The complete build of this source passed on December 29
([`gds` run 52417529541, commit `f891c23`](https://github.com/Tor1121/mimic/actions/runs/52417529541)).
To check your copy, run `git rev-parse HEAD:src`. The source tree used
for this build is `8fa76a1753fe7b1f971c7ec8e3acde125ec1a2e3`.

Get the netlist, the file listing the cells and their connections.
Download `GDS_logs` from the linked December 29 build. Extract the archive
outside the checkout. Find the file matching `final/nl/*.nl.v` within it
and copy it to an unused `/tmp/routed.v`. Check its digest against
[the build log](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851593) with `sha256sum /tmp/routed.v`. If the download fails, this check is blocked.
Local gates come from a different synthesis. The December 14 report cites
49179121327 and `tt_submission/` as history only.

For the 68 routed pin tests, see [the pin job](https://github.com/Tor1121/mimic/actions/runs/52417529541/job/162480851501).
To run them locally, use a clean checkout of the build revision with the
[test dependencies](../test/requirements.txt), simulator and complete
process kit including I/O, standard cell and memory models. Set `PDK_ROOT`
to the parent of `ihp-sg13cmos5l`. From that checkout's root run
`(cd test && cp -n /tmp/routed.v gate_level_netlist.v && make GATES=yes)`
with no existing netlist or simulation cache. See [the gate inputs](../test/Makefile).
The run writes `results.xml` in the `test` directory. From the repository
root, run the following command and confirm 68 passes with zero skips.

```sh
python3 -m cocotb_tools.check_results test/results.xml
```

The comparison below uses the netlist and
the cell library without running pin tests.

Use the [job's library revision](../.github/workflows/gds.yaml#L145-L148)
inside the subshell. The setup default differs. Start with unused temporary
paths. For a repeat, move your previous `/tmp/wrong14` directory and
`/tmp/wrong14.v` file to your own archive first. Leave unfamiliar files alone. Both comparisons must succeed, first
with undefined bits filled with zero, then one. The last comparison
deliberately changes a gate in a copy. Expect exit 1 **and** a mismatch
in the new log. A tool error or an old log cannot establish a catch.

```bash
(
  set -e
  test -s /tmp/routed.v
  PDK_LIB=$(mktemp)
  curl -fsSL --retry 3 -o "$PDK_LIB" https://raw.githubusercontent.com/IHP-GmbH/IHP-Open-PDK/e73adb4045731ddec21634146d536380057f6a26/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/lib/sg13cmos5l_stdcell_typ_1p20V_25C.lib
  test -s "$PDK_LIB"
  echo "34163f3e7de9f854afac57332ba06f1739b78e7ac35660a8a5ddd39c570124ad  $PDK_LIB" | sha256sum -c -
  echo "02f5f9c89f6ba0c453fef33c07c8fdcb6e960e1bb58d4d16a804eb9dc21ff8ef  /tmp/routed.v" | sha256sum -c -
  test ! -e /tmp/wrong14
  test ! -e /tmp/wrong14.v
  verif/equiv/run.sh /tmp/routed.v "$PDK_LIB" "$(mktemp -d)"
  FILL=one verif/equiv/run.sh /tmp/routed.v "$PDK_LIB" "$(mktemp -d)"
  python3 verif/equiv/plant.py /tmp/routed.v /tmp/wrong14.v
  status=0
  verif/equiv/run.sh /tmp/wrong14.v "$PDK_LIB" /tmp/wrong14 || status=$?
  test "$status" -eq 1
  grep -E 'Verification failed|are NOT EQUIVALENT' /tmp/wrong14/cec.log
)
```

### Web examples

Use a fresh temporary directory. Pyodide runs Python in the browser.
The last line tests the examples in Node. [Runner and source checks](../sw/tests/test_web.py) also look for external resource loads in two source files. It does not open the deployed page or click Run. Keep this shell open to reuse `$work`. See the [web instructions](../web/README.md)
to open the page locally.

```sh
work=$(mktemp -d)
(cd "$work" && npm install pyodide@314.0.8)
python3 web/build.py "$work/site" --pyodide "$work/node_modules/pyodide"
node web/check.mjs "$work/site"
```

## What one command cannot show

| Claim | Why not | What there is instead |
| --- | --- | --- |
| Would the tests notice a wrong chip? [Compare the planted faults with the results](../verif/mutation/final/README.md) | Hours on twelve machines | The `mutation` workflow, started by hand (`gh workflow run mutation.yaml -f n=2400` plants every one there is). [The page of the final chip](../verif/mutation/final/README.md) has the runs, every verdict and the proofs. One fault can be tried here, for example a constant in the FIFO changed from 0 to 1: `python3 verif/mutation/mutate.py one mimic_fifo.v:61:53` |
| A real RP2040 agrees with the model where the datasheet is silent | It needs a Pico | `verif/silicon/pio_corner_cases.py` runs on one under MicroPython; what ours printed is in [verification.md](verification.md), layer 3. The 14,414 later cases are in [these folders](../verif/silicon/changed/README.md) |
| The chip's Verilog works on a real FPGA board; a Windows computer found it as a USB device, and got its Ethernet packets and answers to `ping` | It needs the board | The scripts are in `sw/board/`; what the board and the computer printed is kept in `flow/fpga/de10_standard/witness/` and checked against the scripts by `sw/tests/test_witness.py` (part of `software`) |
| Public draws chose the first 16 protocols. Round three took all 23 still eligible | The round is run once, by rules fixed beforehand | [First round](held-out.md), [second](held-out-2.md) and [third](held-out-3.md) give rules and results |
| All 31 real devices of the last blind round work, after a second try | The programs were written once, by rules fixed beforehand | [Round 5](held-out-5.md) has the rules, the choice of recordings and every result |
| All 40 invented protocols work | The same | [invented.md](invented.md) has the sheets, the programs, the opened tests and every result |
| The manufactured chip works | It has not been manufactured | Nothing. Every result here is a simulation, a proof, or the FPGA |

## If a check fails on your machine

That is worth an issue on the repository, with the output and the
versions of your tools. The automatic runs do not all use the same
versions, and yours may differ from each of them:

* The automatic lockstep job installs Icarus Verilog 13.0. The main chip
  test installs the distribution's version. Both use [test/requirements.txt](../test/requirements.txt)
  for pytest 8.4.2 and cocotb 2.0.1. Setup does not install that file.
* Setup and the lockstep job use revision `89d42ee6` of the process
  design kit (the files describing the chip's cells). The routed
  comparison job fetches its library from `e73adb40`.

One failure is known and is not the chip's. With the tools of setup, the
whole-chip test `driven_by_a_pico_s_pio` run by itself passes, and then
the simulator crashes as it closes, so the command ends with an error.
Run with all the others, as `chip` and `gates` run it, or with any test
after it, the same simulator closes normally. The cause has not been
found ([the second run](../flow/reports/gates-after-host-fix-2026-12-14.md)
has the output).
