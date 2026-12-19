# Check it yourself

*New here? [start-here.md](start-here.md) explains what the chip is, and
the [glossary](glossary.md) defines the terms.*

> **In short.** Start with the demos and document checks. The local
> runner groups checks by tool requirements. Decoder tests, the routed
> comparison and web examples have separate instructions below.

## Three ways, by how much time you have

| Time | What you need | Do this |
| --- | --- | --- |
| None | A browser that can reach the page | Open the [page that runs the chip's model in your browser](https://tor1121.github.io/mimic/play/), pick an example and press Run. Nothing is installed and nothing is sent anywhere |
| A minute | Python 3.9 or later and `pytest`. Allow 1–3 minutes after installation | `git clone https://github.com/Tor1121/mimic && cd mimic && python3 check.py quick` ([step by step](#quick-check)) |
| Several hours | An x86-64 Linux machine, 3.2 GB for setup plus build space. Budget about 11 hours for the measured checks plus setup and separate runs | `tools/setup_env.sh`, then `source ~/mimic-tools/env.sh` and `python3 check.py` ([step by step](#more-checks)) |

Pick one route. The table assumes a fresh clone for the quick command.
If you already have a copy, start at its root (`cd ..` from `sw/`).
The first two quick groups took 18 and 27 seconds on a fresh four-core run.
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
The [current 58 pin tests](verification.md) passed on RTL and on the
[routed build](#routed-circuit).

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
Use Bash to make a virtual environment, a private place to install packages.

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
the active tools and shows why tests skipped. Use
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
It uses the packaged tools first and builds the pinned tools in a fresh
directory for the remaining files. Like the [automatic job](../.github/workflows/verify.yaml),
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
| Programs written for the Raspberry Pi Pico run as they are: 34 of Raspberry Pi's own and 22 by other people, and the assembler gives the same words as Raspberry Pi's | [`verify`, job software](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml?query=branch%3Amain) | `pico`. It runs both sets, and compares the words for Raspberry Pi's own; [one more command](#pico-programs) compares them for the 22 |
| The model of the chip behaves as a real RP2040 does: against an emulator written by other people, on random programs and on the official ones | `verify`, job software: `make oracle CASES=10000 SEED=1`, and runs of all the examples | `emulator`, which tries 3,000 random cases by default and not the examples |
| The core and model agree at the register bus on the tested clocks. Architectural registers are compared each cycle under random programs and host traffic, with flip-flops and with the process's latch cell | `verify`, job lockstep: 20 seeds of 5,000 cycles each (a seed starts a repeatable random sequence) | `lockstep` (with flip-flops; `make -C verif/lockstep STORAGE=latch` for the latch cell). Both default to 20 seeds of 4,000 cycles before the extra checks |
| Ten blocks are right for every sequence of inputs their rules allow, not only the simulated ones | `verify`, job formal | `formal`. It also proves deliberately broken copies wrong, so lines with `FATAL` are printed on a successful run too: read the final result |
| The Verilog has nothing Verilator's lint objects to | `verify`, job formal | `lint` |
| The whole chip works through its pins and its SPI port | [`test`](https://github.com/Tor1121/mimic/actions/workflows/test.yaml?query=branch%3Amain) | `chip` |
| **64 wire families**, 24 of them also read by sigrok's decoders. Sigrok also reads all **39** [device protocols](protocols.md#device-trials-on-december-18). We chose these devices and the [latest wire trials](protocols.md#wire-trials-on-december-19) here, unlike the held-out rounds. Try the [original wire tables](protocols.md#the-first-35-families-through-december-14). | `verify`, jobs software and replay | `software` and [the pinned decoder run](protocols.md#repeat-the-device-tests) |
| The host composes Ethernet replies. The register-bus test requires all pings. The SPI test allows only the first to be lost. A separate check receives UDP datagrams | `verify`, job linux | `linux` |
| The chip can be manufactured as designed: layout rules, layout against circuit, timing at every corner, Tiny Tapeout's precheck. The layout check covers the whole chip. Its automatic stop is disabled globally. The [replacement check](memory-waiver.md) found all 115,239 boxes inside SRAM and none naming Metal4. Only power connectivity, voltage drop and extraction use a temporary outline. | [`gds`](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml?query=branch%3Amain), jobs gds, supply and precheck | not in one command: it takes hours and Tiny Tapeout's flow. The link in the middle column has every build and its reports |
| The placed and routed chip passes the 58 whole-chip pin tests, cell by cell, and every latch opens only when it should | `gds`, jobs gl_test and latches | `gates` (on a netlist your machine synthesises, not the routed one) |
| The netlist that is laid out is the circuit of the Verilog, for every input and every state; and the comparison fails when one gate is changed | `gds`, job equiv | [comparison and control](#routed-circuit) on the routed netlist of a build |
| The FPGA version is the same chip and passes the board's own scripts in simulation | `verify`, job fpga | `fpga` |
| The six demonstrations print what [demo.md](demo.md) shows, and their pictures are drawn from those runs | `verify`, job software | `demos`, `docs` |
| The numbers in the documents are the repository's: links inside the repository, files named, program sizes, counts of tests and of protocol families ([test_docs.py](../sw/tests/test_docs.py), [test_protocol_count.py](../sw/tests/test_protocol_count.py), [test_protocol_totals.py](../sw/tests/test_protocol_totals.py), [test_device_counts.py](../sw/tests/test_device_counts.py), [test_target_counts.py](../sw/tests/test_target_counts.py), [test_batch_counts.py](../sw/tests/test_batch_counts.py) and [test_reserve_counts.py](../sw/tests/test_reserve_counts.py) give the checks. Links to other sites are not followed) | `verify`, job software | `docs` |
| The page in the browser runs every example it offers | `gds`, job play on main only. Failure is allowed | [four commands](#web-examples) |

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
`pico` tests how both sets behave. It compares the instruction words
from the two assemblers for local and official files. To compare words
for the other projects too, run this extra check.

```sh
(cd sw && PIO_EXAMPLES="$PIO_THIRD_PARTY" python3 -m pytest -q tests/test_asm_vs_pioasm.py)
```

### Routed circuit

`main`'s build of this source passed on December 17
([`gds` run 50136308829, commit `e8f5b9d`](https://github.com/Tor1121/mimic/actions/runs/50136308829)).
To check your copy, run `git rev-parse HEAD:src`. The source tree used
for this build is `63bf4aca2ea9a696501b229ed4ec8ed08d2f5cdb`.

Get the netlist, the file listing the cells and their connections.
Download `GDS_logs` from the linked December 17 build. Extract the archive
outside the checkout. Find the file matching `final/nl/*.nl.v` within it
and copy it to `/tmp/routed.v`. If the download fails, this check is blocked.
Local gates come from a different synthesis. The December 14 report cites
49179121327 and `tt_submission/` as history only.

Start with unused temporary paths. Both comparisons must succeed, first
with undefined bits filled with zero, then one. The last comparison
deliberately changes a gate in a copy. Expect exit 1 **and** a mismatch
in the new log. A tool error or an old log cannot establish a catch.

```bash
(
  set -e
  test -s /tmp/routed.v
  test -s "$PDK_LIB"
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
The last line tests the examples in Node. See the [web instructions](../web/README.md)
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
| Would the tests notice a wrong chip? [Compare the planted faults with the results](../verif/mutation/unnoticed/results.md) | Hours on twelve machines | The `mutation` workflow, started by hand (`gh workflow run mutation.yaml -f n=2000` plants every one there is); its recorded runs and every survivor read one by one are in [verification.md](verification.md), layer 8. One fault can be tried here, for example a constant in the FIFO changed from 0 to 1: `python3 verif/mutation/mutate.py one mimic_fifo.v:61:53` |
| A real RP2040 agrees with the model where the datasheet is silent | It needs a Pico | `verif/silicon/pio_corner_cases.py` runs on one under MicroPython; what ours printed is in [verification.md](verification.md), layer 3 |
| The chip's Verilog works on a real FPGA board; a Windows computer found it as a USB device, and got its Ethernet packets and answers to `ping` | It needs the board | The scripts are in `sw/board/`; what the board and the computer printed is kept in `flow/fpga/de10_standard/witness/` and checked against the scripts by `sw/tests/test_witness.py` (part of `software`) |
| The held-out protocols came from public draws | The round is run once, by rules fixed beforehand | [First round](held-out.md), [second](held-out-2.md) and [third](held-out-3.md) give rules and results |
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
