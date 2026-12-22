# IRQ WAIT can change a pin with the host idle

**Yes.** The [Pico readings](../../pico/measured/2026-12-22/pico-2026-12-22-d3y.txt)
at D3Y 012 and 024 show a low write survives while another machine
is waiting. Main and C2 suppress the low write. E1 with the measured
behaviour selected agrees with the Pico. Its reset default retains
the older behaviour.

[Which existing programs use this combination?](SURVEY.md)
The D3Y probe does. A randomized test also maps writers to the
same bit, but no peer writes on any of the 35 active side-set
clocks in that run. The application survey found a repository
transmitter with a single writer and an official I²C example with
optional side-set disabled on that instruction.

## Six words, one contested bit

The two machines share [this ordinary PIO program](shared.pio).
Both dividers are one. Start SM0 at 0 and SM1 at 4, simultaneously.
Map SM0's one SET bit and SM1's one optional side-set bit to bit 0.
SM1 has priority if both write. No sticky outputs or extensions
are needed by the program.

```pio
.program shared
.side_set 1 opt
lower:
    nop [4]
    set pins, 0
    irq clear 4
lower_done:
    jmp lower_done
upper:
    irq wait 4 side 1
upper_done:
    jmp upper_done
```

| Tick since launch | SM0 | SM1 on main and C2 | SM1 with E1 measured mode |
|---:|---|---|---|
| 0 | NOP | Sets IRQ4 and writes high, PC stays 4 | Sets IRQ4 and writes high, PC advances to 5 |
| 1–4 | Delay | Repeats high | No write |
| 5 | SET low | Writes high again, so the bit stays high | No write, so the bit goes low |
| 6 | Clears IRQ4 | Repeats high | No write |
| 7 | Parks at 3 | Sees release, advances to 5 | Sees release, PC remains 5 |
| 8 onward | Parked | Parked, high | Parked, low |

The timing in the table is from digital RTL. Replacing SET PINS with
SET PINDIRS and adding PINDIRS to the side-set declaration tests
output enables. Both cases use exactly the six words of their
respective Pico probe. The Pico reads internal latches with no
GPIO mux change. A further RTL run enables output 0 before launch
to make the difference observable on a driven wire. It stays high
on main or C2 and falls on tick 5 on E1 in measured mode.

## Evidence

The packed reading has one hex digit each for PC0 and PC1, then
one byte each for IRQ flags, enables and levels. In both columns
the PCs have reached 3 and 5 and no flag remains set.

| Target | IRQ WAIT, levels | IRQ WAIT, enables |
|---|---|---|
| Pico, D3Y 012 and 024 | `35000000` | `35000000` |
| Main, candidate-A, C2, D2 | `35000001` | `35000100` |
| E1, E2 with reset defaults | `35000001` | `35000100` |
| E1, E2 with COMPAT bit 6 | `35000000` | `35000000` |

Replacing IRQ WAIT with WAIT 1 IRQ and changing SM0 to raise the
flag gives `35000001` and `35000100` everywhere. Replacing IRQ WAIT
with a plain IRQ SET gives `35000000` for both. These two controls
distinguish a repeated side-set from a single write. The Pico
also observed the high bit **before** enabling the lower writer
in a separate test. [All 24 stationary readings](comparison.tsv)
agree with exactly one of the [four earlier predictions](../../interruption/phase.json).
They cannot establish the precise tick of the next ordinary issue
after release. [A separate timing test](../PEER.md) addresses that.

[The replay](run.py) assembles all six variants with the SDK tool
and checks each opcode. The short 87-clock run has 32 clocks with
no bus transactions after the start write. The separate 3,027-clock
test covers three mappings and three instructions. It launches each
four times, once silently and once for each of PC0, PC1 and IRQ
with reads on every tick. The replay compares pre-edge reads and
post-edge pin values and enables. Corrupting only the expected
driven level at tick 5 fails on record 60 in every configuration.
[The receipt](demo.json) includes source identities, replay hashes,
and the first 12 ticks. This is a core RTL check. It does not
measure timing on fabricated Mimic silicon.

## Reproduce

From this directory, point `work` to the [staged trees](../../README.md)
under `main`, `a`, `c2`, `d2`, `e1` and `e2` and set `PIOASM` to the
SDK assembler. Use the [pinned main and candidate-A revisions](../../decision/README.md)
and match each source tree to demo.json.

```sh
set -e
for v in main a c2 d2 e1 e2; do make -C "$work/$v/verif/replay"; done
python3 -BS compare.py > /tmp/d3y-phase.tsv
cmp /tmp/d3y-phase.tsv comparison.tsv
python3 -BS run.py "$work" > /tmp/d3y-demo.json
cmp /tmp/d3y-demo.json demo.json
```

Add `--save` and a fresh directory path to run.py to retain all four
passing binary tapes. The reset-default tapes never access COMPAT.
