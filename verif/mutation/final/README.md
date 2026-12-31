# Every planted fault, on the chip that we submit

**Our checks notice every fault that matters, out of all 2,327 that our tool can
plant in the chip we submit.** No new test was needed.

| Verdict | Faults |
| --- | --- |
| Caught: a check fails | 2,232 |
| Not noticed, and proven to change nothing | 80 |
| Does not build, so there is no chip to test | 15 |
| **All** | **2,327** |

The tool makes one small change at a time in the Verilog, such as `+` to `-`, a 0 to a 1 or a
condition turned round. Then the checks run. No fault was left open because time ran out.
[results.tsv](results.tsv) has every fault with its verdict and what caught or proved it.

**What this does not say.** These are the small faults that this tool knows. A mistake that
the chip, its model and our tests all share would not show up here.

The rules, written before the first run:

- The chip is the one of commit cead8f6b, and nothing in `src/` changes.
- [batches.py](batches.py) fixes the list and the order. The first batch is the 102
  faults on lines that changed since [the last campaign](../newlines/README.md).
- A fault counts as caught only if a check fails. A check that runs out of
  time decides nothing, and that fault is run again.
- Each fault that no check notices is settled: by a proof that it changes
  nothing that a program or the controller can see, or by a new test that
  catches it. Those tests are listed. What is only read and not proven is
  said to be so.
- All of them are listed with their verdict, whatever comes out.

## Batch 0, the newest lines: all 102 settled

| Verdict | Faults |
|---|---|
| Caught by the tool's checks | 98 |
| Caught by a check that runs on every change but that the tool does not start | 2 |
| Harmless, proven | 2 |

The two in the middle undo the repair of reads over SPI in `mimic_core.v`. [one_taker.py](../../formal/one_taker.py),
the proof that belongs to that repair, fails with either of them. The two harmless ones
change only what a register holds after reset, and [prove.py](prove.py) shows that nothing
can see it. No check ran out of time. The run is
[52724311118](https://github.com/Tor1121/mimic/actions/runs/52724311118), and [results.tsv](results.tsv) has each fault.

## Batches 1 to 6, all other lines: 2,225 faults

| Verdict | Faults |
| --- | --- |
| Caught by the tool's checks | 2,132 |
| Harmless, proven | 78 |
| Does not build | 15 |

[settle.py](settle.py) proves the 78. It plants each one in a copy of the chip and
asks one of these questions:

| Question | Faults |
| --- | --- |
| From any state and with any inputs, are the outputs and the next state the same? | 42 |
| Are the outputs the same for ever, from reset on? | 18 |
| Do the memory's test inputs get the same signals? | 7 |
| It changes what a register holds after reset. Is that value never seen? | 5 |
| The same for a held output that is marked as not valid | 3 |
| Does a setting read the same from a latch as from a flip-flop? | 2 |
| Is the chip's circuit the same, cell for cell? | 1 |

[proofs.tsv](proofs.tsv) says which question settled which fault. The proofs are about the logic at clock edges, not
about delays in the wires. The proofs of earlier campaigns also try each kind of question on a fault that
matters, and there the answer is no.

The runs: [1](https://github.com/Tor1121/mimic/actions/runs/52741365423),
[2](https://github.com/Tor1121/mimic/actions/runs/52775362666),
[3](https://github.com/Tor1121/mimic/actions/runs/52808135978),
[4](https://github.com/Tor1121/mimic/actions/runs/52808154441),
[5](https://github.com/Tor1121/mimic/actions/runs/52839183984) and
[6](https://github.com/Tor1121/mimic/actions/runs/52839202786). A run is marked as failed
when one of its faults does not build. The tool stops there instead of counting it as caught.
