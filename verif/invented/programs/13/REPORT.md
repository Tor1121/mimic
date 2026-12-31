# Snowcap (13): report

`candidate.py` answers every valid request and is silent on every damaged one in all final runs, on the
model and on the Verilog, with one known corner at a limit (last section). The processor helps:
`ALONE` is not set.

## What the chip does

| Machine | Task |
| --- | --- |
| 0 `judge` | Measures every run. Asks the store whether the length is legal for this kind of run and this leader, and what must follow. |
| 1 `bytes` | Turns the first mask of a group into two bits and the length of mask 7 into the other two. Checks which gap is one unit and which is two. Says at the end whether the bytes are whole. |
| 2 `listen`, `send` | Two pages. Measures the leader to one clock and the seal against 1.5 times that. Then sends the whole answer: leader, masks, gaps and seal. |
| 3 `edges` | Tells the others when a run starts, finds 20 us of idle, compares the masks at two moments. |

The table (2,048 bytes in the lower half of the store) has nine classes of leader, two clocks wide. So the
limits follow the U of the message and are not one fixed set. The pages are in the upper half.

The answer has a leader of 281 clocks (U = 650 ns), 32 clocks a unit and a seal of 377 clocks. It starts
about 6.8 us after the request in all runs. The processor cannot move it unless it is more than 2 us late.

## What the processor does

- It reads 16-bit words from machine 1: a byte of the message, or a word for "the bytes are whole" or
  "they are not". In a byte the pairs of bits have another order and two pairs are inverted: a fixed change.
- Pad 12 rises when the chip has found every run and the seal right.
- It calculates the check, keeps `s`, and calculates the answer and its check. It swaps the halves of each
  byte and writes the number of bytes and the bytes to machine 2, or 0 for silence.

It receives no level, duration, count or undecoded bit, and drives no wire. It uses the SPI port, the
interrupt pin and pad 12.

A byte takes at least 218 clocks on the wires and 137 to read. The first two words of the answer are
written about 180 clocks after the end of the request, and are needed about 100 clocks later.

## What I decided where the sheet was open

1. **"Index i"** is the number of the group in its byte (0, 1). The worked exchange agrees.
2. **A seal inside 7800 to 8430 ns that is not 12 units** closes the reception and gets silence.
3. **After a wrong run** nothing more of the frame matters. The device waits for 20 us of idle.
4. **Input between the end of a valid request and the answer** is ignored, and the answer still comes at its time.
5. **A gap with the length of the other gap** (one unit for two) is damage, also in the first gap.
6. **A frame with only a check byte, or with more than 33 coded bytes,** gets silence and leaves `s` alone.
7. **Masks 5 and 6, and a mask that changes without the wires going through mask 7 or idle,** are damage.
8. **`s` changes** when the request has been found valid, before the answer is sent.

## What I ran

`test_candidate.py` has a requester, a generator of damage and a checker of the wires, written from the sheet.
The checker looks only at the wires: masks, times, bytes, delay, 250 ns between edges, silence.

| Runs of the final program | Result |
| --- | --- |
| Model: 12 groups of tests, seeds 30 to 32, phases 0, 7, 14, 20 | 144 of 144 runs pass |
| Verilog and model on every clock, through `play`: three varying runs, shortest and longest times (40 requests each, 12 damaged), phases 3, 11, 20, 7, 14 | 5 of 5 pass, no difference |
| Verilog as above: the other groups, phases 0 to 20 | 14 of 14 pass, no difference |
| Model, with a separate script that is not delivered: 1,100 messages with one run exactly on a limit or exactly 100 ns outside it | 1,099 right, 1 wrongly answered (see below) |
| Model, likewise: 12 requests followed by noise before the answer | 12 of 12 answered right |

The groups: the printed exchange; mixtures; 32 bytes as fast as the sheet allows; 110 lengths of the leader;
13 kinds of damage, each followed at once by a good message; runs 100 ns outside their limit;
idle of 19,900 and 20,000 ns; a complete message with a wrong run and more groups before the seal; pulses in the seal.

The model runs used the desk of `chip.py` in one process, which is faster than `play` and the same chip.

Repeat with `MIMIC=/path/to/mimic python3 test_candidate.py` (four runs), `--deep` for all groups, and
`INVENTED_VERILOG=1` after `make -C verif/replay`.

## What does not work

- **A seal just outside its limit.** At 48 MHz the end of the longest legal seal for one leader and the end of
  a seal 100 ns too long for another can look the same. The program then takes the message, so a legal
  message is never lost. In a calculation with random leaders and phases this happened to 0.17 % of
  the seals that were exactly 100 ns too long, 0.01 % of those 100 ns too short, and none that were 110 ns outside.
  The one wrong message in the table is such a seal. Seed and phase can so make `limits` fail in rare cases.
- **A pulse on another wire in the first microsecond of the seal.** If it lies about 0.4 to 1.0 us after the start
  of the seal, no machine looks, and the message is taken as valid. Later pulses are found.
- **A mask that changes inside a run** is found by looks at certain moments, not at all of them. Two examples
  that can pass: a leader that goes from A to another mask near its end, and a mask that changes and changes
  back between two looks. If the bytes are changed by it, the check finds most of these.
- **Without the processor** it does not work, and I did not try. All four machines are in use, and only
  one machine can ask the store, which the table of lengths needs. The two checks multiply every byte by its
  place, and a byte can come every 218 clocks.
