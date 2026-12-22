# PIO editor

Enter one program per editor. This example shifts out a byte using
a separate clock pin. The [two-chip example](../wires) maps OUT
to 8 and side-set to 9. It preloads one TX word on the left. A
blocking PULL waits for data. The other end needs a matching receiver.

```pio
.define BITS 8
.program byte_sender
.side_set 1 opt
.wrap_target
    pull block side 0
    set x, (BITS-1)
send:
    out pins, 1 side 0 [1]
    jmp x--, send side 1 [1]
.wrap
```

Each program starts at address 0 and has 1–32 words. A label such
as `send:` names the following word. Write directives on separate
lines. By default the last word wraps to the first. Use `.wrap`
after the last word in a loop and `.wrap_target` before the first.
The example fixes the divider at 1. Pin mapping and FIFO settings
are separate from assembly.
The assembler rejects `.origin`, embedded host code and configuration
directives outside the set described here.

| Syntax | Operands |
| --- | --- |
| `jmp target` or `jmp condition, target` | Address or label inside the program. Conditions `!x`, `x--`, `!y`, `y--`, `x!=y`, `pin`, `!osre` |
| `wait 1 pin 0` | Optional polarity 0 or 1 (default 1), then `gpio` or `pin` 0–31 or `irq` 0–7 with optional `rel` |
| `in source, count` | Source is `pins x y null status isr osr`. Counts are 1–32 |
| `out dest, count` | Destination is `pins x y null pindirs pc isr exec`. Counts are 1–32 |
| `push`, `pull` | Optional `iffull` for PUSH or `ifempty` for PULL, then optional `block` (default) or `noblock` |
| `mov dest, source` | Destination is `pins x y exec pc isr osr`. Use an IN source, optionally inverted with `!` or `~` or bit-reversed with `::` |
| `irq 3 rel` | Optional `set` (default), `nowait`, `wait` or `clear`, then index 0–7 and optional `rel` |
| `set dest, value` | Destination is `pins x y pindirs`. Values are 0–31 |
| `nop` | No operands |

* `.side_set n` before instructions takes 1–5 data bits. Append
  `opt` for optional side-set (1–4 data bits), then `pindirs` if
  selecting direction. Write `side value` on every instruction
  unless optional. Omission and explicit zero are distinct.
* `[delay]` can precede or follow `side value`. The five-bit field
  carries data bits, one enable bit if optional and the delay in
  the remaining low bits. Two delay bits allow 0–3 extra clocks.
* `.word 0xA042` inserts a raw 16-bit word. No suffixes or required
  side-set are allowed. The raw opcode and any embedded addresses
  are unchecked.
* Use decimal, `0x` hex or `0b` binary integers and `.define`
  constants. Parenthesize sums and differences in operands.
  Literals and intermediate magnitudes are bounded by 2147483647.
  Keywords ignore case. Labels and constants preserve case and
  share a namespace. Comments use `;`, `//` or `/* ... */`.

## Integration and verification

Load `assembler.js` as a plain script. `labAsm.assemble(source)`
returns `name`, `words`, `wrapTarget`, `wrap`, `sideCount` (data
bits), `sideOptional` and `sidePindirs`. Errors carry a one-based
`line`. Each input is limited to 16,384 UTF-16 units, 512 lines,
128 tokens per line, 128 symbols and expression depth 32.

For the offline comparison run the following command from this
directory, with Node, Python 3 and a JSON-capable SDK assembler.

```sh
PIOASM=/path/to/pioasm PYTHONPATH=/path/to/sw python3 -B check.py
```
