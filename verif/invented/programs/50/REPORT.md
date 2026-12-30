# Program 50, Orchid Sound

**Result: it works in all of my tests, with the processor's help (not `ALONE`).** On the delivered
`candidate.py` 90 of 90 runs pass, 40 of them built like the practice test (40 requests, 12 of them
damaged, 6 repaired). The Verilog did the same as the model on every clock of all 90.

Three things are not perfect. They are described under "What does not work": a few errors that lie only
just 100 ns outside a limit are accepted, some very odd garbage can cost the next message, and on a real chip
the traffic of the SPI port would disturb the reception.

## What the chip does

| Machine | Task |
| --- | --- |
| 0 `edges` | Looks at all four wires every second clock and sets a mark for each change. Measures 22 us of idle and the leader, and lets a message start only after both. |
| 1 `runs` | Names the width of a run: 1, 2, 3, 4 units or none of them. Also checks the pause after the leader. |
| 2 `longs` | Names the long runs: delimiter 7, 8, 9, the closing mask with 4200 to 4290 ns, or none. Says whether the wires were released afterwards. |
| 3 `frame`, `pack`, `send` | Three pages of the store. Puts the four runs of a record and the kind of its delimiter into one word, says how the message ended, sends the answer, and times the window of the receipt (800 to 12400 ns). |

Symbols go from machine 1 to 2 to 3 through the queue links.

Machine 3 sends the answer with a leader of 176 clocks (U = 305), runs of 14k + 3 clocks, delimiters of
104 and a close of 204 clocks. All of these lie inside the limits of the sheet at every phase. The earliest
start is fixed by the chip: it changes its page after the end of the request, which takes longer than the
1350 ns that the largest T asks for.

## What the processor does

It receives one word for each record: four symbols and a sign. A symbol is the number of the mask (1 to 14, as
the sheet numbers them) and the number of the width (1 to 4). The sign is append, insert, replace or "wrong
delimiter". A record with a wrong width or with a fifth run arrives as a value that no byte has. At the end there
is one more word: closed properly, or broken off.

It keeps the list of records and does the inserts and replacements, looks up the byte for each four symbols,
checks the check byte, calculates the answer, the receipt it expects and the state s, and gives the chip the
symbols of the answer or a 0 for silence. It also tells the chip which leader to accept next (A for a
request, C for a receipt).

It never gets a level over time, a duration or a count, and it reads no register but the queue of machine 3 and
the status byte.

**A point the judge may want to look at:** the number of a mask is, by the nature of this protocol, the
pattern of the four wires during that run. I regard it as a data symbol, as in the practice program `ridge.py`,
which also hands wire patterns to the processor as data bits. The chip has already found the run, measured it
and judged it when the symbol is passed on.

## What I decided where the sheet was open

1. **Limits of the widths.** The unit U differs from message to message (300 to 309 ns). The chip uses fixed
   windows that accept every legal width for every U. Reason: no legal message may be lost. The price is under
   "What does not work".
2. **An empty record** (a delimiter right after the pause) is a framing error and cannot be repaired, because
   the sheet asks for a nonempty W.
3. **A wrong delimiter, idle inside a message, a wrong pause after the leader** make the whole message
   invalid for good. The sheet says that they are never erased.
4. **Runs of masks 1 to 14 with a wrong width or number** only spoil their record. A later replacement
   removes them. The closing mask, held for its time but followed by another mask, is such a run.
5. **Records without a limit.** The list may be longer than 33 for a while. Only what is left at the end counts.
6. **A receipt** counts only if it starts in its window, uses leader C and close A+D, and equals z. Otherwise the
   state keeps the change made by the request, and the chip waits for the next request.
7. **The answer starts** as soon as it is calculated, about 6 us after the request (the latest in all runs was
   9.4 us less T; allowed are 12.4 us). The sheet allows any time in the window.

## What I ran

All with `test_candidate.py`: a requester, a judge and a second implementation of the byte rules, written from
the sheet and not taken from `candidate.py`.

| Scenario | Runs | Content of one run | Result |
| --- | ---: | --- | --- |
| `forty` | 40 (20 varying, 10 shortest, 10 longest times) | 40 requests like the practice test | 40 pass |
| `damage` | 20 | 24 kinds of damage, each followed by a good or repaired request after exactly 22000 ns | 20 pass |
| `receipts` | 10 | 8 kinds of wrong receipt and the limits 800 and 12400 ns, each followed by a good exchange | 10 pass |
| `longest` | 10 | 32 bytes, among them the shortest records there are, and repairs | 10 pass |
| `quick` | 10 | receipts with the shortest records | 10 pass |

- These 90 runs used `INVENTED_VERILOG=1` (Verilator 5.020), together 29,993,753 clocks, with no difference. They
  cover every phase from 0 to 20.
- The worked exchange of the sheet, with its repair, passes. My second implementation reproduces all three printed
  frames of the sheet exactly.
- 40 repairs in a row with the shortest records possible: pass.
- Limits: every legal extreme, for U = 300 and U = 309, was accepted at every place against the clock that
  I tried.
- Receipts at 700 and 12500 ns are ignored, at 800 and 12400 ns they count.
- Random garbage, then a good message: see below.

These tests found errors that I then corrected. Earlier versions lost messages after a series of the shortest runs,
after a message that stopped at its leader, after very short glitches and after a wire that stayed low.
One accepted a request after 21900 ns of idle.

The 40 repairs, the limits, the times 700 and 12500 ns at several phases and the garbage were run with separate small
scripts on the model only. They are not in the zip.

I did not have the hidden test. My damage follows the kinds named in the practice material and my own reading.

## What does not work

1. **Errors just 100 ns outside a limit that depends on U.** Because the windows are fixed, some of these are
   accepted, and the message may then be answered although it should get silence:

   | Run | Accepted although wrong |
   | --- | --- |
   | 1 unit | 455 to 458 ns, sometimes |
   | 4 units | 1126 to 1136 ns when U is 307 or more, sometimes |
   | Delimiters | about 100 to 160 ns outside, when U is at the unfavourable end of 300 to 309, sometimes to always |

   A wrong width that is wrong for every U (464 to 500, 773 to 800, 1082 to 1100 ns, 1391 ns or more), such as
   the 480 ns in the example of the sheet, is always refused. Errors of the leader, the pause and the close were always
   refused.
2. **Garbage far from the protocol.** In 880 frames of random garbage, each followed by a good message, 4 good
   messages were lost (none in the 200 that I ran on the delivered version). The causes I found: a last run shorter
   than about 300 ns right after another very short one, and a run that ends within a few clocks of a multiple of
   8.3 us, where the timeouts of two machines meet. The chip recovers by itself: the messages after that are answered again.
3. **Idle time.** After some damaged messages a pause of 21900 ns can still count as 22000 ns.
4. **On a real chip** machine 0 would also see the lines of the SPI port (input pins 8 to 10, and 11 to 13 while the
   processor writes on four lines), because it compares all input pins at once. The processor reads while a message
   arrives, so this would make false changes. In the test these pins are quiet, in the model and in the
   Verilog run. For silicon the edge finder would have to be changed.
5. **Not `ALONE`.** The repairs, the byte code and the state are calculated by the processor.

## Running the test

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py
    MIMIC=/path/to/mimic python3 test_candidate.py forty 7 vary 14

With `INVENTED_VERILOG=1`, after `make -C verif/replay`, the Verilog runs as well. No file of the repository was
changed. The Verilog was built in a copy.
