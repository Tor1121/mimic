# Osprey, number 47

**It works in every test I ran.** The chip needs the processor's help: `ALONE` is not set.
Two things a reader should know are under "What does not work, and what is open to argument".

## What the chip does

| Machine | Program | Task |
| --- | --- | --- |
| 0 | `edges` | Looks at the four wires every 2 clocks. At every change it passes on the mask that ended and whether the wires are now released. It is held while the chip itself talks. |
| 1 | `timer` | Adds how long that mask was held: steps of 2 clocks up to about 5.5 us, then of 8 clocks, placed so that the limits 12400 ns and 22000 ns fall between two steps. After 27 us it stays at the last step, so a pause may be as long as it likes. |
| 2 | `prefix` | Turns the masks of a byte into bits (`0`, `10`, `110`, `111`). |
| 3 | `judge` | Follows the frame. Two look-ups in the store for each mask: which legal time is this, if any, and may this mask with this time stand here? Checks leader, gap, masks, widths, delimiters, close, release, idle time and the receipt's delay. |
| 3 | `sender` (second page) | Leader, gap, every run, every delimiter, close and release of the answer. Afterwards it swaps back to `judge` in the state "after our answer". |

The judge tells the processor codes and bytes on the pads 12 to 15, four bits at a time, with a
pulse on the interrupt pin:

- a byte ended properly, with its value. The last two bits come beside it, because they are in the
  length of the last run
- a delimiter: append, replace the last one, replace the last two
- the last byte was damaged after all
- a request or a receipt began, or ended properly

A frame that dies has no end code. The processor is silent on SPI while a frame comes in.

The answer starts about 6.05 us after the request ends. The sheet allows 1.05 us + T to 12 us + T.
It uses U = 300 ns: a leader of 173 clocks, runs of 14 k + 3 clocks (354 ns for k = 1, 2104 ns for
k = 7), a close of 203 clocks.

## What the processor does

- keeps the list of bytes and applies the three kinds of delimiter to it
- undoes the XOR with r x 85, unpacks the bytes and compares the check
- calculates y, the state s, the receipt it expects, and the check of the answer
- works out the answer's bytes and, for each byte, the sheet's list W: pairs of a mask number (1 to
  14, already moved by h) and a number of units (1 to 6). One pair is one byte in the queue
- says GO after a valid request, and nothing after an invalid one. Then it keeps the queue filled. The
  interrupt pin changes its level each time the chip begins a record
- commits the receipt only if it is valid and equal to z

It never gets a level, a time, a count or a program counter. It uses `desk.host`, `desk.run`,
`desk.interrupt` and `desk.flag`, and reads no register after setup.

## What I decided where the sheet was open

- **Close mask inside a record.** A mask held 4200 to 4290 ns only closes if the wires are released
  after it. Otherwise it is a damaged run, which a repair may remove.
- **Width of a removed run.** Any width and any mask from 1 to 14 may be removed. Mask 15 with a wrong
  width, mask 0, an empty record and a repair without its target kill the frame.
- **Width of kept runs and of delimiters.** They are judged against all units from 300 to 309 ns at
  once, not against the unit of this frame. See below for what follows.
- **Receipt.** Its start delay counts as a timing rule. A receipt that starts 100 ns too early or too
  late is not committed. A receipt with a delimiter 8 or 9 is invalid.
- **After a request that gets silence**, everything is ignored until 22000 ns of idle, also a frame
  that would be a correct receipt.
- **A request after a missing or bad receipt** is taken after 22000 ns of idle, counted from the last
  edge. The state keeps the commit of the request before.

## What I ran

All with the files in this zip and the 48 MHz bench of the repository.
`test_candidate.py` has the requester I wrote from the sheet. It first reads the sheet's worked
exchange. It then sends 40 requests, 12 of them damaged in 14 ways, and many of the good ones with
repairs. It judges each answer to the nanosecond, and sends receipts, some of them wrong, early, late
or missing. The pauses between requests last from exactly 22000 ns to 3 ms. The state is never reset
inside a run.

| Test | Result |
| --- | --- |
| 40 requests with the Verilog: vary, min and max at the phases 0, 7, 14 and 20, and 8 more with varying times at other phases | 20 of 20 runs pass. The Verilog did the same on every clock |
| Each of the 14 kinds of damage followed directly by a good or repaired request (vary, min, max) | 3 of 3 runs pass |
| 32-byte messages made of nearly the shortest codes, in both directions, fastest and slowest requester | 16 of 16 answers right |
| The practice bench's own generator of requests with this sheet put into it (repair, restart, unknown, short, timing, check) | 3 of 3 runs pass |
| Receiver alone against a strict receiver in Python, 320 random frames, some after a pause of 21900 ns or less | no difference |

    python3 test_candidate.py REPOSITORY --all
    INVENTED_VERILOG=1 python3 test_candidate.py REPOSITORY --seed 5 --phase 14

The second line needs `make -C verif/replay` first. I built that in a copy: no file of the repository
was changed.

## What does not work, and what is open to argument

1. **A few illegal widths are accepted.** The chip looks every 2 clocks (42 ns) and does not use the
   leader's length to narrow the bands. For runs of 1 to 3 units, every width 100 ns or more outside
   its limits is refused. For 4 to 6 units an error of up to 111 ns can pass, for delimiters (7 to 9
   units) up to 161 ns. This needs an unlucky unit: a delimiter that is too long with U near 300 ns,
   or too short with U near 309 ns. INTERFACE.txt lets tests go down to 100 ns, so a test that puts an
   error just there would get an answer where silence is due. No legal width is ever refused for this.
2. **The code list W of the answer comes from the processor.** The chip alone turns a pair into a mask
   and a time and makes every change of the wires. But which mask number and how many units belong to
   a byte is worked out by the processor. I read this as part of "the bytes of the answer". A stricter
   reader could want that step in the chip. I did not find room for it. In the receiving direction the
   chip does the step itself. There the processor only XORs the last two bits into the byte.
3. **On a real board.** `edges` compares all 16 pads at once. In the bench, pads 4 to 15 read zero.
   On a board the host's SPI lines are among them, so they would have to be quiet, and at zero, while a
   frame comes in. They are quiet here, but chip select rests high. During the answer's delimiters the
   unused pads 4 to 7 are pulled low as well.
4. A change that is undone within about 10 clocks (0.2 us) can be missed. The sheet's rule of 250 ns
   for each wire makes that impossible for a single wire.
