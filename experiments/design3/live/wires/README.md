# Change a pulse. Get a different byte back.

Load the [sender](send.pio) and [listener](answer.pio). One chip
sends the low bit first. A short pulse lasts three clocks and a long
pulse lasts nine. Every bit takes 14 clocks. Five clocks after it
sees a rising edge the listener samples the pin. After eight pulses
it pushes its byte and sends the complement back with a separate
clock. Both receive FIFOs hold the answer in bits 31…24.

Give the sender A6. Both chips use the same rising edges. Only the
previous output levels of the peer are available on each edge.

| Machine 1 on the sender | What the listener receives | Reply |
| --- | --- | --- |
| Disabled | A6 | 59 |
| [Intervention](force.pio), old settings | A6 | 59 |
| Same words, special outputs enabled | A7 | 58 |

The first OUT of machine 1 writes 3. Bit 1 enables the write, bit 0
drives high. The ordinary pulse would fall one clock later. Sticky
output keeps it high through the sampling point. The second OUT
writes zero and lets the underlying writer take over. In the old
mode the first write lasts just one clock. Change the intervention
position or the byte and compare the actual receive words. Forcing
a bit that was high already leaves it high.

## When a hidden MOV bit can stop a reply

In **Write PIO**, load the default A6, bit 0 and select one of the
three MOV settings. The sender and receiver run unchanged. On A,
SM1 stretches the first high pulse with OUT as before. It then
executes `mov pins, osr` on the same single data pin. OSR bit 0
is zero in all three cases. OSR bit 1, outside the pin range, is
the selected inline enable.

| MOV selection | Option at 0x6A | SM1 TX | Data line at clock 17 | B / reply |
| --- | ---: | ---: | --- | --- |
| E1 option off | 01 | 03 | MOV still holds low | waiting / waiting |
| Enable bit 0 | 41 | 03 | SM0 drives high | A7 / 58 |
| Enable bit 1 | 41 | 0B | MOV still holds low | waiting / waiting |

The control register, transmitted words and replies are in hex.
Sticky and inline output control are enabled throughout. In the
middle row MOV suppresses the high-priority write, including its
claim on the pin. The background writer's next pulse becomes
visible. Moving the intervention to bit 7 can let B finish even
if the line stays low since B needs no further pulse.

The [test](mov.cjs) compares all 280 setup clocks in each pair,
including the exact bit that changes. It checks the unchanged
side-set signals, the first distinguishing edge and both replies.
The [12 trials](mov.json) include all eight positions and four
other data choices. Each replays the active and quiet observations
against native E1. The C2 check runs on the common subset. The 22
negative controls substitute the other two uploads for each
observable release and require the native checker to reject that
exact edge.

```sh
cd experiments/design3/live/wires
node mov.cjs "$work/e1/verif/replay/obj_dir/Vreplay_top" \
             "$work/c2/verif/replay/obj_dir/Vreplay_top" | cmp - mov.json
```

## Wiring and clocking

On each chip, output 8 goes to input 0 of the other, 9 to 1 and
10 to 2. These are six **directed** wires. Output 10 marks the
intervention. Both SM0s use one OUT pin and one SET pin at 8.
Side-set starts at 9, the input base and JMP PIN are 0. Both
shifters shift right, automatic transfers are disabled and the
divider is 1. No bidirectional output is enabled. Chip select is
high. This is a synchronous digital test. The trace contains the
two input synchronizers on each receiving chip. No allowance is made
for board propagation and mismatched clocks.

## Reproduce

Start from the [staged chip](../../README.md). Supply a path to
the SDK assembler. The check also assembles every program with the
host library. The two assemblers have to agree word for word.

```sh
lab="$PWD/experiments/design3"
chip="$work/d2"
make -C "$chip/verif/replay"
PYTHONPATH="$chip/sw" python3 -B "$lab/live/wires/pair.py" --all \
  --tool "$PIOASM" --sim "$chip/verif/replay/obj_dir/Vreplay_top" \
  --save "$work/observed.json"
cmp "$lab/live/wires/results.json" "$work/observed.json"
```

Each of 14 cases runs twice, once with the host silent for all 256
exchange clocks and once reading the PC at every step. The outputs
and final register and FIFO reads must agree. Both ends of both runs
are then replayed with Verilog. C2 and D2 matched over 30,464
chip clocks apiece. [Recorded results](results.json) include
separate hashes for both roles and both modes of observation.
