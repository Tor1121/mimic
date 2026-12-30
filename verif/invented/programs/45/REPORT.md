# 45 Elm Lantern: report

**It works in every test I ran.** The chip deals with the wires and the processor with bytes.
It is not a program without the processor: `ALONE` is not set.

## What the chip does

Everything with time or with a wire in it.

| Machine | Job |
| --- | --- |
| 0 `frame` | Measures the leader (3600 to 3719 ns) and keeps its length in five steps, because U follows from it. Measures the gap and every delimiter with that U. Says 7, 8, 9 or "dead". |
| 1 `classes` | Follows the four wires with `mov pc, pins`, one jump a clock, and makes two signals of them: "all low, or none" and "mask 5 to 8". They travel through the CRC unit's status pins. Times 22 us of idle. Its page `encode` turns bytes into masks and widths for the answer. Its page `receipt` ends our closing mask and times the start of the receipt (800 to 12400 ns). |
| 2 `runs` | Looks up each run in a table in the store (state and mask give the next state and the time to look). So it checks the masks, the widths 1 to 4 and the fifth width, 1+sum%6. Measures the closing mask. Its page `send` makes every change of the answer: leader 177 clocks, unit 15 clocks, close 203 clocks. |
| 3 `symbols` | Takes one symbol a run (mask less 1), checks that a record has exactly five runs and a leader or close exactly one, and pushes one word for each record and each pause. |

A word for the processor holds the symbols of a record that has ended, or the one symbol of a
leader or closing mask, and the chip's verdicts: the record was good, the delimiter was longer than 7
or 8, leader, gap and delimiters so far were legal, a pause (not a record), the closing mask had its
legal time, 22 us of idle came before this leader, the leader came in the receipt's window.

## What the processor does

- keeps the list of records and carries out the repairs (7, 8, 9)
- picks the data bits out of the symbols, undoes the XOR of the byte code, checks `c`
- checks which leader and which closing mask it was, by their symbols
- calculates `y`, `z` and the state
- sends, for each coded byte of the answer, its four pairs of bits, each with the number from 0 to 13
  that its mask is turned by. The chip calculates the masks and the width of the fifth run from that.

It never gets a duration, a count or a wire to look at, and it reads no register but the queue and the
status byte. It uses the interrupt pin and SPI, not pads 12 to 15.

## What I decided where the sheet was open

- **Answer time.** The chip starts as soon as the first masks are ready, and never before 2.1 us (it has
  to change a page first). That is legal for every T. It was 8.9 to 9.5 us in ordinary traffic.
- **Damaged records.** Any number of runs on masks 1 to 14, of any length, may stand in a record that a
  repair removes later. Mask 15 with a wrong length, idle, and a delimiter with no run before it are
  framing errors that no repair removes.
- **Repairs in a receipt** make it invalid ("for request repairs only").
- **A frame ended by the wrong closing mask** has not closed. It is then an idle inside the frame: silence.
- **Only a leader directly after 22 us of idle** can begin a request. After a request that failed,
  everything is ignored until then.
- **A late, early, damaged or wrong receipt** changes nothing. The state after the request stays.

## What I ran

`test_candidate.py` holds a requester written from the sheet. It shares no code with the candidate,
judges each answer to the nanosecond and sends the receipt only for a right one.

| Run | Result |
| --- | --- |
| 80 runs chosen at random, model and Verilog side by side, phases 0 to 20, times varied, shortest or longest | 80 of 80 right, no clock differs |
| of these: 30 like the real test (40 requests, 1 to 32 bytes, 12 damaged) | all right |
| 10 with every kind of damage I could think of (35), a good request after each | all right |
| 10 with every kind of missing, late, early or wrong receipt | all right |
| 10 with 32 bytes as fast as possible, 10 with rows of repairs, 10 with pauses of 22 to 90 us | all right |
| The worked example of the sheet, with its times | right |
| `pytest test_candidate.py` on the model | 10 passed |

Some of the damage is harsher than the sheet allows a requester (runs of 200 ns).

I also moved every limit a clock at a time on the model (edges exactly on clock edges): leader, gap,
delimiters 7, 8 and 9 for each leader length, all five runs at each width, close, receipt start, idle.
In each case every count of clocks that a legal duration can give was accepted and every count that a
duration 100 ns outside can give was refused, with the exception below.

## What does not work, or only just

- **Rearming a little early in one case.** After a request that breaks off *after its gap*, a new request
  is already accepted after about 21.3 us of idle, not 22 us. At power-up, after a closed frame, after an
  exchange and after a frame that breaks off in its leader, the limit is right (between 21.9 and 22.0 us).
  A request that keeps the 22 us is always accepted.
- **Storms of repairs.** A long row of damaged records of one shortest run each arrives nearly as fast as the
  processor can read. The answer then starts later, up to 11.6 us in my tests of up to 25 in a row. A much longer
  row could make it too late.
- **Real wires.** The program expects the four wires to change in the same clock, as they do in these tests.
  On a board, edges of one mask change that arrive some clocks apart would look like an extra run.
- **Pads 4 to 7** must read low (pad 4 is part of the jump address of machine 1). On a board, tie pad 4 low.
