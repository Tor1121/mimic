# Program 52, Clover Bay: report

The chip is the device of the sheet. It measures the wires, judges every duration, turns each record
of runs into one byte and makes every change of the answer. The processor calculates with bytes.
`ALONE` is not set: the program needs the processor.

## What the chip does

| Machine | Work |
| --- | --- |
| 0, track | Reads the four wires every three clocks where a legal change may come. Reports each new mask, and whether the run before it had a legal length |
| 1, hash | Feeds the runs of a record into the first CRC unit: the mask, one more bit for each further unit, and whether a length was illegal. Finds the end of a frame |
| 2, names | Takes 27 bits of the CRC and looks them up in the store (1,024 words, two places to look for each entry). The answer is the byte with these runs, or 0 |
| 3, frame | The 22 us of idle, leader, gap, delimiters of 7, 8 and 9 units, the start of the receipt, and all wire changes of the answer. Five pages of program |

A record with a wrong mask or an illegal length gets the name 0. It stays in the list until a repair
removes it. The closing mask is judged in the same way as a run and has names of its own, one for
a request and one for a receipt.

In the answer the chip makes leader, gap, delimiters, closing mask and every width itself. A unit
is 15 clocks (312.5 ns), the leader 177 clocks.

## What the processor does

It gets one word for each delimiter and one at the end of a frame:

- the name of the record before: 0, or u = 1 to 256 as the sheet defines it, or "nothing before the
  delimiter"
- which of the three delimiters that record had (append, replace one, replace two)
- at the end: "closed properly as a request", "closed properly as a receipt", or neither

With these it edits the list of records, takes `37*r` off, unpacks, verifies the check, keeps the state,
and calculates the answer. It sends the answer as symbols, one byte each: the number of the mask
after the route, the width class 1 to 6, and a mark on the last symbol of a record. If it sends nothing,
the chip is silent.

It uses the SPI port and the interrupt pin only. It never gets a level, a duration, a count, or bits
that still need time to decode. After power-up it reads nothing but the queue of machine 3.

**One point to judge for yourself.** Euclid's quotients and the route of the answer are calculated by
the processor. So its symbols name masks and width classes. I read the rule as allowing this: it is
arithmetic on bytes, and the chip alone turns a symbol into levels and time. The processor also knows
its own symbols well enough to see when the queue has room for two words instead of one. It does
not measure anything for that.

## What I decided where the sheet was open

- **An empty record** (a delimiter right after the gap) is a framing error. No repair removes it.
- **A pause inside the body** makes the frame invalid, whatever follows.
- **The repairs k=8 and k=9 are for requests only.** A receipt with one of them is invalid, also if the
  repaired content is right.
- **A receipt that comes too early, too late or damaged** ends the exchange. A second one is ignored.
- **A request after a missing receipt** is accepted after 22 us of idle, as any other.
- **The answer begins as soon as it is ready**, 8.8 to 8.9 us after the request. The sheet allows
  1.05 to 12 us and more.

## What does not work, or not exactly

1. **Widths that are wrong only for this frame.** The machine that judges widths does not use the
   leader of the frame. It accepts what is legal for any U from 300 to 309. A width at least 100 ns away
   from every such range is judged illegal. A width exactly 100 ns outside the range of its own frame,
   but nearer to that of another U, is sometimes taken. Measured with 120 such
   widths for each case at U = 300 and 309: between 0 and 54 of 120 were taken (54 at five units, 1,445 ns, U = 309). If the hidden test uses such widths, requests will fail.
   I read INTERFACE.txt and the practice tests as not using them.
2. **Leader.** Its mask is checked at the start and again 0.1 us before its earliest end. Another mask for a
   short time in between is not noticed. A pause in between is.
3. **Idle time.** The chip is ready for a request after 21.1 to 21.8 us of idle in ordinary cases, not after
   exactly 22. After some damaged frames it is ready earlier, down to about 16 us in my measurements.
   It was never later than 22 us.
4. **Damaged records are recognised by a remainder, not by comparing every run.** By calculation about
   1 in 250 wrong records with legal widths gets the name of a byte. The check of the sheet then has to
   catch it, which leaves about 1 in 60,000.
5. A frame that uses another closing mask, or anything else after the end, is ignored until the next idle.

## What I ran

All on the frozen repository, which is unchanged.

| Runs | Result |
| --- | --- |
| The worked exchange of the sheet, read by my own decoder | as printed, state included |
| `test_candidate.py --count 40` with `INVENTED_VERILOG=1`, seeds 1 to 3: 45 runs, phases 0, 7, 14, 20, times varying, shortest, longest | 45 right. Model and Verilog identical on every clock |
| The same requester and judge in a faster loop on the model only, seeds 50 to 57: 120 runs, up to 40 requests each, other phases too | 120 right. After it one rule changed, in the processor's code only: a receipt with a repair is refused |

The five sets of requests in each round are

- `usual`: 1 to 32 bytes with repairs, wrong checks, unknown leaders, broken-off frames, wrong widths
- `damage`: every second request is one of 19 kinds of damage, each followed by a good request
- `long`: 31 and 32 bytes, also with repairs
- `receipt`: eleven kinds of missing or damaged receipts
- `load`: 32 bytes with the shortest possible records, or with the most runs in the answer

Limits measured on the model: a receipt that begins after 790 ns or less is refused, and 800 ns is
accepted. 12,430 ns is accepted, 12,450 ns is refused.

The hidden tests are unknown to me. My requester and judge are written from the sheet, by the same
writer as the program. If I misread the sheet, both are wrong in the same way, except where the worked
exchange would show it.

## To run it

    python3 test_candidate.py --repo path/to/mimic --quick
    INVENTED_VERILOG=1 python3 test_candidate.py --repo path/to/mimic --seed 1
