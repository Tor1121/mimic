# One SPI bit changes the answer

The test connects two simulated packages at 48 MHz. Each has a
separate mode-0 SPI port. Six jumpers take GPIO8, GPIO9 and GPIO10
of each package to GPIO0, GPIO1 and GPIO2 of the other. The bench
supplies a common clock, reset and the SPI waveforms. Both packages
run their own state machines. The bench has no internal signal access.

All five cases passed on the C2 and D2 RTL. The complete input and
output captures match byte for byte between the two builds. All
requests start with A6 in the sender's TX FIFO. The two pulse
lengths count high clocks at the source and destination of GPIO8.
The RX columns show the full 32-bit hexadecimal words read over SPI.

| Case | Left SM1 | Output controls | First pulse sent / received | Listener RX | Reply sent | Sender RX |
| --- | --- | --- | --- | --- | --- | --- |
| `legacy` | running | off | 3 / 3 | A6000000 | 59 | 59000000 |
| `sticky` | running | on | 9 / 9 | A7000000 | 58 | 58000000 |
| `off` | stopped | off | 3 / 3 | A6000000 | 59 | 59000000 |
| `short` | running | on | 9 / 3 | A6000000 | 59 | 59000000 |
| `return` | running | on | 9 / 9 | A7000000 | 58 | 59000000 |

Both ordinary cases load the same instructions and transmit A6.
Only one bit of one SPI write to the left package changes.
The other package gets exactly the same stimulus on its host pins.

In both [C2](c2.json) and D2, left MOSI goes high for clocks
444 through 447 in `sticky` where it was low in `legacy`. The exchange begins at
clock 3,526. Using that as edge zero, GPIO8 on the left changes
from low to high for edges 6 through 11, and GPIO8 on the right
changes from high to low for edges 120 through 125. All other
exchange levels match. See [the run log](attempts.md) for hashes.

* [send.pio](../wires/send.pio) sends eight pulses, least significant
  bit first. Each takes 14 clocks. Three high clocks encode zero and
  nine encode one.
* [force.pio](../wires/force.pio) on left SM1 writes a high over
  SM0's first pulse. GPIO10 marks the intervention. With the option
  off, SM0 can drive low on its next write. With it on, SM1 holds the
  high until its second OUT disables the claim. Its first OUT shifts
  `11` and the second shifts `00`. Bit 1 qualifies the data on bit 0.
* [answer.pio](../wires/answer.pio) samples the pulses, saves the
  recovered byte in its RX queue and clocks its complement back on
  the return pair. Left SM0 saves that reply. Both queue words have
  the byte in bits 31 through 24.

## Reproduce

Run in this directory with a staged C2 or D2 tree, Python 3 and
Icarus Verilog. Set `CHIP` to the directory containing `sw`, `src`
and `info.yaml`. The optional `--tool` checks all 35 words against
pioasm. For gates set `PDK_ROOT` to the installed process directory
containing `ihp-sg13cmos5l`, and `NL` to the gate netlist, optionally
gzipped. All output paths must be new.

```sh
python3 -B pins.py "$CHIP" --tool "$PIOASM" --controls --traces samples --save rtl.json
python3 -B audit.py samples rtl.json c2.json
```

To check the two ordinary cases on a gate netlist, run the following
in the same directory.

```sh
python3 -B pins.py "$CHIP" --tool "$PIOASM" --gates "$NL" --traces pins --save gates.json
python3 -B audit.py pins gates.json c2.json
```

The five-case runs used one core at nice level 9. Shared-machine
wall time varied with other work.

| RTL | Simulation and compile CPU time | Elapsed | Separate audit CPU time |
| --- | ---: | ---: | ---: |
| C2 | 12 min 23 s | 84 min 56 s | 0.74 s |
| D2 | 11 min 57 s | 106 min 27 s | 1.37 s |

Gate simulation time is unmeasured here. The two ordinary cases
take 9,580 shared clock cycles and the full five take 23,950.

The defaults exercise `legacy` and `sticky`. Each starts at reset.
`--controls` adds `off` and two deliberate connection faults under
sticky mode. In `short`, the request drops six clocks early at the
listener. It sees A6 and returns 59. In `return`, the sender sees
just one inverted sample of the reply, at edge 123. The listener
still sees A7 and transmits 58. The sender must read 59. This
protocol has no error detection.

`audit.py` is a separate reader. It needs only Python's standard
library. It finds every frame from CSn, samples MOSI and MISO on
rising SCK edges, checks the program bursts against the receipt and
counts idle clocks between launch and the first read. It rebuilds
the six expected wire levels directly from the pulse widths, data
and clock positions. It compares the two complete ordinary upload
waveforms and checks any additional receipts against the first.
Different model source digests are reported since the C2 and D2
software bundles differ. Matching cases must have identical SPI
and package traces. The reader reports how many cases were common.

## What is compared

There are 96 reset clocks followed by 32 idle clocks. The SPI loader
writes only the occupied words of each instruction bank, using
reset values for the divider, shifts, PCs and unused words. It
starts at 8 MHz for a write disabling the host spike filter, then
writes at 12 MHz. Readback uses 6 MHz. The shorter upload waits so
both CTRL writes finish together.

One complete cold start takes 4,790 shared clocks (99.79 µs).
The 256 exchange clocks occupy 5.33 µs. Edge zero of the exchange
is the first rising core edge with both CS lines high after CTRL.
After each rising edge the bench allows
2.5 ns for the interconnect and samples at the falling edge. A
receiver sees those levels on the next rising edge. All 256 exchange
clocks have idle SPI. The bench checks for X/Z values, unexpected
outputs and enabled bidirectional drivers from the first reset
clock to the last read. This is a digital test with a fixed jumper
delay and no board, pad or back-annotated cell timing.

The host compares the six transmitted bits clock for clock with
[pair.run](../wires/pair.py) and separately checks the six receiving
pins. Before and after the exchange all six must be quiet. An
independent decoder measures pulse widths and samples reply data
one edge after each rising reply clock. Both packages must return
the corresponding words over MISO. The host reads FLEVEL, SM0 RXF
and FLEVEL again. It checks all 32 data bits per read, each status
byte and any unconsumed SM1 word. The three status bytes must be
F1, F1 and F0. On the left, FLEVEL falls from 0x10 to 0 unless SM1
is stopped. On the right and with SM1 stopped on the left, FLEVEL
falls from 0x110 to 0x100.

This demonstrates the fixed three programs on synchronized digital
peers. It does not check arbitrary phase differences, link training,
error recovery, hardware SPI signal quality or physical board timing.
The clock in this test is external. The actual application must
supply and distribute it.

Each optional trace is ASCII hex, one four-digit row per complete
clock. The first row is clock zero of reset. In the stimulus, bits
0 through 2 are left CSn, SCK, MOSI and 3 through 5 repeat this on
the right. Bit 6 is active-low reset. Bits 7 through 12 are the
fault XOR mask, zero on ordinary runs. In the trace, bits 0 through
2 are left GPIO8 through GPIO10, bits 3 through 5 are the same on
the right. Bits 6 through 11 show those wires at their destinations
in the same order. Bits 12 and 13 record left and right MISO.

The receipt hashes the exact stimulus and trace files. The two short
wire digests cover just the exchange, one byte per clock with the
left triplet low. Each source bundle hashes the concatenation, in
basename order, of UTF-8 basename, NUL and raw 32-byte SHA-256 for
each file. The gate digest covers the decompressed Verilog.
