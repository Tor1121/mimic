# Program 26, Juniper: report

**It works with the processor's help. It is not an `ALONE` program.** Every run listed below
passed, and in all runs of the final program the chip's Verilog did the same as its model on
every clock.

## What the chip does

All four machines run at 48 MHz.

| Machine | Work |
| --- | --- |
| 0, judge | Measures the leader to one clock. Then it checks every run of the frame: the wires must keep their state until a window opens and must change before it closes. The windows come from a table in the store (1,024 words, by looking up), chosen by the leader's length and the place in the frame. It also checks that the two wires of a group have k and 5 - k. |
| 1, digits | Turns wire and length of each run into bits and bits into bytes. Sees the closing mark, checks that the bytes are whole and that the mark is on wire B, waits 20 clocks for objections of the others, and decides that the message ended properly. |
| 2, answer | Page "watch", during a request: both wires low, or a change from one wire to the other without a pause, is an objection. Page "send": waits out the 4000 ns, then sends leader, gap, all groups and the end. |
| 3, pause | Finds 20 us of idle, checks that the message then starts on wire A alone, and tells whether the leader had an odd number of clocks. |

An objection of any machine makes the chip silent until the next pause. Edges are found to one
clock, and each run is measured from the edge before it, so nothing adds up over a long message.

The answer has fixed times: leader 281 clocks (5854 ns, U = 650), runs of 35, 66, 97 and 128
clocks for k = 1 to 4, end 378 clocks. All lie inside the limits by at least 3 clocks, apart from
the leader, for which U = 650 holds from 5850 to 5858 ns.

## What the processor does

It gets three kinds of words from the queue of machine 1: "a new message", a byte, and "the
message ended properly". It looks at the interrupt pin (a word is waiting) and, for a long answer,
at the status byte (room in the queue). It gets no level, duration or count.

1. It sorts the bits of each byte. The chip delivers a group as first wire, two high bits
   inverted, second wire. The bytes of the answer go back in the same order, not inverted.
2. After "ended properly" it checks the number of bytes (2 to 33) and the check byte.
3. If they are right it calculates the answer, updates s, and writes the number of groups less one
   and the bytes. If not, it writes one 0, which means silence.

A message that the chip rejects is never reported as ended, so it cannot change s.

## What I decided where the sheet was open

- **Changes that are too short, or without a pause.** The sheet has no rule for a glitch. Any change
  that is not in the frame's order makes the message invalid.
- **A closing mark that is wrong.** After any violation the chip stays silent until 20 us of idle.
  So it makes no difference whether a wrong mark closes the reception or not.
- **An answer leader in a request** (5850 to 6218 ns) is an unknown leader: silence.
- **Threshold for the pause.** Between the 19,900 ns that must not count and the 20,000 ns that
  must, the chip changes over at 19,920 to 19,960 ns (measured).
- **s commits** when the message has ended properly, before the answer is sent, as the common rules
  say.
- **Start of the answer.** The sheet leaves 4000 to 12000 ns. The chip starts after 6.83 to 6.86 us.
  It alone ensures the 4000 ns.

## What I ran

| Run | Result |
| --- | --- |
| `test_candidate.py`, all 40 runs, 1,522 messages, with `INVENTED_VERILOG=1` | 0 failed. 29.2 million clocks, all identical in the Verilog |
| The practice bench (`bench.py`, `link.py`) with an engine I wrote for this sheet: 21 runs of 40 requests, one at each phase 0 to 20, seven each of `vary`, `min`, `max`, with the Verilog | 21 of 21 pass. The engine is not in the delivery |
| The decision table against every leader (5200 to 5527 ns), every k, every legal duration and every illegal one 100 to 399 ns outside, at every position of the clock | No legal duration is refused. Illegal ones get through only as described below |
| Two faults planted in a copy: s not halved, windows that open three clocks early | The test finds both |

The 40 runs of the test, at phases 0, 3, 7, 11, 14, 17 and 20:

- `mixed`, 16 runs: forty requests of 1 to 32 bytes at random, shortest, longest and extreme times,
  with wrong checks, leaders, ends, single runs, broken messages, and 0 or 33 payload bytes
- `limits`, 12 runs: every run exactly at a limit, and single runs 100 ns outside
- `breaks`: a message that stops after each possible run, each time followed by a good one
- `masks`: wrong wires, both wires, no pause between masks, gaps in leader and end, half a byte
- `pauses`: up to 19,900 ns of idle inside a message, wires stuck low, spikes
- `every_byte`: all 256 values in messages of 32 bytes

Both sides of the test were written from the sheet, by the writer of the program. A
misunderstanding of the sheet would be in both. The worked exchange printed on the sheet is checked
against the requester, the judge and the byte rules.

To repeat: `MIMIC=/path/to/mimic python3 test_candidate.py`, about 25 minutes on two processors.

## What does not work

- **A closing mark that is wrong by almost exactly 100 ns can get through** if the chip sees the
  leader as 251 or 261 clocks (about 5208 to 5251 or 5416 to 5459 ns). Then a mark up to 101 ns too
  short or up to 121 ns too long is sometimes accepted. There the samples of a 48 MHz clock do
  not always tell legal from illegal, and I chose never to refuse a legal message. All other
  runs, and all other leaders, are exact.
- **The chip does not work alone.** The timing check needs the store's look-up all the time, and
  only one machine can have it. The arithmetic would need it as well: sums, the four channels, and up
  to 32 bytes of answer that must be ready before the first one is sent, because the check byte goes
  first. I estimated this and did not try to build it.
- Nothing was tried on real wires or a real chip.
