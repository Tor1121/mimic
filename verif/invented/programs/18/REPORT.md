# Program 18, Brookstone

It works, with the help of the processor. No test that ran on the delivered program failed.
It does not work alone: `candidate.py` has no `ALONE`, so it counts in the first score only.

## Who does what

The chip:

| Machine | Program | Work |
| --- | --- | --- |
| 0 | judge | Measures the leader, every run of every bit, every gap and the seal, each against its own window. Decides the bits. Decides "ended properly" or "damaged" |
| 3 | watch | Compares the three wires with what they may show, every three clocks: the right wire leads (A, B, C, A, B, C, A, B in each byte), then all wires fall together, then all rise together. Finds 20 us of idle, and only then lets a request begin |
| 1 | bytes | Packs eight bits to a byte. Drops the wire levels that machine 0 stored beside each bit, so they never reach the processor |
| 2 | answer | Waits the turn time, takes four bytes, makes every wire change of the answer |

The processor gets one 16-bit word per event through the queue of machine 1: 256 + a byte (its bits
inverted), 6 for "the request ended properly", or 0 for "damaged". The interrupt pin says that a word
waits. The processor checks the length (2 to 33 coded bytes) and the check byte, keeps `s`, and
calculates the answer. It sends 1 and four bytes, or 0 for silence. It sees no level, no time and no
count of clocks or edges.

## Times

In clocks at 48 MHz. The accepted windows are measured, at four phases.

| Run | Legal | Accepted | 100 ns outside the limits |
| --- | --- | --- | --- |
| k = 1 | 31 to 39 | 29 to 41 | up to 27, from 43 |
| k = 2 | 62 to 70 | 60 to 72 | up to 58, from 74 |
| k = 8 | 249 to 257 | 247 or 248 to 259 | up to 245, from 261 |
| k = 12 | 374 to 382 | 372 to 384 | up to 370, from 386 |
| idle | from 960 | from 957, 958 or 959 | 19900 ns is up to 956 |

The answer uses 34 clocks (708 ns) for k = 1, 66 (1375 ns) for k = 2, 284 (5917 ns) for k = 9 and 378
(7875 ns) for k = 12. It started 6.10 to 6.13 us after the request in the sessions where I looked.
4 to 12 us are allowed. The chip enforces the earliest start. The latest start depends on the
processor, with almost 6 us to spare.

A byte takes at least 998 clocks and the processor needs about 140 to read it, so long fast messages
are no problem.

## What I decided where the sheet is open

1. **After any damage the chip is deaf until 20 us of idle.** The sheet closes reception at the first
   release from a seal of legal length, even if the frame is invalid, and otherwise abandons a frame at
   20 us of idle. A frame with one illegal run can never become valid, so both rules give the same
   answers.
2. **"Apply each mask at once" is enforced.** If one wire moves early or late the request is damaged. The
   chip looks every three clocks, so a skew below about 60 ns can pass unnoticed. INTERFACE.txt allows
   a device to ignore deviations below 100 ns.
3. **A wrong wire is damage**, also when all times are right: a wrong leader, a bit on another wire than
   its place in the byte demands, a seal on A or B, or a seal that is not at the end of a byte.
4. **k is judged by the place in the frame.** A run that is legal elsewhere (k = 1 where k = 2 must be)
   is damage.
5. **The first idle counts from power-up.** The machines start 46 clocks earlier, and this is subtracted.
6. **`s` changes when the request ends**, whatever happens to the answer afterwards.
7. **Requests with 1 or with more than 33 coded bytes get silence**, even if their check byte fits.

## What I ran

All with the delivered program (after the last change of its code). "Verilog" means `INVENTED_VERILOG=1`:
every clock was also compared with the chip's Verilog, and there was no difference.

| Test | Result |
| --- | --- |
| `test_candidate.py`, all 16 tests, Verilog: the sheet's example, 6 sessions of 40 requests (4 with varying times, 1 shortest, 1 longest), 6 sessions with all 18 kinds of damage, each followed by a good request, both limits of twelve runs and 100 ns beyond, 32 bytes at full speed, 33 bytes, pauses in steps of one clock | 16 passed |
| 18 runs of the repository's `bench.py` and `practice/hidden/link.py` with a Brookstone engine I wrote from the sheet (10 varying, 4 shortest, 4 longest), Verilog, 16 different phases from 0 to 20 | 18 passed |
| 26 more seeds of `test_candidate.py damage`, 36 requests each, 21 different phases, model only | 26 passed |
| 140 more sessions of 40 random requests, about two thirds damaged, random phases, model only | 0 failures in 5600 requests, 1745 answers |

The Brookstone engine is mine, so it shares my reading of the sheet. The sheet's worked exchange agrees
with it in every edge, for the request and for the answer.

I found two faults in the program, both corrected before the runs above. A wire that rose 109 ns before the other
two went unnoticed. A pulse on another wire at the start of the
seal could be forgotten. A third report was a fault of the test: it had sent two
requests, 20.7 us apart, as one damaged request. The chip had answered the second one, which is right.

`test_candidate.py` finds the repository through the variable `MIMIC`, or as `mimic/` beside it or above.

## What does not work, or is not known

- The chip does not calculate the answer itself. I planned a version without the processor on paper
  (additions and comparisons through tables in the store) and did not build it: the time between the
  last byte and the answer was tight, and it would have needed several program pages.
- If the requester sends on after the seal of a good request, the chip answers all the same, as the
  sheet's "ignore further input" says. No test covers this.
- A wire that is stuck low is not tested on purpose. By design no request is accepted until 20 us of idle.
- It was tested in the model and in the Verilog, not on hardware.
