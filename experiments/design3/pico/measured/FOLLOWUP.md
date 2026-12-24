# D3Y · 92 further observations from the same Pico W

The [unedited December 22 capture](2026-12-22/pico-2026-12-22-d3y.txt)
contains all 92 numbered readings. [The full comparison](README.md)
places the original hypotheses, observed values and chip results
next to one another. The earlier [probe generator](followup.py) and
its predictions are unchanged.

## What the Pico showed

**IRQ WAIT matters to a legal program running without a host.**
After simultaneous launch, SM0 wrote low while SM1 was waiting.
The final level and direction words were both `35000000`. The
original E1 prediction was correct. Main, candidate-A, C2 and D2
repeat side-set during IRQ WAIT and end high in the two tests.
The [two-machine example](../../merge/irqwait/README.md) isolates
this case. The SET and WAIT controls distinguish the two behaviors.

| Side-set destination | Word issued | First | Both writers | Released | Automatic |
| --- | --- | --- | --- | --- | --- |
| Levels | WAIT 1 IRQ 4 | `01000001` | `01000001` | `02000001` | `35000001` |
| Levels | IRQ SET 4 | `02100001` | `02100000` | `02000000` | `35000000` |
| Levels | IRQ WAIT 4 | `02100001` | `02100000` | `02000000` | `35000000` |
| Directions | WAIT 1 IRQ 4 | `01000100` | `01000100` | `02000100` | `35000100` |
| Directions | IRQ SET 4 | `02100100` | `02100000` | `02000000` | `35000000` |
| Directions | IRQ WAIT 4 | `02100100` | `02100000` | `02000000` | `35000000` |

With IRQ WAIT, the first latch was high, PC1 was already 2
and IRQ 4 was set. With the lower-priority writer running both
latches went low in their respective tests. Neither went high
again on release. The observations support one side-set assertion
and no repeated assertion while waiting. They sample stable states.
They cannot exclude short events between the sampling instants.

**MOV PINS uses the transformed data.** Each of plain, inverted,
reversed and selector-31 MOV produced `2 2` on the enabled case and
`3 1` on the suppressed case. The latter let the lower writer through.
Both reserved MOV PINDIRS trials left `0300 0300`. E1 in its version-0
mode predicted every MOV observation. The alternative retaining the
extension differs on four reserved readings.

**Counts 6 and 7 are unsupported.** The Pico acted as if the five
side-set field bits, or four data bits after the optional enable,
were written starting at offset `count − 5` from the selected base.
The lower positions kept their earlier values. With optional mode
and enable clear, the whole latch stayed unchanged. All sixteen count-5
controls passed. Ten of sixteen words at each oversized count differ
from E1's clip rule. The earlier shift hypothesis predicted them all.
These are observations for the sampled values, with no change to E1.

| Prior instruction hypothesis | Clip | Shift | Fill low with zeroes | Fill low with ones |
| --- | ---: | ---: | ---: | ---: |
| C2 | 39 | 19 | 33 | 33 |
| E1 | 20 | 0 | 14 | 14 |
| E1 retaining MOV PINDIRS | 24 | 4 | 18 | 18 |

Each number counts disagreements with the same 92 observations.
The E1 **circuit** uses clip. The separate shift prediction
has zero disagreements. These alternatives do not add board rows.

## Reproduce the probe

Run only on a freshly booted spare RP2040 Pico W.
The script uses PIO0 SM0 and SM1 and overwrites instruction slots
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
* IRQ WAIT 4 (`d824`) was the open question. With both writers active,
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
Here the actual behavior matches the shift prediction for all 48
width rows.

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
for the generated Python file. Those checks preceded the new
physical record. Repeat the comparison without attaching hardware
by supplying the archived file to `followup.py --read`. The reader
returns 1 to report the 20 differences from the clip rule.
