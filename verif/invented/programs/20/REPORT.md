# Program number 20: Rain Barrel

It works with the processor's help: every run I made of the delivered file is right, on the
chip's model and, where noted below, on its Verilog. It does not work without the processor
(`ALONE` is not set).

## What the chip does

Everything with wires and time. All wires and machines run at 48 MHz, a clock is 20.83 ns.

| Machine | Program | Task |
| --- | --- | --- |
| 0 | `frame` | Counts the idle time (20000 ns), checks the leader (A alone, 5200 to 5350 ns), and marks each pulse: does it begin a byte or not? |
| 1 | `judge` | Measures every run after the leader: 650 to 800 ns, a long gap 1300 to 1450 ns, the seal on C 7800 to 7950 ns. It says "valid end" only if the bytes are whole and nobody has complained |
| 2 | `value` | Turns two lanes and a tail into 4 bits and two groups into a byte, refuses combinations above 15 and long gaps in a wrong place, and hands bytes to the processor |
| 3 | `watch` | Page 0, while a request comes: exactly one wire is low, and the same one for the whole pulse |
| 3 | `send` | Page 1, after a valid end: takes each byte of the answer from the store, looks up its lanes and tails in a table, and makes every wire change |

The answer uses constant times inside the limits: leader 284 clocks (5917 ns), runs 32 to 35 clocks
(667 to 729 ns), long gaps 65 to 67 clocks (1354 to 1396 ns), seal 377 clocks (7854 ns). It began
6758 to 7429 ns after the request in the random runs, limits and corner cases. The chip alone keeps the earliest start: after a
valid end it waits about 4.7 us, however fast the processor is.

## What the processor does

It waits for the interrupt pin and reads words from one queue. A word is one of three things: "a
message begins", a whole byte with its bits inverted, or "the message ended properly". After the last
one it undoes the packing, checks the count (2 to 33) and the check byte, keeps `s`, and calculates
the answer. It then writes one byte to the chip, "answer" or "stay silent", and the bytes of the
answer into the store, the last one marked. A damaged message never gets the word "ended properly", so
its bytes are thrown away when the next message begins.

It never sees a level, a duration, a count of clocks or edges, or bits that still need time to be
understood. The step from lanes to numbers (base three) and back is made in the chip, not in the
processor. It reads no register at all while it runs, only that queue.

## What I decided where the sheet was open

- **After the first error a message is dead until 20000 ns of idle.** The sheet says that a seal closes
  reception even if the message is invalid, and that input after that is ignored. An unclosed message
  with an error can never become valid either, so on the wires both are the same: silence.
- **A pulse of the seal's length on C after a whole byte is the seal**, also where the sender meant something
  else. What comes after it is ignored: a message that is right up to there gets its answer.
- **A request that starts before the idle time is over** is not a request. It gets silence, and the
  20000 ns begin again after its last edge. The chip arms after 957 clocks (19.94 us). This lies in
  the 100 ns that INTERFACE.txt leaves free.
- **Power-up** counts as an edge at time 0, so 19900 ns after it is too early as well.
- **"Reject combinations outside one nibble"**: a group above 15 is damage, also if everything else fits.
- **A mask that changes inside a pulse** without a release makes two runs, each judged alone. So it is
  damage, also if both together last 650 to 800 ns.
- **More than 33 coded bytes, none, or half a byte** before the seal: silence.
- **The state** changes only for a valid request, at its end. Whether the answer is heard does not matter.
- **A wire stuck low**, however long, does not arm the chip. The idle time begins at its release.

## What I ran

The sheet's worked exchange is in the test: the chip gives the printed answer, and my encoder gives
both printed traces to the nanosecond.

All results are of the delivered `candidate.py`, unless it says otherwise. "Verilog" means
`INVENTED_VERILOG=1`: the model and the Verilog agreed on every clock.

| What | Result |
| --- | --- |
| `test_candidate.py`, 12 tests, phases 0, 3, 7, 11, 14, 20; times varied, shortest, longest; 14 kinds of damage, most followed at once by a good request (Verilog) | 12 passed |
| `bench.py` of the repository, 40 requests a run, with a bundle I made from the practice judge and my own reading of the sheet; random seeds and phases, 18 varied, 6 shortest, 6 longest (Verilog) | 30 of 30 pass |
| Each kind of run at both limits and 100 ns outside, at 21 positions between two clock edges, phases 0 and 7 | 1512 frames, all right |
| Idle after power-up: 19900 silent; 20000, 20021 and 40000 answered; phases 0, 7, 14, 20 | right |
| A message that breaks off at any place, or is one run only, then a request after exactly 20000 or 19900 ns | 3037 frames, all right |
| Good requests with leader and first gap at their limits, random idle time | 2000, all answered |
| Whole messages, good or with a wrong check, followed by more pulses | 1200 frames, all right |
| Random requests, more than half of them damaged or too early, in 13 ways, random phase | 400 runs of 60 requests, all 24000 right (9693 answers) |
| Corner cases: a wire low for 65 us, 5.3 ms of idle, 60 coded bytes, 300 pulses, 32 bytes at full speed, at phases 0 and 14 | right |

The bundle is not the hidden test. If I had misread the sheet, my tests would share the error. Only the worked
exchange is independent of me.

**Three errors found on the way** by the long random runs, all rare and all corrected. Each has a test of its own
now, which fails with the old program.

1. When the leader's flag came in the very clock in which a watchdog of `judge` ran out, the first gap was
   measured 2 clocks late. Of good requests with the shortest leader and gap about 1 in 75 got silence.
2. When a message was nothing but a leader, or part of one, the count of the idle time began up to 8 clocks late. A
   request after exactly 20000 ns was then missed.
3. When pulses came right after a seal, the chip saw a valid end but did not tell the processor. Machine 3 then
   waited for a word that never came, and the later answers were out of step.

I also broke an earlier version of the program on purpose in six places (whole bytes, seal on C, damage flag,
turning the state, the answer's leader, the idle limit). The test noticed each, two of them only with some seeds.

## What does not work, and limits

- **Not alone.** The processor calculates. I did not try a version without it. The state depends on every byte
  in payload order, but the odd ones arrive only after the check byte, whose place is known only at
  the end. Checksum, largest, smallest and up to 32 steps of state would then have to fit between the
  end and the answer, on a chip that cannot add. I judged that out of reach and did not prove it.
- **A very short second mask** can escape `watch`: one that lasts less than about 6 clocks (125 ns) at the start or
  the end of a pulse, if the pulse as a whole has a legal length.
- **The latest start is not guarded.** The answer starts when the processor says so. With the
  processor of the tests there are more than 4 us to spare. One that took much longer would answer late, and one that
  never decided would leave machine 3 waiting.
- The limits of the receiver lie inside the 100 ns that the tests leave free, not at the exact nanosecond.

## To run the test

    MIMIC=/path/to/mimic python3 test_candidate.py --seed 1 --mode vary --phase 7
    make -C /path/to/mimic/verif/replay
    INVENTED_VERILOG=1 MIMIC=/path/to/mimic python3 -m pytest test_candidate.py

`MIMIC` is the unpacked repository. Nothing in it was changed.
