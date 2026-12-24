# A read with rising and falling bits

The SRAM has a **single vector output path** in the Verilog model.
The extracted delay file gives 16 rise times and 16 fall times.
The original preparation takes the maximum for each direction at
the slow corner and the minimum at fast. VVP can use just one of
those times for the entire word. On known words in the test below,
bit zero previously low selects rise and bit zero previously high
selects fall. This happens even when bit zero is unchanged.

## Measurements on the historical 3.1.0rc1 D2 50% route

| Corner | Rise / fall from the SDF (ps) | Observed rise / fall selection (ps) | Observed minus individual bit delay (ps) | Uniform control (ps) |
| --- | ---: | ---: | ---: | ---: |
| Slow | 7,221 / 7,095 | 7,220 / 7,100 | −121 to +179 | 7,230 |
| Fast | 2,632 / 2,597 | 2,630 / 2,600 | −57 to +33 | 2,590 |

The [receipts](historical.json) identify the raw SDFs by their
uncompressed digest and the two unchanged models by file digest.
A 32-word sequence covers all ordered pairs of `0000`, `0001`,
`fffe`, and `ffff`. Each run had 23 known word changes after the
initial unknown value. Of 240 changed bits, 120 moved opposite to
the selected direction. VVP issued 120 notices per corner. One
notice can represent a single bit within a larger word transition.

The uniform control feeds the same delay to rise and fall. Rounding
outwards to the 10 ps model grid covered all 32 arc values without
a notice. Moving inwards by a single grid interval broke each bound.
These controls measure only the macro output path. They leave the
original workload and SDF preparation unchanged. Wire delays,
the other logic, clock arrival, and timing checks still need their
own analysis. The numbers above do not measure a change in slack.

## Repeat

Run from this directory with `PDK_ROOT` pointing to the correct
kit, `SDF` the corresponding delay file (plain or gzip) and
`CORNER` either `slow` or `fast`. The output folder must be new.

```sh
python3 -B probe.py "$SDF" "$CORNER" "read-$CORNER"
python3 -B -m pytest -q check_words.py
```

The [dev4 timing runner](../../layout/timing.sh) also saves
`word.json` after the full original timing and archive checks.
To reproduce this extra audit on its own, use the full job's output,
including `stderr.log`, and its own SDF.

```sh
python3 -B review.py "$OUT" "$SDF"
```

The reader checks the log, delay and path hashes against
`result.json`, both simulator streams against each other, and the
readback of the two vector delays against the extracted 16 pairs.
Only complete copies of the two-line vector notice are recognized
on standard error. The minimum and maximum differences in this
report are **possible** for known input words under the measured
selection rule. A log contains no per-bit timestamps to say which
of those boundaries the workload actually reached. Use the small
probe for observed values and the three-corner STA reports for
timing closure.
