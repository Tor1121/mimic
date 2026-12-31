# Report: program 07, Starling

**It works in every test I ran, and the chip does it alone.** `ALONE = True`: after `setup` the
processor does nothing, `serve` is empty. I know of nothing in the sheet that is missing.

## What the chip does

| Machine | Job |
| --- | --- |
| 3 `frame` | Finds 50 µs of high with its watchdog. Measures the leader, and every low that may be a seal |
| 0 `body` | Measures every other run, one unit of 53 clocks per turn. Checks the order of the runs, shifts in one bit per group and pushes whole bytes. At the seal it looks whether a byte is unfinished |
| 1 `check` | Counts the check down (`c`, less `x + 17` for every byte), calculates `x[0] + x[i]`, and says "answer" only if the check ends at 0 |
| 2 `answer` | Writes the answer into the store while the request arrives, adds up its check, counts the bytes, waits and sends |

Machines 0, 1 and 2 change pages of the store. Machine 2 uses it as memory too. Additions are loops
that count down. The slowest take about 1,100 clocks a byte, and a byte lasts at least 2,957.

**The answer** starts 14.6 to 26.7 µs after the end of the request (allowed: 12 to 30). It depends on
the last bytes, because machine 2 waits a fixed time after its last sum. The later figure is the
slowest case, a last byte of 255 whose answer is 255 as well. Its runs last, in clocks: one unit 60,
two 113, three 160 or 170, leader 482, seal 642.

## What the processor does

It loads the chip in `setup`. Nothing after that.

## What I decided where the sheet was open

1. **A run that is wrong ends the reception at once.** The chip then waits for 50 µs of idle. The sheet
   lets a damaged frame run on to its seal, but the result is the same: silence until the idle time.
2. **A low of seal length closes the reception wherever it stands**, also as the first low of a frame or in
   the middle of a byte. This follows from the sheet's "even if invalid".
3. **A frame with only the check byte, or with more than 33 coded bytes, gets silence**, also if its check is right.
4. **After a valid request the chip ignores the wire until 50 µs of idle after its own answer.** A request that
   starts 49.9 µs after the answer or after power-up is not answered.
5. **Between the limits and 100 ns outside, the chip may do either**, as INTERFACE.txt allows. In a sweep in
   steps of 6 ns over ten runs of a frame, at two phases, it accepted 26 to 74 ns more than the legal range on
   either side.
6. **A wire that is stuck low** stops everything. The idle time counts from its release.

## What I ran

The final `candidate.py` has the SHA-256
`44b9e0d3034ea4b6d89e37a854101c58be07d63299dec5ec6cfb0269206a6f23`.
`test_candidate.py` holds the requester and a judge that decides from the sheet, by the requester's edges
alone, which frames are valid. My encoder gives exactly the 136 edges of the sheet's worked exchange.

All of these ran on the model with the Verilog beside it. The two agreed on every clock, 62.9 million in all.

| Tests | Runs | Result |
| --- | --- | --- |
| 40 requests, 12 of them damaged, 1 to 32 bytes: three with varying times, one shortest, one longest | 5, each at phases 0, 7, 14 and 20 | 20 of 20 passed |
| The worked exchange | 1, at the same four phases | 4 of 4 passed |
| `edges`: 35 runs of a one-byte frame, each at both limits and 100 ns outside both | 4 | passed |
| `damage`: wrong leaders and seals, frames broken off, 0 to 25 bits in the body, wrong checks, wrong units, short pulses inside a run, 0 and 33 to 40 bytes, pauses of 12 to 49.9 µs. Each is followed by a good request | 5 | passed |
| `early`: 30 to 51 µs after power-up and after an answer | 6 | passed |
| `lengths`: every length at shortest and longest times, 128 first bytes, the slowest sums | 4 | passed |

The last four rows ran at one phase per run, among 0, 3, 11, 17 and 20. `early` also passed at phases 0, 7, 14 and
20 on the model alone.

**Errors found on the way.** The first version missed a delay of 13 clocks, so the second low of a group was
measured too early. It answered the worked exchange, which uses the shortest times, and refused longer runs. The tests
with varying times found it. Later I moved the answer 1 µs earlier, only to be nearer the middle of the allowed time.
All results above are from after both changes, except the sweep of point 5: it ran before the second one, which
touches no receiving program.

To repeat, in the directory of these files:

    make -C mimic/verif/replay
    python3 test_candidate.py --repo mimic --verilog

## What does not work, and what I do not know

- No failure is known.
- The hidden tests and their requester are not known to me. My damaged frames are my own reading of the sheet.
- Everything is simulated: the model and the Verilog, no real wire.
- Input that arrives between the end of a request and the end of its answer was not tested. The sheet forbids it.
