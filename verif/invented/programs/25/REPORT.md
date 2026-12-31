# Program 25: Porcelain

The program answers every request of the sheet in every run I made, on the model and on the
Verilog. It needs the processor (`ALONE` is not set). I know of no request that fails.

## What the chip does

| Machine | Job |
| --- | --- |
| 3 `pause` | Finds 20 us of unbroken idle, from power-up or from the last edge of anyone, then the first fall. It wakes machines 0 and 1. |
| 0 `judge` | Looks at A, B and C together. It accepts a change of the wires only in the window that belongs to a whole number of 650 ns units. For each unit it asks a table in the store: "this state, these wires, what now?" The table is the whole grammar: leader, first idle, the four runs of a group with their lengths, the unbroken wire chosen by the group before, whole bytes only, seal, release. Anything else ends the message, and the machine waits for the next pause. |
| 1 `bytes` | Measures the cut in the pulses once more, only for its value, and puts four groups into a byte. |
| 2 `answer` | Waits from the end of the request, then makes every run of the answer from plain bytes: groups, unbroken wire, leader, seal. |

## What the processor does

It receives, through the queue of machine 1 and the interrupt pin:

- a mark when a message begins (decided by machine 3)
- the coded bytes, with every bit inverted, which it inverts back

and on output pad 12 the sign "this message ended properly" (decided by machine 0). It then checks
the number of bytes and the check, runs the stack operation, packs the answer and writes one byte
that says "stay silent" or "answer, with T = 0 or T = 2000 ns", followed by the plain coded bytes.
It never gets a level, a duration, a count of clocks or an unfinished byte, and it reads no register
that shows pads or program counters. For a damaged message it gets no sign and does nothing.

## Where the sheet was open

| Question | Decision and reason |
| --- | --- |
| T uses x[-1] | The last byte of the payload, not of the coded bytes: "x the request payload list". For n = 1 the last coded byte is the check. |
| When does a damaged message end? | The first wrong run makes the rest of the turn worthless, until 20 us of idle. On the wires this is the same as "closed" or "abandoned", because no request may begin earlier in either case. |
| Too early a start | A message that begins after less than 20 us of idle (tested from 19,900 ns down) belongs to the turn before and gets silence. Power-up counts like an edge. |
| C low during a request | A wrong mask, so damaged. Request pins are A and B. |
| 1 or more than 33 coded bytes, or an incomplete byte | Silence, state kept. The chip refuses incomplete bytes, the processor counts the whole ones. |
| Durations less than 100 ns outside a limit | Accepted or not, depending on the phase of the clock. INTERFACE.txt allows both. |
| A and B not quite at the same time | A skew that no sample of the chip shows (at most about 42 ns) is accepted. A longer one is damage. |
| When to start in the allowed 2700 ns | About 4040 ns + T after the end. The chip counts this. The processor's word arrives about 35 clocks before it is needed. |

## What I ran

All runs used `play` or `bench.py` with 48 MHz and the unchanged repository. Runs marked V had the
Verilog beside the model, which was identical on every clock.

| Run | Requests | Result |
| --- | ---: | --- |
| `sheet` (V): the worked request. Separately, my encoder gives both printed traces entry by entry | 1 | pass |
| `plan` (V): like the practice tests, 12 of 40 damaged. 6 varying, 1 shortest, 2 longest, 7 phases | 9 x 40 | pass |
| `body` (V): each run of a group too short or too long, wrong wire, gaps missing or doubled | 4 x 47 | pass |
| `frame` (V): leaders, seals, incomplete bytes, broken off after 12 places, wrong checks | 4 x 93 | pass |
| `pauses` (V): starts too early, exactly on time, late, stuck wires | 4 x 52 | pass |
| `long` (V): every length 1 to 32, slowest and fastest bytes, 34 to 41 coded bytes | 4 x 42 | pass |
| `limits` (V): each of the 35 runs of a frame exactly at both limits and 100 ns outside | 4 x 140 | pass |
| `bench.py` of the repository (V) with a Porcelain engine I wrote from the sheet for the practice kit: 4 varying, 2 shortest, 2 longest, 8 phases | 8 x 40 | pass |
| 60 starts after 19,880 to 19,900 ns, each followed by one after 20,000 to 20,020 ns | 120 | pass |

`body`, `frame`, `pauses` and `long` ran with varying times twice, shortest and longest once each, at
phases 0, 7, 14 and 20. In `body` and `frame` every damaged message is followed by a good one, whose
answer also shows that the state was kept.

To see whether the test notices mistakes, I ran ten broken copies of the program: T ignored, wrong
wire, either wire, state changed by a bad check, pause too short, pause too long, a too short run
accepted, incomplete bytes, stack of nine, a longer leader. All ten failed.

The bench engine, the 120 early starts and the broken copies were throwaway scripts and are not in
the zip.

## What does not work, and what is not shown

- **Not alone.** I did not try to build that version. The four machines and the store's look-up are
  all in use, so it would be a different design, not an extension of this one.
- If the processor is late, the answer starts later. In one run 100 extra clocks were still legal
  (about 5400 ns), and 200 were too many.
- `PIO_COMPAT.PAD_INPUTS` is on, and machines 0, 1 and 3 compare all 16 pads at once. On a real
  board the unused input pads must hold a steady level. The program writes its queues on one
  line, not four, so that pads 11 to 13 stay quiet.
- The hidden tests were not available to me, and nothing here ran on hardware.

## How to run the test

    python3 test_candidate.py --repo PATH/TO/mimic
    python3 test_candidate.py --repo PATH/TO/mimic plan vary 1 0
    MIMIC=PATH/TO/mimic python3 -m pytest test_candidate.py

With `INVENTED_VERILOG=1`, after `make -C verif/replay`, the Verilog runs as well.
