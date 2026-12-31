# Harbor Mint (sheet 11)

**It works, and the chip does it alone.** `candidate.py` has `ALONE = True`: after `setup` the processor does nothing.
All 20 runs of 40 requests with both the model and the Verilog passed. One very rare case can still go wrong: see
the end of this report.

## What the chip does

| Machine | Work |
| --- | --- |
| 0 `watch` | Finds 20000 ns of idle and the exact fall and rise of the leader. Latches every rise of the wire in a flag |
| 1 `runs` | Measures every low and high after the leader, decides which k it is or that it is damage, limits a body to 33 bytes |
| 2, five pages | Checks the group code (`4-v`, `v^p`, `1`), makes bytes, judges the closing low |
| 3, twelve pages | Measures the leader, calculates state, sums and answer in the store while the request arrives, sends the answer |

- **Times that depend on U.** Machine 3 measures the leader to one clock and gives the result to the others as four
  flags. They choose their windows from it. A window is always 12 clocks (250 ns), which is the allowed 150 ns, plus
  half of the 100 ns gap on each side.
- **`v ^ p`** is checked with the CRC unit, set to a width of 2: it then adds pairs of bits without carry.
- **Arithmetic.** `a*(a+1)//2` is a table of the store. Sums are made by counting down, one half of a byte at a time.
  For the longest, fastest messages the chip was ready for the next byte at least 265 clocks before it came (72 requests).
- **The answer** always uses a leader of 6000 ns, so its U is 666. Its runs are about 60 to 130 ns longer than
  k*U, and the closing low is about 8040 ns. It starts 8.9 to 9.5 us after the request (the sheet allows 4 to 12).

## What the processor does

It loads programs, tables and settings in `setup`. `serve` returns at once. No register is read after power-up.

## What I decided where the sheet was open

1. **After any closed or broken frame the chip needs 20000 ns of idle before it looks at a leader again.** The sheet
   says "ignore further input on that turn". So a good frame that follows a bad one too early gets silence.
2. **Extra edges between a valid request and its answer do not stop the answer.** The request was closed and valid.
3. **A low outside 7800 to 8430 ns does not close the frame, but it is a run that no rule allows.** So the frame is
   invalid either way, and I treat both cases the same: silence.
4. **Idle counts from power-up**, and the chip also counts the few clocks of `setup` after its machines start.
   A request before 20000 ns, which the sheet forbids, could be accepted if it came those few clocks early.
5. **The check of the length is made by the chip on the wire:** the 34th coded byte ends the reception as damage.

## What I ran

A clock is 20.83 ns. Tests marked V ran the Verilog as well, and it agreed on every clock.

| Test | Result |
| --- | --- |
| `test_candidate.py`, 12 runs of 40 (5 varying, 4 shortest, 3 longest times), phases 0, 3, 7, 14, 20, V | all passed |
| The repository's `bench.py` with its practice requester and checker, given a description of this sheet that I wrote, 8 runs of 40 (4 varying, 2 shortest, 2 longest), phases 0, 7, 14, 20, V | all passed |
| `python3 -m pytest test_candidate.py` from a fresh copy of the repository: the numbers of the sheet, the worked exchange, one run per mode, model only | 5 passed |
| My own faster bench, 40 requests each, 22 seeds, nearly half of the requests damaged, 14 of the seeds with long messages, model only | all passed |
| The limits of each kind of run, clock by clock, at several leaders | every window starts and ends at the planned clock |
| 250 ns of the other level at every possible place in the leader, the gap, runs of 3 and 4 units and the closing low, for three leaders: 2579 cases, with good frames between them | all right |
| A broken frame, then a good one after 900 to 960 clocks of idle | ignored up to 957 clocks (19937 ns), accepted from 959 (19979 ns) |

In `test_candidate.py` every second request is damaged, so each kind of damage is followed by a good message that
starts exactly 20000 ns after the last edge. The kinds are: wrong check, unknown leader, broken off, leader only, a run
far outside or exactly 100 ns outside its limits, a short run, a run split by 250 ns, a missing edge pair, a missing
group, a wrong closing low, a very long low, no payload, more than 32 bytes, and a body after a closed bad frame.

## What does not work, or is not certain

- **The limits of the closing low are not perfect at three of the 18 leader lengths.** U is known from a leader seen in
  steps of 20.83 ns, and an error in it counts twelve times. If the leader measures 251, 259 or 261 clocks, one legal
  length (the very longest, 12*U+150) can be refused, and a closing low exactly 100 ns too short can be accepted, both
  only when the edges fall badly between the clocks. At 251 and 261 no limits are right in all cases. At 259 there are
  better ones, one clock later, but my way of calculating the limit does not reach them. For random
  times I calculate that about 1 legal request in 2 million is refused, and that about 1 in 17000 of the closing lows
  that are exactly 100 ns too short is accepted. With all times at their shortest or longest neither can happen.
  All other limits are right at every leader length and for every position of the edges.
- **The idle time** has one clock to spare at 20000 ns, because the sheet demands an exact limit there.
- The chip has been simulated only.
