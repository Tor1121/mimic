# Program 19, Quince: report

**It works, with the processor's help** (`ALONE = False`). All 29 runs of 40 requests passed on the
final `candidate.py`, each with the Verilog beside the model and no clock on which they differed. One
limit is known: a seal that is wrong by exactly 100 ns is now and then taken for a right one (see
"What does not work").

## What the chip does

| Machine | Job |
| --- | --- |
| 0 `runs` | Measures the leader and every run of 1 to 5 units, to the clock. After each run it asks a table of 2,048 bytes in the store: is this legal for this leader? The table was made in `setup` and never changes. |
| 1 `digits` | Counts the units of each low, puts four pairs of bits together to a byte, and checks the grammar: the long gap only after the fourth group, the seal only after a long gap, one unit after the leader. |
| 2 `answer` | Waits about 8.4 us from the end of the request, then sends leader, gaps, groups and seal. |
| 3 `pause` | Finds 20 us of idle (also after power-up), and measures the seal: 12 units are 1.5 leaders, so it counts three clocks there for every two of the leader. |

The answer uses U = 666 ns: the leader lasts 288 clocks (6000 ns), a run of k units 32k + 2 or a few
clocks more. It began 8416 to 8478 ns after the request in every run of my own test. With a shorter wait, tried
in one run, the processor's bytes were there after 4.4 us, so the start is timed by the chip and not by the processor.

## What the processor does

It gets 16-bit words from machine 1, and nothing else:

- `0`: a new message has begun, forget what you have
- `0x100 + byte`: a byte
- `1`: the message ended properly. This word never comes if any run, gap or the seal was wrong.

It undoes the scrambling, checks the number of bytes and the check byte, keeps `s`, calculates the
answer and writes it into the queue of machine 2: the number of bytes less one, then the bytes. For a
wrong check byte it writes `0xFF`, which means silence. It uses the interrupt pin, the queues and the
fill level of the send queue.

## What I decided

- **The scrambling is done by the processor.** Each pair of bits is sent as `v ^ (b & 3)`, with b the
  byte before. That is `byte ^ 0x55 * (b & 3)`: it needs no time and no level, only bytes. The chip
  delivers the pairs as they were on the wire, already as whole bytes.
- **"Closes reception even if invalid."** After any mistake the chip ignores everything until 20 us of
  idle. That is the same thing seen from outside, because a frame with a mistake can never become valid.
- **Frames of 34 or more coded bytes** have right timing, so the processor refuses them by their number.
  It also refuses frames with one coded byte or none.
- **Where the limits lie.** A duration is known to 21 ns either way. For runs of 1 to 5 units no legal
  run can be refused and no run that is 100 ns off can be accepted. For the idle time the limit lies
  between 19,900 and 20,000 ns.
- **U of the answer** follows from its own leader, as the sheet says. I send always the same one.

## What I ran, and the result

All on the final file.

| Test | Runs | Result |
| --- | --- | --- |
| `test_candidate.py`, plain: 28 good requests, 12 damaged (check, leader, broken off, one wrong run) | 1 with Verilog, 4 in pytest | pass |
| `test_candidate.py`, hard: 24 good ones and 16 kinds of damage in one run (list below) | 8 with Verilog, 4 in pytest | pass |
| `test_candidate.py`, edge: 12 seals wrong by exactly 100 ns in each run | 3 with Verilog | pass |
| 32 equal bytes ten times over, so that the run length passes 256, with damaged messages between | 2 in pytest | pass |
| Power-up: a request after 20,000 ns is answered, one after 19,900 is not | 2 in pytest | pass |
| `bench.py` with the request generator and judge of the practice kit, to which I added a description of Quince from the sheet | 17 with Verilog | pass |
| The worked exchange of the sheet, read by my judge | in pytest | pass |

The 29 runs with Verilog are 9 with shortest times, 8 with longest and 12 with varying ones, at the
phases 0, 3, 5, 7, 10, 11, 14, 17 and 20.

The hard kinds: a low 100 ns too short or too long, the same for a short gap and for a long gap, a seal
130 ns off, a wrong leader, no byte at all, one byte, 34 bytes, a long gap inside a byte, a long gap after
the leader, a short gap after a byte, a seal inside a byte, a pulse of 250 ns inside a run, a seal of 9 to
30 us, a good frame that follows a bad one too early, and a good frame after 19,900 ns of idle. Good
messages follow all of them.

Beside this I calculated, for every leader from 5200 to 5527 ns, what the table and the seal limits say
to durations on both limits and 100 ns outside.

## What does not work

- **A seal wrong by exactly 100 ns can pass.** The sheet's window for 12 units moves by 1.5 ns for every
  nanosecond of the leader, and a 48 MHz chip knows both only to a clock. Together that is a little more
  than the 100 ns between right and wrong. I chose the limits so that a legal seal is never refused. By
  calculation, a seal that is 100 ns too short is then accepted in 0.5 % of cases and one that is 100 ns
  too long in 0.2 %. The 36 such seals in the edge runs were all refused.
- **The chip does not do it alone.** I did not try: the check has a product and a place in the middle of
  the message that is known only at the end, and the chip has little arithmetic.

## How to run the test

    MIMIC=/path/to/mimic python3 -m pytest -q test_candidate.py
    MIMIC=/path/to/mimic INVENTED_VERILOG=1 python3 test_candidate.py vary 7 14 hard

`MIMIC` is not needed if the repository is beside the files, above them or in the current directory. The
pytest set takes about fifteen minutes (13 passed, run from an unpacked copy of this zip). No file of the repository was changed.
