# Program 21, Silver Loom

It works with the help of the processor. `ALONE` is not set: the processor calculates the check and the
permutation. Every run of 40 requests that I made with the delivered file passed, on the model and on the
Verilog, apart from a few in a sweep whose stimulus my copy of the judge does not allow (see "What I ran").

## What the chip does

| Machine | Job |
| --- | --- |
| 0 judge | Looks at both wires every other clock, notices every change of the mask, and measures every run anew. After each run it looks up the class of U (from the leader) and the length in the store (2,048 bytes, written in `setup`). The answer is: legal, legal leader, legal seal, or dead until the next 20 us of idle |
| 1 digits | Tells 1, 2, 3 and 4 units apart, undoes the XOR of a group with a constant of 32 bits, checks that the masks come in the order 1 2 1 0 and that the third run has 4 - v%4 units, makes bytes, and notices a seal inside a byte |
| 2 pause | Finds 20 us of idle to the clock. Declares a message void if anything in it lasts longer than about 9.9 us. During an answer it loads two other pages and turns each byte into the lengths of its runs, XOR included |
| 3 answer | Measures the delay from the end of the request, and makes every change of the answer |

The answer uses a leader of 289 clocks (6,020 or 6,021 ns, so U = 668 or 669), runs of k * 32 clocks plus 1 or 2,
and a seal of 387 clocks.

## What the processor does

It gets from the chip:

- "a new message begins" (a word of ones in the queue of machine 1)
- bytes. The queue's word has the eight bits in the fixed order `32 1 32 1` of the two halves, low pair first,
  with a constant 1 after each half. The processor only rearranges them
- "the message was right on the wires and its bytes were whole" (pad 13)
- "something in it was far too long" (pad 14)

It checks the length and c, keeps `s`, calculates y and its c, and gives the chip the bytes of the answer, the
number of groups, and T as one of four numbers. For a bad check it does nothing, and the chip stays silent. It
reads no register, only the queue, the status byte (is there room for a byte?), the interrupt pin and pads 13, 14.

Its word that there is an answer reaches the chip 92 to 93 clocks after the end of the request. Machine 3 looks
for it about 13 clocks later. The answer starts 837 to 895 ns after the earliest legal time, in a window of
1,600 ns.

## What I decided where the sheet was open

1. **Durations that depend on U.** The chip sees an edge up to a clock late and looks every other clock, so it
   knows U and a length only within a range. It accepts a run if any length in its range is legal for any U in its
   range. A legal message is therefore never refused for this reason, and a wrong one close to a limit can pass.
2. **Idle between 19,900 and 20,000 ns**: the threshold lies between them. Power-up counts as an edge at 0.
3. **After an error** the chip ignores everything until 20 us of idle. That is the same as the sheet's "closes
   reception", because an answer is impossible either way.
4. **State.** `s` changes when the request has been found valid, also if the answer were lost.
5. **A seal must be 7,800 to 8,430 ns and k = 12 for the U of this message.** Both are checked, the second as
   closely as item 1 allows.
6. **A frame without bytes, or with 34 or more**, is invalid.

## What I ran, with which result

All on the delivered `candidate.py`, unless it says otherwise. "Verilog" means `INVENTED_VERILOG=1`: model and
Verilog agreed on every clock. I built the Verilog replay in a copy of the repository.

| What | Result |
| --- | --- |
| `test_candidate.py`, 23 tests, Verilog: the printed exchange, six runs of 40 requests (vary, min, max; phases 0, 3, 7, 11, 14, 20), every length 1 to 32, ten kinds of damage each followed by a good message after exactly 20 us, every U from 650 to 690 with runs at both limits, idle of 19,900 and 20,000 ns, wires that hang low | all passed |
| 14 runs of 40 requests with a second requester, Verilog, phases 0 to 20, vary, min and max. It has the form of the hidden test of the practice pair, with this sheet's rules filled in by me, and it was run by `bench.py` | all passed |
| 32 runs of the same kind on the model, with random values for the illegal length and the unknown leader | 28 passed. In 4 the judge stopped with "extra leader" before it compared answers: the damaged request itself held a run of 5,850 to 6,218 ns on the answer's wire. That is a stimulus this judge does not accept, so these 4 runs say nothing |
| 500 messages with every run at or near a limit | all answered correctly |
| 3,520 frames with runs deleted, doubled, swapped, split, lengthened or on the wrong mask, compared with the frame rules without the check | no difference, if limits are taken with a tolerance of 100 ns |
| First request at 19,900 and at 20,000 ns, each at all 21 phases | 0 and 21 answers |
| One run 100 ns outside the limit for its U, 373 messages | see the next section |

Earlier versions failed some of the frames with changed structure. I rebuilt machines 0, 1 and 2 because of that,
and repeated the tests with the delivered version.

## What does not work

- **A limit that depends on U is not exact at 100 ns.** With one run exactly 100 ns outside the limit for the
  message's own U, the chip still answered:

  | Run | Answered |
  | --- | --- |
  | leader, idle, 1 or 2 units | 0 of 216 |
  | 3 units | 2 of 64 |
  | 4 units | 0 of 42 (earlier versions: a few) |
  | seal | 10 of 51 |

  At 115 to 150 ns outside it still answered some wrong seals (8 of 74), at 200 ns none (0 of 31). For the seal
  this cannot be cured fully at 48 MHz: one clock of doubt in the leader is up to 31 ns of doubt in 12 U on each
  side, before the seal itself is measured. A length that is wrong for **every** U was always refused.
- **Very short runs.** A mask that lasts less than about 270 ns directly after another change can be missed. The
  runs beside it are then too short as well, and I found no such frame that was answered.
- **Built for this processor.** The word that starts the answer has 13 clocks to spare. A processor that needs
  more than about a quarter of a microsecond longer to react would be too late, and the chip would stay silent.
- **Two pads are used as constants.** Two programs jump to an address read from the pins. They need pads 2 and 3
  high and pads 4 and 5 low, as in the test bench.
- Not tried on hardware, and no answer without the processor.
