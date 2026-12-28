# Off means off

**Keep PIO_COMPAT bits 4 and 6 clear from reset and the four-machine core
matches main (`c64a6f32`) on every clock.** This covers every output and
every shared register, with no limit on program length. Host accesses,
pad values, programs and all other option bits are free. The two cores
receive the same inputs and start with the same contents wherever reset
leaves storage unspecified.

## Why one step is enough

Split at `g_sm[0..3].u_sm`. The [runner](../verif/formal/off/run.py)
checks that the surrounding Verilog is identical after removing just the
new input connection `.pads_now(sampled)`. With bit 4 clear the core
sends that same sample on `pins[15:0]`. Bit 6 feeds `pio_options[2]`.
The input proof below checks both connections in all four instances.

For each machine separately, Yosys exposes all 27 shared registers.
Their reset values, clocks and reset signals match. Give the two copies
any equal current state and equal inputs subject only to those connections
and bit 6 being zero. SAT proves every output and every next register
value equal. Even choosing the extra `div_late` bit freely cannot affect
them. So the identical surrounding logic gets identical requests, updates
the same storage and returns identical inputs on the next clock. Repeating
this argument proves the result from reset, including simultaneous writes,
feedback and stalls. This is RTL with the default latch model.

[Two bus traces](../verif/formal/off/controls.txt) show why both conditions
matter. With bit 4 alone, JMP PIN sees a rising pad earlier and jumps to
3 while main stays at 0. With bit 6 alone, MOV EXEC leaves one clock of
delay while main leaves zero.

## Which sample reaches the instruction?

Count back from the instruction edge. Zero means the level already at
`pads_in` on that edge. These are ages in system clocks for physical
pins 0–15, with loopback off and no inversion.

| Synchroniser | Bit 4 | IN PINS, MOV from pins, WAIT PIN | JMP PIN, WAIT GPIO |
|---|---|---:|---:|
| Bypassed | 0 | 0 | 0 |
| Bypassed | 1 | 1 | 0 |
| Enabled | 0 | 2 | 2 |
| Enabled | 1 | 3 | 2 |

The [history](../verif/formal/off/history.vh) follows inversion and
loopback at capture. Each pad uses its own bypass bit. The extra stage
uses the **previous** clock's bypass choice even if just enabled.
[Operand checks](../verif/formal/off/operands.vh) compare the rotated
source before transforms and the selected test bit. Instructions,
configuration and unrelated operands are arbitrary in each machine.
The check starts with arbitrary history and tests the fourth sample.
Any clock fits this window because the oldest tap is three clocks back.
Reset anywhere in the window clears the stored samples, covering startup
too. This proves digital sampling, independent of whether a word retires.

A SET changes the pad **after** its edge, adding one clock to these ages.
At 125 MHz the [Pico readings](../verif/silicon/pio_input_age-2026-12-26.txt)
for rises at 5, 6 and 11 show JMP high at +3 and IN and MOV at +4.
The two observed marker gaps were 4 clocks for WAIT GPIO and 5 for WAIT
PIN, including the following SET. That agrees with the last row. The
capture does not test the other rows or measure this core in silicon.

## Faults

The [edit table](../verif/formal/off/faults.txt) lists every generated
edit on changed lines. Of the 30 outside refill, the off proof caught
16, the input proof 7 and the existing MEASURED comparison 23, with
overlap. One escaped all three. At line 833 a false carry survives an
input edge. MEASURED fixes EXTCTRL at zero, disabling EDGESYNC. A new
four-step check resets SM0, presents a rising input with EDGESYNC and
MEASURED set at divider 1, then checks two consecutive ticks. The edit
misses the second tick.

With OSS CAD Suite on PATH and the main commit available, run
`python3 verif/formal/off/run.py --faults --jobs 4`. Omit `--faults` for
just the clean proofs and controls.
