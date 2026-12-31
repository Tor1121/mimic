# Program 01, Copperleaf

**It works in every test I ran, and the chip does everything alone** (`ALONE = True`). 18 runs of
40 requests passed, 10 of them with the Verilog, which agreed with the model on every clock.
I know of no request the sheet allows that fails.

## What the chip does

| Machine | Program | Work |
| --- | --- | --- |
| 0 | `body`, 32 words | Measures every low and high after the leader, checks each against its limits, collects eight bits to a byte. It ends each request with one word: "ended properly" or "damaged" |
| 1 | `check`, 29 words | Unpacks the bytes, adds them up, compares the sum with the last byte, gives the verdict |
| 2 | `take`, `calc`, `finish`, `send`: four pages of the store | Keeps the request in the store, checks its length, calculates the answer and its check, makes every wire change of the answer |
| 3 | `start`, 15 words | Finds 50 us of idle, measures the leader, tells machine 0 to begin |

- **The sum.** Machine 1 counts down a register. A byte takes at most about 570 clocks. The shortest byte
  on the wire lasts 844 clocks, so it never falls behind.
- **Adding n.** n is known only at the end of the request. Machine 2 adds it to each byte while the answer
  is on the wire, in the high before the byte. Two table look-ups do it, one for each half of the byte. All
  8,192 pairs of byte and n were checked in the tables.
- **The check of the answer** is sum(y) + n = c + n*n, where c is the check of the request. The chip stores
  c + n*n - n as one more byte, and sending adds the last n.

## What the processor does

Nothing after `setup`. `serve` is empty. It receives and sends no byte.

## The times

The chip counts samples of the wire at 48 MHz. Its limits lie between the sheet's limit and
100 ns outside it. I measured them clock by clock over different alignments of the polling loops:

| Run | Legal, ns | Shortest accepted, clocks | Must lie in | Longest accepted, clocks | Must lie in |
| --- | --- | --- | --- | --- | --- |
| Bit 0, low | 1100 to 1400 | 49 to 50 | 49 to 52 | 68 to 69 | 68 to 71 |
| Any high | 1100 to 1400 | 50 to 51 | 49 to 52 | 70 to 71 | 68 to 71 |
| Bit 1, low | 3300 to 3600 | 156 to 157 | 155 to 158 | 173 to 174 | 173 to 176 |
| Leader | 8800 to 9100 | 419 | 419 to 422 | 438 | 437 to 440 |
| Seal | 13200 to 13500 | 630 to 631 | 630 to 633 | 649 to 650 | 648 to 651 |
| Idle | from 50000 | 2398 to 2399 | 2397 to 2400 | | |

What the answer sends, measured on the wire:

| Part | Sent, ns | Allowed, ns |
| --- | --- | --- |
| Start after the request | 15354 to 25977, depending on n | 12000 to 30000 |
| Leader | 10041 to 10042 | 9900 to 10200 |
| Bit 0, bit 1 | 1354 to 1355, 3354 to 3355 | 1100 to 1400, 3300 to 3600 |
| High | 1208 to 1292 | 1100 to 1400 |
| Seal | 13354 to 13355 | 13200 to 13500 |

## What I decided where the sheet was open

1. **A seal in the wrong place**, even as the first pulse, closes reception until the next 50 us of idle. So
   does any other fault. The sheet asks for the first. For the second it asks only for silence, and an
   unfinished frame may be abandoned only at idle, so the result on the wire is the same.
2. **More input after a valid request.** The sheet says to ignore it on that turn. The answer is then sent at
   its usual time, counted from the end of the request.
3. **A frame that starts less than 50 us after power-up** is ignored, like one that starts too soon after an
   edge.
4. **A request may start 50 us after the last edge of the answer.** Idle is measured from the last edge,
   whichever side made it.
5. **One coded byte** (n = 0, coded `00`) has a check that would be right. It gets silence, because the sheet
   wants 2 to 33 coded bytes. 34 or more get silence for the same reason, at any length.

## What I ran

All with Python 3.13 and Verilator 5.020, on the program as delivered (its last edit after some of the runs
moved one space in a comment).

| Test | Result |
| --- | --- |
| `test_candidate.py` with the Verilog, 40 requests a run: varying times at phases 14, 0, 20, 3, all shortest at 7, 20, all longest at 14, 0, a mix of shortest and longest at 7, 14 | 10 of 10 runs passed. The Verilog was identical on 1.36 to 1.47 million clocks in each |
| The same on the model alone: varying at phases 0, 7, 7, shortest at 7 twice, longest at 7 twice, the mix at 0 | 8 of 8 passed |
| The exchange printed on the sheet, at its exact times | Answer `37 CC`, check `05` |
| Every length from 1 to 32, and extremes such as 32 bytes of 0 or of 255 | 71 of 71 right |
| 60 sessions of 12 requests, 238 good and 482 damaged in ten ways, with extreme and mixed times | No wrong answer, no answer to a damaged one |
| Corners at phases 0, 7, 14, 20: request at exactly 50000 ns, idle of 49900 ns | 16 of 16 right |
| Corners at phase 0: 34 to 130 and 1026 coded bytes, wire stuck low, pulses after the seal, two longest requests in a row | 14 of 14 right |
| Six faults planted in copies of the program | `test_candidate.py` failed all six |

In a run of `test_candidate.py`, 27 requests are good and 13 damaged, and a good one follows every damaged
one. Each request starts exactly 50000 ns after the last edge on the wire. Only `test_candidate.py` is in the
zip. The length, session, corner and threshold tests used a faster bench of mine around the same model.

To repeat:

    python3 test_candidate.py --repo PATH/mimic --modes vary min max --seeds 0 1 2 --phases 0 7 14 20
    INVENTED_VERILOG=1 python3 test_candidate.py --repo PATH/mimic --seeds 3 --phases 14

## What does not work, or is not shown

- I found no failure in the finished program.
- Some limits have no clock to spare inside the 100 ns the tests keep: the shortest seal, leader and bit 0, and
  the longest bit 0, bit 1 and high. They were measured to be on the right side, but the program counts on the
  promised 48 MHz clock and on that distance of 100 ns.
- A duration less than 100 ns outside a limit may be accepted. The rules allow that.
- The wires were simulated. Nothing ran on a real chip.
