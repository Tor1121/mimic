# Replay: the Verilog under the tests of the model

Most tests of protocols run on the reference model (`sw/mimic/`), because
it is fast and a test can look inside it. The chip is the Verilog
(`src/`). This directory lets any such test run the Verilog too, without
changing the test.

## How

`recorder.py` is a plugin for pytest. With it loaded, every model a test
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

```
make                # builds the simulation: needs Verilator and a C++ compiler
cd ../../sw
PYTHONPATH=../verif/replay:. python3 -m pytest -q -p recorder tests/test_spi_target.py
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
  `verify` workflow. On December 12, 2026 that was 1,184 tests that make
  a model, 2,547 chips and 62.7 million clocks. Three tests differed, and
  were meant to: two break the model's memory on purpose and one models
  the chip as it was before it could look words up. The Verilog has
  neither fault and answered otherwise (for the stuck bit, at clock
  1,297,957 of the test). Models like these are now recognised and left
  out; the last line of the output says how many.
- **The 16 runs of the two held-out rounds**, by hand: 538 tests, 688
  chips, 58.0 million clocks, no difference
  ([docs/held-out.md](../../docs/held-out.md) and
  [docs/held-out-2.md](../../docs/held-out-2.md), "Afterwards").

`heldout-2026-12-12.tsv` and `suite-2026-12-12.tsv` are the records of
those two runs: a line for each test with its chips, its clocks and the
verdict. `sw/tests/test_replay.py` holds the pages to them.

## The held-out rounds

`make heldout` replays every test of the 16 runs of the two held-out
rounds (`verif/heldout/runs/`, `verif/heldout/runs2/`), unchanged, and
prints a table: tests, chips simulated, clocks, and the number of tests in
which the Verilog differed. The runs need the rounds' sigrok decoders, as
each test file says at its top.
