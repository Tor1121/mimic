# Seven pin tests with routed delays at 48 MHz · 2026-12-16

**All seven tests passed at both corners. Every observed gated clock
high pulse was shorter than half the block clock period.** The shortest
was 10.303667 ns slow and 10.367667 ns fast, against 10.4166665 ns.
The clock tree and gate rise/fall delays account for the difference.

I used my local rebuild of `ac074b8`. Its layout figures matched
the selected build from GDS run 49768333984. One Icarus process per corner ran the following
cases in order with one SDF annotation and a **20.833333 ns** clock
throughout.

| Test | Clock rises | SPI samples | Simulated (ns) | Slow max | Wall (s) | Fast min | Wall (s) |
|---|---:|---:|---:|---|---:|---|---:|
| `uart_transmit` | 8,390 | 872 | 174,797.081 | PASS | 17.56 | PASS | 18.60 |
| `store_through_the_pins` | 65,002 | 7,416 | 1,354,213.728 | PASS | 162.02 | PASS | 142.75 |
| `usb_control_read` | 62,850 | 7,144 | 1,309,380.396 | PASS | 190.45 | PASS | 232.21 |
| `can_node` | 174,436 | 14,784 | 3,634,088.692 | PASS | 483.41 | PASS | 506.70 |
| `i2c_target` | 42,086 | 3,736 | 876,797.069 | PASS | 84.57 | PASS | 86.28 |
| `full_speed_usb_over_spi` | 73,335 | 6,808 | 1,527,812.476 | PASS | 327.34 | PASS | 371.80 |
| `wide_stream_through_the_pins` | 13,738 | 1,632 | 286,213.745 | PASS | 29.94 | PASS | 27.93 |

The table covers each original test body including reset. I timed the bodies
with a monotonic clock after time-zero annotation. Including compilation
and annotation, the concurrent Make runs took 4,145 s slow and 4,168 s
fast. Each XML file recorded seven passes with no failures or skips.
Including the wrapper and gaps, each simulation ran 9,163,451.69 ns.

## Gated clock widths

I monitored all 40 `sg13cmos5l_lgcp_1` instances at **GCLK**, before
downstream buffers. I paired every binary rise with its next fall,
including reset and the gaps between cases. Each corner had **4,012
complete high pulses, all below half a period**. There were no unpaired
rises. The shortest low interval between pulses was 31.343999 ns slow
and 31.296999 ns fast. Counts were identical across corners.

| Case | Active gates | Pulses | Slow high (ns) | Fast high (ns) |
|---|---:|---:|---:|---:|
| UART | 5 | 50 | 10.312667–10.332667 | 10.368667–10.377667 |
| Store | 6 | 124 | 10.303667–10.332667 | 10.368667–10.377667 |
| USB control | 23 | 437 | 10.303667–10.333667 | 10.367667–10.388667 |
| CAN | 17 | 1,784 | 10.303667–10.333667 | 10.367667–10.388667 |
| I²C | 9 | 95 | 10.303667–10.333667 | 10.367667–10.379667 |
| Full-speed USB | 24 | 1,512 | 10.303667–10.333667 | 10.367667–10.388667 |
| Wide FIFO | 8 | 10 | 10.313667–10.333667 | 10.367667–10.377667 |

- **FIFO** — 123 pulses across 21 of 32 word gates. The wide stream
  case loaded five different 32-bit words from SRAM into machine 1.
  The fifth waited for space. The program pulled each word, copied OSR
  to ISR and pushed it to RX. SPI read back all five in order, with no
  TX overflow. The eight word gates pulsed **2, 1, 1, 1** for TX and
  **2, 1, 1, 1** for RX. Both banks wrapped.
- **X and Y** — all four X gates pulsed (3,297 pulses) and all four Y
  gates pulsed (592). The eleven inactive gates were machine 0 FIFO
  word 7, machine 2 words 4–7 and machine 3 words 2–7.

### Gate model and measured delay

