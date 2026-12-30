# Program 43, Marble Estuary: report

The chip is the device of the sheet, with the processor's help (not `ALONE`).
Every request I sent it in the final runs was answered or ignored as the sheet
says, on the model and on the Verilog. **One limit remains:** a duration that is
wrong by 100 to about 180 ns is not always refused (see "What does not work").

## What the chip does

| Machine | Task |
| --- | --- |
| 0 | Samples the four wires together every 2 + 106/256 clocks (50.3 ns), six times per U. |
| 1 | Finds every change of the mask and measures every run in samples. Tells machine 2 the mask, each further unit, and "this run had a wrong length". |
| 2 | Finds 22 us of idle, the leader (12 units, mask 1 or 4) and the idle after it (2 units). Turns masks 5, 10 and 9 into data. Any other mask, or a wrong width, spoils the piece. Three pages of program. |
| 3 | Counts the units of the delimiters (7 append, 8 replace, 9 extend, all else is fatal). Checks the closing mask: 14 equal units and nothing before them since the last delimiter. Sends the answer. Measures the time in which a receipt may begin. Six pages. |

The answer has U = 307 ns (leader 177 clocks), 15 clocks for each unit, a closing
mask of 204 clocks. It begins about 7.0 us after the request in ordinary cases and
between 5.7 and 10.8 us in all runs. The sheet allows 1.53 to 12.2 us for every
`x[0]`, so T needs no special care. The start cannot be too early: a page change of
100 clocks lies between the end of the request and the leader.

## What the processor does

It receives, through the queue of machine 3, always after the chip has decided:

- the signs "a request begins", "a receipt begins", "closed by mask 5" or "9", "dead"
- for each delimiter one word: the data bits since the last delimiter, and append, replace or extend

A data bit comes as a pair: 01 is 0, 10 is 1, and 11 is "the same bit as before, sent
with the long-run mask". A spoilt piece has more pairs than a byte can have.

It keeps the list of records and applies append, replace and extend to it, looks up
each record in the table of the 256 codes, undoes the XOR, checks the sum, keeps `s`,
and calculates the answer. For each closed frame it returns one verdict: silence, or
the records of the answer. A record is again eight pairs, with the three masks for
"0", "1" and "long run" that follow from `h`. The chip turns pairs into masks and
makes every change and every delimiter.

The processor never gets a wire level, a time or a count of clocks, and reads no
register that shows pads or program counters. It uses the SPI port and the interrupt pin.

**Two points a strict reader may want to look at:**

- A run of mask 5 or 10 that lasts 7 or 8 whole units has a width the chip accepts.
  That such a run needs mask 9 from the seventh unit on is a rule of the code. The
  processor applies it, when the record is not in the table.
- Two parts of a byte joined by "extend" are joined by the processor.

## What I decided where the sheet was open

1. A delimiter with no run before it is a framing error. It cannot be repaired.
2. If "extend" joins two runs of the same mask, the record is damaged, because no code
   contains such a pair. A later "replace" can still remove it.
3. Delimiters of 8 or 9 units in a receipt make it invalid.
4. A receipt must start 800 to 12400 ns after the answer. The chip accepts about 735 to 12470.
5. Only a completely correct receipt changes `s`. A missing or bad one leaves the change
   that the request made.
6. After a frame that is dead or closed, the chip listens again only after 22 us of idle.
   It distinguishes 21900 from 22000 ns, also at power-up.
7. A first mask other than 1 (or 4 for a receipt) spoils the turn until the next idle time.

## What I ran

`test_candidate.py` holds a requester, a strict decoder and a judge written from the
sheet. The judge sees only the wires. It checks the printed example too.

Final version of `candidate.py`:

| Run | Result |
| --- | --- |
| My 40 mixed requests, 110 runs with random seeds, phases 0 to 20 ns, three timing modes, model | 110 passed |
| `bench.py` with a copy of the practice engine to which I added this sheet, 11 runs, all three modes, Verilog | 11 passed, see below |
| `example`, model and Verilog | passed |
| `lengths`: 1 to 32 bytes, fewest and most runs, Verilog, min and max | passed |
| `damage`: over 360 requests, every kind of damage followed by a good message, Verilog | 2 of 2 passed |
| `repairs`: append, replace, extend, repeated, long-run bytes split, Verilog | 2 of 2 passed |
| `hurry`: the shortest pieces, up to 25 repairs for one byte, Verilog | 2 of 2 passed |
| `receipts`: 14 kinds, good and bad, idle of 21900 ns, Verilog | passed |
| `patience`: hanging wires, pauses to 5 ms, Verilog | passed |
| `bytes`: every byte value, Verilog, min and max | passed |

In every Verilog run the model and the Verilog agreed on every clock.

One bench run (seed 206, max) first failed with "receipt mismatch". The fault was in my
adapter: it looked up the receipt by the answer alone, and two requests had the same
answer. With that corrected the same run passes. I have not seen the real hidden
test, so my bench copy only shows that the program works in that frame.

## What does not work

**Durations wrong by little.** INTERFACE.txt says that errors are at least 100 ns
outside a limit. With one sample every 50 ns and one fixed set of limits for all U,
the chip refuses for certain only from these distances on. Between 100 ns and the
distance given it may accept the wrong duration, depending on the phase.

| Duration | Refused for certain when wrong by |
| --- | --- |
| run of 1 unit | 122 ns too short, 104 ns too long (480 ns, as in the sheet's example, is always refused) |
| runs of 2 to 5 units | 108 to 150 ns |
| runs and delimiters of 6 to 9 units | 146 to 183 ns |
| leader | 100 ns too short, 115 ns too long |
| closing mask | 96 ns too short, 148 ns too long |
| idle of 22000 ns | 100 ns |

The table is calculated from the sampling. All legal durations are accepted at every phase.
My damage tests use errors beyond these distances, so they do not show this weakness.

**A pulse shorter than one sample** (about 50 ns) can be missed.

**Speed.** With endless repairs of the shortest kind the processor falls a little
behind. The latest answer I saw began 10.8 us after its request.

## How to run it

    MIMIC=<repo> python3 -m pytest test_candidate.py
    python3 test_candidate.py --repo <repo> --phase 7 --mode min --seed 3 forty damage

`INVENTED_VERILOG=1` adds the Verilog, after `make -C <repo>/verif/replay`.
