# Five whole-chip tests with routed delays · 2026-12-16

**All five passed at both corners with one SDF annotation per corner.**
USB and CAN also passed near their intended bus rates. Reset restored every
flip-flop and latch. SRAM retained its contents, and the only unknown on
an output after reset was an unsampled MISO bit during store read-ahead.

## Results in execution order

The first five tests ran at the design clock of 40 MHz. The two drivers
that assume 24 MHz then ran again near that frequency. UART ran last
as an isolation check. Each row took the same simulated time at both
corners.

| Test | Clock period (ns) | Simulated (ns) | Slow max | Wall (s) | Fast min | Wall (s) |
|---|---:|---:|---|---:|---|---:|
| `test.uart_transmit` | 25 | 209,757.500 | PASS | 37.44 | PASS | 40.17 |
| `test_store_chip.store_through_the_pins` | 25 | 1,625,057.500 | PASS | 320.62 | PASS | 311.37 |
| `test.usb_control_read` | 25 | 1,530,057.500 | PASS | 422.36 | PASS | 489.52 |
| `test.can_node` | 25 | 4,360,907.500 | PASS | 1,672.61 | PASS | 1,656.74 |
| `test.i2c_target` | 25 | 1,052,157.500 | PASS | 242.49 | PASS | 254.73 |
| `test.usb_control_read` | 41.666 | 2,550,058.365 | PASS | 446.03 | PASS | 393.46 |
| `test.can_node` | 41.666 | 7,268,066.209 | PASS | 1,356.16 | PASS | 1,308.46 |
| `test.uart_transmit` again | 25 | 209,757.500 | PASS | 48.46 | PASS | 38.17 |

I timed each original test body including reset with a monotonic clock.
The wrapper waited 1 ps before starting the timer so time-zero annotation
was over. Cocotb charges that startup to the first UART (1,611.39 s slow,
1,708.27 s fast). From launching the corner script to starting the first
body took about 1,602 s slow and 1,697 s fast, including preparation,
compilation, annotation and path readback. The full scripts through Make
took 6,149.16 and 6,190.01 s respectively, running concurrently on a
four-CPU quota. Each simulator finished normally with eight passes in
the XML and console, 18,805,819.589 ns including wrapper and test gaps.

## When the pins changed

These are digital block ports, with routed connections but no pad cells.
I logged all 24 output and enable bits from external reset release to
test return, including intermediate changes. Each binary transition in
a given direction on a given pin had the same delay from the preceding
rise of `tb.clk`. For USB and CAN the delays and counts repeated at 41.666 ns.
Counts are per test run per corner. The two transitions involving X are
listed separately below.

| Test | Port | Changes ↑ / ↓ | Slow ↑ / ↓ (ns) | Fast ↑ / ↓ (ns) |
|---|---|---:|---:|---:|
| All five | SPI MISO `uo_out[3]` | See below | 2.497 / 2.467 | 1.325 / 1.315 |
| UART | TX `uo_out[4]` | 15 / 14 | 4.317 / 4.059 | 2.201 / 2.086 |
| Store | TX `uo_out[4]` | 38 / 37 | 4.317 / 4.059 | 2.201 / 2.086 |
| Store | Page program `uo_out[5]` | 94 / 94 | 4.036 / 3.806 | 1.986 / 1.876 |
| USB | D+ `uio_out[2]` | 69 / 69 | 4.227 / 3.986 | 2.066 / 1.965 |
| USB | D− `uio_out[3]` | 70 / 69 | 4.951 / 4.692 | 2.466 / 2.332 |
| USB | D+ `uio_oe[2]` | 6 / 6 | 3.776 / 3.715 | 1.883 / 1.813 |
| USB | D− `uio_oe[3]` | 6 / 6 | 4.693 / 4.605 | 2.284 / 2.221 |
| CAN | TXD `uio_out[4]` | 74 / 74 | 3.878 / 3.570 | 2.012 / 1.897 |
| CAN | TXD `uio_oe[4]` | 11 / 11 | 4.423 / 4.183 | 2.162 / 2.062 |
| I²C | SDA `uio_oe[0]` | 8 / 8 | 4.100 / 4.002 | 2.120 / 2.035 |

MISO rose/fell 29/28 times for UART, 393/393 for store, 306/305 for
USB, 1,042/1,041 for CAN and 146/145 for I²C. No other output changed.
CAN RXD on bit 5 was input only. For I²C both data outputs stayed low
and SCL enable stayed off. SDA enable rising pulls low and falling
releases the wire. The peer supplies the pull-up in simulation.

## What survived reset

Each cocotb case ended its own tasks, including its clock, recorders
and peer. The next case started low with a new host, `ena=1`, `ui_in=01`
(hex), `uio_in=00` and reset asserted. I checked the spacing of all clock edges within
each case, 595,144 rises per corner in all.

- At reset release after five rises all 2,548 flip-flop and 2,761 latch
  Q outputs were zero, as were all output ports and enables.
