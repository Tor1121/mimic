# Program 15: Amber Stair, the device

It works in every run I made with the final program. One limit is not exact: the relation between
seal and leader (see "What does not work"). The processor is needed: `ALONE` is not set.

## What the chip does

All four machines run at 48 MHz.

| Machine | Words | Work |
| --- | ---: | --- |
| 0 `judge` | 32 | Measures the leader and every run after it. It looks at the wire every two clocks and always begins 25 clocks after the last edge. It asks the store twice per run: "is this length k = 1, 2, 3, 4, 5 or 12 for this U?" and "may this k follow here?" The second table holds the whole grammar: gap, four runs per group, the third digit, the long rest, two groups per byte, the seal only after a whole byte. Raises a flag when the seal is right. |
| 1 `bytes` | 31 | Turns the first two runs of each group into two bits each and four pairs into a byte. Passes on the end sign of machine 0, unless machine 3 objects. |
| 2 `answer` | 32 | Turns bytes into groups, calculates the third digit, makes every change of wire B. |
| 3 `pause` | 28 | Finds 20 us of high and tells machines 0 and 1. Follows every edge and objects to a run shorter than about 0.55 us, which machine 0 could miss. Gives the time of the answer. |

- **U is measured for each frame.** The leader falls into one of 10 classes. After it, machine 0 keeps
  an instruction (`out null, n`) that picks the bit of this class from each table word.
- **The answer** starts 8.89 to 8.94 us after the end of the request (allowed: 4 to 12). Its leader is
  289 clocks, so U is 668 or 669. Runs last 32k + 2 or 32k + 3 clocks for k = 1 to 4, 161 to 166 for
  k = 5, and the seal 388. All lie inside the limits for both values of U and any clock phase.
- **After any damage, and after the seal,** machine 0 looks at nothing until the next pause.

## What the processor does

It reads 16-bit words from the queue of machine 1 when the interrupt pin is high. There are three kinds:
"a message begins" (0), a byte (256 + byte) and "the message ended properly" (1). For each message it

- undoes a fixed order and inversion of the bits in each byte
- undoes the packing, wants 2 to 33 coded bytes and compares c
- calculates y and the new s, and writes the coded bytes of the answer, each with a bit
  "another one follows"

If c or the number of bytes is wrong it writes nothing, and the chip stays silent. It never gets a level,
a duration or a count. It reads only that queue and the status byte. It has no part in the time of any
edge: its first byte is in the chip about 3.9 us before the chip begins the answer.

## What I decided where the sheet was open

- **Uncertain lengths count as legal.** An edge is seen up to a clock late and a look comes every two
  clocks. If a legal pair of leader and run could have looked like this, the run is accepted. So a legal
  frame is not refused for its times.
- **Pause.** The limit lies between 19.92 and 19.97 us of high: 20 us counts, 19.9 us does not.
- **Only wire A counts for the pause.** The chip is ready again 20 us after the end of a request, also
  while a long answer still runs. The requester may not send then, so no legal traffic shows a difference.
- **Anything wrong ends the frame at once.** The sheet keeps receiving until a seal or the timeout. On the
  wires both are silence until the next pause.
- **Payload of 0 or 33 bytes:** silence, s unchanged.
- **A second frame** without 20 us of idle before it is ignored, also after a damaged first one.

## What I ran

`test_candidate.py` has a requester and a referee written from the sheet. The referee decodes the wires
by the exact limits.

With the delivered file, through `play`, with `INVENTED_VERILOG=1` (model and Verilog were identical on
every clock):

| Run | Phase | Result |
| --- | ---: | --- |
| The exchange printed on the sheet | 0 | pass |
| 40 requests, 12 damaged, varying times | 0, 7, 14 | 3 of 3 pass |
| The same, all times shortest | 20 | pass |
| The same, all times longest | 9 | pass |
| 84 requests, every second one damaged, varying times | 3 | pass |
| The same, each time shortest or longest | 17 | pass |
| 8 requests of 32 bytes, all times shortest | 11 | pass |
| Every length from 1 to 32 | 5 | pass |

Before the last tidying, which moved one constant and changed nothing else, I also used a faster bench of
my own with the same clocking, on the model only: 30 runs of 40 or 84 requests at many phases, and 10
runs of about 240 with very short pulses, noise and pauses of exactly 19,900 or 20,000 ns. All passed.

The repository's practice bench (`bench.py`, `link.py`) passed 4 runs of 40 with the delivered file, one
of them with the Verilog. For those I described this sheet to it outside the repository. The description
is mine, so this is not the hidden test.

The damage: wrong c, c of an answer, wrong leaders (also exactly 100 ns outside), frames cut anywhere,
lengths between and just outside the limits, wrong digits, half bytes, seals that do not fit U, 33 and 34
bytes, none, pulses of 250 ns, wires stuck low, frames after too short a pause, an answer as a request.

Two mistakes were found this way and corrected: the frame after an endless leader was lost, and a frame
exactly 20 us after a final pulse of 250 ns was lost.

## What does not work

- **A seal that is wrong only in relation to its leader.** A seal between 7800 and 8430 ns that misses
  12\*U to 12\*U+150 by exactly 100 ns is still taken as right in about 15 of 100 cases, at 120 ns in 4,
  and never beyond 155 ns. The error of the leader counts one and a half times here. Even a chip that
  looks on every clock could not decide all of these cases. Seals 100 ns outside 7800 to 8430 are
  refused.
- **The long rest, k = 5,** missed by exactly 100 ns is taken as right in about 2 of 1000 cases, and never
  beyond 101 ns. For k = 1 to 4 every miss of 100 ns is refused.
- These figures are calculated from the tables of the chip. My tests keep 102 ns from the limits of k = 5
  and at least 160 ns from those of the seal for this reason.
- **Not alone.** All four machines are full with the wires. I did not try to put c, the packing and the
  list of recent bytes into the chip.

## How to run the test

    python3 test_candidate.py --repo PATH/mimic --mode vary --seed 1 --phase 7
    MIMIC_REPO=PATH/mimic python3 -m pytest -q test_candidate.py