The IHP model latches GATE while CLK is low and ANDs the latched value
with CLK. Its single `(CLK => GCLK)` specify path defaults to zero.
OpenSTA supplied separate rise and fall delays for each instance.
All 40 paths read back with nonzero delays at the model's 10 ps precision.
There is no separate GATE → GCLK propagation path. Icarus uses copies
of CLK and GATE for the delayed inputs and ignores the model's setup/hold
and width checks.

| Corner | SDF rise (ps) | SDF fall (ps) | VPI rise (ps) | VPI fall (ps) |
|---|---:|---:|---:|---:|
| Slow max | 207–271 | 170–240 | 210–270 | 170–240 |
| Fast min | 87–117 | 71–107 | 90–120 | 70–110 |

I timestamped the local CLK edge for each GCLK transition. Every edge
delay matched that gate's VPI value. For each pulse the local CLK
high time was already 53–74 ps shorter than the external high time at
slow and 18–29 ps shorter at fast. The GCLK high time equals the local
CLK high time plus fall delay minus rise delay. For example, during CAN
the machine 1 X gate at slow gave 10.343667 + 0.220 − 0.260 = 10.303667 ns.
At fast the machine 0 Y gate gave 10.387667 + 0.070 − 0.090 = 10.367667 ns.
The half-period threshold is a diagnostic comparison. The library
has its own minimum pulse-width limits.

## When the pins changed

I recorded all 24 digital output and enable bits from external reset
release through each test's return, including intermediate changes.
Times are relative to the preceding rise of `tb.clk`. Every binary
transition for a given pin and direction had the same delay at that
corner. Counts are per corner. The latest change was full-speed USB
D− rising at **4.617 ns slow** or **2.235 ns fast**.

| Case | Block port | Changes ↑ / ↓ | Slow ↑ / ↓ (ns) | Fast ↑ / ↓ (ns) |
|---|---|---:|---:|---:|
| All seven | SPI MISO `uo_out[3]` | See below | 2.575 / 2.545 | 1.360 / 1.350 |
| UART | `uo_out[4]` | 15 / 14 | 3.717 / 3.628 | 1.858 / 1.816 |
| Store | `uo_out[4]` | 38 / 37 | 3.717 / 3.628 | 1.858 / 1.816 |
| Store | `uo_out[5]` | 94 / 94 | 3.796 / 3.636 | 1.842 / 1.761 |
| USB control | `uio_out[2]` | 69 / 69 | 3.797 / 3.647 | 1.879 / 1.809 |
| USB control | `uio_out[3]` | 70 / 69 | 4.074 / 3.803 | 1.973 / 1.853 |
| USB control | `uio_oe[2]` | 6 / 6 | 4.216 / 4.356 | 2.035 / 2.076 |
| USB control | `uio_oe[3]` | 6 / 6 | 4.230 / 4.251 | 2.089 / 2.078 |
| CAN | `uio_out[4]` | 74 / 74 | 3.640 / 3.530 | 1.804 / 1.744 |
| CAN | `uio_oe[4]` | 11 / 11 | 3.744 / 3.662 | 1.872 / 1.811 |
| I²C | `uio_oe[0]` | 8 / 8 | 4.269 / 4.170 | 2.169 / 2.103 |
| Full-speed USB | `uio_out[5]` | 148 / 148 | 4.617 / 4.346 | 2.235 / 2.105 |
| Full-speed USB | `uio_out[6]` | 150 / 149 | 4.492 / 4.231 | 2.143 / 2.023 |
| Full-speed USB | `uio_oe[5]` | 22 / 22 | 4.054 / 3.954 | 2.000 / 1.928 |
| Full-speed USB | `uio_oe[6]` | 22 / 22 | 3.910 / 3.621 | 1.946 / 1.813 |

MISO rose/fell 29/28 times for UART, 393/393 for store, 314/313 for
USB control, 1,042/1,041 for CAN, 146/145 for I²C, 281/280 for
full-speed USB and 99/98 for wide FIFO. No other pins changed.
USB control uses D+ on bit 2 and D− on 3. Full-speed uses D+ on 6
and D− on 5. CAN drives TXD on 4. I²C pulls SDA low by asserting
output enable on bit 0 and releases it by deasserting enable.