- Internal `rst_ni` rose 2.332 ns slow and 1.303 ns fast after the
  second rise following release. On the fifth falling edge after
  release, before SPI, the same 12 Q bits were high every time. The
  remaining 5,297 were low. Only MISO was high at the outputs. Both
  snapshots matched bit for bit across all 16 invocations.
- SRAM word 1000 was X before the store test and still held `9F76`
  after every later reset. Only the store test enabled the memory.
  The test wrote each word before using its value.
- For each case I compared the input changes by clock index and all
  24 output bits immediately before every rise after release against
  a fresh RTL process with the PDK array and the same stimulus timing.
  All matched, including X. Within each corner every output event in
  the UART repeat matched the first run in value and relative time.

## Clock and phase audit

The test module defaults to 20 ns. I used the design's 25 ns period,
then repeated USB and CAN at 41.666 ns (two 20,833 ps halves, about
16 ppm fast relative to 24 MHz). The device and peer dividers are
unchanged. The 40 MHz runs exercise the protocols at higher wire rates.

| Test | Rising edges | SPI and reset change times | Peer input change times | SPI samples |
|---|---:|---:|---:|---:|
| UART | 8,390 | 1,812 | 0 | 872 |
| Store | 65,002 | 15,345 | 0 | 7,416 |
| USB | 61,202 | 14,394 | 404 | 6,904 |
| CAN | 174,436 | 30,496 | 427 | 14,784 |
| I²C | 42,086 | 7,800 | 170 | 3,736 |

Counts are per invocation, excluding initial assignments. I checked each
timestamp against its own test's clock. After initialization all reset
releases and SPI input changes led the next rise by 5 ns. All peer input
changes were on falling edges, 12.5 or 20.833 ns before the next rise.
None coincided with a rising edge. The host samples MISO when it raises
SCK, every eight chip clocks within a transfer. The shortest observed
interval from a MISO change to a sample at 40 MHz was 42.503 ns slow
and 43.675 ns fast. At the longer period the minima were 75.835
and 77.007 ns respectively.

- **UART and store** use a divider of 2 and eight ticks per bit, giving
  16 clocks or 400 ns per bit. The recorders sample the preceding cycle's
  value at each rise. The five UART bytes were `55 A3 00 FF 4D`. The store
  test also checked the 100-clock page swap and the new pulse pattern.
- **USB** uses 16 clocks per bit, the host 16 × 1.0025. That gives the
  device 2.5 Mbit/s at 40 MHz and about 1.5 Mbit/s at 24 MHz. The check
  includes SETUP, NAKs, DATA1, status and 2–6.5 bit times of turnaround.
- **CAN** uses eight ticks of three clocks per bit, the peer 24 × 1.002
  clocks. That gives 1.667 and about 1 Mbit/s respectively. The assertions
  require four acknowledged transmissions, four own frames, one bad frame
  and one arbitration loss by the chip.
- **I²C** uses 64 clocks per half period, giving 312.5 kHz SCL. On each
  falling edge the peer combines the open-drain outputs, enables and
  pull-ups. The controller reads that saved level at the end of SCL high.
  Address 0x3A acknowledged, 0x3B did not. The write was `12 00 A5` and
  the read returned `81 7E`.

### Preserving CAN arbitration

USB and CAN normally read the chip and write back the resolved bus in
the same rising-edge callback. The temporary runner kept the read there
and queued the response until the fall. A routed internal clock edge
can arrive after a write at the block clock edge.

Applying the [UART trial](gates-with-delays-trial-2026-12-15.md) waits
unchanged to CAN passed on RTL but added 70 clocks. After an idle gap
the stock SPI master starts on an edge and shortens the first wait by
5 ns. The trial already resumes 5 ns before the next edge, so it loses
that alignment. The three close starts were 0, 0 and 5 clocks apart
instead of 5, 1 and 3. This matters for the
[arbitration check](can-node-on-gates-2026-12-14.md).

For CAN only, on the first transfer and after each gap I gave CSn three
clocks to the first MOSI update instead of four. Back-to-back transfers
and every SCK half-period kept four clocks. That restored the original
SCK and MOSI cycles for all 29,707 changes. I compared TXD after the
pull-up and the resolved bus with the stock 20 ns RTL test. Both lists
of transition cycles matched exactly,
including the starts 5, 1 and 3 clocks apart. I kept the original
frames, peer clock ratios, expected values and assertions.

## SRAM timing in the store test

The store test wrote 48 pseudorandom words from 1000 across the 1024-word
wrap, read them back and checked the pointer was 24. It also streamed
`Hello, store` to TX and checked a program page swap on output 5. The
macro monitor counted 92 full-word writes (48 + 12 + 32) and 188 reads
including prefetches. I compared the output before the next local clock
with the last write to each address, including X for 96 reads of unwritten
locations. Both corners agreed.

