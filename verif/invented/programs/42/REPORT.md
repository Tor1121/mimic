# 42 Saffron Gull: the device on a Mimic chip

The program works in every complete run listed below: requests with repairs, answers with their turn and
shift, receipts, the state across a run, and silence after damage. One weakness is known and measured: the
chip judges a delimiter or a gap that is wrong by only about 100 ns by limits that do not know the
leader of the frame. Some of these it accepts. See "What does not work".

## What the chip does

All four machines are used. The programs that do not fit are pages in the store.

| Machine | Work |
| --- | --- |
| 0 | Looks at the four wires and measures every run: one unit, two units or neither. Finds the end of a frame, waits for the right leader mask. In an answer it hands on one word for each byte, times the closing mask and lets it go. |
| 1 | Turns three runs into a number: two look-ups in the store and a compare of all 15 bits, lengths included. In an answer it turns the words of the processor into masks, with the shift, and drives them. |
| 2 | Measures the delimiters (7, 8, 9 or bad) and the closing mask (right or not). |
| 3 | Checks the length of leader and gap, measures the 22,000 ns before a request and the 12,400 ns for a receipt, collects the numbers of a record for the processor, and beats the time of an answer. |

So the chip alone finds start, end and pauses, makes numbers from the wires, decides whether each time is
legal, and makes every change of the answer.

## What the processor does

It gets these words, and nothing else:

- 0: the leader and the gap were right
- for each record: two numbers and a sign. A number (1 to 120) says which three masks came in which order;
  the chip has already checked their lengths. 0 means that no byte has such runs. The sign is
  7, 8, 9 or bad.
- at the end of a frame: the number of the closing mask, and "right" or "not right"
- "no receipt came"

It joins the two numbers to `u` and `u - 97*r` to the byte, carries out the repairs on its list, checks the
check byte, keeps the state and computes the answer. For an answer it writes one word for each coded byte:
where the two halves stand in the store, and which of the 14 shifts applies. It writes them as soon as there is
room. The chip starts the answer and times it. The processor never gets a level, a time or a count, and it does
not read pads or program counters. It works after `setup`, so there is no `ALONE = True`.

## What was decided where the sheet was open

- The answer starts about 11.8 to 11.9 us after the request ended. That fits every `T`, so `T` is not used.
- Every answer has the same times: leader 3,687 ns, so U = 307; units 312 or 313 ns; delimiters 2,187 ns; closing
  mask 4,229 ns (give or take 1 ns).
- A receipt must have the right payload and be a right frame. Otherwise the exchange ends and the state stays as it
  was after the request.
- Activity after the end of a frame is ignored, and the 22,000 ns start again with its last edge.
- An idle inside the body ends the frame. The rest of it is such activity.

## What was run

"Plain" runs have 40 requests with the lengths 1 to 32, repairs, and 12 damaged ones: check byte, unknown leader,
a frame that breaks off, a run of wrong length, a repair without a target. "Rare" runs damage every other
request in 24 ways (leader, gap, masks, delimiters, closing, order, number of runs and records, idle inside, a wire
held low) and leave out or spoil receipts. A good request comes after the damage. "Wild" runs are rare ones in which
the wrong records before a repair have runs of any length from 250 to 3,500 ns.

| Run | Result |
| --- | --- |
| The worked example of the sheet, against the coder in the test | right |
| `test_candidate.py full` through `play`, `INVENTED_VERILOG=1`: 29 plain and 27 rare runs, phases 0, 7, 14, 20 | 56 of 56, the Verilog did the same on every clock |
| Model alone, in a faster bench of my own that is not in the zip, with the requester and judge of the test: 260 plain runs, phases 0 to 20 | 260 of 260 |
| The same, rare | 60 of 60 |
| The same, wild | 60 of 60 |
| 272 receipts with start times spread over all positions of the waiting loop, shortest and longest times | all accepted |
| One single error of exactly 100 ns in a request, 18 kinds, 64 of each | see below |

The runs mix varying, shortest and longest times. The Verilog was built in a copy of the repository; no file of
the original was changed. The practice tests in `verif/invented/practice` were read to see what such a test looks
like.

## What does not work

**Errors of exactly 100 ns.** The limits for delimiters are the same for every leader, because the chip does not
carry U from the leader to the machine that measures them. Good ones are always accepted. A wrong one can pass if it
would be legal, or nearly, under another leader. How many of the wrong requests were accepted:

| Error | shortest times (16) | longest times (16) | varying (32) |
| --- | ---: | ---: | ---: |
| delimiter 7: 100 ns too long / too short | 6 / 0 | 0 / 16 | 2 / 15 |
| delimiter 8: too long / too short | 8 / 0 | 0 / 16 | 3 / 10 |
| delimiter 9: too long / too short | 16 / 0 | 0 / 10 | 12 / 7 |
| gap: too long / too short | 0 / 0 | 0 / 14 | 0 / 16 |
| first run, one unit: too long | 2 | 0 | 1 |

Leader, closing mask and all other runs: none of them was accepted.

**Other known limits**

- The mask of a leader is only looked at in its first 2 us or so.
- After some frames that break off, the next request is accepted a little before 22,000 ns have passed: usually
  0.1 to 0.3 us, in odd cases (activity shortly after the end of a frame, a gap far too long) up to about 7 us.
  No good request was refused because of this.
- The leader of a receipt may be a little shorter than allowed, by up to about 200 ns.
- Glitches shorter than about 100 ns can be missed.
- Machine 0 compares all inputs at once. In the test bench pads 4 to 15 read 0. On a real chip the lines of the SPI
  port would have to be kept out of that compare. This was not solved and not tried on hardware.
