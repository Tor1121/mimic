# Nighthawk, program 16: report

**Result.** The program answers every valid request and stays silent on every damaged one in all
final runs listed below, on the model and, where stated, on the chip's Verilog. It needs the
processor for the arithmetic, so `ALONE` is not set. The hidden test itself was not available.

## What the chip does

All times are taken by the chip at 48 MHz. Wires A to D are pads 0 to 3.

| Machine | Program | Task |
| --- | --- | --- |
| 0 | `runs` | Follows the edges and samples each mask. Measures both masks, the idle after them, the seal and the longest legal leader. Gives machine 1 one word per group, and the words START and END |
| 1 | `digits` | Accepts only one wire high, then exactly that wire low. Turns the pair into a symbol. Ignores everything between an error or END and the next START |
| 2 | `bytes`, `verdict`, `send` | Three pages of the store. Checks the idle against "same symbol as before", also across bytes. Makes bytes, refuses incomplete ones, says "ended properly". Then sends the answer with all its times |
| 3 | `guard` | Finds 20 us of idle, checks that only A is low during the leader, and marks a message in which any run is too short |

Input pin 26 (pad match) shows "all four wires high", pin 30 "only D low".

The answer's times are fixed in the program: leader 284 clocks, first idle 96 to 99, masks 32, idle
32 to 38 or 63 to 69, seal 378. Each is inside the sheet's limits.

## What the processor does

- It reads the bytes, whose bits the chip sends inverted. 0xFF above a byte marks the first one of
  a message. The word 0x0300 is the chip's sign "this message ended properly".
- On that sign it checks the length (2 to 33 coded bytes) and the check byte, calculates the answer and
  keeps s. It writes back "silence", or "answer" and the coded bytes.
- It uses the SPI port and the interrupt. It reads no register that shows pads, counters or times,
  and it gets no sign at all for a message the chip has refused.

The start of the answer follows from the processor's speed: 9.29 to 9.38 us after the request in
all runs (allowed: 4 to 12 us). A processor that needs no time at all would get 5.0 us, so the
chip itself keeps the earliest start. The chip does not enforce the latest start: a processor that
is more than about 2.6 us slower than the bench's would answer late.

## What I decided where the sheet was open

1. **Damage inside a message.** After the first error nothing counts until 20 us of idle, also not a
   complete good message that follows sooner. The sheet starts a frame at the first fall and
   demands all rules on the retained data, so such a message is part of the damaged one.
2. **Runs that nobody asked for.** Any mask, idle included, that is too short to be one unit makes the
   message invalid, also inside the leader and the seal ("measure anew at every mask change").
3. **Input after a proper end** is ignored: it neither cancels nor changes the answer.
4. **Up to 100 ns outside a limit** the sheet leaves the choice to the device. Here the change from
   accepted to refused lies about 10 to 85 ns outside.
5. **Idle of 20 us** rearms from 957 to 960 clocks (19.94 to 20.00 us) after the last edge.

## What I ran

Final files, SHA-256 of `candidate.py`: `b662c2d51a0e20c52e6e394fc76b275cdc357a2eb79ed89a08c73414e308634e`.

| Test | Extent | Result |
| --- | --- | --- |
| The repository's `bench.py` with the practice kit's generator and judge, and a description of Nighthawk that I wrote from the sheet | 30 runs of 40 requests (18 varying, 6 shortest, 6 longest), random seeds and phases, model and Verilog | 30 pass, no clock differs |
| `test_candidate.py`, all 12 kinds of run, phases 0, 7, 14, 20, model and Verilog | 48 runs | 48 pass |
| `test_candidate.py`, damage only, seeds 2 to 16, phases 3 and 11, model | 90 runs of 60 requests, 27 of them damaged | 90 pass |

`test_candidate.py` covers the worked example, 32 bytes at the fastest and the slowest speed, every
limit exactly and 100 ns outside, rearming at 19.9 and 20 us, and 27 kinds of damage, each followed by
good messages. Its judge sees the wires only and decides by itself which request is valid.

Also on the final file, on the model: every duration limit in steps of 11 ns from 112 ns outside to
112 ns inside (2,688 messages, no wrong decision by the chip), and the rearming after 398 different
last runs (always at 957 to 960 clocks). Those two scripts are not in this delivery.

These tests found three faults that are repaired: a message right after one that broke off in a run
that was too short was missed; an extra run of 166 ns was once overlooked; and my judge did not
insist on silence. A fourth, at power-up, was reduced and is described next.

## What does not work, or only nearly

- **The first message after power-up may come up to 0.55 us early.** The machines start before
  the wires have power, so the first idle counts from there (accepted from 19.45 us, refused at 19.4).
  I kept this on purpose: an exact value would depend on the processor's speed during loading, and a
  legal first message could be missed. All later idle times are exact.
- **Not alone.** The chip has no arithmetic for the check and the moving average, and all four program
  memories are full or nearly full while a message arrives. I did not attempt it.
- **Two wires that do not move together** make a short extra mask. One shorter than about five
  clocks (0.1 us) can fall between two samples and is then not noticed.
- Pads 4 to 7 must not be used for anything else: nothing here drives or reads them.
- Nothing was tried on a real chip or board. There is none yet.

## How to run it

    REPO=/path/to/mimic python3 test_candidate.py
    INVENTED_VERILOG=1 REPO=/path/to/mimic python3 test_candidate.py --phases 0,7,14,20