The IHP `RM_IHPSG13_1P_1024x16_c2_bm_bist` ran its behavioral array
inside the timed wrapper, BIST off, A_DLY high. The wrapper declares one
A_CLK → A_DOUT vector path. As in the trial, the adapter took the maximum
of the 16 SDF arcs at slow and the minimum at fast, separately for rise
and fall. These are nanoseconds measured at the macro and block.

| Corner | Selected SDF ↑ / ↓ | VPI readback ↑ / ↓ | Block clock to A_CLK | Observed block clock to A_DOUT |
|---|---:|---:|---:|---:|
| Slow | 7.186 / 7.066 | 7.190 / 7.070 | 1.242 | 8.312 or 8.432 |
| Fast | 2.628 / 2.593 | 2.630 / 2.590 | 0.479 | 3.069 or 3.109 |

**The whole word changed together.** Icarus warned that it uses the
least-significant bit's delay for all bits. At each corner 27 word
changes took the longer delay from A_CLK and 37 the shorter. For
example, on `4164` → `BDE5` (hex), bit 0 rose and some bits fell.
All changed at +7.190 ns slow, +2.630 ns fast. The 10 ps model precision
accounts for rounding. This checks the vector approximation on real
accesses, with no per-bit skew or SRAM setup/hold enforcement.

### The unknown on MISO

After the request for word 23, the store prefetched unwritten word 24.
A_DOUT went unknown. At the end of the last data byte the SPI port
prepared another byte in case SCK continued. MISO went 0 → X → 1
at 823,214.997 and 823,339.997 ns slow, 823,213.825 and 823,338.825 ns
fast, relative to the start of the test. Both transitions were 2.497 ns
slow or 1.325 ns fast after a rise. CSn went high at 823,257.500 ns.
The surrounding samples were at 823,057.500 and 823,657.500 ns. All
7,416 samples were known. RTL with the uninitialized PDK array showed
the same five-clock interval. No check was masked.

## Build and measurement method

I built a clean archive of `5f22965a1ac0ac27803a589e17b332f5be4ce2dc`,
source tree `2f49d62ef0befa55fd6bce5e3b818359d9a2f67b`. The cached route
differed in seven source files. The [trial build commands](gates-with-delays-trial-2026-12-15.md#reproduction)
took 7,009 s through LibreLane 3.1.0rc1 OpenROAD.STAPostPNR with
tt-support-tools `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd` and IHP PDK
`e73adb4045731ddec21634146d536380057f6a26`. The routed netlist SHA-256 was
`3c4bc06345197c5303a03675594688a6674be8ad287ca0fa4b97e820be2e0c0c`.

Both OpenSTA 3.1.0 SDFs used nominal extracted wires. Slow was 1.08 V at
125 °C with `-Tmax`. Fast was 1.32 V at −40 °C with `-Tmin` and the
flow's −55 °C SRAM library. I used Icarus 14 `s20260301-174-gc7530dbcc-dirty`,
`-gspecify -ginterconnect -sdf-verbose` and cocotb `2.1.0.dev0+41564633`.

I used [the trial runner](../sdf/run.sh) as a template in scratch
directories. I kept its models, `prepare.py` and `audit.c`. The temporary
cocotb module registered one wrapper per row in order and awaited each
existing test's `.func(dut)`. It set `test.CLK_NS` to the exact period
in ps divided by 1,000 using Python fractions. As in `trial.py`, start
the clock low and follow each `test.ClockCycles(clk, n)` wait with a
timer of one period less 5 ns. For CAN, return one period from
`SpiMaster._lead` when the transfer start differs from the preceding
return time, otherwise zero. For USB and CAN, forward the peer's pending
`uio_in` write on the fall, leaving the initial assignment immediate.
I²C already drives on the fall.

A Verilog observer called `$sdf_annotate` and `$audit` once,
logged input values, both clock edges, reset and pin events to a separate
file at 1 ps resolution, and sampled the Q pins by flat instance name.
I recorded the macro controls and address on enabled A_CLK rises and
timestamped A_DOUT changes. I ran [the trial checker](../sdf/check.py)
through its wire assertions for each annotation, then used the per-case
comparisons above in place of its UART-only checks.

At each corner 98,128 cell paths matched readback and all 100,845
interconnects matched creation and delay writes. Icarus ignored 57,168
conditional variants and 5,309 timing-check blocks. The adapter removed
the indexed SRAM checks. The unused BIST clock path retained its
1 ns default. Static timing analysis found positive setup and hold
slack. It still reported four maximum-capacitance violations per corner
and three slow and one fast maximum-slew violations.

## What I did not check

The other 33 whole-chip tests, other test orders, repeated store use
with old data, other phases or corners, independent delays on individual
SRAM bits, conditional delay selection, dynamic setup, hold, recovery,
removal or pulse-width checks, metastability, physical pads, package,
board, silicon and full sign-off remain unchecked.
