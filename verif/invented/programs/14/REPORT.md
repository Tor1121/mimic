# 14, Brass Orchard: report

The program works in everything I ran, on the model and on the Verilog. It uses the processor
for bytes, so it does not claim `ALONE`. Nothing is known to be wrong with it in the test's setting;
limits are listed at the end.

## What the chip does

Four machines, no pages, the store is not used.

| Machine | Job |
| --- | --- |
| 0 `watch` | Checks the leader (mask 1, 8 units). Then flags every run, of any mask, that is shorter than a unit. |
| 1 `body` | Follows the four runs of each bit with an upper limit on each. A mask 3 of one unit must be followed by the other value, one of two units by the same value; anything else ends the message. Makes bytes. Measures the seal and checks that no byte is unfinished. |
| 2 `answer` | Waits a fixed time after the end, takes the verdict and four bytes from its queue, and makes every edge of the answer. It works out the masks and the lengths from the bits. |
| 3 `pause` | Finds 20 us of idle, always running. Also says when a run that began after idle is not mask 2 all the time (for the seal). |

A message counts as properly ended only if the leader, every run, the order of the masks, the
seal, the release from the seal and whole bytes were all right. Otherwise the chip stays silent and waits
for the next 20 us of idle.

## What the processor does

It gets from the chip: a word "a message begins", the bytes with their bits inverted, and pad 12 "the message
ended properly". If a message breaks off inside a byte at a good seal, one word with the unfinished bits
also arrives; no "ended properly" follows, and the word is thrown away. The processor inverts the bytes,
reverses their order, checks the count (2 to 33) and the check byte, keeps `s`, and sends either "silence"
or "answer" with the four coded bytes. It gets no level, no duration and no count, and it times nothing:
the answer starts at the same moment as long as the verdict comes in time, and it comes about 2 us early.

## Numbers

| | Sheet | Sent |
| --- | --- | --- |
| Start of the answer after the request | 4000 to 12000 ns | 5000 to 5020 ns |
| Unit run | 650 to 800 | 666 to 730 |
| Double run | 1300 to 1450 | 1375 |
| Leader | 5850 to 6000 | 5916 to 5917 |
| Seal | 7800 to 7950 | 7875 |

Received lengths in whole clocks, as the chip sees them. A legal length can appear as any number in the
second column, a length 100 ns outside as the third or beyond.

| Run | Accepted for certain | Refused for certain |
| --- | --- | --- |
| Unit | 31 to 39 | up to 27, from 43 |
| Double | 62 to 70 | up to 58, from 74 |
| Leader | 249 to 257 | up to 245, from 261 |
| Seal | 374 to 382 | up to 370, from 386 |
| Idle | from 960 | up to 956 |

## What I decided where the sheet was open

- **Answer pins.** "Answer pins are BA" means that mask 1 is wire B and mask 2 is wire A in the answer. The
  worked exchange shows the same.
- **Order of the bytes.** The check uses the index in the payload, not on the wire: `j` = 0 is the byte
  that arrives last before the check.
- **Durations between a limit and 100 ns outside it** may be accepted or refused, as INTERFACE.txt allows.
- **Seal released to another mask than 0**: not a closure, so silence.
- **A frame that starts after less than 20 us of idle**: ignored, whatever it holds. It belongs to the old turn.
- **An early exact seal** closes the turn, also if the message was invalid. What follows is ignored.
- **State** changes at the end of a valid request, also if the answer were lost.

## What I ran

All on the delivered `candidate.py`. "Verilog" means `INVENTED_VERILOG=1`: model and Verilog were identical on
every clock of all 13 runs, about 9 million clocks.

| What | Result |
| --- | --- |
| The worked exchange of the sheet | right |
| The repository's `bench.py` with the practice generator and judge, to which I added this protocol: 3 varying, 1 shortest, 1 longest, 40 requests each, phases 2, 10, 19, 6, 15, Verilog | 5 of 5 pass |
| `test_candidate.py` `plain`: 28 good and 12 damaged requests, varying, shortest, longest, phases 4, 16, 1, Verilog | 3 of 3 pass |
| `nasty`: 37 kinds of damage, most followed at once by a good message, phases 0, 7, 14, 20, Verilog | 4 of 4 pass |
| `limits`: every length from 1 to 32 once, which also carries `s` past 256, phase 11, Verilog | pass |
| `pytest test_candidate.py` from the unpacked zip with a fresh copy of the repository, model only | 7 of 7 pass, 7 minutes |
| Each window at both limits and at the nearest illegal length, 5 random surroundings each, random levels on all unused inputs; also idle after 7 kinds of broken message | all right |
| 2,709 randomly garbled messages (314 of them still proper): does "ended properly" agree with the sheet? | no difference |

The last two rows were scripts of my own beside the delivery. They run the model directly. Every run
of `test_candidate.py` can be repeated with the command in its header.

Three faults were found this way and corrected before the final runs: an idle limit one clock too low, a seal that was
interrupted by an idle and still accepted, and an overlong gap after the leader that was reported to the
processor as an empty message.

## Limits

- `ALONE` was not tried. The check byte needs the index counted from the end of the message, whose length is
  only known at the seal. It looked possible with tables in the store, but it would be a much larger program.
- The program needs a clock of 48 MHz. The windows leave room for the 42 ns of sampling, not
  for a clock that is wrong as well.
- Real wires were not tried. A slow rise makes low times longer and high times shorter.
- No processor other than the simulated one was tried. If it paused for more than about 2 us at the end
  of a request, the answer would begin later; about 7 us beyond that would break the sheet's limit.
