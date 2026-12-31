# Program 24, Rust Finch: report

**State: it works, with the processor's help.** No request failed in the final runs below. It is
not an `ALONE` program.

## What the chip does

| Machine | Task |
| --- | --- |
| 0 | Judges the frame. It measures the leader to one clock, which gives U, then every run. Two look-ups in the store per run decide whether it is one or two units long for this U, and whether this mask and this length may come here. A second page measures the seal against 12 U and gives the verdict. |
| 1 | Turns the two one-wire masks of a group into four bits, and two groups into a byte for the queue. |
| 2 | Tells machine 0 when "all low" begins and ends. After a good request its second page sends the answer: leader, group code from bytes, seal. |
| 3 | Finds 20 us of idle, tells machine 0 when idle begins and ends, and watches for a mask that changes inside a run. |

The verdict appears on output pads 12 and 13: "damaged" or "the message ended properly".
The answer starts 4.50 to 4.55 us after the request (4 to 12 are allowed). The chip itself waits
at least 4 us, however fast the processor is.

## What the processor does

It takes whole bytes from the queue when the interrupt pin is up. At "damaged" it forgets them. At
"ended properly" it undoes the packing, verifies the check, runs the operation, keeps `s`, and
writes the coded bytes of the answer, with 1 in front, into a queue. For a wrong check or length it
writes 0: silence. It never gets a wire level, a mask, a duration or a count of clocks. During a run
it reads only the byte queue and the fill level of the send queue.

## What I decided

- **Any broken rule kills the frame** until 20 us of idle, whether or not a seal follows. On the
  wires this is the same as "closes even if invalid, ignore further input".
- **Idle limit:** the chip re-arms between 19.92 and 19.98 us, so 19.9 us is too short and 20.0 is enough.
- **Length of "all low":** one unit where the two numbers must give two, or the reverse, is damage.
- **Near a limit:** every legal duration is accepted, however the sampling falls. Therefore some
  durations less than 100 ns outside are accepted too, as INTERFACE.txt allows.
- **Answer:** U is about 661 ns, and every run is near the middle of its limits.

## What I ran

All with the delivered program. (Three comments and some spaces changed after the first row's runs
began. I compared the assembled words and the tables: identical.)

| What | Result |
| --- | --- |
| 360 runs in a faster bench of my own (the chip's model, the same clock and SPI rules), 17,160 requests, random phases 0 to 20, all three timing modes | 360 right |
| `test_candidate.py --runs 4 --seed 41` with `play` and `INVENTED_VERILOG=1`, phases 0, 7, 14, 20 | 13 of 13 right, Verilog identical on every clock |
| `verif/invented/bench.py` with the practice engine and a Rust Finch specification I wrote from the sheet, 8 runs (4 vary, 3 min, 1 max), 8 phases, with the Verilog | 8 passed |

Each kind of damage is followed by a good request at exactly 20 us: check, leader (length, mask),
break-off at any run, a break-off inside a run, a single pulse, any run 100 ns too short or too
long, seal (too short, too long, wrong mask, interrupted), wrong mask, wrong length of "all low",
half a byte, 0 and 33 payload bytes, pauses up to 19.9 us, a second frame too early, a second wire
low for 300 ns. The longest request (32 bytes) is in every run of `mix`, and at the highest speed in every
run of `limits`.

The real hidden test is unknown to me. The requesters here share my reading of the sheet. The
worked exchange in the sheet agrees with it: my encoder gives its request edge by edge, and the
chip answers it with the printed bytes.

To repeat: `make -C verif/replay`, then
`INVENTED_VERILOG=1 python3 test_candidate.py --mimic DIR`. Verilator was 5.020.

## What does not work, or is not proved

- **No `ALONE`.** All four machines are busy while a request arrives, and the look-up unit is
  taken by the timing. The place of the check byte is known only at the end, so the chip would have
  to calculate the check in a way this design has no room for. I did not try it.
- **The seal's limits, in theory.** Twelve units are known only to about 60 ns, because the leader
  is sampled too. By calculation a seal 100 to about 115 ns outside its limit can be accepted in
  rare positions of the clock. No run at exactly 100 ns outside showed it.
- **Very short extra changes.** A second wire that is low for less than about 250 ns inside a run,
  or only in the last clocks of a seal, can go unnoticed.
- **The processor must keep up while the answer is sent.** The end of the queue is the end of the
  answer. In all runs it was far ahead.
