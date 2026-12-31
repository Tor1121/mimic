# Program 03: Lime Kite

**The chip is the whole device. The processor does nothing after `setup` (`ALONE = True`).**
All runs of the final file passed, on the model and on the Verilog. I know of no request
within the sheet that it gets wrong.

## What the chip does

| Machine | Program | Task |
| --- | --- | --- |
| 3 | `watch`, 32 words | Times the 50 µs of idle with its watchdog, measures the leader, and watches every low: a run must be one mask from its fall to its release |
| 0 | `receive`, 32 words | Measures every other low and every gap, turns lows into bytes, checks the seal and that the bytes are whole |
| 1 | 4 pages | Adds up the request, compares the check byte, counts 2 to 33 bytes, gives the verdict |
| 2 | 4 pages | Calculates the answer into the store while the request arrives, then sends it |

- **The check needs no length.** Taken in the order of the wire (last payload byte first), the
  check is the sum of the running sums. So it is up to date after every byte, and any byte
  can turn out to be the check when the seal comes.
- **The answer has the same order as the request.** `x[::-1]` XOR 90 is `y[::-1]`, so each byte
  goes into the store as it comes. The XOR is a table of 256 words.
- **An addition is a counting loop**, at most 512 clocks. Machines 1 and 2 each do two of them per
  byte, about 1,060 clocks at worst, counted from the programs. The shortest byte lasts 1,267.
- **Both wires are read inverted**, so the two pins are the mask. The two pad comparisons of the
  chip give "idle" and "mask 1 and nothing else".

## What the processor does

`setup` loads the programs, the pages and the table before the wires have power. `serve` returns at
once. No byte, sign or register is read after that.

## The answer on the wires

| | Sheet, ns | Sent, ns |
| --- | --- | --- |
| Start after the request's end | 12000 to 30000 | 20104 to 25492, measured over about 10,800 requests |
| Leader | 9900 to 10200 | 10062 to 10063 |
| Gap | 1100 to 1400 | 1229 to 1250 |
| Bit | 2200 to 2500 | 2333 to 2334 |
| Seal | 13200 to 13500 | 13375 |

The start varies only with how long the last additions take.

## Where its limits are

Durations in clocks as the chip samples them, found by sweeping each one. In between, the
result depends on the phase. The tests never send those durations.

| Run | Always refused up to | Always accepted | Always refused from | Sheet in clocks |
| --- | ---: | --- | ---: | --- |
| Leader | 418 | 420 to 438 | 440 | 422.4 to 436.8 |
| Gap | 48 | 50 to 69 | 71 | 52.8 to 67.2 |
| Bit | 101 | 104 to 121 | 124 | 105.6 to 120 |
| Seal | 630 | 632 to 650 | 652 | 633.6 to 648 |
| Idle that rearms | 2396 | 2400 and more | | 2400 |

A duration 100 ns outside a limit is always on the refused side, 4.8 clocks away from the legal one.

## What I decided where the sheet was open

1. **Any error ends reception until 50 µs of idle.** The sheet says so for the seal and for the
   timeout. A frame with a wrong duration, a wrong mask or an extra run can never become valid
   again, so the chip stops listening at once. The result on the wires is the same.
2. **A good frame that comes less than 50 µs after the last edge gets silence**, also when what
   came before was only a pulse. The idle counts from the last edge, whoever made it, the chip's own
   answer included. After power-up it counts from time 0.
3. **A change from one wire to the other, or to both, without a release is damage**, also when
   the total length is legal. The grammar has mask 0 after every bit and after the leader.
4. **A seal of the right length on the wrong wire is damage.** Only mask 2 closes a frame.
5. **A frame with one coded byte gets silence, even `00`**, whose check would fit an empty list. The
   sheet asks for 2 to 33 coded bytes. More than 33 get silence too, however many there are.
6. **What follows a good seal does not take the answer back.** The sheet says to ignore
   further input on that turn.
7. **50 µs of a low wire are no idle.** The timer starts again at the release.
8. **The times of the answer** are free within the ranges, so I took the middle of each.

## What I ran

The final `candidate.py` has SHA-256 `14437d573c0a005fd5dbe2c3923ad0de2a731574137178a818476c5ab6784b80`.

**1. `test_candidate.py`, all 72 runs, with `INVENTED_VERILOG=1`: 72 of 72 passed.**
It holds a requester, a judge and an ideal device written from the sheet, and uses `play`. Every
run also compared the model with the Verilog on every clock, 120 million in all. Ten phases from 0 to 20 ns are in use.

| Group | Runs | Requests | What |
| --- | ---: | ---: | --- |
| trial | 42 | 1,680 | 40 requests like those of the brief, 12 damaged. Varying, shortest, longest and mixed extreme times |
| damaged | 4 | 2,748 | Each kind of damage, each followed by a good request at the earliest legal time |
| lengths | 3 | 144 | 1 to 32 bytes, and 33, 34, 36 and 60 |
| sums | 3 | 75 | The payloads that cost the most and the least additions |
| values | 2 | 64 | All 256 values of a byte |
| fuzz | 6 | 900 | Random damage. The judge decides from the sheet what is still valid |
| limits | 12 | 972 | Every duration at its limits, 1 ns inside and 100 and 121 ns outside |

**2. The bench of the repository, `bench.py`, with the Verilog: 8 of 8 passed.** For this I taught a
copy of the practice bundle this sheet (its requester, damage and `check` unchanged) and ran 40
requests at each of 8 seeds: four with varying times, two shortest, two longest, at phases 0, 3, 7,
10, 14, 17 and 20 and one more at 0. Each run had another illegal bit length and another
unknown leader. That is my reading of the sheet in their test, not the hidden test.

**3. Many more requests on the Verilog alone**, with a small driver that is not part of the
delivery:

- 240 runs with 10,800 requests, a third of them with the payloads that take the additions longest: none wrong.
  The times in the table above come from these.
- 112 seeds of random damage, 44,800 requests, none wrong.
- The sweeps for the table of limits.

The tests found four faults on the way, all fixed before the runs above: the longest legal seal was
sometimes refused, a leader that changed wires in its last 250 ns was accepted, a request exactly 50 µs after a
very short pulse could be missed, and the first idle after power-up was counted too early.

To repeat: `INVENTED_VERILOG=1 python3 test_candidate.py --repo PATH/mimic` after
`make -C verif/replay`. It takes about 85 minutes on two processors. Without the variable
only the model runs. `--list` shows the runs, and naming groups runs only those.

## What does not work

Nothing that I know of. Three limits of the evidence:

- The hidden test is unknown to me. Points 1 to 7 above are my reading of the sheet.
- Durations less than 100 ns outside a limit are partly accepted, as the interface allows.
- The delay for power-up fits the time `setup` takes in `chip.py`. On another host the first
  50 µs could be counted from a slightly earlier or later moment. Everything after the first edge is
  independent of that.
