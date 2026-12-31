# Program 23: Chalk Garden

The chip answers every request of the sheet correctly in everything I ran. It needs the
processor for the check byte and the operation, so `ALONE` is not set.

## What the chip does

- **Machine 0, judge.** Measures every low and every high to two clocks and looks each one up
  in a table in the store: is this duration legal at this place of the frame, and what comes
  next? The table has eight states: leader, gap, first low or seal, first high (two states, after
  a short and after a long low), second low (two states) and second high. So a wrong leader, gap,
  run or seal, a second low that does not complement the first, and a seal inside a group all end
  the message. After that, and after a seal, it listens again only after a full pause.
- **Machine 1, bytes.** Collects three bits a group (first low, first high, second high), checks
  that the two highs complement each other, packs four groups into a byte and gives it to the
  processor. It gives two signs as well: START after a right leader, END after a right seal that
  came exactly after a whole byte. On END it also tells machine 2 that an answer is due.
- **Machine 2, answer.** Waits, then makes every edge of the leader, the gap, the groups and the
  seal. It turns each pair of bits into its four runs itself. If its queue is empty when the
  wait is over, it stays silent.
- **Machine 3, pause.** Finds 20,000 ns of high. It also changes the level of pad 12 once when a
  low has become longer than any run inside a byte (a leader or a seal has begun).

## What the processor does

It receives whole bytes and the signs START and END through the queue, and the sign on pad 12.
At the pad 12 sign it reverses the bytes, checks length and check byte, calculates the answer
and puts it in the queue. A header word chooses T (0 or 3500 ns), and each byte has its bits
spread in a fixed way. It keeps the state, and takes over the new one only at the sign END. If
START comes without an END before it, it throws away the prepared answer.

It sees no level, duration or count. Pad 12 only changes once per event. It does not follow the
wire and does not show when the low ends. The processor uses `desk.run`, the interrupt pin, pad
12 and SPI, and reads only the queue of machine 1, a configuration register when it empties the
answer queue, and the fill level of the queues.

## The answer's times (48 MHz, measured on the wire)

| | Sheet, ns | Chip, ns |
| --- | ---: | ---: |
| Leader, k=9 | 5850 to 6000 | 5916 to 5917 |
| k=1 | 650 to 800 | 708 to 709 |
| k=2 | 1300 to 1450 | 1375 |
| Seal, k=12 | 7800 to 7950 | 7875 |
| Start, even length | 3100 to 4600 | 3756 to 3808 |
| Start, odd length | 6600 to 8100 | 7258 to 7309 |

The processor can be 150 clocks later than it is and every answer is still right. At 250 clocks
later the answers fail.

## What I decided where the sheet was open

- **Tolerance when receiving.** The limits for received runs lie about 50 ns outside the sheet's,
  in the middle of the 100 ns the tests leave free. Durations in that zone may go either way.
- **The pause.** The chip rearms between about 19,920 and 19,980 ns, depending on the phase. So
  20,000 always counts and 19,900 never does.
- **After an error the rest of the turn is ignored**, not only after a legal seal. A complete good
  message that follows a broken one after less than 20,000 ns gets silence, because the sheet
  abandons an unfinished frame only after that idle time.
- **When the state changes.** At the END sign, which is the end of the valid request, whatever
  happens to the answer.
- **Lengths.** The chip does not count bytes. The processor refuses fewer than 2 or more than 33.
- **A stuck low** never rearms the chip. It must see a full pause after the release.

## What I ran

Everything below ran on the delivered `candidate.py`, unless it says otherwise.

| Run | Result |
| --- | --- |
| `test_candidate.py`, 20 tests, with `INVENTED_VERILOG=1` | all pass |
| `bench.py`, 15 runs of 40 requests (9 varying, 3 shortest, 3 longest), random seeds and phases, with the Verilog | all pass, every clock the same |
| `bench.py`, 20 more such runs at 20 phases, on the version before a clean-up that removed an unused branch in `serve` | all pass, every clock the same |

`bench.py` needs a hidden test, which I do not have. I put my own description of this sheet into
a copy of the practice test's engine. Both that and my own test follow my reading of the sheet, so
they cannot show a misreading that both share. The worked exchange on the sheet is the check on
that: it gives the request's length and the answer bytes printed there.

`test_candidate.py` covers

- the worked exchange, and runs of 40 requests in all three timings at seven phases, with lengths
  from 1 to 32 bytes
- each run of a frame too short and too long, each followed by a good message
- a break after each low run, each followed by a good message
- halves of a group that do not complement each other, missing and extra groups, 0, 33 and 70
  payload bytes, wrong seals, split runs, pauses of 3, 12 and 19.9 us inside a message, whole
  messages inside the turn of a broken one, and a pause of 2 ms
- all-zero and all-255 payloads from power-up, and the longest messages one after another
- messages in which the bytes so far already have a right check byte

These tests found one fault, now corrected: a flag stayed up when the highs of a group did not fit
and the seal came later, and the next message was lost.

## What does not work

- It does not work without the processor.
- I know of no request that gets a wrong answer.

## How to run the test

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py
    MIMIC=/path/to/mimic python3 test_candidate.py vary 1 0
