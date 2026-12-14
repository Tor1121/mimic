# DRV8825 STEP/DIR

**Speaks it.** One state machine, 10 instructions, five pads. At 40 MHz
the maximum demonstrated rate was **250,000 STEP rising edges/s**, the
limit in [TI SLVSA73F](https://www.ti.com/lit/ds/symlink/drv8825.pdf)
§7.6. The test held that rate across 24 single-pulse moves, reversing
direction and changing resolution at every boundary.

## Interface and program

Connect pads 0..4 to STEP, DIR, MODE0, MODE1, MODE2 in that order.
The driver assumes nRESET and nSLEEP high, nENBL low, with the 1.7 ms
wake and 650 ns enable allowances already met. This interface has no
reply, so there was no answering role to try. The test covers the
digital commands only. It says nothing about winding currents or
whether a particular motor can follow the requested rate.

Pass `Stepper(host, sm, prog).start(moves)` a sequence of
`(signed pulse count, microsteps per full step, period in ticks)`.
A positive count sets DIR high to follow Table 2, a negative count
sets it low to traverse the table in reverse (§8.3.5). For divisions
1, 2, 4, 8, 16, 32 the driver uses MODE2..0 codes 000 through 101
respectively (Table 1). Codes 110 and 111 also mean 32. After a mode
change the DRV8825 advances to the next valid state on the next rise.

Each move occupies two 16-bit store words. The first holds DIR in bit 0,
MODE in bits 3..1 and the magnitude minus one in bits 15..4. The second
holds the period minus 16. The host preloads up to 511 moves of 1..4096
pulses each, then starts STREAM_TX. A full 512 moves would make the
start and end addresses equal, disabling the stream. The store keeps
the FIFO fed without host traffic during motion. No lookups, machine
writes to an address, PIN_MATCH, page swaps or four-line SPI are used.

The divider is 10, so a tick is 250 ns. Side-set drives STEP high for
eight ticks and low for at least eight. The low path spends one tick
plus the programmable extension in the Y loop, one on the X branch,
then six either fetching a move or repeating the current one. Thus
a change of speed, direction or mode costs no extra time. Empty pulls
wait with STEP low. No chip changes were needed.

| Figure 1 constraint | Required at 40 MHz | Program at the fastest rate |
| --- | ---: | ---: |
| Rise to rise | ≥160 clocks | 160 |
| High and low widths | ≥76 clocks each | 80 each |
| DIR and MODE setup | ≥26 clocks | 50 |
| DIR and MODE hold | ≥26 clocks | ≥110 |

## What the judge saw

Using `Sim(spi=True)` with the ordinary 5 MHz host SPI port, seed 8825
gave three batches with 15, 18 and 27 pulses. The test compares every
speed and position line from the pinned `stepper_motor` decoder against
the requested moves. Sigrok prints one pair per interval between rises.
The first pair for each batch and the last printed position were

| Batch | Speed | Position | Last position |
| --- | --- | --- | --- |
| 1 | `85106 steps/s` | `1 steps` | `4 steps` |
| 2 | `133333 steps/s` | `1 steps` | `11 steps` |
| 3 | `114286 steps/s` | `1 steps` | `6 steps` |

Each batch ends with an explicit one-pulse reversal to close the last
seeded interval. That reversal itself has no following edge and gets
no annotation. Sigrok counts signed pulses and cannot see MODE or
infer mechanical position. The independent pad checks cover every
pulse including the last, all six resolutions, output enables, widths,
periods and command setup and hold. At maximum rate sigrok printed
`250000 steps/s` 23 times with positions alternating `1 steps`, `0 steps`.

Replacing `out pins, 4` with `out null, 4` left DIR low. Sigrok reported
positions −1, −2, −3, −4 instead of 1, 2, 3, 2. A second bad program
moved a tick from high to low. Sigrok still agreed on every interval,
but the pad check rejected the 1.75 µs high.

## Reproduction

From the repository root with pytest and sigrok-cli on PATH, point
SIGROKDECODE_DIR at the unmodified libsigrokdecode checkout shown below.

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
git -C "$SIGROKDECODE_DIR" rev-parse HEAD
# 71f451443029322d57376214c330b518efd84f88
python3 -m pytest -q -s verif/heldout/runs3/stepper_motor/test_stepper_motor.py
```

I verified the commit ID of the decoder archive and the decoder path
loaded by sigrok-cli 0.7.2. All eight tests passed. The repository's
Verilog replay matched on 108,422 clocks across seven simulations.
The Pico SDK assembler and Mimic assembler agreed on all ten words.
The ten round-registration tests also passed. Elapsed time was about
six minutes from checkout, plus about two minutes for workspace startup.
