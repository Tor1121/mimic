# Program 48, Hazel Spire

**It works.** All 59 runs of the final `candidate.py` pass: 48 on the model and 11 with the chip's Verilog
beside it, which agreed on every clock. The processor calculates while messages arrive, so `ALONE = False`.

Two things to know first:

- **A few illegal lengths are accepted.** Every legal length is always accepted. Close beyond a limit, up to
  194 ns, some illegal ones are too. The table is under "What does not work".
- **One point of the processor rule deserves a look.** With each header and each delimiter the processor gets
  a small sign that the chip has chosen. It is described under "What the processor gets".

## What the chip does

All four machines work as a chain of queues. Nine pages of program lie in the store.

| Machine | While it receives | While it sends |
| --- | --- | --- |
| 0 | Samples the four wires, measures every run, gives it the sign of its length, measures 22 us of idle | Turns a byte into masks and unit counts, both rotations included |
| 1 | Leader, gap, body, idle where none may be, closing mask, end of the frame, receipt or request | Times and drives every change of the answer |
| 2 | Puts the runs of a record in the order of the positions, rejects widths other than 1 to 3, carries a record on when a later piece extends it | |
| 3 | Turns the positions into a byte, checks that all widths fit one of the three patterns of `r%3` | |

- A unit of the answer is 15 clocks and its leader 178 clocks, so U = 309 ns and every run is inside its limits.
- The answer begins 7.3 to 11.3 us after the request. The sheet asks for 1.05 + T to 13 + T us. The start is
  never too early, because two page changes of 100 clocks lie before it.

## What the processor gets

- **Output pad 12**: the frame has ended properly.
- **One word for each record**: the byte's minority positions, which of the three width patterns they have (or
  "damaged"), and the signs of the delimiter and the header.

A sign is a number of seven bits that machine 0 gives to a run according to its length. Six signs mean append,
replace or extend (two each). Six mean a count of 0 to 4. The processor looks a sign up in a table of these. Any
other sign means that the chip has found no legal length there, and the record or the frame is damaged. The
processor never orders signs or calculates with them, and it gets none for the position runs, the leader, the
gap or the closing mask.

The weak point: different illegal lengths have different signs, so the word says more than "damaged", although
nothing uses it. I looked for a way to reduce them to one inside the chip. I found no class word that does it,
and the program memories of all machines that receive are full or have three words left at most.

## What the processor does

- Inverts the positions if v is 0, subtracts 13r, compares the width pattern with `r%3` and the number of
  positions with the count of the header.
- Keeps the list of records: append, replace the last, or take the extended version of the last. The chip has
  already joined the pieces.
- Calculates both checks, the state s, the answer and the expected receipt.
- Sends one word for each byte of the answer: its minority positions, their count, and where the two rotations
  begin. If a request is wrong it does nothing, and the chip stays silent.

It reads the queue of machine 3, writes the queue of machine 0 and the register INTE, and looks at the interrupt
pin and at pad 12. It drives and times no wire.

## What I decided where the sheet was open

- **Edits work on the last record only.** A new append makes the record before it final.
- **A record is whole or not at the moment it is final.** Damage in it does not matter if a later delimiter
  replaces it. Idle, a wrong delimiter and an edit without a record end the frame's chance for good.
- **A header inside a record**, also as the start of an extending piece, never fits a byte. The record is
  damaged until it is replaced.
- **Replace and extend in a receipt** make it invalid. The sheet allows repairs in requests only.
- **After a wrong receipt** the state stays as the request left it.
- **A frame that is damaged** is ignored until 22 us of idle have passed, whether or not it still closes.
- **The answer uses one U and nominal times**, not random ones. The sheet allows any time within its limits.

## What I ran

`test_candidate.py` has a requester and a complete decoder written from the sheet. It checks every answer to the
nanosecond, sends receipts, and compares the state through all later answers.

| Kind | Requests in a run | What it is |
| --- | ---: | --- |
| `mix` | 40 | The mixture of the practice tests: lengths 1 to 32, 6 repairs, 12 that must get silence |
| `wild` | 126 | 63 cases of repair or damage in frames and receipts, each followed by a good request |
| `fast` | 3 | Requests made of the shortest possible bytes, 20 and 32 long |
| `brief` | 3 | Answers made of the shortest possible bytes, 17 and 32 long |

Results of the final version, with random, shortest and longest times:

| | Runs | Phases | Result |
| --- | --- | --- | --- |
| Model | 40 `mix`, 8 `wild` | 0, 7, 14, 20 and 11 | all pass |
| Model and Verilog | 6 `mix`, 3 `wild`, 1 `fast`, 1 `brief` | 0, 7, 14, 20 | all pass, no clock differs |

The sheet's worked exchange passes too: answer, receipt and state. To repeat:

    MIMIC=/path/to/mimic python3 test_candidate.py                 # the exchange and seven runs
    MIMIC=/path/to/mimic python3 test_candidate.py 301:vary:7:wild # seed, times, phase, kind

For the Verilog, run `make -C verif/replay` in the repository and set `INVENTED_VERILOG=1`. No file of the
repository was changed.

## What does not work

**Lengths.** Inside a frame machine 0 looks at the wires every second or third clock, and it does not adapt to the frame's U. I
calculated the sign of every length, for every U from 300 to 309 and every way the clock can fall. Every legal
length gets a right sign. These illegal ones, 100 ns or more outside a limit, can be accepted:

| Run | Too short by up to | Too long by up to |
| --- | ---: | ---: |
| Leader of a request | 162 ns | none |
| Closing mask | 179 ns | none |
| Gap | none | 115 ns |
| 1 unit | none | 124 ns |
| 2 units | none | 115 ns |
| 3 units | 114 ns | 107 ns |
| 4 units (header) | 131 ns | none |
| 5 units (header) | 149 ns | 194 ns |
| Delimiter | 183 ns | 161 ns |

Beyond these distances everything is rejected. A run of 480 ns, the damage in the sheet's own example, is always
rejected. A length halfway between 7 and 8 or 8 and 9 units can pass as one of its neighbours.

**Idle.** A request that starts after 21.85 to 21.9 us of idle, instead of 22, can be accepted.

**Receipts.** The start delay is not checked against 800 to 12400 ns. A correct receipt that comes too early or
too late still changes the state. A receipt's leader may also be up to 135 ns too long.

**On a real chip.** The programs compare all sixteen input pads and expect 4 to 15 to be constant, as in this
test bench. On a board the SPI lines are on some of them. Machine 0 would then see false changes, so it would
need another way to look at only four wires.
