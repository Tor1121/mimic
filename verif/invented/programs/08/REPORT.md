# Report 08: Ochre Bell

The chip answers alone. `setup` loads it, `serve` returns at once and the processor does nothing
after that (`ALONE = True`). Every test I ran passes, on the model and on the Verilog. I know of
nothing in the sheet that does not work.

## What the chip does

| Machine | Program | Job |
| --- | --- | --- |
| 0 | `body` | Measures every pulse, gap and seal. Turns each pulse into a two-bit group. |
| 1 | `bytes` | Makes bytes of the groups, checks that they are whole, adds them up. |
| 2 | nine pages | Keeps the bytes in the store, checks length and check byte, sends the answer. |
| 3 | `guard` | Finds 50 us of idle, measures the leader, watches the mask of every pulse. |

The four pads are inverted on the way in. One pin match says "all four released", the other "only
A is low".

**Runs.** The limits in clocks (20.83 ns) lie between the legal range and the tested damage:

| Run | Legal, clocks | Damage begins at | Accepted |
| --- | --- | --- | --- |
| Gap | 52 to 68 | 48, 72 | from 49 to 51, up to 69 to 71 |
| k = 1 | 52 to 68 | 48, 72 | 50 to 70 |
| k = 2 | 105 to 120 | 101, 124 | 103 to 121 |
| Leader | 422 to 437 | 418, 441 | from 420, up to 438 or 439 |
| Seal | 633 to 648 | 629, 652 | 631 to 649 |
| Idle | 2400 and more | 2396 and less | from 2398 or 2399 |

**Masks.** During every pulse machine 3 compares all four wires every two clocks. A mask other than
A alone or B alone, or a change from one mask to another without a release, spoils the frame.

**Arithmetic.** Let b be the coded frame, n the payload length and m = (n + 1) // 2 the place of the
check. Subtracting the position from every byte lowers the check by 3n(n - 1)/2. So the answer
is the request with something taken off each coded byte:

- 2i before the check
- 3n(n - 1)/2 at the check
- 2(i - m - 1) + 1 after it

The chip stores b[i] - 2i + 128 as each byte comes. After the seal it checks
c = sum(x) + x[-1] * n with one table for the products and counting loops for the sums. While it
sends, two table look-ups per byte give the wire and length of the four pulses. The questions to the store run
ahead of the pulses, so all of this fits into one gap.

**Answer.** All its runs are near the middle of their ranges:

| Run | Sent, ns |
| --- | --- |
| Leader | 9979 to 9980 |
| Gaps | 1145 to 1250 |
| k = 1 | 1229 to 1230 |
| k = 2 | 2333 to 2334 |
| Seal | 13354 to 13355 |

The start depends on the bytes, because the sums are counted. Seen in the suite: 13.9 to
22.6 us after the request. Calculated from the loop lengths: never outside 13.4 to 23.2 us. The sheet
allows 12 to 30 us.

## What the processor does

It loads programs, tables and settings in `setup`. After power-up it does nothing: no SPI transaction, no
interrupt, no output pad.

## What I decided where the sheet was open

- **Wires C and D during a request.** The sheet says that a request uses A and B. A request during
  which C or D is low has a mask that does not exist, so it gets silence.
- **Two wires that change almost together.** "Apply each mask at once" is taken literally: a mask
  that is there for two clocks or more counts.
- **An invalid frame without a legal seal.** Nothing closes it, so everything up to the next 50 us
  of idle belongs to it. It gets silence, also if it contains a complete good frame.
- **An invalid frame with a legal seal.** It is closed. Further input gets silence until 50 us of idle.
- **Traffic between a good request and its answer.** It is ignored ("Ignore further input on that
  turn"). The answer is sent as usual.
- **After the answer.** The 50 us count from its last edge, as for every other edge.
- **Durations less than 100 ns outside a limit.** INTERFACE.txt leaves them open. The table above
  says what the chip does.
- **"Initialize s", `initial s = None`.** There is no state. Nothing is kept between messages.
- **More than 33 coded bytes.** Silence, whatever the number of bytes.

## What I ran

`test_candidate.py` holds a requester, a decoder and a judge written from the sheet. The judge looks
at the wires only: every duration, the start of the answer, every byte, silence where it belongs,
and 250 ns between edges of a wire. The worked exchange of the sheet is a test of the requester itself.

| Run | Result |
| --- | --- |
| Suite: 42 runs, 1,788 requests, phases 0, 3, 7, 11, 14, 20, model and Verilog together | all pass, no clock differs |
| Eight more runs with `INVENTED_VERILOG=1` at phases 0, 5, 7, 9, 13, 14, 17, 20 | all pass, no clock differs |
| `pytest test_candidate.py`, eight tests, model only | all pass |
| The check arithmetic outside the chip: 60,000 random frames, each also damaged, and all 255 wrong checks for every length | right |

One suite run contains, for six seeds:

- 40 requests like the announced test, with varying, shortest and longest times
- every length from 1 to 32
- the longest messages at full speed with the bytes that leave the least time
- every run at both limits, and 100 ns outside them
- 20 kinds of damage, each followed by a good message

The damage: wrong check, wrong leader, leader on B, frame cut short, missing groups, wrong gap, wrong pulse,
wrong seal, seal on A, both wires low, C or D low, mask changed inside a pulse, missing gap, 34 and
more bytes, one byte, no byte, a seal alone, a wire stuck low for 60 or 120 us, more traffic after
the seal, and a good frame after only 49.9 us of idle.

Three further tests in the pytest selection: pauses up to 5 ms, traffic before the answer, and the worked
exchange.

No file of the repository was changed. `make -C verif/replay` only added its build directory.

To run it again, set `MIMIC` to the repository, or put the files beside a directory `mimic`:

    MIMIC=/path/to/mimic python3 test_candidate.py --suite
    MIMIC=/path/to/mimic INVENTED_VERILOG=1 python3 test_candidate.py --seed 7 --mode min --phase 14

## What does not work, and what was not tried

- Nothing known fails.
- The hidden test itself was not available. My damage may differ from its damage.
- An extra mask that lasts less than two clocks (42 ns) can be missed. The sheet and INTERFACE.txt
  do not ask for more.
- The timings are for a chip clock of 48 MHz.
