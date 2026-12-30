# 09 Mosslight: report

**Result: it works in every run I made, and the chip does everything alone** (`ALONE = True`;
`serve` is empty). The processor loads the chip in `setup` and then does nothing.

## What the chip does

| Machine | Work |
| --- | --- |
| 0 `body` | Finds the leader, measures the leader, every gap, every bit and the seal, takes the levels of A and B once per bit, sends 16 samples (one byte) to machine 1. At the seal it sends what lies behind the last whole byte, at any fault the word 0 |
| 1 `decode` (2 pages) | Turns samples into bytes ("A: the bit is as the one before, B: it is the other"), keeps the sum, compares it with the last byte, checks that exactly one sample follows the last whole byte and that it is B (the seal), reads flag 4, gives the verdict |
| 2 `answer` (4 pages) | While the request arrives: turns each byte left by one bit, writes it to the store, adds it up. After a good verdict: checks that there are 2 to 33 coded bytes, writes the check of the answer and an end mark, waits, sends |
| 3 `guard` | Finds 50 us of idle since the last edge (also after its own answer, and from power-up). Raises flag 5 when the first low after it is A alone. Raises flag 4 when A and B change over without idle, are low together, or are idle for less than about 12 clocks |

The arithmetic:

- `y` is `x` turned left by one bit. For the write to the store the byte is taken twice and shifted by 7.
- Sums are counting loops. The slowest byte costs about 510 clocks of adding. A byte takes at least
  1267 clocks on the wires.
- The check byte is added like a payload byte, because nobody knows yet that it is the last. At the
  end machine 1 sends the *inverted* check, twice. The same loop then takes it out again, since
  turn(~c) = 255 - turn(c). The loop starts from -87, which makes the 85 of the sheet come out.

Programs are in the upper half of the store and the answer is in the lower half. A request that is
much too long can therefore not overwrite a program.

## Limits, as measured on the model

Swept in steps of 15 ns at two phases (0 and 13). The tests keep 100 ns of distance from each limit.

| Duration | Sheet, ns | Shortest accepted | Longest accepted | Always rejected at |
| --- | --- | --- | --- | --- |
| Leader | 8800 to 9100 | 8725 | 9145 | 8710, 9160 |
| Gap | 2200 to 2500 | 2110 | 2560 | 2095, 2575 |
| Bit | 1100 to 1400 | 1025 | 1475 | 1010, 1490 |
| Seal | 13200 to 13500 | 13140 | 13545 | 13125, 13560 |
| Idle before a request | from 50000 | 49925 | none | 49910 |

Between an accepted and a rejected value the result depends on where the edge falls between two clocks.

| Answer | Sheet, ns | Sent, ns |
| --- | --- | --- |
| Start after the request | 12000 to 30000 | 17479 to 26333 in all runs. It depends on the check byte: an adding loop of up to 510 clocks |
| Leader | 9900 to 10200 | 10020 to 10021 |
| Gaps | 2200 to 2500 | 2270 to 2334 |
| Low of one or two units | 1100 to 1400, 2200 to 2500 | 1229 to 1230, 2312 to 2313 |
| Seal | 13200 to 13500 | 13354 to 13355 |

## What the processor does

Nothing after `setup`. It never reads a register and never gets a byte. `setup` writes programs and
settings, before the wires have power.

## What I decided where the sheet was open

