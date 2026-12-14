# Check it yourself

*New here? [start-here.md](start-here.md) explains what the chip is, and
the [glossary](glossary.md) defines the terms.*

> **In short.** Nothing on these pages has to be taken on trust. Each
> claim below has a command that checks it on your own machine and an
> automatic run that checks it on every change to the repository. One
> script runs all of the commands and prints a line a claim.

## Three ways, by how much time you have

| Time | What you need | Do this |
| --- | --- | --- |
| None | A browser | Open the [page that runs the chip's model in your browser](https://tor1121.github.io/mimic/play/), pick an example and press Run. Nothing is installed and nothing is sent anywhere |
| A minute | Python 3 and `pytest` | `git clone https://github.com/Tor1121/mimic && cd mimic && python3 check.py quick` |
| An afternoon | A Linux machine and 2.5 GB | `tools/setup_env.sh`, then `source ~/mimic-tools/env.sh` and `python3 check.py` |

`python3 check.py --list` says what each check needs and about how long it
takes. A check whose tools are missing is reported as **left out**, never
as passed, and the script ends with an error if any check fails.

```
$ python3 check.py quick
...
check     result      time  what it shows
demos     pass         19s  Six protocols run against a model of the other end of the wire
docs      pass         22s  The counts, links, file names and program sizes the documents quote are the repository's
pico      pass          3s  Raspberry Pi's own programs run unmodified, and assemble to the same words as with its assembler

3 passed, 0 failed, 0 left out
```

(`pico` needs Raspberry Pi's assembler and examples, which
`tools/setup_env.sh` fetches; without them it is left out. On a machine
with nothing but Python and pytest the table therefore ends
`2 passed, 0 failed, 1 left out`.)

A check that passes can still have skipped a part for which a tool is
missing: the 22 programs by other people need the directory that
`tools/setup_env.sh` fetches (`PIO_THIRD_PARTY`), the sigrok comparison
needs `sigrok-cli`, and the board scripts need `micropython`. pytest
prints the number it skipped. The automatic runs install all three, and
fail if the sigrok tests are skipped.

## Each claim, what shows it, and how to run it again

"On every change" names the job of the automatic runs that checks the
claim whenever anything is pushed; the links show its latest result on
the main branch. "Here" is the name to give `check.py`.

| Claim | On every change | Here |
| --- | --- | --- |
| Programs written for the Raspberry Pi Pico run as they are: 34 of Raspberry Pi's own and 22 by other people, and the assembler gives the same words as Raspberry Pi's | [`verify`, job software](https://github.com/Tor1121/mimic/actions/workflows/verify.yaml?query=branch%3Amain) | `pico` |
| The model of the chip behaves as a real RP2040 does: against an emulator written by other people, on random programs and on the official ones | `verify`, job software (10,000 random programs and all the examples) | `emulator` |
| The Verilog is the model: every register compared on every clock under random programs and host traffic, with flip-flops and with the process's latch cell | `verify`, job lockstep | `lockstep` (with flip-flops; `make -C verif/lockstep STORAGE=latch` for the latch cell) |
| Ten blocks are right for every sequence of inputs their rules allow, not only the simulated ones | `verify`, job formal | `formal` |
| The Verilog has nothing Verilator's lint objects to | `verify`, job formal | `lint` |
| The whole chip works through its pins and its SPI port | [`test`](https://github.com/Tor1121/mimic/actions/workflows/test.yaml?query=branch%3Amain) | `chip` |
| Every protocol on [protocols.md](protocols.md) speaks its protocol: 35 families against decoders and device models written from the specifications, 24 of them also read by sigrok's decoders, which nobody here wrote | `verify`, job software (the sigrok tests may not be skipped there) | `software` |
| The Linux kernel pings the model of the chip over Ethernet | `verify`, job linux | `linux` |
| The chip can be manufactured as designed: layout rules, layout against circuit, timing at every corner, Tiny Tapeout's precheck. (One of the flow's two layout-rule checks, Magic's, is switched off for the memory block; [STATUS.md](../STATUS.md) says why and what stands in for it) | [`gds`](https://github.com/Tor1121/mimic/actions/workflows/gds.yaml?query=branch%3Amain), jobs gds and precheck | not in one command: it takes hours and Tiny Tapeout's flow. Fork the repository and push, and the same jobs run for you |
| The placed and routed chip passes the whole-chip tests, cell by cell, and every latch opens only when it should | `gds`, jobs gl_test and latches | `gates` (on a netlist your machine synthesises, not the routed one) |
| The netlist that is laid out is the circuit of the Verilog, for every input and every state; and the comparison fails when one gate is changed | `gds`, job equiv | `verif/equiv/run.sh NETLIST LIBERTY` with the routed netlist of a build and the cell library's `.lib` file in place of the two words (see [verification.md](verification.md), layer 9) |
| The FPGA version is the same chip and passes the board's own scripts in simulation | `verify`, job fpga | `fpga` |
| The six demonstrations print what [demo.md](demo.md) shows, and their pictures are drawn from those runs | `verify`, job software | `demos`, `docs` |
| The numbers in the documents are the repository's: links inside the repository, files named, program sizes, counts of tests and of protocols (`sw/tests/test_docs.py` says exactly which; links to other sites are not followed) | `verify`, job software | `docs` |
| The page in the browser runs every example it offers | `gds`, job play | `node web/check.mjs` after `web/build.py` (see [web/README.md](../web/README.md)) |

## What one command cannot show

| Claim | Why not | What there is instead |
| --- | --- | --- |
| The tests would notice a wrong chip: all 1,343 small faults a tool could make in the Verilog of December 8 were planted, and every one that changes what the chip does is caught. (The run was made again on December 13 on the chip as it is now, 1,817 faults; [verification.md](verification.md), layer 8, has what it found) | Hours on twelve machines | The `mutation` workflow, started by hand (`gh workflow run mutation.yaml -f n=2000` plants every one there is); its recorded runs and every survivor read one by one are in [verification.md](verification.md), layer 8. One fault can be tried here, for example a constant in the FIFO changed from 0 to 1: `python3 verif/mutation/mutate.py one mimic_fifo.v:61:53` |
| A real RP2040 agrees with the model where the datasheet is silent | It needs a Pico | `verif/silicon/pio_corner_cases.py` runs on one under MicroPython; what ours printed is in [verification.md](verification.md), layer 3 |
| The chip's Verilog works on a real FPGA board; a Windows computer found it as a USB device, and got its Ethernet packets and answers to `ping` | It needs the board | The scripts are in `sw/board/`; what the board and the computer printed is kept in `flow/fpga/de10_standard/witness/` and checked against the scripts by `sw/tests/test_witness.py` (part of `software`) |
| The chip speaks protocols nobody here chose | The round is run once, by rules fixed beforehand | [held-out.md](held-out.md): the rules, the draw and every result |
| The manufactured chip works | It has not been manufactured | Nothing. Every result here is a simulation, a proof, or the FPGA |

## If a check fails on your machine

That is worth an issue on the repository, with the output. The automatic
runs use pinned versions of every tool. `tools/setup_env.sh` installs the
same release of the OSS CAD Suite, the same revision of the cell library
and the same releases of Raspberry Pi's assembler and examples; the
Python packages (`test/requirements.txt`) and Icarus Verilog may differ
by a version from the automatic runs, which install their own. With
another version of a simulator a check may behave differently, so say
which versions you have.