The only unknown after reset was MISO on store read-ahead. After word
23 the SRAM prefetched unwritten word 24. MISO went 0 → X → 1 at
686,012.980690 and 686,117.147355 ns slow, 686,011.765690 and
686,115.932355 ns fast, relative to test start. CS rose at
686,047.072356 ns. The adjacent SCK samples at 685,880.405692 and
686,380.405684 ns both saw known values. RTL showed the same five
cycles of X. All **42,392** MISO samples per corner were known.
The shortest interval from a MISO change to sampling was 34.091666 ns
slow and 35.306666 ns fast.

## Stimulus and sampling

A temporary cocotb wrapper called the branch's original test functions
and kept their assertions. Each case started with a new host, clock and
peer tasks. The wrapper set the test clock and SPI time base together,
including the full-speed helper that usually starts a 20,834 ps clock.
At 1 fs resolution the period is exactly 20,833,333 fs. The clock starts
low for 10,416,666 fs and stays high for 10,416,667 fs. After each body
the wrapper waited for a fall and another 8 ns before ending the case.

I followed the [December 16 procedure](https://github.com/Tor1121/mimic/blob/297a315bda8321132fe7a46b59024c0ce9364206/flow/reports/gates-with-delays-2026-12-16.md)
for input phase. After the host's cycle waits the wrapper waited a
further period less 5 ns. For CAN only, the first transfer and transfers
after idle gaps used three clocks from CS assertion to the first MOSI
update. SCK half periods stayed at four clocks. The CAN and USB control
peers still read the previous output at a rise, with their responses
applied on the fall. I²C and full-speed USB already use the fall.

- UART and store use 16 clocks per UART bit. The store test wraps 48
  words from address 1000, reads them back, checks the pointer at 24,
  sends `Hello, store` and checks the program page swap.
- The older USB and CAN drivers still assume 24 MHz. With their original
  dividers, USB control runs at 3 Mbit/s (16 clocks per bit) and CAN at
  2 Mbit/s (24 clocks). CAN requires four acknowledgments, four own frames,
  one bad frame and one arbitration loss by the chip.
- I²C runs at 375 kHz. Address `3A` acknowledged, `3B` did not. The
  controller wrote `12 00 A5` and read `81 7E`.
- Full-speed USB uses four clocks per bit (12 Mbit/s), with the peer
  at 4 × 0.9995 clocks. The host checked SETUP, NAKs while waiting,
  the eight-byte DATA1 reply, status and turnaround. Its SPI host uses
  five clocks per half period.

After initialization all reset releases and SPI input changes led
a rise by 5 ns, except for 658 SPI changes on falling edges in the
full-speed case. Peers drove their inputs on falling edges. I checked
the clock spacing across 439,837 rises within the test bodies. Input
events and all 24 output and enable bits sampled immediately before
each post-release rise matched a separate seven-case RTL run with
the same timing and PDK array, including unknowns.

## Reset and SRAM

At each external release, all 2,566 flip-flop and 2,931 latch Q pins
and the three output buses were zero. Internal `rst_ni` rose 2.534 ns
slow or 1.338 ns fast after the second subsequent clock rise. At the
fifth fall after release, 12 Q bits were high in six cases. Full-speed
USB starts with D+ high, so `sync0[6]` and `sync1[6]` were also high.
Both corners agreed. SRAM word 1000 started unknown and retained
`9F76` through all resets following the store test.

Only store and wide FIFO enabled the SRAM. Store made 92 writes and
188 reads, including 96 reads of unwritten addresses. Wide FIFO made
10 writes and 21 reads. I compared read results with the last full-word
write at each address, allowing X for unwritten locations. The PDK
`RM_IHPSG13_1P_1024x16_c2_bm_bist` used its behavioral array inside
the timed wrapper, with BIST off and A_DLY high.

| Corner | SDF envelope ↑ / ↓ (ns) | VPI ↑ / ↓ (ns) | Block rise to A_CLK (ns) | Block rise to A_DOUT change (ns) |
|---|---:|---:|---:|---:|
| Slow | 7.196 / 7.075 | 7.200 / 7.080 | 2.164 | 9.244 or 9.364 |
| Fast | 2.632 / 2.596 | 2.630 / 2.600 | 1.208 | 3.808 or 3.838 |

As before, the model has a single vector path. The adapter collapsed
16 arcs to their slow maximum or fast minimum per direction and removed
the indexed SRAM timing checks. Icarus warned that it uses the LSB
delay for all bits. All 83 observed word changes at each corner had
one of those two delays. The unused BIST clock path kept its 1 ns default.

## Layout and annotation

I rebuilt a clean archive of [`ac074b8`](https://github.com/Tor1121/mimic/tree/ac074b89b0c28a2a92b3ac0d70c2d7a9c7f22d49)
locally through LibreLane `OpenROAD.STAPostPNR`, including the branch's
automatic repair. [GDS run 49768333984](https://github.com/Tor1121/mimic/actions/runs/49768333984)
built that same commit. The final wire length matches its routing log.
All four figures below match the [selected 40% placement](https://github.com/Tor1121/mimic/blob/ac074b89b0c28a2a92b3ac0d70c2d7a9c7f22d49/docs/codex-experiment.md).
The final detailed router reported zero violations. STA counted zero
setup, hold, slew, capacitance and fanout violations.

| Standard cells (µm²) | Wire (µm) | Slow setup slack (ns) | Fast hold slack (ns) |
|---:|---:|---:|---:|
| 602,818 | 2,993,470 | +0.8335786 | +0.1771352 |

I used the [trial build procedure](https://github.com/Tor1121/mimic/blob/5f22965a1ac0ac27803a589e17b332f5be4ce2dc/flow/reports/gates-with-delays-trial-2026-12-15.md#reproduction)
with tt-support-tools `a329b99ef7e38e8c7953c06e2a02fb94bf67dbdd`,
IHP PDK `e73adb4045731ddec21634146d536380057f6a26` and LibreLane
image ID `262e41929dc9146ea00a05c6131d33195e2e52416b29c0867fd1114bbc926190`.
OpenSTA 3.1.0 read the filled netlist and nominal extracted SPEF.
These SHA-256 values identify my unmodified inputs from `runs/wokwi/final`.

| File | SHA-256 |
|---|---|
| Routed `.nl.v` | `7ab2068a74899718942b8e8e1afea06298339c79c871d1ae9240031b08699bf7` |
| Slow SDF, 1.08 V, 125 °C | `71545b11c5a1d159f49c0b343603fe64f1e983d0d2bf40814a877e1035448f5e` |
| Fast SDF, 1.32 V, −40 °C, SRAM library −55 °C | `79f814f972adb2f8f2750fd001c3c4fbe551a61919aaf19b9f1256c252c7b6b1` |

I used [the trial tools](https://github.com/Tor1121/mimic/tree/5f22965a1ac0ac27803a589e17b332f5be4ce2dc/flow/sdf)
in scratch directories with Icarus 14 `s20260301-174-gc7530dbcc-dirty`,
cocotb `2.1.0.dev0+41564633`, `-gspecify -ginterconnect -sdf-verbose`,
`-Tmax` for slow and `-Tmin` for fast. I used the timed IHP cell,
UDP and SRAM models. The adapter renamed escaped instances consistently
in the netlist and SDF. A separate Verilog observer called
`$sdf_annotate` once per process and read back the specify paths with
`audit.c`. I checked the results against the selected SDF entries
using the path and interconnect checks from `check.py`.

At each corner **92,572 unconditional cell paths** matched readback
within rounding tolerance. All **95,435 interconnects** matched the
verbose creation and delay-write records. In each raw log, cocotb
printed its results in the middle of one buffered Icarus warning.
I rejoined the two fragments for the audit and verified every ignored
timing block by SDF line number. I did this on the original logs without rerunning either corner.

## What I did not check

Icarus ignored 54,320 conditional delay variants and 5,537 timing-check
blocks per corner. It did not enforce setup, hold, recovery, removal or
pulse-width constraints. Measuring GCLK high times does not verify
timing at every downstream clock pin. I did not check the eleven idle
word gates dynamically, independent SRAM bit delays, other tests or
orders, other input phases or corners, nominal-rate low-speed USB or CAN,
metastability, physical pads, package, board, silicon or full sign-off.
