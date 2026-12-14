# Why `can_node` failed on the locally built gates · 2026-12-14

**The chip was not at fault, and neither was the netlist. The test bench
was: its SPI host changed its pins in the very instant in which the
chip's clock rises, and which level the chip then sees is the
simulator's choice.** The Verilog and the routed netlist happened to get
one answer, the netlist that `make gl` builds the other, and one
whole-chip test depends on the difference. The host now changes its pins
5 ns before the edge. With that, the Verilog and the local gates do the
same thing clock for clock, and it is what the Verilog did before.

## What was seen

A check of the page "Check it yourself" on a fresh machine (the report
`fresh-machine-2026-12-14.md`, pull request 106) ran
`python3 check.py gates`. 37 of the 38 whole-chip tests passed.
`can_node` failed, three times in three clones, always the same way:

```
assert {'acked': [True, True, True, True], 'bad': 1, 'lost': 0, 'own': 4}
    == {'acked': [True, True, True, True], 'bad': 1, 'lost': 1, 'own': 4}
```

The same test passes on the Verilog, and on the routed netlist in every
build (`gds`, job gl_test: 38 of 38).

It was reproduced here from `main` at `7a634dd`, with the tools that
`tools/setup_env.sh` installs (Yosys 0.65, Icarus Verilog 14.0
development, cocotb 2.1.0 development). `can_node` alone, on the netlist
of `flow/gl_netlist.sh`: the same failure. On the Verilog: passed.

## What the test needs

`can_node` puts the chip on a CAN bus with one other node, a model in
Python. Twice it makes both nodes start a frame in the same bit, once
with the chip's identifier the lower and once with the other's. In the
second case the chip must notice that it has lost the bus, stop, and
send again later. The host counts that in `lost`, and the test expects
1.

"In the same bit" has little room. The chip looks at the bus until a few
clocks before its own start bit. If the other node's start bit is there
by then, the chip sees a busy bus and waits, as it should. Then nothing
is lost, every frame still arrives in the same order, and the only
thing that differs at the end is `lost`.

The test was run with every clock of the bus written to a file (which
node drives, clock by clock). On the Verilog the chip's three starts
that meet a start of the other node come 5, 1 and 3 clocks after it. A
bit is 24 clocks. So one clock more or less can decide.

## What differed

The bus traces of the Verilog and of the local gates are the same for
the first 38,108 clocks. Then the chip's first acknowledgement comes 3
clocks later on the gates. Three clocks are one tick of the receiving
machine.

Inside, the two runs differ much earlier, from the host's first
transfer on. Everything the host does reaches the chip one clock later
on the gates. The first rise of SCK shows why:

| | Verilog | Local gates |
| --- | --- | --- |
| The host raises SCK at | 340 ns | 340 ns |
| The chip's clock rises at | 340 ns | 340 ns |
| The first flip-flop behind SCK has the new level at | 340 ns | 360 ns |

The test's host waited whole clock periods between its pin changes and
started on a clock edge. So every change of SCK, MOSI and CSn fell in
the instant of a rising edge. A simulator has to take the two events in
some order, and Verilog leaves the order open:

- In the Verilog the flip-flop behind a pin is a block that runs when
  the clock rises and then reads the pin. By the time it read, the pin
  had changed: it took the new level.
- In a netlist the same flip-flop is the cell library's model of it, a
  table with the clock and the pin as two inputs (in the local netlist
  the pad and the clock go straight to the cell). The simulator gave it
  the clock's change first, and the table took the old level.
- The routed netlist is made of the same cells, with buffers and a clock
  tree in front of them. Its gate-level test gives what the Verilog
  gives, 38 of 38 in every build. Why the order comes out that way there
  was not looked into.

None of the three is more right than the others. A real host is not in
step with the chip's clock at all, and the chip's two flip-flops behind
each pin are there for that. The fault is a test bench that puts its
changes where the answer is not defined.

The other node of the CAN test is not driven that way. It is stepped
after each clock edge and never raced. So on the local gates the chip's
host was one clock late against the bus, and the second meeting of the
two start bits did not happen: the other node started alone and the chip
sent its frame afterwards.

## The proof

Two runs with the host's changes moved away from the edge by 5 ns, by a
change that delays each transfer (an experiment, not what is in the
repository):

| | Clocks | `lost` | Result |
| --- | --- | --- | --- |
| Verilog | 174,820 | 1 | passed |
| Local gates | 174,820 | 1 | passed |

The two bus traces are identical in all 174,820 clocks. Once no pin
changes on a clock edge, the Verilog and the gates cannot be told apart
on this test.

## What was changed

`test/test.py`, the SPI host (`SpiMaster._lead`). A transfer that starts
on a clock edge and has a half period of whole clocks now makes its pin
changes 5 ns before the edges, where it used to make them on the edges.
The clock edge that takes each change is the one that took it in the
Verilog before. Transfers that are out of step with the clock on purpose
(the tests of SCK periods and starting points, and of spikes) are as they
were.

| `can_node` with the change | Clocks | `lost` | Bus trace |
| --- | --- | --- | --- |
| Verilog | 174,426 | 1 | The same as the Verilog's before the change, in every clock |
| Local gates | 174,426 | 1 | The same again |

Nothing in `src/` changed, and nothing in the model.

## What this does not settle

- **The margin of `can_node` is as small as it was.** The test passes
  because the starts fall within a few clocks of each other, and now
  they do so in every simulator. A change to the host's timing or to the
  programs can still move them apart. If `lost` comes out 0 again, look
  at who started alone on the bus before looking for a fault in the chip.
- **Other benches may have the same habit.** The FPGA wrapper's test
  (`flow/fpga/de10_standard/sim/test_wrapper.py`) has an SPI host of the
  same kind. It runs on Verilog only, so the choice is always made the
  same way there. It was not changed.
- **The whole of `make gl` was not run again here.** One test was, the
  one that failed. The other 37 passed on the local gates before the
  change.
