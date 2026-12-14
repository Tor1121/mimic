# Check it yourself

**Start with an example.** Open [Play](https://tor1121.github.io/mimic/play/),
choose one and press Run. Your browser needs access to the site to load it.

For a first check in a terminal, try `quick`. For the hardware checks,
allow several hours. Read the [fresh Linux run](../flow/reports/fresh-machine-2026-12-14.md)
for measurements on four shared CPU cores under Debian 13 on x86-64.
Times depend on your computer and which tests run.

## Start here for either terminal option

Get the full history. A shallow copy can leave out a commit that the
[board tests](../sw/tests/test_witness.py) need to check saved results.

```sh
git clone https://github.com/Tor1121/mimic
cd mimic
```

Run the remaining commands from this directory.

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
Add `sigrok-cli` for signal decoders and `micropython` for board scripts.

For `emulator` and the web build, use Node 22 and npm with access to the
npm registry. For `linux`, you need `ip`, `ping`, a usable `/dev/net/tun`
and permission to create a TAP device (a virtual network card).
The script tries `sudo -n true` first. It must work without a password prompt.

Run these commands in Bash.

```bash
tools/setup_env.sh
source ~/mimic-tools/env.sh
python3 -m pytest --version
make -C verif/replay
python3 check.py
```

Run the `source` line in each new Bash session. It puts the tool suite
first, so check which pytest you get. If you give `tools/setup_env.sh` a
directory, use an absolute path without spaces and source its `env.sh`.
The `make` line builds the simulation for the replay test.

### Read the result

Use `python3 check.py --list` for commands, time estimates and missing
requirements. The report has no timing for the Linux ping.

**LEFT OUT** means the check did no work. If nothing runs or a check
fails, the script exits with code 1. A group can exit with code 0 when
some checks passed and the rest were left out.

Even a pass can hide skipped tests. To see the reasons for skips in
`software`, run `(cd sw && python3 -m pytest -q -rs tests)`.
The automatic software job checks for skipped decoder tests in
`test_sigrok.py`. Other files also use decoders.

## Each claim and how to check it

Give `check.py` a short name from the last column, for example `python3 check.py pico`.
The middle column names the automatic job. Its inputs can differ from yours.

| Claim | Automatic job | Here |
| --- | --- | --- |
| Pico programs run on the model | [`verify`, job software](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml?query=branch%3Amain) | `pico` and the [extra word comparison](#pico-programs) |
| The model agrees with an RP2040 emulator on the cases tried | `verify`, job software runs `make oracle CASES=10000 SEED=1` and separate example runs | `emulator` runs 3,000 random cases by default |
| The Verilog and the model agree clock by clock | `verify`, job lockstep uses 20 seeds of 5,000 cycles each | `lockstep` uses flip-flops. For latches run `make -C verif/lockstep STORAGE=latch`. Both default to 20 seeds of 4,000 cycles before extra checks. A seed starts a repeatable random sequence |
| Proofs check ten blocks under their stated assumptions | `verify`, job formal | `formal`. Tests of deliberately broken copies can print `FATAL` even on a successful run. Check the final result |
| The Verilog passes the configured warning checks | `verify`, job formal | `lint` |
| Whole-chip tests exercise the pins and SPI port | [`test`](https://github.com/Tor1121/mimic/actions/workflows/test.yaml?query=branch%3Amain) | `chip` |
| Tests check 35 [protocol families](protocols.md) against the protocols themselves | `verify`, job software | `software` |
| The Linux kernel pings the model over Ethernet | `verify`, job linux | `linux` |
| The layout goes through rule, circuit and timing checks. See [STATUS.md](../STATUS.md) for the memory exception | [`gds`](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml?query=branch%3Amain), jobs gds and precheck | See the build results on GitHub |
| The placed and routed chip passes the whole-chip tests, cell by cell, and every latch opens only when it should | `gds`, jobs gl_test and latches | `gates` (on a netlist your machine synthesises, not the routed one) |
| The routed circuit matches the Verilog. The comparison catches a gate changed by the test | `gds`, job equiv | [Compare both circuits](#routed-circuit) |
| Board scripts exercise the FPGA design in simulation | `verify`, job fpga | `fpga` |
| The demonstrations reproduce the text and pictures in [demo.md](demo.md) | `verify`, job software | `demos`, `docs` |
| Document checks cover internal links, files, program sizes and counts of tests and of protocol families | `verify`, job software | `docs` includes [document tests](../sw/tests/test_docs.py) and the [protocol count](../sw/tests/test_protocol_count.py) |
| The web examples run under the page's Python | `gds`, job play | [Build and test the page](#web-examples) |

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

Get the netlist (a file listing cells and connections) from the
[`gds` build for your commit](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml).
Download the `GDS_logs` artifact (the files saved by the build). The
automatic job uses `final/nl/*.nl.v` in that archive. The
[reported run](https://github.com/Tor1121/mimic/actions/runs/49179121327)
used the chip Verilog in `tt_submission/`. Save the routed file as
`/tmp/routed.v`. The local `gates` command makes a different file.

First compare it with the Verilog using the cell library from setup.
Then change one gate in a copy and compare again.

```sh
verif/equiv/run.sh /tmp/routed.v "$PDK_LIB"
python3 verif/equiv/plant.py /tmp/routed.v /tmp/wrong14.v
verif/equiv/run.sh /tmp/wrong14.v "$PDK_LIB" /tmp/wrong14
```

Expect the last command to exit with code 1. Look for a differing output.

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
| The tests would notice a wrong chip: all 1,343 small faults a tool could make in the Verilog of December 8 were planted, and every one that changes what the chip does is caught. (The run was made again on December 13 on the chip as it is now, 1,817 faults; [verification.md](verification.md), layer 8, has what it found) | Hours on twelve machines | The `mutation` workflow, started by hand (`gh workflow run mutation.yaml -f n=2000` plants every one there is); its recorded runs and every survivor read one by one are in [verification.md](verification.md), layer 8. One fault can be tried here, for example a constant in the FIFO changed from 0 to 1: `python3 verif/mutation/mutate.py one mimic_fifo.v:61:53` |
| A real RP2040 agrees with the model where the datasheet is silent | It needs a Pico | `verif/silicon/pio_corner_cases.py` runs on one under MicroPython; what ours printed is in [verification.md](verification.md), layer 3 |
| The chip's Verilog works on a real FPGA board; a Windows computer found it as a USB device, and got its Ethernet packets and answers to `ping` | It needs the board | The scripts are in `sw/board/`; what the board and the computer printed is kept in `flow/fpga/de10_standard/witness/` and checked against the scripts by `sw/tests/test_witness.py` (part of `software`) |
| The chip speaks protocols nobody here chose | The round is run once, by rules fixed beforehand | [held-out.md](held-out.md): the rules, the draw and every result |
| The manufactured chip works | It has not been manufactured | Nothing. Every result here is a simulation, a proof, or the FPGA |

## If a check fails on your machine

Open an issue with the output and tool versions. Versions vary by job.

* The automatic lockstep job installs Icarus Verilog 13.0. The main chip
  test installs the distribution's version. Both use [test/requirements.txt](../test/requirements.txt)
  for pytest 8.4.2 and cocotb 2.0.1. Setup does not install that file.
* Setup and the lockstep job use revision `89d42ee6` of the process
  design kit (the files describing the chip's cells). The routed
  comparison job fetches its library from `e73adb40`.
