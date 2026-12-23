# Replay: the Verilog under the tests of the model

> **[E1 rehearsal](../../docs/adopting-e1.md) · Do not merge.** Examples assume reset settings unless stated otherwise.

Most tests of protocols run on the reference model (`sw/mimic/`), because
it is fast and a test can look inside it. The chip is the Verilog
(`src/`). This directory lets any such test run the Verilog too, without
changing the test.

## How

`recorder.py` is a plugin for pytest. With it loaded, each eligible model a test
makes gets a compiled simulation of the chip's Verilog of its own
(Verilator; `replay_top.v` is the core with its ports brought out,
`replay.cpp` the loop around it). On every clock that the model is
stepped, the simulation is sent what went into the model on that clock:

- the levels on the 16 pads, and the levels at mid-clock where a test
  gives them (the Manchester receiver looks there too);
- the host's access to a register, if there is one;

and what came out:

- the level on every pad the chip drives, and which pads it drives;
- the answer, if the access was a read.

The simulation applies the same inputs to the Verilog and stops at the
first clock on which a pad or an answer is not the model's. A test whose
Verilog differed fails, whatever the test itself found.

From the repository root with a C++ compiler and Verilator installed,
run the following block. The search path lets pytest find the recorder
plugin alongside the software. In `PYTHONPATH` the colon separates
two directories. After `cd sw`, `../verif/replay` contains the plugin
and `.` means the current software directory. That assignment applies
to one command. The subshell returns you to the root.

```sh
make -C verif/replay && (
  cd sw &&
  PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_spi_target.py
)
```

The last line of pytest's output says how much was replayed, for example
`replayed on the Verilog: 25 tests, 97 chips, 74440 clocks`.

## What it shows, and what it does not

The Verilog, given the same inputs clock by clock, drives the same pads
and gives the host the same answers. So whatever a decoder, a modelled
device or the test's own arithmetic made of the model's pins, it would
have made of the Verilog's: they are the same pins.

It does not compare what is inside (program counters, queues, the CRC
register): `verif/lockstep` does that, on random programs and on directed
ones. And a test that reaches into the model past the host's bus, to set a
register by hand, gives the Verilog nothing to follow; such a test shows
up here as a difference.

The simulation costs next to nothing beside the model: it runs on another
processor core and is the faster of the two.

## Does it notice anything?

`make check` makes the watchdog count by two in a copy of the Verilog,
builds a second simulation from the copy, and runs the SPI target's tests
on both. On the true Verilog they pass; on the copy they must fail.

## What it has been run on

- **The software suite** (`sw/tests`), on every push: job `replay` of the
  `verify` workflow. On December 12, 2026 that was 1,180 tests that make
  a model of the chip, 2,544 chips and 60,367,975 clocks without the official examples, without a
  difference. Five models are left out because a test makes them
  something other than the chip on purpose: two with a broken memory,
  two of the chip as it was before it could look words up, one without
  the store that is asked for one of its registers. Before they were left out
  the Verilog, which has none of those faults, answered otherwise in each
  (for a stuck bit in the memory, at clock 1,297,957 of the test). The
  last line of the output says how many were left out. The tests of the
  instruction page's claims (`sw/tests/test_isa_claims.py`, December 13) are
  left out as well: they put program and registers into the model by hand,
  past the bus, so there is nothing for the Verilog to be given.
- **Later software measurements.** The December 13 window branch ran
  68,983,016 clocks with 11 exclusions. The [release candidate](../../docs/codex-experiment.md)
  ran 90,588,066 clocks with 43 exclusions. Totals depend on the revision.
- **The 16 runs of the first two held-out rounds**, December 12 and 13, by hand: 538 tests, 688
  chips, 58.0 million clocks, no difference
  ([docs/held-out.md](../../docs/held-out.md) and
  [docs/held-out-2.md](../../docs/held-out-2.md), "Afterwards").

- **The 23 runs of the third held-out round**, on December 14, 2026:
  190 tests, 223 chips, 55.6 million clocks, no difference
  ([docs/held-out-3.md](../../docs/held-out-3.md), "The same tests with
  the Verilog beside the model"). `make heldout3` runs it;
  `heldout3-2026-12-14.tsv` is its record, and
  `sw/tests/test_heldout_3_results.py` holds the page to it.

- **The seven runnable deliveries of rounds 4 and 4B**, December 22,
  2026. The [continuous replay](heldout4-2026-12-22.tsv) covers 106
  test nodes, 83 chips and 272,136,176 clocks without a difference.
  [Humax](../heldout/draw4/checks/README.md#humax-fixture-lifetime)
  required running the receiver test first so the recorder saw setup
  and readback together. The original order's six differences remain
  archived. Fifteen infrared judge comparisons failed even though the
  pins agreed. PXX1 supplied only a report. See [round 4](../../docs/held-out-4.md#results)
  and [round 4B](../../docs/held-out-4b.md#results) for the separate scores.

`heldout-2026-12-12.tsv` and `suite-2026-12-12.tsv` are the records of
those two runs: a line for each test with its chips, its clocks and the
verdict. `sw/tests/test_replay.py` holds the pages to them.

`heldout-2026-12-13.tsv` is the same run made again a day later, on the
chip with the four changes of December 12 (`main` at `acf953a`), by a
second AI tool on its own machine with decoders it built from the
rounds' pinned revision. It is the first table again, line for line:
none of the 538 tests met a clock at which the changed chip does
anything else.

## The held-out rounds

`make heldout` replays every test of the 16 runs of the two held-out
rounds (`verif/heldout/runs/`, `verif/heldout/runs2/`), unchanged, and
prints a table: tests, chips simulated, clocks, and the number of tests in
which the Verilog differed. The runs need the rounds' sigrok decoders, as
each test file says at its top.
