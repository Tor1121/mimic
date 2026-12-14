# Seven-segment display

**Speaks part of it.** Both polarities pass the pinned decoder for digits
0 through 8, with and without the decimal point. All ten digits match the
[specified tutorial](https://www.electronics-tutorials.ws/blog/7-segment-display-tutorial.html)
at the pads. Its “7-segment Display Truth Table” and the drawing immediately
above it show 9 with a, b, c, f and g lit, leaving d (the bottom) dark.
That is 0x67 with a in bit 0 and active-high drive. Sigrok calls it
`q`, or `q.` with the point. The test preserves that disagreement. No
chip feature is missing for this digit. Changing which segments light
would change the character specified by the table.

## Wiring and program

One machine uses 3 of 32 instructions. Both assemblers gave
`4005 80a0 6008`. The circuit plays the tutorial's BCD decoder/driver
role. A passive display has no reply or second communicating role.

- Drive A, B, C, D (weights 1, 2, 4, 8) on input pads 11 through 14,
  and the point request on 15. Tie the point request low if unused.
- Read a through g and DP, in order, on bidirectional pads 0 through 7.
  Common cathode lights on high, common anode on low. Use suitable
  current limiting per segment and external drivers as needed. This
  experiment measures digital levels only.
- The host loads 32 store words starting at zero, one per input combination.
  Codes 10 through 15 blank the digit by design. DP is independent.
  The host sets the outputs dark before enabling drive, configures
  `LOOK` and starts the machine. It can then stay silent.
- `in pins, 5` automatically pushes the address. The store returns the
  word to the same machine's TX FIFO. `pull block` waits for it, then
  `out pins, 8` updates all segments together. No addressed writes by
  the machine, page swaps, `PIN_MATCH` or four-line host transfers.
  Ordinary SPI leaves the BCD inputs available.

## Rate

At 40 MHz with divider 1 and no competing traffic, the model accepted
one new value every **6 clocks (150 ns, 6.67 million updates/s)**.
Measured from IN at clock 0, PULL gets the answer at 4, OUT executes
at 5 and the next IN at 6. Changing the input phase through all six
offsets gave a delay of 7 through 12 clocks from input change to pad
update, including the input synchroniser. The tests check every output
sample and output enable, including a repeated digit. The inputs change
together in the model. On a board, a transition across several input
bits can be sampled mid-change. Hold a stable code for display. The
tutorial specifies no refresh rate.

## Judge and reproduction

From the repository root with pytest, sigrok-cli and an unmodified
libsigrokdecode checkout at `71f451443029322d57376214c330b518efd84f88`
(set the path to its decoders directory):

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
PYTHONPATH=sw:sw/tests python -m pytest -q -s verif/heldout/runs3/seven_segment/test_seven_segment.py
```

I ran sigrok-cli 0.7.2 with that revision's seven_segment decoder.
The waveform is the eight pad bits at one sample per chip clock.
Sigrok reports the preceding state when a segment changes, so each
recording starts and ends with a real blank driven by input code 15.
The leading space is the initial blank. For three permutations of
0 through 8 with point flags drawn using seed 712, both polarities gave
these exact annotations via `sw/tests/sigrok.py`.

```text
[' ', '4.', '7', '3', '0', '6.', '1.', '5', '8.', '2']
[' ', '5', '3', '7', '4.', '8', '2.', '0', '6.', '1.']
[' ', '5.', '8', '6.', '2.', '0.', '7.', '1.', '3', '4']
```

The exhaustive run used `Sim(spi=True)` for setup, then drove inputs
0 through 31. Both polarities gave the following. The test checks the
two mismatches explicitly and separately compares the pads to the
segment names in the tutorial.

```text
[' ', '0', '1', '2', '3', '4', '5', '6', '7', '8', 'q', ' ', '0.', '1.', '2.', '3.', '4.', '5.', '6.', '7.', '8.', 'q.', ' .']
```

For the negative control I reassembled with `out pins, 6` in place of
`out pins, 8`. With common cathode this loses g and the point. For the
same 1, 8, 7 input the original gave `[' ', '1', '8', '7']` and the
mutant gave `[' ', '1', '0', '7']`, failing the digit comparison.

Ten run tests and ten round-registration checks passed. Elapsed time
was about four minutes from checkout through verification, plus about
two and a half minutes for the environment to start.