1. **The payload rule.** "Rotate each byte left through its own top bit" and
   `(2*a+a//128)%256` are the same: a rotation by one bit. The text at the top of page 1 ("doubles
   the low units on answer") only describes the group code.
2. **A pause inside a broken frame.** Idle from 50000 ns on discards the frame, and the next fall
   begins a new request. A shorter one does not: everything up to the next real pause is ignored, also a
   perfect request 49900 ns after a broken one. This follows "at least 50000 ns of continuous idle".
3. **After a damaged frame** I do not wait for its seal. Nothing but a real pause rearms, so whether a
   seal "closed" the bad frame makes no difference on the wires.
4. **A and B changing in the same moment, or a very short idle between them,** is a mask change
   without the gap of k = 2, so the request is invalid.
5. **Traffic between a valid request and the end of the answer** is "further input on that turn":
   ignored. The answer is sent anyway. I tried three such cases by hand (model only). They are not in
   the test file, as no requester may do it.
6. **The first request** counts its idle from power-up, as the sheet says. Machine 3 starts before
   power-up, so its first pause is lengthened by a fixed delay. 49900 ns is refused and 50000 ns accepted.
   That delay belongs to the SPI timing of `chip.py`. On other hardware with a slower host the chip would
   accept a first request a little too early, and nothing else would change.
7. **The start of the answer** may be anywhere from 12000 to 30000 ns. It varies with the data and
   stays away from both ends.

## What I ran

All with `play`, my own requester and my own judge, which sees only the wires. The chip's clock is
the one of `chip.py`.

| Run | Seed, times, phase in ns | Result |
| --- | --- | --- |
| `plan`: 40 requests, 12 of them damaged, model and Verilog on every clock | 101 min 0, 102 max 7, 103 vary 14, 104 vary 20, 105 vary 3, 106 min 13, 107 max 2, 301 vary 4, 302 vary 10, 303 vary 19, 304 min 8, 305 max 15 | 12 of 12 passed. Model and Verilog identical |
| `plan`, model only | 201 vary 1, 202 vary 5, 203 min 11, 204 max 17 | 4 of 4 passed |
| `nasty`: 190 to 196 requests, every second one damaged, model and Verilog | 21 vary 0, 22 min 14, 23 max 20, 25 vary 7 | 4 of 4 passed. Model and Verilog identical |
| `nasty`, model only, up to 198 requests | 30 min 3, 31 max 9, 32 vary 18, 33 vary 12, 40 max 5 | 5 of 5 passed |
| `fuzz`: 110 good and randomly changed requests, model and Verilog | 306 vary 6 | passed. Model and Verilog identical |
| `fuzz`, model only | 7 vary 11 | passed |
| The whole `test_candidate.py` with pytest, before `test_random_changes` was added (that test is the line above) | phases 0 to 20 | 21 of 21 passed in 53 minutes. It includes all 256 byte values, 32 bytes of 0, 127, 128 and 255, and the printed exchange |

The five runs with seeds 301 to 305 and the fuzz with 306 were made from files unpacked from an archive with this same `candidate.py`; after that only this report and one comment of the test changed.

Kinds of damage in `nasty`, each followed by a good request 50000 ns after the last edge: leader too
short, too long, of another k, on B, on both, with a hole, changing wires; gaps and bits 100 ns and
more outside their limits, at the first, the last and a random place; gaps missing or with a pulse in
them; both wires low; one wire taking over from the other, with and without a short hole; bits and
bytes missing or added; seal too short, too long, on A, on both, with a hole, missing, doubled in
length; frames cut off; a wrong check; the check of an answer; 0, 1, 34, 65 and 130 coded bytes with a
right check; an answer sent as a request; a good request after a pause that is too short.

Three faults planted in copies of the program (no guard, a pause of 2370 clocks instead of 2381,
another start value of the sum) were each noticed by the test.

The first versions of my test were wrong in four ways, and the program did not change for any of them.
The test sent damage that was by chance a valid request, edges closer than 250 ns, two equal masks in a
row, and a pause of more than 50 us inside one case. These are now filtered out or joined.

## What does not work

Nothing that I know of. Not tested: spikes shorter than 250 ns on one wire, which the sheet excludes. Everything is simulation: the reference model and, where it says so, the Verilog.

## How to run it

    make -C mimic/verif/replay                                         # only for the Verilog
    MIMIC=mimic python3 -m pytest -q test_candidate.py                 # about an hour on a slow computer
    MIMIC=mimic INVENTED_VERILOG=1 python3 test_candidate.py plan 101 min 0
