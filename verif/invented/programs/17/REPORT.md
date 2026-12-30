# Wicker, program 17

**It works, with the help of the processor.** All 20 runs of 40 requests passed, on the model and on the Verilog.
One kind of damage is not always recognised when it is only just outside its limit: a seal that misses 12
units by 100 to 150 ns. See "What does not work". `ALONE` is not set.

## What the chip does

A frame is a row of runs: times with no pin low, and times with A or B low.

| Machine | Program | Instructions | Work |
| --- | --- | ---: | --- |
| 0 | `judge` | 32 | Counts the clocks of every run and looks up in the store whether that length is legal for this leader |
| 1 | `digits`, `seal` | 31 + 13 | Checks which pin fell, that every length is in the right place, turns separations into bytes, finds the seal. `seal` is a second page of the store |
| 2 | `answer` | 30 | Waits, then sends leader, groups and seal |
| 3 | `pause` | 31 | Finds 20 us of idle, then a leader on A alone. During a frame it notices when the low pins change or are both low |

**Every length is judged against the measured leader.** The leader's length falls into one of 13 classes. The
look-up of the leader returns an instruction, `out null, class`, and `judge` keeps it in Y. Every later look-up
returns one word with a bit for each class, and that instruction selects the bit. A turn of the counting loop
takes four clocks. Two more samples then show where in the turn the edge was, to one clock in three cases of
four and to two clocks in the fourth.

**A modular step is a count of units.** `digits` lowers X by one, modulo 4, for every unit that passes between
A and B. When B falls, X holds the group, across byte boundaries too. `answer` does the same backwards: it lets
units pass until X equals the group to send. So the differences between groups never leave the chip.

**The answer** begins about 8.2 to 8.3 us after the request. Its leader is 288 clocks (6000 ns), so U = 666 ns.
Every other run is 1 to 5 clocks longer than its 32 clocks for each unit, and all are inside the limits.

**After any fault** the chip ignores the wires until 20 us of idle. It arms after about 957 clocks (19.94 us),
so 19.9 us is too short and 20.0 us is enough.

## What the processor does

It receives over SPI:

- a sign "a new message has begun"
- whole bytes, inverted
- a sign "the message ended properly", which the chip gives only if every run, pin and place was right

After that last sign it checks the number of bytes and the check byte, calculates the answer, keeps `s` and
queues the answer. The answer goes out as two words for each byte: two inverted groups and a bit "there is
more". If the bytes are wrong it queues one word that means silence, and `s` stays.

It never gets a level, a time or a count. It does not choose the moment of the answer either: the chip has a
fixed delay. The first word is in the queue about 150 clocks before the chip needs it.

## What I decided where the sheet was open

1. **Closed or only damaged.** After a damaged run the device could go on listening for the seal. Nothing in such
   a frame can become valid, so the chip stops at the first fault and waits for 20 us of idle. On the wires this
   is the same.
2. **Between a limit and 100 ns outside it** INTERFACE.txt lets a device choose. The table accepts every
   count of clocks that a legal run can give, so no legal run is refused.
3. **C during a request.** The sheet gives requests only A and B. If C stays low the chip does not rearm. A pulse on
   C inside a request is not always noticed. I did not test it.
4. **A frame with fewer than 2 or more than 33 bytes, but proper wires**, is rejected by the processor, because
   the number of bytes is a rule about bytes.
5. **Two groups are missing from a byte.** The sheet wants whole bytes. The chip rejects a seal that does not come after
   the fourth group.

## What I ran

All on candidate.py as delivered. Two comments in it were corrected while the tests ran.

| Round | Runs | Messages in each | Result |
| --- | ---: | ---: | --- |
| The repository's own `bench.py`, with Wicker written into a copy of the practice engine (not in this delivery) | 18: six each of `vary`, `min`, `max` | 40, 12 of them damaged | 18 pass |
| `forty`: the same mixture from my own requester | 2 | 40, 12 damaged | 2 pass |
| `harm`: every kind of damage, each followed by a good message | 8 | 58, 29 damaged | 8 pass |
| `limits`: every kind of run at both limits and outside both, for units of 650 to 690 ns | 18 | 64, 32 damaged | 14 pass, **4 fail**, all on the seal: see the end of this file |
| `long`: 28 to 32 bytes, all 0 and all 255 among them | 3 | 9 | 3 pass |
| `idle`: a new start after 19.9 us (no answer) and after 20.0 us (answer) | 3 | 25 | 3 pass |
| `pauses`: up to 5 ms between messages | 2 | 9 | 2 pass |
| `pytest test_candidate.py`, with the printed exchange of the sheet | 1 | | 3 tests pass |

All of these ran with `INVENTED_VERILOG=1`: the Verilog did the same as the model on every clock. The phases
were spread over 0 to 20 ns. The six triples of the first line used different guesses for the unknown leader
and the illegal run.

`test_candidate.py` has a requester, a decoder and a judge written from the sheet, without code from
candidate.py. The printed request of the sheet is reproduced edge for edge. The judge checks every edge of every
answer: delay, pins, 250 ns on each pin, leader, every run, seal, bytes.

The 29 kinds of damage in `harm`: wrong check, unknown leader, broken off, run between two legal lengths, very short
run, echo of the wrong length, legal length in the wrong place, separation of 5 units, wrong seal, seal or
leader on the wrong pin, both pins low, pins exchanged, one pin turning into the other, overlapping pins,
missing pause, missing or extra groups, 0, 1 or 34 bytes, a wire that hangs for up to 200 us, and a good message
less than 20 us after a damaged one. A good message follows each of them.

To repeat it: put `candidate.py` and `test_candidate.py` in one directory, set `MIMIC` to the repository and
run `python3 test_candidate.py`. The first lines of the file list the other rounds. Verilator 5.020 came from
`apt-get`.

## What does not work

- **A seal that fits another leader.** The seal must last 12 units of this frame's leader. If it misses that window by
  only 100 to 150 ns, the chip sometimes answers although it should be silent: in a calculation of the measurement,
  about 5% of the seals 100 ns too short, 3% of those 100 ns too long, and 0.1% or less at 150 ns. An ideal
  48 MHz receiver would also fail, in up to 0.4% of these cases. The cause: a leader seen at 48 MHz gives the unit
  only to some nanoseconds, and 12 units multiply that. No legal seal is refused.
- **How this showed in the tests.** The first version of `limits` had the seal exactly 100 ns outside: 5 of 9 runs passed
  and 4 failed, each on such a seal. The version delivered here has the seal 160 ns outside and every other run still
  at 100 ns. It passed 9 of 9, among them the four units that had failed.
- **For all other runs** the same calculation, with 12 million frames, found no legal run refused and no run
  100 ns outside accepted. It is a calculation of the counting and the table, not a simulation of the chip.
- **The chip does not work alone.** The checksum multiplies bytes, and the request arrives last byte first, so the
  whole payload must be stored before the answer can begin. Only one machine can read and write the store freely, and it
  is busy judging the runs. I did not try further.
