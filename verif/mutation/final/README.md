# Every planted fault, on the chip that we submit

**Running since December 30, 2026.** We plant every fault that our tool can
make in the frozen chip, 2,327 in all, one at a time, and see whether the
checks notice. The earlier campaigns were for older versions of the chip.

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
