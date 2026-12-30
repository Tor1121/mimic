# Program 02, Sandglass

**The chip does everything alone.** `serve` is empty and `candidate.py` says `ALONE = True`. Every trial
passed, on the model and on the Verilog. Two small limits are listed under "What does not work".

## What the chip does

| Machine | Work |
| --- | --- |
| 0, highs | Counts the leader, measures the gap and every high (2 U or 5 U), makes bits and words. At the end of the seal it asks machine 3 whether all lows were right |
| 1, bytes | Checks the range of the leader, unpacks bytes, refuses a frame that ends inside a byte, and keeps `c - x[0] - sum(x)` |
| 2, answer | Writes the bytes into the store, counts them (1 to 32), checks `c`, calculates the check byte of the answer, waits, and sends |
| 3, lows | Counts the leader, measures every low (U) and the seal (12 U), and finds the 50 us of idle |

Machines 0, 1 and 2 change pages of the store: 17 pages in one half. The other half holds a table of 256
words (`3b` and `2b - 3`) and the bytes of the request.

- **The limits move with the leader.** U is a leader's length divided by 8, so machines 0 and 3 both
  count the leader and keep the count. They make U, 2 U, 5 U and 12 U out of it with loops of different
  length and look at the wire on exactly the first and the last clock that is allowed.
- **The check of the answer needs no second sum.** If the request is right,
  `255 - c' = c + 2 x[0] + n + 3 - 2 x[-1]` modulo 256. Machine 2 calculates `c + 2 x[0]` while the rest
  arrives.
- **The answer** is `255 - x` from the last byte back to the first, read out of the store. Its leader is
  490 clocks (U = 1134 ns), and its runs are 61, 116, 279 and 660 clocks. All of them lie near the
  middle of what is allowed.
- **The turn** was between 14.4 and 27.9 us in the trials. The sheet allows 12 to 30.

## What the processor does

Before power: it loads the programs, the pages and the table. After that nothing.

## What I decided where the sheet was open

1. **"Reverse the byte order and complement each byte"** on page 2 describes the operation, not the
   packing. The worked exchange settles it: 92 35 CA is on the wire in this order and not complemented.
2. **After any fault the frame is dead** until 50 us of idle, also when a right seal follows. The sheet
   says that such a seal closes the reception even if the frame is invalid, and the result is the same:
   silence, and nothing is accepted before the next full idle.
3. **Idle means that both pins are high.** So the time begins again with the last edge of the answer.
4. **The bounds between legal and illegal.** The tests keep 100 ns from every limit, and the chip sees an
   edge up to 42 ns late. So each bound lies inside these 100 ns, and every legal duration is accepted.
   This is the most that can be outside and still be accepted, calculated for every leader and every
   alignment of the clock:

   | Run | Below | Above |
   | --- | ---: | ---: |
   | Leader | 49 ns | 44 ns |
   | Gap after the leader | 92 ns | 92 ns |
   | Low, U | 67 ns | 93 ns |
   | High, 2 U | 92 ns | 71 ns |
   | High, 5 U | 96 ns | 97 ns |
   | Seal, 12 U | **166 ns** | **199 ns** |

5. **Idle of 49 900 ns** is refused, 50 000 ns is accepted, also from power-up.

## What I ran

All with the final program.

| Trial | Result |
| --- | --- |
| The worked exchange of the sheet, and its printed answer through the decoder of my test | pass |
| 14 runs of 40 requests with the Verilog, phases 0 to 20: 6 with varying times, 3 all shortest, 3 all longest, 2 with a mixture of both ends | 14 of 14 pass, identical on every clock (1.4 to 1.6 million a run) |
| 18 kinds of damage, each followed by a good request exactly 50 000 ns later, with times shortest, longest and mixed, with the Verilog | pass |
| 30 leaders from 8800 to 9351 ns, runs at both ends of their range, and runs 100 ns outside, with the Verilog | pass |
| 32 bytes at the fastest speed: 00, 80, C0, E0, FF, with the Verilog | pass |
| The idle limit: 49 900 and 50 000 ns after seven kinds of damaged frame and from power-up, six alignments each, model only | pass |
| Another request, or noise, on A during the turn and the answer, model only | pass, the answer is not disturbed |
| Random requests, model only, at random phases | 650 legal ones: all answered right. 2368 damaged ones: all silent. 87 with a pulse on B: 5 answered (see below) |

Every answer was judged from the wires alone, by a decoder written from the sheet with the exact limits.
The requester and the decoder are in `test_candidate.py`. The idle and the random trials used a faster
bench of mine around the same model. It is not part of the delivery.

The run of 40 is built like the brief describes it: 28 good requests from 1 to 32 bytes and 12 damaged
ones. I read the tests of the practice protocols to see how damage is made there.

## What does not work

- **A wrong seal can pass up to 199 ns outside its limit** (table above). 12 U makes a leader that is seen
  one clock late into one and a half clocks, so no 48 MHz device can place this bound within
  100 ns for every alignment. Mine is wider than the best possible, because I preferred to accept
  every legal seal. At 200 ns or more outside, it is refused.
- **A pulse on B by the requester** can go unnoticed: a low on B alone, 1100 to 1468 ns long and in the
  middle of a high of 5 U on A. Then the request is answered. The sheet forbids the requester to touch B.
  Other traffic on B that I tried (a frame on the wrong wire, both wires low) gets silence.
- **Not tried:** real hardware.
