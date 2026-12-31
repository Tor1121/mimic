# Program 53, Tawny Owl

**It works, with the processor's help.** All 63 runs of the repository's judge passed, and 99 of
100 runs of my own harsher mix. The chip measures and
judges the wires, makes bytes, and makes every edge of the answer. `ALONE` is not
set: the checksum, the state and the edits of the record list are the processor's.

There are two known weaknesses in what it refuses: a wire change *inside* a run can go
unseen, and a few errors of only 100 to 130 ns are accepted (see "What does not work").

## What the chip does

| Machine | Work |
| --- | --- |
| 0 `classes` | Jumps to the address that equals the mask, once per clock. Each address shows the class of its mask on two inputs that all machines can read. Within a good word the class changes with every run, so one input shows the end of a run to the clock. It also times idle: 11 us "answer now", 22 us "a request may begin". |
| 1 `words` | At the start of each run it asks the store about (state, mask). The answer holds two bits of the byte, the next state and the width this run must have. The run must end within an 8-clock window. The first run of a word has two possible widths, which give the tag r. |
| 2 `symbols` | Collects the bits from machine 1 and hands one word per record to machine 3. Sends the answer. |
| 3 `frames` | Leader, gap, delimiter 7, 8 or 9, close, idle before a request, delay before a receipt. A receipt can only start in the idle right after our own answer. The machine changes between five pages of the store. |

The answer starts 11.33 to 11.38 us after the request ends, always. That is legal for every
T, so nobody has to choose. Its times: leader 177 clocks (U = 307), 15 clocks per
unit, close 204 clocks.

## What the processor does

It gets one 16-bit token per record: the byte (its bit pairs in reverse order and
inverted), the tag r, "whole word" or not, and which of the three delimiters followed.
Four output pads tell it: request began, receipt began, ended properly (request or
receipt), over and not good. It then

- applies the edits (delimiters 8 and 9) to its list of records,
- compares each r with (j + p + 3d) % 4 at the final position,
- checks the checksum, calculates y, z and the state,
- gives machine 2 the answer as numbers: a mask and a count of units for each run.

It never sees a wire, a duration or a count of clocks. The interrupt pin means "a token
is waiting" and, while a long answer goes out, "there is room in the queue".

## What I decided

- **r goes to the processor.** A word decodes to exactly one byte and one r without
  knowing its place. The place is known only after all repairs, so the comparison
  belongs to the list, not to the wires.
- **The processor calculates W for the answer.** The sheet defines W by arithmetic on the
  request (`sum`, `% 14`, `% 5`). The numbers are masks and units, and the units are
  times the sheet allows. The chip turns them into edges and adds the delimiters.
- **Widths are judged for any U from 300 to 309**, not for the U of this leader. For 1 to 5
  units, legal widths and errors of 100 ns or more hardly overlap. For delimiters they do a little.
- **"Damaged" ends with the record.** A word with a wrong mask, width or number of runs is a
  damaged record that a later 8 or 9 may remove. Idle, a bad delimiter or an empty
  record ends the frame.
- **After any fatal error** the chip ignores everything until 22 us of idle. That also covers
  "the first close ends reception even on error".
- **A receipt** counts only if it starts 800 to 12400 ns after the answer and is right in every
  byte. After a bad one there is no second try.

## Limits measured by sweeping each duration

| Duration | Legal, ns | Accepted, ns | Error of 100 ns |
| --- | --- | --- | --- |
| Leader | 3600 to 3719 | about 3530 to 3755 | refused |
| Gap, 2 units | 600 to 673 | about 525 to 755 | refused |
| Close | 4200 to 4290 | about 4115 to 4370 | refused |
| Idle before a request | from 22000 | from about 21960 | refused |
| Delay of a receipt | 800 to 12400 | about 710 to 12480 | refused |
| Runs of 1 to 5 units, delimiters | by U | every legal value for each U from 300 to 309 | mostly refused, see below |

## What I ran

All on the delivered `candidate.py`, one power-up per run.

| Test | Runs | Result |
| --- | --- | --- |
| `verif/invented/bench.py` as judge, 40 requests with 12 damaged, `INVENTED_VERILOG=1`, all 21 phases in each of the three modes | 63 | 63 pass, Verilog and model identical on every clock |
| My requester: 40 requests, about 30 % damaged in 32 ways, repairs, bad and missing receipts | 100 | 99 pass, 1 fails (see below) |
| Legal words and delimiters, 1000 in one frame, at the limits, every U from 300 to 309 | 10 | none refused |
| 32-byte messages chosen to be as dense as possible, 8 in a run | 2 | all right |
| `test_candidate.py` as delivered, `INVENTED_VERILOG=1` | 1 | all right, all six chip runs identical in the Verilog |

The judge uses the practice package's own `link.py`. I gave it an engine for this sheet, built on
my reading of it. The hidden engine may read something differently, and then these results do
not help.

To repeat: `MIMIC=/path/to/mimic python3 test_candidate.py` (add `--quick` for one mode).
With `INVENTED_VERILOG=1` it needs `make -C verif/replay` first. No file of the repository
was changed. I built the Verilog in a copy.

## What does not work

- **A change inside a run can go unseen.** The chip looks at the mask when a run begins and at
  its class (A = B or C = D) when it should end. If a sender splits a run of two or more
  units into several masks and the total width stays right, the word usually passes: in a
  test of 700 such words, 613 of the 690 damaged ones were taken as good. The sheet calls them
  damaged. Wrong masks, wrong widths and missing or extra runs were refused in all tests
  except as described in the next point.
- **Some errors of 100 to 130 ns at a delimiter or a long run are accepted**, because the chip
  does not use this frame's own U. Examples: a 7-unit delimiter of 2269 ns with U = 300 (limit 2155)
  was accepted once, and an 8-unit one about 100 to 120 ns too short with U = 309 can be.
  This caused the one failure in the table above. My own test keeps such delimiter
  errors at or below 2330 ns, so it does not show the second example.
- **The close has the first gap too.** Its length is measured from the last delimiter, and its mask must
  have appeared. A second mask within those 4200 ns would go unnoticed.
- **If the processor were too slow** for the 11 us mark, the answer would be missing. In all runs
  it was in time, also after the densest 32-byte requests I could construct.
