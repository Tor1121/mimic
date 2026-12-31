# Program 22, Painted Fin: report

The program works. Every run of the final version passed, on the chip's model and on its Verilog.
It uses the processor: it is **not** an `ALONE` program, and I did not try to make one (see the end).

## What the chip does

| Machine | Job |
| --- | --- |
| 0 `edges` | Raises a flag at every change of A and C, exact to a clock, and another flag after 20 us of idle. |
| 1 `judge` | Measures every run from flag to flag and checks it against a window for its length. Checks the new mask with a table of 256 words in the store. The table knows leader, gap, the three runs of each of the four groups of a byte, and the seal. It also knows how long the rest must be for the two bits just seen. |
| 2 `bytes` | Looks at all three wires every three clocks. Raises an extra flag, which makes the judge refuse the frame, when B changes alone or a mask cannot be (2, 5, 7). Turns runs into whole bytes. |
| 3 `answer` | Waits after a good request, takes the bytes of the answer from its queue and makes every wire change. It works out the masks and the length of each rest from the bits. |

The chip shows its decision on pads 12 and 13: 0 nothing yet or damaged, 1 the leader was good and
bytes follow, 2 the request ended properly. A partial byte, a wrong duration, mask, rest or seal never gets a 2.

## What the processor does

It reads whole bytes when the interrupt pin says that one is waiting, and the two pads above. It swaps
neighbouring bits in each byte (a fixed rearrangement, in both directions), checks that there are 2 to 33 bytes
and that `c` is right, keeps `s`, calculates the answer and writes it to machine 3's queue. For a
request with a wrong check it writes a 0, which means silence. It never sees a level, a duration or a count of clocks.

## Times of the answer

A tick of machine 3 is two clocks (41.67 ns). Whole ns can differ by 1 ns.

| | Sheet, ns | Sent, ns |
| --- | ---: | ---: |
| start after the request | 4000 to 12000 | 5897 to 5967 seen |
| leader | 5850 to 6000 | 5917 |
| rest after the leader | 1300 to 1450 | 1375 |
| run k=1 | 650 to 800 | 667, and 708 before the seal |
| rest k=2 | 1300 to 1450 | 1333, and 1375 before the seal |
| seal | 7800 to 7950 | 7875 |

If the processor were late, the answer would start later. It has about 6 us to spare.

## What the chip accepts

In clocks that the chip saw. I measured the windows in the model, with and without traffic on the SPI port, and
allowed one clock more at the upper end for a late answer of the table.

| Run | Must be taken | Always taken | Never taken outside | Must be refused |
| --- | ---: | ---: | ---: | ---: |
| k=1 | 31 to 39 | 31 to 39 | 29 to 41 | up to 27, from 43 |
| k=2 | 62 to 70 | 62 to 70 | 60 to 72 | up to 58, from 74 |
| leader | 249 to 257 | 249 to 257 | 247 to 258 | up to 245, from 261 |
| seal | 374 to 382 | 374 to 382 | 372 to 384 | up to 370, from 386 |
| idle | from 960 | from 958 | from 958 | up to 956 |

The processor's bus traffic can make the table's answer one clock late. The windows allow for that. An
earlier version did not, and answered a request whose seal was 100 ns too long. The table above and all results below
are from after that correction. After some of these runs only comments
and the name of one constant in `candidate.py` changed.

## Where the sheet was open

- **After damage** the chip is silent until 20 us of idle, whatever follows. The sheet says so for a frame
  that was closed by an exact seal. For one that was not closed nothing else is possible either: the rules hold for
  all retained data, so what is damaged cannot become valid again.
- **20 us of idle inside a frame** ends it. What follows is a new frame and needs a leader.
- **Bytes**: "2 to 33 whole coded bytes" excludes a frame with only `c`, and one with 33 payload bytes.
  Both get silence, also with a right check. So does a number of groups that is no multiple of four.
- **"Apply each mask at once"**: wires that change less than about three clocks (62 ns) apart may
  count as one change. The tests stay 100 ns away from limits, so this should not matter.
- **Durations less than 100 ns outside a limit** are taken or refused, as the table above shows.
- **Commit of `s`**: at the end of a request whose check is right, also if the answer were lost. Nothing in the
  sheet of this protocol asks for a rollback.
- **The start of the answer** is free within 4 to 12 us. I chose about 5.9 us, so that the processor has time on both sides.

## What I ran

"Verilog" means `INVENTED_VERILOG=1`: every clock was compared, and none differed.

| Test | Runs | Result |
| --- | --- | --- |
| bench, 40 requests: vary, min and max, at phases 0, 1, 3, 5, 7, 10, 14, 16, 19, 20, Verilog | 30 | all right |
| bench, other seeds: vary, min and max, at phases 1, 4, 5, 10, 16, 19, model only | 18 | all right |
| mixed: vary, min and max, at phases 3, 11, 17, Verilog | 9 | all right |
| damage: at phases 0, 7, 14, 20, Verilog | 4 | all right |
| damage: other seeds, at phases 10 and 11 with Verilog, 11 and 12 on the model only | 4 | all right |
| limits: each of the 7 kinds of run, at phases 7 and 20, model only | 14 | all right |
| the plain `python3 test_candidate.py` from the unpacked zip | 1 | all right |

- **mixed**: 40 requests of 1 to 32 bytes, 12 of them damaged, three with 31 or 32 bytes, and two of those
  made only of the fastest digits. State is kept through the run. The next request usually comes after exactly 20000 ns.
- **damage**: every kind of damage I could think of, about 145 in a run, each followed by a good request that must be
  answered: leaders, gaps and seals of wrong length or mask, every bit of the check, changed bytes, no payload, too many
  bytes, incomplete bytes, a break after every run, runs 100 ns outside, wrong masks, the wrong rest,
  B moving within a run, overlaps, junk after the seal, a pause of 20 us in the body.
- **limits**: each kind of run at both limits (must be answered) and 100 ns outside (must not), at eight or more
  positions of the edge against the chip's clock.
- **bench**: `verif/invented/bench.py`, unchanged, with a description of this protocol that I wrote from the
  sheet in the form of the practice bundle. It sends 40 requests as the practice requester does. It is not in the delivery.

`test_candidate.py` contains the first three. Run it with the unpacked repository beside it, or in the folder that
`MIMIC` names.

## What does not work, or was not tested

- No known failure.
- The requester, the judge and the program come from one reading of the sheet. A misreading would be in all
  of them. The worked exchange of the sheet is the outside check: the encoder reproduces the
  lengths of its frames, and the program gives its answer bytes from its request.
- **No `ALONE` version.** Two checks that multiply, a median of three bytes, the additions and up to 33 stored bytes would
  need many table look-ups in at least 374 clocks a byte. Only one machine can use the look-up, and here the judge does.
  I estimated this and did not build it.
