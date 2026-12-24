# How the C2 writer proof applies to E1

Both normalized graphs match exactly. All 28 ordinary program
replays passed. All 16 one-bit changes were caught at clock 235.
The [record](transfer.json) includes the canonical hashes, core
tape hashes and staged source identities.

| Writer cone | Named ports | Primitive cells | Register cells | Latches | Graph changes caught |
|---|---:|---:|---:|---:|---:|
| FF | 30 | 171 | 47 | 0 | 4 of 4 |
| Behavioral latch | 30 | 257 | 6 | 41 | 4 of 4 |

These are Yosys primitives in the extracted logic. A register cell
can hold multiple bits. They do not measure the area of the chip.

The [C2 proof](proof-c2.json) starts with all four level and
direction masks and values free. It includes the real priority
logic, retained pad registers, reset, inversion and pin routing.
There are two separate obligations when the machine changes.
Check that the receiving logic is still exactly the circuit proved
on C2. Also test what the new machines actually send to it.

## Structure

[Extract the E1 writer cones](transfer.py) using the exact C2
extractor on both configuration storage choices. The
[reviewer](transfercheck.py) checks the staged tree identities and
the original C2 proof files, solver logs, witnesses and four-state
records. It cuts both chips again from the saved elaborations and
requires each result to match the corresponding extracted file.

For each cone, start at every named port in a fixed order. Follow
every bit to its source. External inputs keep their port names and
bit numbers. Every primitive gets a distinct number at first visit,
including before following its inputs. This records sharing and
feedback. Each output reference includes the primitive, port and
bit index. Retain exact cell types, parameters, attributes other
than source location, port direction, width, input connections and
constants. Reject multiple drivers, unknown constants, aliased
external inputs or any unreached cell.

Compare the complete normalized descriptions byte for byte.
The SHA-256 fields identify those descriptions for reproduction.
Cell renaming, order changes and new source locations must still
pass. Exchanging two priority mask inputs, reversing one reset
polarity, bypassing level inversion or aliasing two enable values
must fail separately.

This transfers the writer-port property only. The state machines
and six other block types are still cut at their ports. The
equivalence does not establish instruction decoding, electrical
timing or the behavior of individual library cells.

## Executions

Run the original seven C2 control tapes and four one-bit changes
on the uncut E1 RTL core. Repeat with just compatibility bit 6,
bit 7 and both set. The 246-clock expectations stay fixed in all
44 trials. A four-clock readback per setting also checks that the
two options latch and bit 5 stays masked. See [a distinguishing
MOV program](MOV.md) for an instruction that does change behavior
when MEASURED is on. These executions use register transactions
through the core replay port. They do not include the SPI wrapper.

## Reproduce

First use the [C2 commands](README.md#reproduce) to create
`$work/full-c2` and `$work/core-c2`. Use the corresponding staged
E1 tree in `$work/e1`. The new extraction needs a fresh directory.

```sh
set -e
lab="$PWD/experiments/design3/merge"
make -C "$work/e1/verif/replay"
nice -n 10 python3 -BS "$lab/transfer.py" "$work/e1" "$work/transfer"
nice -n 10 python3 -BS "$lab/transfercheck.py" \
  "$work/c2" "$work/e1" "$work/full-c2" "$work/core-c2" "$work/transfer" \
  > "$work/transfer.json"
cmp "$work/transfer.json" "$lab/transfer.json"
```

Both cuts should use the same Yosys version. Regenerate the
elaborations and the replay binaries to establish their provenance.
