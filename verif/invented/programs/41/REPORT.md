# Program 41, Willow Fen: the device

It works in everything I ran except for the limits listed at the end. The processor helps, so there is
no `ALONE`.

## What the chip does

| Machine | Program | Work |
| --- | --- | --- |
| 0 | `runs` | measures the five runs of a record on wire D, the only wire that changes at each of them; refuses a delimiter shorter than 7 units |
| 1 | pages `decode`, `lead`, `send`, `shut` | looks the five lengths up in the store, asks a second table which byte they are, checks the fifth length, measures the delimiter (7, 8, 9 units or none of these); later sends the whole answer from tables |
| 2 | `masks` | follows every mask: 3 C 5 A 6 F for a record, 5 or 9 as the closing mask; marks a record or a frame with a wrong mask |
| 3 | pages `pause`, `lgap`, `frame`, `turn`, `rcpt` | the 22 us of idle, leader, gap, length of the closing mask, breaks, start of the answer, window for the receipt |

The store holds nine pages of program, the table of lengths, the table of the 256 five-part groups in
both directions, and the 14 hopped mask sequences. The chip makes every wire change by itself. A unit
of the answer is 15 clocks (312.5 ns) with a leader of 176 clocks.

The chip hands over one word for each record: the rank as a byte, "whole" or "damaged", and the kind of
the delimiter (7, 8, 9 or illegal). Further signs: "the frame ended properly" (pad 12), "the frame broke
off", "no frame came of this leader, or the time for the receipt is over", "no answer is due".

## What the processor does

It keeps the list of records and applies the repairs (8 replaces the last, 9 the one before it), undoes
the XOR, the order and the check, keeps `s`, and calculates the answer. For each answer byte it gives
back the rank (as an address in the chip's table) and the hop 0 to 13. It tells the chip to load the page
that sends, and names the closing mask to expect next. It never gets a level, a time or a count, reads no register
that shows pads or program counters, and drives nothing. If it says nothing, the chip stays silent.

## What I decided where the sheet was open

- **Time of the answer.** Fixed, 11.71 to 11.76 us after the request. That is legal for every T (1050+T
  to 12000+T) and leaves the time that 32 bytes need.
- **Repairs in a receipt** are violations, since the sheet allows them in requests only. The receipt is ignored.
- **A bad delimiter, an idle inside the frame, a wrong leader or gap** cannot be repaired. The frame is dropped.
- **A repaired record** may contain anything before its delimiter: wrong masks, wrong lengths, too few or
  too many runs, also a first mask that equals the closing mask.
- **Receipt.** `s` changes only for a receipt that is right in every respect and starts 800 to 12400 ns
  after the answer. Otherwise the request stays committed and the device waits for the next one.
- **Legal lengths.** The chip compares with fixed limits, midway between what is legal for U = 300 and for
  U = 309, and not with the U of the frame it is in. See the end for what follows from that.

## What I ran

Everything below is with the program as delivered. `test_candidate.py` holds the requester, written from the
sheet; its encoder makes the three frames of the worked exchange exactly, and its judge looks at every mask and every
nanosecond of every answer.

| What | Result |
| --- | --- |
| Chip's Verilog beside the model (`INVENTED_VERILOG=1`), 40 requests a run: three runs with varying times, one with the shortest and one with the longest, at each of the phases 0, 7, 14, 20 | 20 of 20 right, model and Verilog the same on every clock |
| The same at phase 7 with one kind of trouble in every other request: bad receipts, damaged records, repairs without a target, broken frames, wrong leaders; and repairs of a record that begins with the closing mask | 6 of 6 right |
| Model only, 40 requests a run, all kinds of damage and repair, 21 phases, varying, shortest and longest times | 330 of 330 right |
| `play` from the unpacked delivery, quick set of `test_candidate.py`, with the Verilog | 9 of 9 right |
| Leader, swept in steps of 10 ns (legal 3600 to 3719) | accepted 3550 to 3790 |
| Gap (600 to 655 at U = 300) | 540 to 730 |
| Closing mask (4200 to 4290) | 4130 to 4350 |
| Delimiter of 7 units (2100 to 2218) | 2050 to 2243 |
| Pause before a receipt (800 to 12400) | 760 to 12470 |
| Start of the answer | 11708 to 11758 ns after the request |

The kinds of damage in the runs: wrong check, wrong length of a run, delimiter, leader, gap or closing mask, wrong mask
anywhere, wrong sum, rank above 255, one record or none, a missing delimiter, a missing target of a repair, an idle
inside, a frame that breaks off anywhere, leader alone, and for the receipt also a wrong value, too early, too late,
a repair, and none. Each is followed by a good request after exactly 22000 ns or more.

## What does not work, or only nearly

- **Errors close to 100 ns with U near 300 or 309.** Because the limits are fixed, these few are still taken as legal at
  some clock phases: a run of 5 units that lasts 100 to 109 ns too long with U = 300, a run of 4 units that is
  100 to 109 ns too short with U = 309, a 7-unit delimiter 100 ns too short with U = 309. For the
  delimiters 8 and 9 of repairs the lower limits are wider: 8 is accepted from about 2240 ns and 9 from about 2555 ns.
  No legal length was refused.
- **A very short damaged first record.** If the first record of a frame is damaged and its runs last less than about
  700 ns together, a frame that repairs it stays unanswered. The example of the sheet (780 ns) works, and so
  does the next request. Later records may be as short as 280 ns.
- **Rearming.** After a complete exchange the device is ready again after 21.9 to 22.0 us of idle, after a broken frame after 20.8 to
  22.0 us, and after a receipt that breaks off in its first record after about 19 us. A request that comes
  too early by less than that would be answered.
- The leader's mask is looked at at its start and near its end, not on every clock between.
- Everything was run in the model and in the Verilog, not on a real chip.
