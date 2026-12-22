# D3Y · optional post-capture checks

**Unmeasured.** These 92 readings have no physical record in the
[comparison](README.md). Run them on a freshly booted spare RP2040 Pico W
only. The script uses PIO0 SM0 and SM1 and overwrites instruction slots
0–5. It never assigns a GPIO to PIO0. It changes the internal output
and direction latches. No wiring is required. The preflight refuses
enabled machines, pending instructions or sticky writes, queued data,
IRQ or output enables, or a GPIO mux assigned to PIO0. It cannot detect
a stopped program kept for later. Power-cycle before other work.

From this directory, use a host with Python 3 and `mpremote` and substitute
the actual serial port. Keep the output even if the predictions differ.

```sh
work="$(mktemp -d)"
python3 -B followup.py --emit > "$work/d3y.py"
mpremote connect /dev/ttyACM0 run "$work/d3y.py" > "$work/d3y.txt"
python3 -B followup.py --read "$work/d3y.txt"
```

[The generator](followup.py) emits only register operations, preflight,
capture and cleanup. All hypotheses live in the host reader. It checks
the complete row order, compares every combination below and prints the
measured word beside each difference from E1's clipped counts. A
nonzero result is expected if over-range fields behave like the earlier
Pico observations. A malformed or partial file is inconclusive.

## Repeated side-set or a single write?

The first 24 rows pack an instability flag in bit 31, PC0 in 30–28,
PC1 in 27–24, IRQ in 23–16, PADOE in 15–8 and PADOUT in 7–0.
Bit 31 indicates variation across eight samples. Only interpret clean
controls. Consecutive register reads cannot prove the intervening cycles.

Repeat the test with side-set on levels and on directions. SM1 selects
one optional side bit on pin 0, with two encoded bits including enable.
Start it at PC 1 at divider 1. The three commands all assert side 1.
The `first` sample precedes a continuous low writer on SM0. The `both`
sample observes both writers, with SM1 higher priority. Then stop SM0,
release SM1 through IRQ 4 and read `released`.

* WAIT 1 IRQ 4 (`38c4`) should stay at PC 1 with IRQ low and a high latch
  until IRQ_FORCE sets its flag. The WAIT should consume the flag,
  reaching the JMP at PC 2 with the high latch preserved.
* IRQ SET 4 (`d804`) should advance to PC 2, leave IRQ 4 high and
  write a single high. SM0 should then win low and clearing the flag
  should leave it low.
* IRQ WAIT 4 (`d824`) is the open question. With both writers active,
  C2 predicts PC 1 and high, for levels `01100001`. E1 predicts PC 2
  and low, `02100000`. A low followed by a high after release could
  indicate a separate release pulse. A high with PC 2 would distinguish
  a retired instruction still asserting side-set.

The `auto` rows use a fresh simultaneous launch. SM0 executes NOP [4],
writes low on tick 5, changes IRQ 4 on tick 6 and parks at PC 3. SM1 starts
at PC 4 and parks at PC 5. Both dividers are 1. **The host leaves both
machines alone after launch.** Expect `35000001` on the WAIT level
control and `35000000` on the SET level control. C2 and E1 respectively
predict those values for IRQ WAIT. Direction cases move the low bit to
bit 8. The final steady state alone cannot distinguish a continuous
assertion from a pulse on release. The [separate model](../../interruption/phase.py)
varies both PC retirement and side-set lifetime. It checks the exact
program at three bus spacings with both side-set destinations.

## Which data does MOV test?

The next 20 rows use sticky and inline output. A SET first holds 3 on
two bits. Each MOV reads the OSR. The `write` observation reads the
resulting latch. In `lower` SM0 then attempts to write 1. An allowed
MOV of 2 gives `2 2`. A suppressed MOV that releases the claim gives
`3 1`. An ignored word gives `3 3`.

* For selector 2, compare plain inputs 6 and 2, inversion of 1 and 5,
  and reversal of `60000000` and `40000004`. For selector 31, reverse
  `40000001` and `c0000000`. In each transformed pair the source
  selector bit disagrees with the result. E1 predicts gating on the
  transformed value. In the last low case unconditional MOV writes 3,
  distinguished from suppression by the lower writer.
* Repeat the plain pair with raw MOV PINDIRS. E1 in version-0 mode
  predicts `0300 0300` both times. C2 and E1 with the extension kept
  predict `0200 0200` both times. A gated low case would instead give
  `0300 0100` if it releases the earlier claim.

## What happens beyond five side bits?

The final 48 observations vary count 5, 6 or 7, optional side-set,
an initial latch of `00` or `ff`, and instruction bits 12–8 equal to
`00 10 15 1f`. Count 5 is the valid control. All other cases are outside
the specified range. The reader compares clipping (`clip`), shifting the
field up one or two positions while retaining lower bits (`shift`),
and writing zeroes (`fill`) or ones (`ones`) in the vacated positions.
The earlier high-initial, zero-data samples could not distinguish
`shift` from `ones`. Different starting levels make that distinction.
The actual behaviour may differ from all four predictions.

For the digital controls, use an E1 staging directory with its replay
binary built. The checks include both measured modes, C2-compatible
mode, bad transcripts, interrupted cleanup and guard failures.

```sh
export PYTHONPATH="$chip/sw:$chip/verif/replay"
python3 -B -m pytest -q -p no:cacheprovider -p recorder check_followup.py
```

On E1 source `7239f6f4`, all six digital checks passed. Three complete
runs of the emitted program took 7,096 clocks each. Interrupted cleanup
took 315. The 21,603 clocks agreed at the bus, levels and output enables.
The exact source cross-compiled for ARMv6-M with SHA-256
`f9ddcd022d7ace89234f92d6d63e6a1ab898b9e088e066c641f3f22c4dea0e67`
for the generated Python file. There are no D3Y readings from a board.
