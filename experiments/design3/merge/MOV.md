# One hidden bit chooses who drives the pins

Watch bidirectional pins **2 and 3** once the programs park. With
the same eight visible bits in the higher-priority MOV, one hidden
input bit can swap which pin stays high. This works on E1 with
MEASURED enabled. Both pins remain driven, so observing the final
choice needs no single-clock capture.

## Run

Use the [staged trees](../README.md) under `$work`. Build the two
ordinary replay binaries once if needed. Start at the repository root.

```sh
make -C "$work/c2/verif/replay"
make -C "$work/e1/verif/replay"
lab=experiments/design3/merge
python3 -BS "$lab/mov.py" "$work/c2" "$work/e1"
```

The last command checks both cores and the E1 software model. For
a byte-for-byte comparison with [the record](mov.json), use the
same command with `--json`. Add `--save "$work/mov-tapes"` to keep
all eight 246-clock traces in a new directory.

## What changes

Three [programs](release.pio) stay unchanged. SM0 supplies new levels
and SM1 new output enables. SM3 temporarily claims the enables. On
the same edge as SM3 releases, [SM2](mov.pio) now executes
`mov pins, ~osr` in place of its second `out pins, 9`. Both choices
use four words in SM2 and one FIFO word. MOV leaves the remaining
OSR data available. The shift counter stays at 9. The original reached
18. The host checks this and the two parked output registers.

After the first nine bits, SM2's OSR contains either `09a` or
`19a`. MOV complements the value. Both results have low byte `65`.
The next bit, bit 8, is outside the eight visible outputs. The write
enable tests that bit **after** inversion. With MEASURED on, `09a`
writes and keeps ownership. The `19a` case releases it on that
edge. The simultaneous lower-priority write becomes visible immediately.

| Core and options | OSR | Clock 235 levels / OE | Parked levels / OE | Parked pin 2 | Parked pin 3 |
|---|---|---|---|---|---|
| C2 or E1, MEASURED off | either | 65 / 33 | 65 / 3c | high | low |
| E1, MEASURED on | 09a | 65 / 33 | 65 / 3c | high | low |
| E1, MEASURED on | 19a | **0f / 33** | **69 / 3c** | **low** | **high** |

The output options are enabled throughout. Bit 7 of the compatibility
register makes no difference here. On E1 the script checks both
settings. At clock 235 itself, pin 5 stays driven in both cases.
It is high for the retained MOV and low when SM0 supplies the data.
At 48 MHz this lasts about 20.8 ns before the parked pair appears.

For each of two hidden-bit flips and two MEASURED-bit flips the
checker keeps the original output expectations. E1 must reject all
four first at clock 235. The disabled case is also run on C2. The
tests use core RTL with unmodified pin inversion settings. The pin
levels above describe the digital mapping. This demonstration does
not establish electrical performance or report a hardware run.
