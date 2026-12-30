# Driftwood, number 10

The program works with the help of the processor (`ALONE = False`). In every run listed below
each answer was right and each damaged request got silence. I know of nothing on the sheet that
fails. An answer without the processor was not tried.

## What the chip does

All four machines are used. Machine 2 has two pages in the store.

| Machine | Job |
| --- | --- |
| 0 `change` | Compares both wires with their last level every two clocks and reports each new mask to machine 1. It begins only at a first fall after a pause, and only if A alone fell. |
| 1 `meter` | Measures each run from report to report and decides whether it is legal: leader, one unit, one unit, two units, one unit, and the seal in the place of an entry lane. At the first wrong run it gives up until the next pause. |
| 2 `lanes` | Checks the order of the masks, turns two lanes into two bits, four groups into a byte, and gives the bytes to the processor. After a good seal it changes its page. |
| 2 `send` | Waits, asks for the decision, and makes every edge of the answer. |
| 3 `pause` | Finds 50 us with both wires high and catches the first fall after it. |

Accepted, in clocks as the chip sees them (20.83 ns each), found by sweeping each run:

| Run | Sheet | Accepted |
| --- | --- | --- |
| leader | 8800 to 9100 ns, 422.4 to 436.8 | 420 to 439 |
| one unit | 1100 to 1400 ns, 52.8 to 67.2 | 51 to 70 (entry lane 52 to 71) |
| two units | 2200 to 2500 ns, 105.6 to 120 | 104 to 123 |
| seal | 13200 to 13500 ns, 633.6 to 648 | 632 to 651 |
| idle | from 50000 ns, 2400 | from 2398 (from the program, not swept) |

Sent: leader 10125 ns, one unit 1250, two units 2333, seal 13333. The answer starts 20.27 to
20.34 us after the request's end.

## What the processor does

It polls the status byte and reads two queues. It gets only

- from machine 3, "a message begins";
- from machine 2, whole bytes (with a 1 above them), 0 for "damaged", and one word at the proper
  end of a message, which is 1 if the bytes were whole.

It checks the length and the check byte, calculates the answer, and writes the number of groups
(0 for silence) and the bytes to machine 2, with the four pairs of bits of each byte in the
other order. It never gets a level, a time or a count of edges, and it never times a wire. It
does not use the interrupt pin or the output pads.

## What I decided where the sheet was open

- **Any wrong run ends the message.** The chip then ignores everything until 50 us of idle. The
  sheet lets only idle rearm the device, so this gives the same silence as reading on to the seal.
- **The seal** and an entry lane on B begin alike. The chip decides by the length: a B in the
  place of an entry lane that lasts longer than one unit must be the seal.
- **An idle time of 49.9 us inside a message** does not rearm. A good message that follows it is
  part of the damaged one and gets silence.
- **More than 33 coded bytes, only one, or a part of a byte:** silence.
- **A pause may begin before power-up** as the chip sees it: it is loaded shortly before the
  wires have power and counts from there. A request still cannot come before 50 us.
- **Start of the answer:** near the middle of 12 to 30 us, for distance on both sides.
- **Rollback** is named under the common rules but not defined on this sheet, and the state is
  None. The program keeps nothing between messages.

## What I ran

All with the delivered `candidate.py`. No file of the repository was changed.

| Test | Phases | Verilog too | Result |
| --- | --- | --- | --- |
| `sweep`: eight runs of the frame at their exact limits and from 100 ns outside, 96 requests | 0, 7, 14, 20 | yes | pass |
| `example`: the printed exchange | 0, 7, 14, 20 | yes | pass |
| `runs`: 40 requests, three varied, one shortest, one longest, for each phase | 0, 14 | no | 10 of 10 pass |
| `damage`: 181 kinds of damage, a good message after each, with three timings | 0, 20 | yes | pass |
| `damage`, shortest and varied times only (a run with longest times was cut off by my time limit) | 7 | no | pass |
| `lengths`: 1 to 32 bytes, plain contents, 5 ms pauses | 0, 7, 14, 20 | yes | pass |
| the repository's `bench.py` with a copy of the practice engine changed to this sheet (not in the zip) | 0, 3, 5, 7, 11, 14, 18, 20 | yes | 8 of 8 pass (4 vary, 2 min, 2 max) |

The changed engine is my own reading of the sheet, so it cannot find a mistake in that reading.
The printed example can, and passes.

One fault was found on the way: when the coded answer filled its last word (3, 7, 31 bytes), the
chip waited for another word before the seal. The processor now always sends one behind it.

To repeat: `MIMIC=/path/to/mimic python3 test_candidate.py all`, with `INVENTED_VERILOG=1` after
`make -C verif/replay`. One part can be named instead of `all`. On two processors everything takes
more than an hour.

## What does not work, or was not tested

- Two changes on different wires less than about 170 ns apart can be seen as one. No legal message has
  them; the message is then judged by the masks that were seen.
- The processor has to answer within about 9 us after "the message is over", or the answer starts
  later than 30 us at the worst. In the tests it was always ready before the chip asked.
- Nothing was run on real hardware.
