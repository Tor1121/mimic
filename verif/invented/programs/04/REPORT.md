# Program 04: Dewpath

The chip answers alone (`ALONE = True`). The processor loads it in `setup` and does nothing afterwards.
Every test I ran on the delivered program passes. I know of nothing that does not work.

## What the chip does

| Machine | Work |
| --- | --- |
| 0 `wire` | Measures every run to the clock, checks that it is a whole number of units, and counts the 50 us pause from the last edge of anybody |
| 1 `parse` | Checks leader and gap, turns runs into bits and bytes, finds the end, checks that no byte is unfinished |
| 2 `sums` (2 pages) | Adds up the low and the high nibbles while the bytes arrive. At the end it makes both check bytes from them |
| 3 `keep`, `check`, `send` (3 pages) | Exchanges the nibbles and writes the answer into the store, compares the check through a table, checks for 2 to 33 bytes, sends |

The queues between the machines are linked inside the chip. The upper half of the store holds the
pages, the lower half two tables of 256 words and up to 64 words of answer.

Three facts make it small. The runs of a byte are its bits, lowest first. All limits lie on one grid of
52.8 clocks, so one loop measures every run. And the sum of the exchanged bytes needs only
the two sums of nibbles that the request's own check needs, so nothing is added twice.

The answer is sent with times inside the limits, not on them:

| | Allowed, ns | Sent, ns |
| --- | ---: | ---: |
| start after the request | 12000 to 30000 | 15270 to 17791 in all runs |
| leader | 9900 to 10200 | 10021 |
| gap | 3300 to 3600 | 3437 |
| 1 unit | 1100 to 1400 | 1229 to 1250 |
| 2 units | 2200 to 2500 | 2333 to 2354 |
| seal | 13200 to 13500 | 13375 |

## What the processor does

Before power-up: it writes tables, pages, programs and settings. After power-up: nothing. `serve` returns at once.

## What I decided where the sheet was open

- **Between a limit and 100 ns outside it** the chip may do either. It takes runs up to about 80 ns too
  short or 50 ns too long. From 100 ns outside on it refuses. The same holds for the pause: 49900 ns are too short, 50000 are enough.
- **Any wrong run ends the message.** The sheet lets a damaged frame go on until its seal. It must get silence
  either way, so the chip stops listening at once and waits for 50 us of high.
- **"Ignore further input on that turn"**: after any seal, good or bad, nothing counts until a pause of 50 us. If a
  requester pulls the wire low after a valid seal, against the rules, the answer is still sent.
- **Pause after power-up**: it is counted from the moment the wires have power, although the machines start a little earlier.
- **"Exchange the two nibbles in each byte"** at the top of the byte rules names the operation. It is no step of the
  packing: the worked exchange (35 CA with check 58) shows the bytes unchanged on the wire.
- **More than 33 coded bytes, only one, or none**: silence. The chip goes on counting, so a longer frame cannot wrap around into a good one.

## What I ran

Python 3.13, Verilator 5.020, always with `INVENTED_VERILOG=1` after `make -C verif/replay`. The Verilog was
identical on every clock of every run.

1. `python3 test_candidate.py`: 51 of 51 runs pass, 4965 messages, 59.8 million clocks, phases 0, 7, 14 and 20,
   with varying, shortest and longest times.

   | Test | Content |
   | --- | --- |
   | `example` | the worked exchange |
   | `forty` | 40 requests, 12 damaged in four ways, two of 32 bytes; every mode at every phase |
   | `lengths` | 0 to 36 coded bytes, 71 coded bytes, 32 times 00, FF, 0F, F0 |
   | `single_bytes` | all 256 bytes, all eight single-bit errors of a check |
   | `limits` | eleven places at both limits and 100 ns outside |
   | `other_units` | whole units, but the wrong number, at twelve places |
   | `wrong_run` | a run of 300, 700, 1800 or 2900 ns at every place |
   | `broken` | the message breaks off after every low, or with a low of 20 to 300 us |
   | `late_ends` | lows from 250 ns to 23 us as the last run, then the shortest pause and a leader at or outside a limit |
   | `power_up` | a message 49900 ns after power-up, then a good one |
   | `spikes` | 250 ns pulses inside runs |
   | `pauses` | pauses from 50 us to 2.5 ms, second messages after 3.3 to 49.9 us, an answer sent as a request |

   After each kind of damage follows a good message, mostly after exactly 50000 ns.
   The judge sees the wire only and checks every edge of the chip against the sheet.
2. The repository's own `bench.py`: 18 of 18 runs pass (8 varying, 5 shortest, 5 longest, 11 different phases). For it I wrote
   Dewpath as an entry for the practice test's engine, from the sheet. That is a stand-in, not the hidden test, and it is not in this zip.
3. Machine 0 alone, with runs of every number of samples around each limit, to see its windows exactly.

The tests found four faults on the way, all repaired: a word lost after a good message, a pause counted up to four clocks late
after a seal of 13600 ns, a message lost after a damaged one that ended in the third group of a byte, and a chip that was ready 125 ns
too early after power-up.

## What does not work

Nothing known. Two remarks:

- The programs of machines 0, 1 and 3 (`send`) fill all 32 words. A change of the protocol would need another page there.
- All runs are simulations: the Python model and the Verilog. Real edges, noise and a clock that is off were not tested.

To run the test: `python3 test_candidate.py --repo PATH_TO_mimic`, about 45 minutes on two cores. With names of tests, only those
run; `--full` runs every test in every mode at every phase.
