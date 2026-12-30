# Program 46: Bramble Ferry

**It works in every run of 40 requests that I tried, with the processor's help.** The chip's Verilog did the same as
the model on every clock. One thing is not exact: some durations that are only just 100 ns outside a limit are
still taken as legal ("What does not work", below). `ALONE` is not set.

## What the chip does

The machines form a chain. Each hands its words to the next through a queue.

| Machine | Work |
| --- | --- |
| 0 `edges` | Samples the four wires together every two clocks. At each change it passes on the new mask. When a request seems to have ended it loads the page `answer`, waits for the first word of the answer until 12 µs are over, and then makes every change of it: leader, gap, runs, delimiters, closing hold. |
| 1 `widths` | Measures every run in steps of two clocks. It decides which runs are 1 to 6 units long and which are illegal. Longer runs and pauses go on as a count, inside the chip. |
| 2 `ends` | Decides whether a delimiter is 7, 8 or 9 units long or illegal. |
| 3 grammar | Decides whether the pause, the leader, the gap and the closing hold are legal, cuts the frame into records and gives them to the processor. It has ten pages of program in the store. |

Machine 3 accepts a request only after 22000 ns of idle, and the leader of a receipt only 800 to 12400 ns after a
frame. After an error it drops everything until one of these comes again.

The answer uses 15 clocks for a unit and a leader of 178 clocks, so U is 309 ns. It began 6.06 to 6.72 µs after the
request in all runs below. The sheet allows 1.43 to 12.6 µs for every length.

## What the processor does

It reads whole words from machine 3, watches the interrupt pin and output pad 12, and writes to the queue of machine 0.
It reads no register but the queue and the status byte.

It receives

- "a request has begun" or "a receipt has begun"
- for each record six digits and the kind of its delimiter: append, replace the last, replace the next-to-last, or
  not legal
- the sign "the message has ended properly", on pad 12

It turns the six digits into the number of the record, carries out the repairs on its list of numbers, undoes the
chain of coded bytes, calculates the check, the answer and the state, and compares a receipt with the one it expects. Then it
writes one word for each byte of the answer, or nothing.

**About the rule.** Three of the six digits are the symbols (masks 1 to 14) and three are the units of the runs. The chip has
already found the runs, measured them, and marked illegal ones, so nothing is left to decode with the help of time. The digits
are the remainders of the sheet's congruences plus fixed numbers, and I counted finding the number from them as
calculation. In the same way the processor sends digits for the answer. It never gets a count of clocks or steps and
never chooses a time. The chip fixes the unit, and it starts the answer when the first word is there, never before 1.43
and never after 12.6 µs.

## What I decided where the sheet was open

1. **A missing repair target.** It makes the whole request invalid, also if later records would repair it.
2. **A record with a wrong number of runs, or with a run of any length on masks 1 to 14,** is a damaged record. It may be
   replaced. Mask 0 inside a frame, or a delimiter of an illegal length, cannot be repaired.
3. **An empty record** (two delimiters without a run between them) cannot be seen on the wires. It would be one long delimiter.
4. **A receipt with a repair delimiter** is invalid.
5. **The number of records** is checked after the repairs, not during them.
6. **A new request instead of a receipt** is accepted after 22000 ns of idle. The state then has only the request's change.
7. **A receipt leader when none is expected** is read and ignored.

## What I ran

All with the delivered files, `verif/invented/play.py` and `INVENTED_VERILOG=1`, unless it says otherwise. The requester and the
judge in `test_candidate.py` were written from the sheet. They reproduce its worked exchange.

| Test | Runs | Result |
| --- | ---: | --- |
| `example`: the worked exchange, then its request again | 1 | passed |
| `forty`: 40 requests as in BRIEF.md, 12 damaged; for each of 4 seeds three runs with varying times, one shortest, one longest; phases 0, 7, 14, 20, 3 | 20 | all passed |
| `rough`: 30 damaged requests of 18 kinds, each followed by a good one with up to 4 repairs; receipts right, missing or damaged; 6 seeds, three timings | 18 | all passed |
| `long`: 12 requests of 32 bytes with the shortest and the longest possible records and up to 12 repairs; 2 seeds, three timings | 6 | all passed |
| `limits`, model only: 162 requests with a duration exactly at a limit | 1 | all answered |
| `limits`, model only: 151 requests with a duration exactly 100 ns outside, at four phases | 4 | 12 or 13 of 151 wrongly answered, see below |
| the repository's `bench.py` with a bundle I made for this sheet from the practice files | 5 | all passed, 2 of them with the Verilog |

The bundle is my guess at the hidden test and is not in the zip. Earlier versions failed twice: the first
request could come 21900 ns after power-up, and an answer could start as late as 11.4 µs. Both are corrected.

## What does not work

- **Durations just outside a limit.** The chip samples every 42 ns and uses one window for all units from 300 to
  309 ns. It accepts every legal duration. It may also accept an illegal one that is close to the limit for the unit of that
  frame. Tried at exactly 100 ns outside, it accepted some delimiters of 7, 8 and 9 units and some runs of 1 and 5
  units. By calculation it accepts nothing further outside than 112 ns for a run and 137, 139 and 162 ns for the
  delimiters 7, 8 and 9.
  A length that is 100 ns away from the legal range of every unit, such as the 480 ns in the sheet's example, is
  always refused. Leader, gap, closing hold and the 22000 ns were right at 100 ns in all these tries.
- **Pauses of a multiple of 2.8 s.** The counter has 26 bits. A request that comes in the first 22 µs after such a multiple is not
  answered. I tried this by setting the counter forward in the model.
- **The chip does not answer alone.**

To repeat: `INVENTED_VERILOG=1 python3 test_candidate.py path/to/mimic all 1`, after `make -C verif/replay`.
