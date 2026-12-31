# 44 Dusky Aster: report

The program passes every final run listed below, on the model and on the Verilog. It needs the
processor (`ALONE` is not set). Three things to know first:

- Run widths are checked against the limits of all legal units together, not against the unit
  of the frame at hand (see "What does not work").
- For the answer the processor sends the masks of each byte, already moved round by `h`,
  as data. The length of every run is worked out in the chip (see "The rule").
- It was never run on a real chip or with the hidden test.

## What the chip does

| Machine | Program | Work |
| --- | --- | --- |
| 0 | `decode` | One look-up in the store per run. State (64) and new mask (16) give the next state, the length the new run must have, and the two bits it carries. Checks the length of data runs and of the closing mask, puts four digits together to a byte, sends the byte or a sign |
| 1 | `delim` | Times mask 15 and says 7, 8, 9 or wrong |
| 2 | `pause` | 22 us of idle, the leader and its mask, the first gap, the window for the receipt, and the whole answer. Five pages in the second half of the store |
| 3 | `edges` | Looks at the four wires every third clock and raises a flag on a change |

A damaged run (mask, step or width) makes the record "damaged"; the chip then only waits for
the next delimiter. Idle inside the body, a wrong leader or gap, an empty record or a bad
delimiter ends the frame for good.

The answer: leader 176 clocks (3666 or 3667 ns, unit 305), runs of 15, 30 and 45 clocks,
delimiter 104, closing mask 203. The delimiter lasts exactly as long as the program page takes
to load again. The length of each run is calculated in the chip, from the digit and the sum
(ring position + place) % 3 that it keeps. The answer starts 6.35 to 6.40 us after the request,
which is legal for every `n`.

## What the processor does

It receives, on pads 12 to 15 with the interrupt pin as "look now":

- bytes, in four pieces of three bits: the byte, its start step `r` (0 to 3), two unused bits
- signs: a frame begins, dead, closed with mask 5, closed with mask 9, and the kind of the
  delimiter that has ended (7, 8, 9 or wrong). A delimiter without a byte before it means
  "that record was damaged"

It puts the two-bit digits in order, keeps the list of records (append, insert, replace),
compares `r` with `(p//4+d-j)%4`, checks `c`, keeps `s`, and calculates `y` and the receipt it
expects.

It sends one 32-bit word per byte of the answer: the four digits, the five masks and the
start value `(r+2)%3`. The last word is the closing mask.

### The rule

The processor gets no level, duration, count or program counter. It sends no duration. It does
apply the mask table and `h` to the answer, because the chip cannot add modulo 14 and its only
look-up machine holds the table for reception. This is the same kind of step as `folded()` in
`rehearsal/ridge.py`, where the host prepares the bits that go to the wires. When a mask
appears, and for how long, is decided by the chip alone.

## Decisions where the sheet was open

1. **Which unit.** The widths of a run are accepted from the smallest to the largest legal unit
   (300 to 309), with some room at both ends. The leader can only be measured to about 42 ns,
   which is three units, so the unit is not known exactly.
2. **A damaged first gap** is a framing error. It belongs to no record, so no edit removes it.
3. **An empty list W** before a delimiter is a framing error, not a damaged record.
4. **Mask 5 for 4200 to 4290 ns followed by another mask** is a damaged run, not a close.
5. **Records of any length** may be removed, down to a single run of 300 ns.
6. **k=8 with one record** puts W first. With none it invalidates the request, as k=9 does.
7. **A receipt with an edit** (k=8 or 9) is bad: the sheet allows them in requests only.
8. **After a missing or late receipt** the state keeps what the request did, and the next
   request needs 22 us of idle as always.
9. **An early receipt** (700 ns or less after the answer) is refused as a whole.

## What was run

`test_candidate.py` has a requester and an exact decoder written from the sheet. Before a run,
each message is checked with that decoder. In every run of this table the model and the
Verilog agreed on every clock, and the program was the delivered file, unchanged since.

| Suite | Content | Runs (seed, times, phase) | Result |
| --- | --- | --- | --- |
| example | the printed exchange: all masks | 0 vary 20 | pass |
| forty | 40 requests, 12 of them bad, up to 32 bytes, repairs | 501 vary 0, 502 vary 7, 503 vary 14, 510 vary 18, 504 min 20, 505 min 4, 506 min 13, 507 max 20, 508 max 2, 509 max 10 | 10 of 10 pass |
| damage | 23 kinds of damage twice, each followed by a repaired good request | 204 min 20, 401 vary 5, 402 max 9 | 3 of 3 pass |
| receipts | 11 kinds of bad or missing receipt twice, each followed by a good exchange | 403 min 16, 404 vary 12 | 2 of 2 pass |

Earlier runs found two mistakes, both corrected: an early receipt cost the next request its
answer, and a delimiter that came 300 ns after the last one was missed.

Besides that, on the model only:

- 1472 damaged and repaired requests, one at a time, seeds 2000 to 2015, at mixed times and
  phases: no difference.
- Limits, at phases 0, 7, 14, 20. Only the listed points of a sweep were tried. "Taken" and
  "refused" mean at all four phases; between them it depends on the phase or was not tried.

| ns | Refused up to | Taken | Refused from |
| --- | ---: | ---: | ---: |
| leader of the request, 3600 to 3719 | 3500 | 3530 to 3719 | 3760 |
| first gap, 600 to 673 | 520 | 550 to 690 | 740 |
| run of 1 unit, 300 to 364 | not below 250 | 250 to 400 | 430 |
| run of 2 units, 600 to 673 | 540 | 580 to 700 | 755 |
| run of 3 units, 900 to 982 | 800 | 850 to 1000 | 1030 |
| delimiter of 7, 2100 to 2218 | 2000 | 2030 to 2230 | 2280 |
| close, 4200 to 4290 | 4150 | 4200 to 4340 | 4390 |
| idle, 22000 | 21900 | 21950 and more | |
| start of the receipt, 800 to 12400 | 700 | 740 to 12420 | 12440 |

## What does not work

- **Errors that are only errors for one unit.** With unit 309 a run of 827 ns is too short for
  3 units, and is taken at some phases. The same holds for delimiters: 2063 ns with unit 309 or
  2255 ns with unit 300 can be taken as 7 units, and similar widths near 8 and 9 units. An error
  that is 100 ns away from the limits of all units is refused, except the next one.
- **Runs far too short.** A run of 1 unit that lasts under about 200 ns may be taken as good.
- **After a single short pulse** (under about 2 us) in place of a leader, the next request may be
  accepted after about 21.4 us of idle instead of 22.
- **Speed of the processor.** It must see signs that last only 4 clocks (83 ns).
