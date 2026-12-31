# Program 49, Birch Delta

**It works in everything I ran.** The delivered `candidate.py` passed 35 of 35 runs, 1,476
requests in all, at 18 of the 21 phases. Six of these runs also ran the Verilog, which agreed
with the model on all 4.4 million clocks. The hidden test itself I have not seen. The limits I know of are
under "What does not work".

It needs the processor, so it does not say `ALONE`.

## What the chip does

| Machine | Work |
| --- | --- |
| 0 | Looks at the four wires every 2 clocks and passes on each new mask |
| 1 | Measures every run in looks of 2 clocks: which k, and inside its limits or not |
| 2 | Idle time, leader, gap, delimiters, closing mask, start and end of a frame. The time in which a receipt may start. During an answer it hands on the processor's words |
| 3 | Asks the store: the runs of a record become a byte, the byte of an answer becomes runs. It makes every wire change of the answer |

Machines 2 and 3 use nine pages of program. A table of 1,024 words holds the code of the sheet.
Machine 3 adds up the Fibonacci terms of a record itself and gives the finished byte.
For the answer it follows a list of runs in the store and turns the masks by a second table.

Every answer has the same times: leader 3625 ns (so U = 302), runs of 14 k + 3 clocks, delimiters 2125 ns, close
4208 ns. It starts 9.2 to 9.3 us after the request, which is legal for every T.

## What the processor does

It never gets a level, a time or a count. It gets, on pads 12 to 14 with a strobe on pad 15:

- the byte of each record (u - 1 of the sheet),
- for each run its check digit (`u%3`, or "damaged") and which of the two groups its mask was from,
- signs: "a request / a receipt has started / ended", and the delimiter: append, replace, swap, or bad.

It keeps the list of records, applies the repairs, compares the digits with those the byte must
have, takes off `57*r`, tests the check byte, keeps the state, calculates the answer, and
compares the receipt. It writes one 16-bit word for each byte of the answer: the value `u - 1` and
the turn `(max(x)+j)%14`, each with a fixed prefix. The words for "start", "close" and "no answer" are fixed.
The interrupt pin says "there is room in the queue". While a frame arrives it uses no SPI.

## What I decided where the sheet was open

- **T:** the window of the answer depends on x[0]. One start time lies in all six windows, so the
  processor has nothing to choose.
- **Damaged runs in a record that is replaced later:** any mask 1 to 14 and any time. An empty record, a
  delimiter that is neither 7, 8 nor 9 U long, or idle inside the body ends the frame for good.
- **k = 8 and 9 in a receipt** make it invalid, as they are "for request repairs".
- **Damaged records are counted only after the repairs**, so a frame may send more than 33 records if
  33 or fewer remain.
- **Bad, late or missing receipt:** the state stays as it was after the request.

## What I ran

All with the delivered file (SHA-256 `04dade77...2f182`). Requests in one run: 40, "stress" 24, "damage" 68.

| Test | Runs | Passed |
| --- | ---: | ---: |
| Forty mixed requests, 1 to 32 bytes (`test_candidate.py SEED MODE PHASE`), one with Verilog | 11 | 11 |
| `stress`: 32-byte requests and answers from the shortest and longest records, one with Verilog | 4 | 4 |
| `damage`: 17 kinds of damage twice each, a good request after each, one with Verilog | 5 | 5 |
| `rough`: also receipts that are missing, wrong, damaged or late, and pauses up to 5 ms | 2 | 2 |
| The repository's `bench.py`, three with Verilog, see below | 13 | 13 |

They cover varying, shortest and longest times. The worked exchange of the sheet passes too.

For the last line I described this sheet in the format of `verif/invented/practice/hidden`, in a copy
outside the repository, so that the practice requester and judge could be used. That description
is mine and may differ from the sealed one. It is not in the zip.

Calculated, not simulated: all 256 bytes decode, and of all 3.2 million lists of 1 to 6 skips no
illegal one within the code's 12 terms can pass as a byte.

Failures on the way, all repaired before the final runs: an answer that ran dry when all its records were short, a
request missed after a silent one, after idle inside a frame and after a lone leader.

## What does not work

1. **Times just over the 100 ns.** The chip looks every 41.7 ns and does not use the U of the frame.
   Every legal time is accepted. A wrong one can also be, if U is near an end of its range and the
   time is only a little more than 100 ns outside:

   | Wrong time of | can be accepted up to this far outside |
   | --- | ---: |
   | runs with k = 1, 4, 5, 6 | 103, 110, 111, 103 ns |
   | delimiters 7, 8, 9 | 136, 138, 149 ns |
   | closing mask, too short | about 117 ns |

   The likeliest case for a run: k = 5, U = 300 and exactly 1655 ns, accepted about 3 times in 10. So a damaged
   request of this kind could get an answer. My test keeps its wrong times clear of these zones.
2. **A receipt that starts too early** (before 800 ns) is not noticed. Too late is: 12400 ns was always
   accepted and 12500 ns always refused.
3. **Rearming comes early,** after about 10 to 20 us of quiet and not 22 us. A request after a
   shorter pause than the sheet allows would be answered.
4. **Very long damaged records:** 12 runs of 1 U in a row were fine, 14 were not (8 and 10 with runs of 250 ns).
   A legal record has at most 6.
5. **82 lists of skips that run past the last term** would pass as a byte if their check digits fit as well.
6. **On a real board:** machine 0 compares all 16 input pads. The model and the replay show 0 on the
   pads of the SPI port, a board would not, so SPI traffic could look like a change of the wires. And the
   three parts of a byte follow each other clock by clock on the pads: a real processor would need a
   capture unit for them.

## How to run the test

    make -C verif/replay                                    # only for the Verilog
    MIMIC=/path/to/mimic python3 test_candidate.py          # eight runs
    MIMIC=/path/to/mimic python3 test_candidate.py damage 48 min 9
    INVENTED_VERILOG=1 MIMIC=/path/to/mimic python3 test_candidate.py 59 vary 20
