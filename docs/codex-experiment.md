# Mimic design experiments

*This page is about the design of December 17, with half of today's store and
one CRC unit. [STATUS](../STATUS.md) has the figures of the current chip.*

Treat local timing as provisional until the GitHub replay and GDS checks on the same commit pass. See [draft PR #120](https://github.com/Tor1121/mimic/pull/120) for the comparison with the submitted artifact.

**The submission targets 48 MHz (20.833333 ns) with automatic repair.**
I selected 40% requested density for the largest fast-corner hold margin.
OpenROAD started placement at 46%. Slow-corner setup slack is
**+0.8335786 ns** and fast-corner hold slack is **+0.1771352 ns**.

**Weakest margins across the three 48 MHz placements.** Slow setup
reached its minimum of **+0.6223040 ns** at 47% requested density.
Fast hold was lowest at 48%, **+0.0290816 ns**. The pages use these
two minima. Recheck hold after any layout change. A single difference
below 0.5 ns is too small to claim a repeatable improvement.

| Source | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Setup/hold failures | DRC/antenna/open | Slew/cap/fanout |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Local candidate | +0.8335786 | +0.1771352 | 602,818 | 2,993,470 | 0/0 | 0/0/0 | 0/0/0 |

The local build passed 10 Tiny Tapeout precheck cases. LVS errors
and illegal overlaps were zero. Magic reported **115,239 boxes under
7 rules** in the foundry SRAM, **0 outside**. Extraction reported
no overlap entries. I verified the supply map against the PDK’s LEF and
GDS. The SRAM and its checks are unchanged. The detailed router’s
zero DRC count is a separate check.

The log records `PSM-0069` on both supply nets before the existing
SRAM step extends the stripes over the macro. The next power-grid
check finds every shape connected on both VPWR and VGND. The final
power-grid violation count is zero.

Each triple under DRC/antenna/open counts detailed routing errors, antenna
nets and critical disconnected pins. The unused `ena` input is the one
noncritical disconnected pin. The last triple counts pins violating the
slew, capacitance and fanout limits, taking the maximum per check across
corners. The setup and hold counts refer to violating endpoints.

The experiment began at `18d749b` on `hw/window` and incorporated
`main` at `c33b9b55`. The clock target moved from 40 to 48 MHz.
The selected layout uses **5.62% less cell area** and
**2.93% less wire** than the starting chip.
The SRAM and pinout stayed fixed.

At the original 25 ns, before the routing repairs, slow setup slack
grew by **3.900 ns**. Sharing FIFO write enables cut
area. Aligning outgoing fields in the pin rotator and sharing one X/Y
input shortened the critical path. The starting RTL is identical to
`main` at `c33b9b55`. Its measured area, wire length and both slacks
match the full build on `main` at `b1e8192` in the
[verification log](verification-log.md).

The four new hardware capabilities are 32-bit FIFO streams, exact
watchdog timeouts, programmable CRC seeds and a read that leaves the
word in the TX FIFO. New programs include triggered history, mixed CAN
frames, a clock-stretching I²C target, writable memories, variable-clock
cJTAG and two-wire SWD.

**Digital full-speed USB** includes a 12 Mbit/s control endpoint,
optional retry on IN, a separate interrupt IN option and a five-switch
keyboard. Retry and interrupt modes are mutually exclusive. These are
alternative programs for the four machines. There is no claim for pads
or physical USB compliance.

## Three placements at 48 MHz

All three builds started from synthesis. There was one LibreLane
invocation per placement. Only the density setting differed. The columns
show the request, the first density the placer used and the density when
it found the least congestion. The flow sets input and output delays to
one fifth of the period, 4.1667 ns here. Clock uncertainty stays at 0.25 ns.
Setup is slow at 1.08 V and 125 °C. Hold is fast at 1.32 V and −40 °C.

| Requested | Initial | At minimum congestion | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | DRC/antenna/open | Slew/cap/fanout |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% | 46% | 61.81% | +0.8336 | +0.1771 | 602,818 | 2,993,470 | 0/0/0 | 0/0/0 |
| 47% | 47% | 61.82% | +0.6223 | +0.0363 | 603,275 | 3,016,117 | 0/0/0 | 0/0/0 |
| 48% | 48% | 59.57% | +0.6381 | +0.0291 | 600,770 | 3,020,752 | 0/0/0 | 0/0/0 |

For the selected row, the request was 40%, placement started at 46%
and congestion was lowest at 61.81%. Those are placer settings.
The final cells occupy 49.90% of the core (49.20% of the die).
[Build measurements](timing-margins.md) cover the selected design.
The other two rows record local trials.

### What the repair changes

The temporary route of each build gave these results before the step selected any changes.

| Source | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Setup/hold failures | DRC/antenna/open | Slew/cap/fanout |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 40% before repair | -0.0125606 | +0.1768727 | 602,588 | 3,002,240 | 3/0 | 9/0/0 | 21/1/2 |
| 47% before repair | +0.3976233 | +0.0369067 | 603,199 | 3,020,677 | 0/0 | 0/0/0 | 13/1/0 |
| 48% before repair | -1.7373552 | -0.1870881 | 600,171 | 3,025,898 | 23/39 | 0/0/0 | 15/0/0 |

- At 40% the build selected 13 buffers, 11 larger gates.
- At 47% the build selected 5 buffers, 2 larger gates.
- At 48% the build selected 6 buffers, 27 larger gates, 24 delay cells.

### Choosing the routing limit at 40%

The default limit of 64 let the provisional route spend 1 h 43 min in
iteration 61, reducing nine shorts to eight. Those wires still needed
repair. I limited the build to iteration 60. Its first route reproduced
the same violation counts through iteration 60. Its final route cleared
all markers by iteration 5. No DRC rule was relaxed. The 64 rows
are the earlier separate experiments. The 60 rows come from the build
itself. The other two densities finished earlier and reproduced the
separate experiments exactly, including both final netlist hashes.

| Source | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Setup/hold failures | DRC/antenna/open | Slew/cap/fanout |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 64, before repair | -0.0125588 | +0.1915126 | 602,588 | 3,002,238 | 3/0 | 8/0/0 | 21/1/2 |
| 64, after repair | +0.9068053 | +0.1918401 | 602,820 | 2,993,483 | 0/0 | 0/0/0 | 0/0/0 |
| 60, before repair | -0.0125606 | +0.1768727 | 602,588 | 3,002,240 | 3/0 | 9/0/0 | 21/1/2 |
| 60, after repair | +0.8335786 | +0.1771352 | 602,818 | 2,993,470 | 0/0 | 0/0/0 | 0/0/0 |

### Which change fixed each failure

Each row compares two runs on the same original placement at 48 MHz.
The runs on the two sides of an arrow differ by one option. The
two counts under failing paths are setup and hold endpoints.
DRC counts come from detailed routing. The 25 ns control in the
main table shows what each option costs when timing already passes.

| Commit | Change | Initial | Cells (µm²) | Setup (ns) | Hold (ns) | Wire (µm) | Failing paths | DRC |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `02000b572` | Buffer long nets | 48% | 600,171 → 600,258 | -1.7374 → -1.7367 | -0.1871 → -0.1839 | 3,025,898 → 3,020,858 | 23/39 → 23/38 | 0 → 0 |
| `7b5af9cf8` | Size slow gates | 48% | 600,258 → 600,305 | -1.7367 → -0.4362 | -0.1839 → -0.1842 | 3,020,858 → 3,020,892 | 23/38 → 5/38 | 0 → 0 |
| `89e425986` | Delay short paths | 48% | 600,305 → 600,697 | -0.4362 → -0.4334 | -0.1842 → +0.0296 | 3,020,892 → 3,020,974 | 5/38 → 5/0 | 0 → 0 |
| `ff389c556` | Update the critical path after sizing | 48% | 600,697 → 600,770 | -0.4334 → +0.6381 | +0.0296 → +0.0291 | 3,020,974 → 3,020,752 | 5/0 → 0/0 | 0 → 0 |

At 48% placement, buffering and the first sizing pass cleared 15
slew violations and cut failing setup endpoints from 23 to five. The remaining setup paths
start at machine 1’s program counter or the CRC selector. The short
paths land at X and Y in machine 0.

I placed a delay cell on each of 24 branches to 43 register inputs
with less than 20 ps of hold margin, including all 38 failing inputs.
These 43 inputs then had at least +0.0584 ns hold and +3.3547 ns setup.
A different input set the hold limit of +0.0296 ns. The setup
change on the longest path was within the noise.

The next pass found the new worst path after each change of drive
strength. A change also had to help the path through that gate or
the worst path overall. The pass left the original wires in place
for its estimates. I then legalized, routed and extracted again
before comparing results.

### Clock enables and I/O margin

I checked all 40 clock gate enables and pulse widths at all three corners.
Holding both I/O delays at the original 5 ns instead gives a minimum of
+0.0877 ns setup and +0.0291 ns hold across the three layouts.
All columns below are slack in ns.

| Initial | Enable setup (ns) | Enable hold (ns) | Pulse (ns) | Setup with 5 ns I/O | Hold with 5 ns I/O |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 46% | +4.3544 | +0.3780 | +9.9109 | +0.8336 | +0.1771 |
| 47% | +4.1041 | +0.1457 | +9.9218 | +0.6223 | +0.0363 |
| 48% | +3.1156 | +0.0995 | +9.8928 | +0.0877 | +0.0291 |

### Routed pin tests

All four repaired netlists, including the 25 ns control, passed all 58
pin tests with the PDK’s functional gate models. With the same seed the
simulated duration of every test matched the RTL run, 83.394 ms per suite.
The five digital full-speed USB pin cases also ran separately on the four
unrepaired exploratory netlists, 9.175 ms per suite. Those cover control
transfers, retries, interrupt reports, address changes and a false token
inside a bad packet. Their clock period is 20,834 ps.

These are functional tests. An exploratory attempt to annotate SDF
aborted in Icarus. A smaller attempt reported unsupported timing checks
and unresolved cell paths. I counted neither as timing evidence. Timing
comes from extracted STA. The USB results cover digital logic only.
Pad electrical behavior, hardware interoperability and USB certification
remain untested.

### Sensitivity to clock period

Here only the period changes on already routed wires. These rows retain
the 48 MHz I/O delays of 4.1667 ns. The last column includes setup, hold,
clock gates and pulse widths for all three placements. Only 48 MHz has
three independent layouts built for that period. Faster rows are estimates.

| Frequency | Setup at 46% | Setup at 47% | Setup at 48% | Worst hold | All meet timing |
| ---: |  ---: | ---: | ---: | ---: | --- |
| 40 MHz | +5.0002 | +4.7890 | +4.8047 | +0.0291 | yes |
| 42 MHz | +3.8098 | +3.5985 | +3.6143 | +0.0291 | yes |
| 44 MHz | +2.7275 | +2.5162 | +2.5320 | +0.0291 | yes |
| 45 MHz | +2.2225 | +2.0112 | +2.0270 | +0.0291 | yes |
| 46 MHz | +1.7394 | +1.5281 | +1.5439 | +0.0291 | yes |
| 47 MHz | +1.2768 | +1.0656 | +1.0813 | +0.0291 | yes |
| 48 MHz | +0.8336 | +0.6223 | +0.6381 | +0.0291 | yes |
| 48.5 MHz | +0.6188 | +0.4075 | +0.4233 | +0.0291 | yes |
| 49 MHz | +0.4084 | +0.1971 | +0.2129 | +0.0291 | yes |
| 50 MHz | +0.0003 | -0.2110 | -0.1953 | +0.0291 | no |

## Controls at the original 40 MHz

| 40 MHz layout | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Slew/cap/fanout |
| --- | ---: | ---: | ---: | ---: | ---: |
| Start on `hw/window` | +0.5058 | +0.0898 | 638,712 | 3,083,934 | 3/4/0 |
| First checkpoint | +0.8362 | +0.1557 | 603,538 | 2,991,666 | 5/1/0 |
| Second checkpoint, without repair | +4.4060 | +0.1971 | 602,535 | 2,996,350 | 8/2/6 |
| Split overloaded nets | +4.4056 | +0.1965 | 602,695 | 2,990,614 | 0/0/0 |
| Separate prototype with all options | +5.7013 | +0.1966 | 602,738 | 2,990,409 | 0/0/0 |
| Integrated control, same placement | +5.7013 | +0.1966 | 602,738 | 2,990,409 | 0/0/0 |

The published archives for [GDS #512](https://github.com/Tor1121/mimic/actions/runs/49486185800) on `432f071fe` and
[GDS #516](https://github.com/Tor1121/mimic/actions/runs/49671923461) on `89e425986` match the corresponding unrepaired local builds.
The 25 ns integration test reused the second checkpoint’s state immediately
before detailed routing. It reproduced the separate repair’s final netlist
and extracted metrics. All three 48 MHz builds used fresh placements.

## What happened on the six fanout nets

The 25 ns route after sharing the X/Y inputs gave the same results before
and after integrating main. I compared the routed Verilog byte for byte.
Both copies have SHA-256 prefix `8dc1244e0429`. Their electrical reports
match pin for pin.

The SDC allows ten loads. All three standard-cell libraries specify a
default fanout limit of eight and a load of one per input. OpenSTA checks
the tighter limit. The six signals below have 29 functional receivers
and 26 antenna diodes in total. No signal has more than eight functional
receivers. Counting the diodes, five have nine loads and one has ten.
These are real loads. I kept them in the check.

The eight slow transitions are **eight pins on three other nets**.
Each count includes the driver and all receivers. These are long wires
driven by small gates, with no diodes. The worst transition took
3.550 ns against the 2.5074 ns limit. Two further nets, both over
1.76 mm long, exceeded 0.3 pF. Altogether 11 distinct nets needed work.

Slew / capacitance / fanout counts by corner are slow 8/2/6, typ 0/2/6, fast 0/2/6.

| Check | Net | Driver | Wire | Non-diode loads + antenna diodes | Worst / limit | Pins over limit (slow / typ / fast) |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| fanout | `_17481_` | `mux2_1` | 1.07838mm | 3 + 6 | 9 / 8 | 1/1/1 |
| fanout | `net14844` | `buf_8` | 1.1368mm | 6 + 4 | 10 / 8 | 1/1/1 |
| fanout | `net15022` | `buf_8` | 1.152115mm | 5 + 4 | 9 / 8 | 1/1/1 |
| fanout | `net15038` | `buf_8` | 1.366335mm | 8 + 1 | 9 / 8 | 1/1/1 |
| fanout | `net15758` | `buf_8` | 1.54082mm | 3 + 6 | 9 / 8 | 1/1/1 |
| fanout | `u_core.g_sm[2].u_fifo.b_wdata[0]` | `a21oi_1` | 165.555µm | 4 + 5 | 9 / 8 | 1/1/1 |
| slew | `_08491_` | `nand3_1` | 1.47098mm | 1 + 0 | 3.55 / 2.5074 ns | 2/0/0 |
| slew | `_15725_` | `a22oi_1` | 1.21754mm | 1 + 0 | 2.79662 / 2.5074 ns | 2/0/0 |
| slew | `_23490_` | `nand2_1` | 1.57624mm | 3 + 0 | 2.64541 / 2.5074 ns | 4/0/0 |
| cap | `net11075` | `buf_1` | 1.774125mm | 2 + 0 | 0.309104 / 0.3 pF | 1/1/1 |
| cap | `net11077` | `buf_1` | 1.768385mm | 3 + 0 | 0.333276 / 0.3 pF | 1/1/1 |

At the 25 ns target, the integrated step fixed these violations.
It splits each chosen branch, keeps the diode loads, sizes selected
gates and checks short register paths before routing and extracting again.

Two attempts to compare a second USB token in hardware both missed
timing. The retained interrupt endpoint uses instruction slots and
store lookups. With only the clock changed to 48 MHz on the original
40 MHz wires, slow setup missed by 3.661 ns. The redesigned 40 MHz
wires before repair met that check by 0.239 ns and the repaired wires
by 1.535 ns. These timing checks motivated the independent layouts.

## Measurements by commit

Read each arrow as the previous retained design followed by one
change. The measurements are from the installed LibreLane flow through
`OpenROAD.STAPostPNR`. Setup and hold are worst slack in ns at 1.08 V,
125 °C (slow) and 1.32 V, −40 °C (fast). I treat a difference below 0.5 ns
as a tie unless it repeats. Area counts standard cells in µm², excluding
the SRAM and fill. Wire is detailed route length in µm. The starting
cells occupied 52.87% of the core.

The table uses **25 ns until the last row**, where the after column is
the selected 20.833333 ns build. The early incremental repair trials
show one addition to the selection policy at a time. The later rows
use the same selection policy inside the build. Software and test-only
changes reuse the measured layout after checking source hashes. Rejected
trials are documented by a commit and leave the design unchanged. The
check names are the ones at the introducing commit. I reran the dedicated
check on each retained commit. The last documentation commit gathers
the results. The 48 MHz comparisons show the effects of the individual
repairs on the most timing-sensitive placement.

The slew and capacitance column uses the largest count of violating pins at any corner.

| Commit | Idea and purpose | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Slew/cap | Cost and limits | Check |
| --- | --- | ---: | ---: | ---: | ---: | --- | --- | --- |
| `fcb91598a` | Resolve the MicroPython executable before isolating the replay process. The installed interpreter lives outside the test's restricted PATH. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Test only. Keeps the traffic and assertions intact. No board attached. | `test_board.py` |
| `6586f25f3` | Move CRC start masks off the bank-select path. Form each bank's prefix OR in five steps before selecting a result. | +0.5058 → -0.1157 | +0.0898 → +0.1980 | 638,712 → 636,718 | 3,083,934 → 3,092,578 | 3/4 → 17/5 | Rejected. The new slowest path from input 5 to pad 7 output enable missed the clock by 0.116 ns. Setup lost 0.622 ns despite saving 1,994 µm². Two sets of prefix logic. No extra cycle or state. No power measurement. | Routed trial |
| `77251d7c0` | Keep history before a logic analyser trigger. `StoreAnalyser.arm(levels, after=…)` records 1,024 × 16 bits at 8 MS/s at 40 MHz. The old queue kept at most 38 words, all after the trigger. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, 16 instructions, PIN_MATCH and the whole store. A stall reports a gap. Pulses between samples can be missed. No analogue timing test. | `test_store_analyser.py` |
| `a67f20d6a` | Receive and arbitrate 11- and 29-bit CAN on the same wire with `CanNode(..., mixed=True)`. The first packing took five receive words. Sending a count and a PUSH or NOP across the link made every frame fit four. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | All four machines and IRQ 3. Drain between long frames. Checked 1 Mbit/s including arbitration, stuffing and bad CRCs. No error frames, nonzero-length remote requests or real transceiver. | `test_can_mixed.py` |
| `aaeef60fb` | Stop acknowledging dropped I²C writes. `I2CTarget(..., stretch=True)` holds SCL when the fifth byte arrives or a read needs data. Waiting until the FIFO operation missed a short address ACK, so hold on an address match too. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Same three machines. The controller must wait and the host must service the queue. Tested 11-byte writes and delayed reads. No timeout recovery for a host that never returns. | `test_i2c_target.py` |
| `c733b3baa` | Let a 1-Wire master discover the device. `OneWireDevice(..., search=True)` handles SEARCH ROM and READ ROM. An extra tick before the first read missed a 1 µs pulse, so check for low immediately after the rise. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Three machines and flags 4–6. Found three codes on one modelled wire including a shared 32-bit prefix. No analogue rise times, overdrive mode or device-specific commands. | `test_onewire_search.py` |
| `119eaccb1` | Run a JTAG target with IDCODE and BYPASS. A store lookup selects the next TAP state and one of five actions. Two simulated chips exchanged scans at 1 MHz and the independent walk covered all 32 transitions. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, its 32 instructions, both FIFOs and 256 store words. Keep the host idle during scans. No boundary scan, debug operations or physical chain. | `test_jtag_target.py` |
| `d2a09032f` | Give an I²C target 256 writable bytes via `I2CMemory`. A lookup or addressed write handles each byte at 400 kHz without the host. The first version returned the right bytes bit-reversed, fixed by shifting the low byte up before sending. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | All four machines, flags 2–7 and 256 store words. Checked a 35-byte write across the wrap, repeated START and NACK. Volatile contents. No EEPROM programming times or physical bus. | `test_i2c_memory.py` |
| `8bcc3e415` | Answer the held-out Z80 processor with a writable 32-byte RAM. Start the lookup at /MREQ and discard the reply on a write or refresh. Read data took nine clocks, down from eleven for the ROM. This allowed fetches at 5 MHz instead of 4 MHz. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, 30 instructions and 32 store words. The first poll was two ticks early and driving after the data was ready missed a fetch. Tuned to the held-out bus. The previous byte is driven briefly. No full address bus or electrical timing test. | `test_z80_ram.py` |
| `2994cef85` | Take one-bit OUT directly from the appropriate end of OSR for the coder and CRC. This bypasses a path through the shifter shared with IN. | +0.5058 → -0.9618 | +0.0898 → +0.2700 | 638,712 → 646,409 | 3,083,934 → 3,130,193 | 3/4 → 13/1 | Rejected. The path from CRC bank select through machine 0 to pad 10 still set the limit. Two endpoints missed setup, the worst by 0.962 ns. Area grew 1.2% and one net exceeded the fanout limit. Adds an endpoint selector per machine. No extra cycle or register. No switching-power estimate. | Routed trial |
| `9ac1413e4` | Share each FIFO word's write enable across 32 flops using a library clock gate. This removes the feedback muxes without changing FIFO contents, even on flush. | +0.5058 → +0.3864 | +0.0898 → +0.0282 | 638,712 → 594,588 | 3,083,934 → 3,156,760 | 3/4 → 26/1 | Cell area fell 6.91%. Wiring grew 2.36% and one net exceeded the fanout limit. The 32 gate enables had at least +6.979 ns setup and +0.169 ns hold over all three corners. No power or silicon clock measurements. | `fifo_gate.v` |
| `a8ac2ff58` | Accept arbitrary CRC start words per bank via `crc_config(..., init=…)`. FlexRay at 10 Mbit/s takes 27 instructions instead of 31 and drops three FIFO words per frame. | +0.3864 → +1.2787 | +0.0282 → +0.0444 | 594,588 → 592,454 | 3,156,760 → 3,057,622 | 26/1 → 13/1 | 66 configuration bits. Two fanout violations. The 0.89 ns setup gain is from a single route. One CRC engine remains shared. Static and dynamic frames through 254 bytes, no simultaneous channels. | `test_flexray_crc.py` |
| `a50c7a574` | Reject pad choices that would leave an open-drain bus stuck. The new I²C, 1-Wire and CAN modes now check they can release their drive pads before changing any machine. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | The checks apply to the opt-in modes only. Invalid assignments raise ValueError before any bus access. No electrical contention test. | `test_open_drain.py` |
| `05cacaa7d` | Make the held-out SDA 2506-5 memory writable with no host service. One machine keeps the command across a page swap. It programs each bit as old AND incoming, including when a write follows an erase without a new command. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Two full pages, PIN_MATCH and 128 more store words for the image. The 100-clock swap fits before PHI can rise. Volatile. Also repeated erase and write at 10 ms each, with 1,629,278 clocks across both chips. No partial reads, total erase or physical test. | `test_sda2506.py` |
| `aedee4f95` | Give IN and OUT independent rotators. This removes a timing path from the CRC status pins through an input operation and on to an output operation. Those operations never execute together. | +1.2787 → +3.8006 | +0.0444 → +0.1573 | 592,454 → 608,136 | 3,057,622 → 3,195,244 | 13/1 → 19/6 | Rejected. Timing reached extraction, then the flow failed with 31 shorts and three spacing errors. Fifteen reports named the SRAM instance. The apparent 2.52 ns gain is unusable. Cells grew 2.65% and wire 4.50%. One extra rotator per machine with a shared shift amount. No state, instruction or timing exception added. No switching-power measurement. | Routed trial |
| `4abbf64cb` | Generate a DCF77 time signal without refilling the store after 102 minutes. One machine walks six calendar indices, using the CRC unit for parity. The other times the marks. Checked table transitions over all 36,525 dates and leap-day, February and year changes on the wire. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Eight pages plus indices and tables in words 0–703. Two machines, IRQs 4–7 and exclusive store access. Fixed standard time, years 2000–2099, no leap seconds or drift correction. 105 minutes at a scaled 640 Hz and a 4,000,000-clock first mark at 40 MHz passed replay. See `verif/dcf77_duration.py`. | `test_dcf77_clock.py` |
| `b273155c1` | Read and write 1,024 bytes with `PdiRam` at 4 MHz on a 40 MHz chip. The held-out target read at 3.33 MHz. Moving the opcode check to the receiving machine freed a tick before driving the start bit. Rejected bad parity in every byte position. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Two full programs, CRC, IRQs 4–5 and the store. LDS and STS only with two address bytes, one data byte and ten address bits implemented. Checks parity, assumes valid stops. No BREAK, stopped-clock recovery or physical timing margin test. | `test_pdi_ram.py` |
| `a4f46c9ff` | Stream 32-bit FIFO entries from pairs of 16-bit store words via `store_write` and `stream_tx` with `wide=True`. A 17-bit Z80 cycle now fits. 512 cycles ran without host service at 20 MHz. Widening the PDI reply count to 20 bits also allowed one 512-byte answer at 10 MHz, up from 15 bytes. | +1.2787 → +1.4800 | +0.0444 → +0.0618 | 592,454 → 597,270 | 3,057,622 → 3,055,533 | 13/1 → 18/1 | 17 flops and two memory reads per entry. At most 512 entries. Cell area grew 0.81%. One fanout violation. Both slack changes are within the noise. No extra pads or full Z80 bus. The original 16-bit mode keeps its RUN timing. | `test_wide_tx.py` |
| `ea1a573db` | Decode the program counter once per machine. Each of the 16 instruction bits selects the same word by masking a column and ORing the result. This replaces four banks of 32-to-1 multiplexers. | +1.4800 → +0.4207 | +0.0618 → +0.0092 | 597,270 → 591,462 | 3,055,533 → 3,170,459 | 18/1 → 10/0 | Rejected. The clean route saved 5,808 µm² (0.97%) and cleared the capacitance and fanout violations. It also added 114,926 µm of wire (3.76%) and lost 1.059 ns of setup margin. The worst path started at input 5. Fast hold met the constraint by 9 ps. The instruction latches and their writes stay unchanged. The selected row now drives 16 gates. No new state, timing exception or change to the SRAM. No power estimate. | Routed trial |
| `7b7f9e4ef` | Set a stall timeout of 1 to 16,777,216 ticks with `set_watchdog_ticks(vector, ticks)`. The AM230x responder rejected 999 µs and accepted 1,000 µs at 40 MHz. | +1.4800 → +0.1961 | +0.0618 → +0.1676 | 597,270 → 603,101 | 3,055,533 → 3,024,781 | 18/1 → 17/3 | 100 configuration bits. Counts stalled machine ticks. The first 24-bit comparison hit a disconnected route guide (DRT-0218) before extraction. Two parallel 12-bit comparisons routed cleanly. Added 5,831 µm² and lost 1.284 ns of setup. The worst path still runs from CRC bank select to a pad. One fanout violation. At the full 24-bit limit one machine timed out and the other saw its input on the last tick and continued. See `verif/watchdog_duration.py`. No sensor or analogue pulse test. | `test_watchdog_ticks.py` |
| `432f071fe` | Repeat a comparison without consuming the source word. With `set_tx_peek()`, `pull peek` copies the TX head into OSR. The AUD responder used two machines instead of three over 109 addresses at 20 MHz. | +0.1961 → +0.8362 | +0.1676 → +0.1557 | 603,101 → 603,538 | 3,024,781 → 2,991,666 | 17/3 → 5/1 | One enable bit per machine. Added 437 µm². The 0.640 ns setup gain is from one route. Holds a FIFO entry until a consuming pull. Normal autopull still applies. No physical debug interface tested. | `test_pull_peek.py` |
| `887d0ae34` | First try at a second complete match on JMP X!=Y, so a second USB endpoint can have its own IN token. | +0.8362 → -1.0714 | +0.1557 → +0.0240 | 603,538 → 612,717 | 2,991,666 → 3,102,635 | 5/1 → 11/2 | Rejected. The route was clean but setup fell 1.908 ns and missed the clock by 1.071 ns. The extra 60 configuration bits and compare logic cost 9,179 µm² and 110,969 µm of wire. The failing path ran from CRC bank select to output enable on pad 5. No power or physical USB check. | Routed trial |
| `b6feb689f` | Place an outgoing OSR field with the pin rotator. Mask the departing bits and add the shift count to the pin base on left shifts. Rotating by 8 and 16 first lets synthesis trim the later stages to the 16 pads. A one-bit coder takes the departing bit directly. This keeps the IN shifter off the pin write path without a fourth rotator. | +0.8362 → +2.5189 | +0.1557 → +0.1616 | 603,538 → 605,449 | 2,991,666 → 3,096,023 | 5/1 → 21/6 | An extra mask and base selection per machine. The shift and pin counts remain independent. Setup improved 1.683 ns. The path from CRC bank select to pad 5 is still the longest. Added 1,911 µm² and 104,357 µm of wire. One fanout violation. No new state, timing exception or power measurement. | `test_out_field.py` |
| `933c39ff1` | Try the second USB endpoint after shortening the OUT path. This keeps all 32 bits of both token comparisons, including the check bits. | +2.5189 → -0.9367 | +0.1616 → +0.0494 | 605,449 → 613,095 | 3,096,023 → 3,283,707 | 21/6 → 2/5 | Rejected. Antenna repairs finished cleanly, but wiring grew 6.06% and the design missed the clock by 0.937 ns. Slow setup fell by 3.456 ns. The two failing paths started at CRC bank selection and ended at pads 1 and 12. Two nets exceeded the fanout limit. No physical USB test. | Routed trial |
| `089dcf8d9` | Share one data input between X and Y. A decrement and a write are mutually exclusive. Gate the addressed scratch register once for the whole word. | +2.5189 → +4.4060 | +0.1616 → +0.1971 | 605,449 → 602,535 | 3,096,023 → 2,996,350 | 21/6 → 8/2 | Eight additional clock gates. Saved 2,914 µm² and 99,673 µm of wire. Slow setup improved by 1.887 ns. With the extracted wiring it had +0.239 ns at 48 MHz, +0.025 ns at 48.5 and −0.186 ns at 49. Little margin and six fanout violations. No change to registers or cycles. No measured power. | `fifo.sby` |
| `e3e517bb1` | Compute both virtual CRC pins per bank before selection. Compare each residue directly to the start pattern on the first enabled clock, bypassing the full polynomial prefix. | +4.4060 → +2.1980 | +0.1971 → -0.0160 | 602,535 → 609,947 | 2,996,350 → 3,295,840 | 8/2 → 18/11 | Rejected. The worst path moved from CRC bank selection to input 1, yet setup lost 2.208 ns. Four register paths missed fast hold, the worst by 16 ps. Added 7,412 µm² and 299,490 µm of wire. Routing and antennas were clean. Parallel checks of residue and initial bit. Adds combinational logic, no state or ticks. No power measurement. | Routed trial |
| `9e87abae9` | Bring the experiment onto the current main build (`c33b9b55`). Keep the foundry outline during routing. Only the three upstream checks use their temporary view. Preserve both sets of programs and test them together. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Integration only. No RTL, memory or constraint change. The updated build replaces the starting configuration in the following rows. No new GDS or silicon check. | `test_build_of_record.py` |
| `3411bc172` | Run a 12 Mbit/s endpoint zero with four 48 MHz clocks per bit. Use `UsbDevice(..., dp=5, clk_hz=48_000_000, full_speed=True)`. D+ is pad 5 and D− pad 4 in this example. PIN_MATCH gives the sampled level a clock later so an early edge can shorten a bit. Enumeration, stuffing, the CRC, reset, NAKs and an eight-byte SPI-serviced reply were exercised. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Four machines, both wires, PIN_MATCH, the line coder, exact watchdog and CRC. Use an external pull-up on D+ and suitable line hardware. Digital simulation only. Eight-byte control packets, no retry on a missing ACK and no USB compliance claim. | `test_usb_full_speed.py` |
| `3ea799c7a` | Check output ownership before enabling independent programs with `mimic.pins.check_outputs` (idea seen in another entry). UART, SPI, Wiegand and PS/2 produced the same edges and enables together as alone. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Optional host check. Four machine proofs, including a negative control that overlooks the second Manchester pad. Counts configured write windows even if unused and reserves the coder pair. Pass all machines and the host IRQ and quad read settings. No hardware lock, live remapping check or electrical test. | `test_pin_plan.py` |
| `765410d32` | Answer a two-wire cJTAG probe with a real two-bit instruction register, IDCODE and BYPASS. The held-out target needed preloaded answers and one clock rate. A second machine recognises the seven-change selection and checks the activation word. WAIT and direction side-set follow the TDO slot even when the clock pauses. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Two machines, IRQ 0 and 1, the lookup port and 258 store words. Keep the host idle. Allow at least ten chip clocks per half-period and use an external keeper. The first version loaded IDCODE too late. Moving both reads after release and driving directly from Y gave at least four stable samples before the rise. No multidrop, automatic reconnect or debug port. The pinned decoder still misses the selection. | `test_cjtag_edges.py` |
| `40978c5af` | Retry a full-speed IN packet when the ACK is missing. `UsbDevice(..., full_speed=True, retry=True)` uses a 44-clock timeout and one extra sample to distinguish a complete handshake. Tested missing, late, truncated and damaged replies, a lost SET_ADDRESS handshake and an interrupted descriptor transfer. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Uses IRQs 2 and 5 and the handshake machine’s watchdog and TX queue. Poll `sent()` or `Control.poll()` even for the final packet. Earlier polls on the cable may get NAK or, during an address change, no reply. Eight-byte control packets, no retry for OUT. | `test_usb_retry.py` |
| `4a78e4d1c` | Add a second USB IN endpoint without another hardware comparison. Set `full_speed=True, interrupt_in=1`, then call `device.interrupt.queue(data)` with eight bytes. The handshake machine recognises a complete IN token and issues seven lookups while the control queue stays independent. A second WAIT realigns after a short gap. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Reserves IRQ5, the store port and words 0–63 and 1017–1023. Fixed-size reports. The host builds the CRC and queues the next report. This alternative to retry mode ignores ACKs on both endpoints. No USB compliance or physical keyboard test. | `test_usb_reports.py` |
| `90f3495a4` | Connect a five-switch keyboard to full-speed USB. `Keyboard(device, vid, pid).poll(switches, now_ms)` serves HID descriptors, GET_REPORT, GET_IDLE and SET_IDLE. IN 1 carries the switches in an eight-byte report and stays available during control requests. Selecting a configuration restarts at DATA0. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Uses the independent interrupt endpoint above and needs a polled host. A report parser decoded all 32 chords. A short press between reports can be lost. No boot protocol, LEDs, lost-ACK retries, hardware keyboard or host test. | `test_usb_keyboard.py` |
| `76321eda2` | Answer a Serial Wire Debug probe after 50 reset clocks. `SwdTarget` serves an ID and two writable 32-bit words. A table selects the responding machine from the header. CRC-1 checks data parity before committing a write. Tested with an unchanged probe program on a second simulated chip. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | All four machines, CRC, IRQs 0–6, the lookup port and 128 store words. Allow 16 chip clocks per half-period and use a pull-up. Unsupported requests and bad headers require a line reset. No access port, JTAG switching, partial transfers, processor or physical probe. | `test_swd_target.py` |
| `c486f49ba` | Answer IN on endpoint zero throughout SET_ADDRESS. Stopping the handshake machine to reload the interrupt token missed host polls. Borrow the seven inactive report instructions to fetch the new address and CRC from the store, then restore them after the token changes. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | One temporary branch in live instruction memory. Requires a status IN before publishing reports. Tested with three SPI rates and through chip pins. No address changes during an active report. | `test_usb_address.py` |
| `7df0675db` | Let USB handshakes use the store between report writes and FIFO reads. Without gaps, the model’s host could occupy every memory cycle and delay NAK beyond 7.5 bit times. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Two idle clocks per report word and per received FIFO word in interrupt mode. Swept 71 start positions for NAK and STALL each and 18 polling intervals for ACK. The first check assumed the optional endpoint was present. The unplugged-line test uses a receiver alone, so the driver now defaults to no endpoint. No guarantee with another store user. | `test_usb_arbitration.py` |
| `ba8516fee` | Discard full-speed sync bits before sampling each packet. During a long wait over SPI the old receiver filled its FIFO from ignored packets. Clearing it after the first sample still let a truncated packet push an extra word. Clear before that sample, in the same slot. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Reuses one instruction. Tested 100 consecutive polls answered with NAK, truncated packets and a keyboard with 50 µs per register access and 1 ms between driver polls. With two 10 ms resets and 116 start-of-frame packets, the 953 replies in `verif/usb_frames.py` took 2.50 to 6.75 bit times. An invalid packet can still leave complete payload words. Digital simulation only. | `test_usb_sync.py` |
| `06e6d013f` | Check old programs against the starting core by induction on a single transition. Tie new state to zero and prove it stays there. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Verification only. Assumes writes under the old register contract. The SRAM pins are compared at its boundary. The check uses FF storage. | `legacy.py` |
| `4c7ea5bed` | Group OpenSTA slew, load and fanout violations by routed net. Count attached antenna diodes and cross-check pin totals against the flow. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Analysis only. Six fanout violations on the X/Y route include diode loads. No waiver or repair. | `test_electrical.py` |
| `1e50e2041` | Replay timing with a new period while retaining the extracted wiring and the resolved input and output delays. Check setup, hold, pulse width and clock gates at three corners. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Analysis only. Requires the same libraries, reproduces the original slacks first and does not change placement. | `test_reclock.py` |
| `02000b572` | Split overloaded nets after detailed routing. `verif/layout/repair.py` places a buffer on each selected branch, holds the placed cells fixed and routes the affected connections before repeating extraction and timing. Include diode loads and require a real receiver on the new branch. | +4.4060 → +4.4056 | +0.1971 → +0.1965 | 602,535 → 602,695 | 2,996,350 → 2,990,614 | 8/2 → 0/0 | Optional second pass. The normal build is unchanged. Extra buffer cells and a second extraction. No relaxation of library limits or timing constraints. An unsuitable split can still cause congestion or a new violation. No power or final GDS checks. | `test_repair.py` |
| `7b5af9cf8` | Give slow paths more setup margin. With `--strengthen`, try doubling a gate’s drive in OpenSTA on the old extracted wires. Select up to 16 changes that reduce the worst delay. Apply the same electrical repair as before, place the selected cells and reroute every signal at each one. | +4.4056 → +5.7013 | +0.1965 → +0.1966 | 602,695 → 602,738 | 2,990,614 → 2,990,409 | 0/0 → 0/0 | Optional sizing on top of the repair. Some gates occupy more sites and move. The old wire loads only guide selection. The table uses new extraction after routing. No clock, register, SRAM or constraint change. No power measurement. | `test_strength.py` |
| `89e425986` | Protect short data paths with `--hold`. When the initial route fails hold, group register inputs with less than 20 ps of margin by net. Insert one delay cell for each group, leaving the other loads on the driver. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | Consumes setup on those paths and needs free sites beside the loads. Does not handle clock, reset or macro endpoints. No change on a route that already passes hold at all corners, including the 25 ns comparison. See the 48 MHz measurements below. | `test_minimum.py` |
| `ff389c556` | Keep sizing when several paths compete to set the clock speed. Recompute the critical paths in OpenSTA as each cell changes. Check both the margin through a gate and the worst setup margin. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | More sizing trials and placement changes where setup still fails. Estimates use the old wires. Only the new post-route measurements count. No retiming, added state or relaxed constraints. See the 48 MHz measurements below. | `test_follow.py` |
| `a404bdf98` | Wait for a good CRC before treating a FIFO word as a full-speed USB token. A SETUP payload can contain an exact OUT token. Machine 0 clears IRQ3 at the next matching token and machine 1 raises it after the last push. Recheck FIFO empty after reading the flag, in case a word arrived during the SPI read. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | Uses IRQ3 and up to two more register reads per poll with pending words. Only the newest full-speed request is delivered if a new transaction overtakes one the host has yet to read. Tested a damaged payload, recovery and a race on the flag read. Low speed keeps its original framing. | `test_usb_completion.py` |
| `6f5d81a60` | Keep a token-shaped payload from being reported as a low-speed USB request. Clear IRQ3 on the token and set it only after the data CRC passes and the token has been pushed. The first attempt lost a SETUP when its empty OUT status was already waiting. Mark checked SETUPs separately with IRQ5 so both can be read in order. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | Five more slots in the loaded low-speed data receiver, IRQ3 and IRQ5, and extra reads while polling. A SETUP and its empty status fill all four FIFO slots. The example files are unchanged. Tested both clock extremes, a bad CRC and a false SETUP between two OUTs. No physical USB tests. | `test_usb_low_completion.py` |
| `775b04f20` | Keep both full-speed USB packet scenarios active when sigrok-cli is absent. Mark just the two external decoder tests with the suite’s skip reason. Test the two-bit end of every packet independently. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | The previous CI replay lacked sigrok-cli and failed after the traffic matched. With no decoder, two skips and two passes over 52,787 clocks. With the decoder installed, all four pass over 105,574 clocks. No hardware change. | `test_usb_full_speed.py` |
| `6aa21b73c` | Time the SPI target’s release of MISO directly in RTL with both storage modes. Sample pad 3 on every clock after chip select rises. The new check needs neither a reference model nor replay. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | Both modes released the pin 24 clocks after chip select. A copy with the watchdog increment doubled released it after 16. Both checks rejected it. Covers the default watchdog and one mode 0 transfer. No program or hardware change. | `test_watchdog_pin.py` |
| `dee0084c6` | Run the routing repair inside the Tiny Tapeout build. Classic inserts Project.RepairRouting before detailed routing. A temporary route of this build supplies extracted delays, pin violations and wire lengths. Compute the buffers, gate sizes and short-path delays there. Keep the normal final router, extraction and checkers. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | Costs one provisional route and extraction. Uses the installed sg13cmos5l flow. The 25 ns comparison reuses the placement up to the input of detailed routing. The final netlist and metrics match the separate experiment. No saved selection lists are build inputs. | `test_inflow.py` |
| `4161c4d22` | Read back the low-speed USB demo’s loaded instructions and wrap points. Confirm that IRQ3 and IRQ5 start clear and the four assembled programs stay unchanged. Refresh the transcript and waveform from the demo. | +5.7013 → +5.7013 | +0.1966 → +0.1966 | 602,738 → 602,738 | 2,990,409 → 2,990,409 | 0/0 → 0/0 | The new check exposed stale flags on the older driver. Two existing checks also caught the old duration and waveform after the driver fix. Host polling took 6,844 bit times instead of 6,841. Reply times stayed in the 2.9–4.2 range. No program, hardware or electrical change. | `test_usb_loaded.py` |
| `bc7e2a41b` | Build for 48 MHz in the submitted configuration. Set 20.833333 ns and request 40% density with the repair in the flow. Choose the passing placement with the most fast hold slack. Use five OpenROAD threads, stop routing at iteration 60 and set the Tiny Tapeout clock field to 48 MHz. | +5.7013 → +0.8336 | +0.1966 → +0.1771 | 602,738 → 602,818 | 2,990,409 → 2,993,470 | 0/0 → 0/0 | The faster target reduces setup margin. The flow scales I/O to 4.1667 ns. Separate checks kept 5 ns. Lower hold margins at the other densities limit the claim to the measured cases. No claim for pad timing or voltage levels. | `test_clock_target.py` |
| `5c0f816` | [Recognize 3–9 samples of full-speed USB SE0](../flow/reports/program-deadlines-2026-12-17.md#follow-up-on-the-full-speed-receiver). Stretch DATA end on IRQ1 and test the line twice per token bit. Both silent SETUPs now get ACK, after 21 and 25 clocks. | +0.8336 → +0.8336 | +0.1771 → +0.1771 | 602,818 → 602,818 | 2,993,470 → 2,993,470 | 0/0 → 0/0 | Five more instructions on SM0. A shorter watchdog lost good packets. A faster interrupt sender broke report tests. Same hardware as GDS runs 49768333984 and 49873259871. Checks cover standard endpoint zero, digital only. No pad check or proof of optional modes. | `test_usb_eop.py`, `usb.py` |

## Programming the four hardware additions

The table gives the addresses for a host that writes the registers
directly. Machine `i` has base address `0x20 + 0x10*i`. The configuration
methods in `sw/mimic/host.py` take unshifted values.

| Addition | Register settings | Behavior |
| --- | --- | --- |
| CRC seed | Write the left-aligned start word to `0x61` for A or `0x62` for B. Set bit 2 or 10 respectively in `CRC_CTRL` at `0x18`. | The two banks share one accumulator. The programmed start replaces the default on initialization. Give `crc_config` a width-bit `init` value without `init_ones`. |
| Paired TX stream | Set `STREAM_TX` bit 27 at `0x1e`. Set bit 31 to run. Use 16-bit store addresses with matching parity for start and exclusive end. | Each entry takes two addresses, low half first. Addresses wrap at 1,024. Equal addresses with RUN set select 512 entries. `stream_tx` takes an entry count and clears RUN for count zero. A full queue can hold up the last entry. |
| Exact timeout | Write `ticks - 1` to the low 24 bits at machine offset `0x0e`. Set bits 16 and 30 at offset `0x08` and put the vector in bits 21–17. | On the chosen consecutive stalled tick of WAIT or IRQ WAIT, jump to that vector. A condition met on that tick still succeeds. This counts machine ticks, including the effect of the divider. |
| Peek | Set bit 31 at machine offset `0x08` and execute `pull peek`, encoded as `0x80a1` before side-set and delay. | Wait for a word, then copy it to OSR and reset the shift count. The word remains at the head of the TX FIFO. Autopull can consume it later. With the bit clear this encoding remains reserved. |

For example, run this from `sw/`. One 32-bit value straddles
the end of the store. A peek leaves the value in the queue
and the following pull removes it. The readback uses only host accesses.

```python
from mimic import isa
from mimic.host import SMConfig
from mimic.sim import Sim

chip = Sim()
h = chip.host
h.sm_init(0, SMConfig().set_tx_peek())
h.store_write(1023, [0x89ABCDEF], wide=True)
h.stream_tx(0, 1023, 1, wide=True)
chip.run(10)
for op, left in [(isa.encode_peek(), 1), (isa.encode_pull(), 0)]:
    h.sm_exec(0, op)
    h.sm_exec(0, isa.encode_mov(isa.MOVD_ISR, isa.MOV_OP_NONE, isa.SRC_OSR))
    h.sm_exec(0, isa.encode_push())
    chip.run(2)
    assert h.get(0) == 0x89ABCDEF
    assert h.tx_level(0) == left
```

## Using the new USB modes

At exactly 48 MHz, assemble the existing `sw/examples/usb_device.pio`
programs and pass them to `UsbDevice` with `full_speed=True`. Use
two consecutive bidirectional pads with D+ above D−. For example,
`dp=5` puts D− on pad 4. Leave the other machines and the line coder
free for the device. The external circuit needs a D+ pull-up and a
suitable interface for the bus. The digital tests do not check USB
electrical levels or compliance.

| Mode | Use | Limits |
| --- | --- | --- |
| Control | Endpoint zero, eight-byte packets | The host must poll to service requests. |
| `retry=True` | Repeat a control IN packet when the ACK is lost | Poll for completion, even after the last IN. No OUT retry or interrupt endpoint. |
| `interrupt_in=1` | Control and a separate eight-byte interrupt IN endpoint | Reserve the store port. Neither endpoint retries a lost ACK in this mode. The interrupt endpoint number can be 1 through 15. |

For the keyboard, select `interrupt_in=1`. Pass the device and the
board's vendor and product IDs to `Keyboard` in
`sw/mimic/drivers/usb_keyboard.py`. Call `poll(switches, now_ms)` even
during enumeration. The low five bits give the states of A through E.
The driver now queues up to 16 sampled changes behind an unread report.
If the queue fills it preserves the oldest 15 and the current state,
counting replacements in `dropped`. Reset or reconfiguration clears
pending changes. A press entirely between calls is still invisible.

### Digital full-speed USB receive bug

The bug is reproducible at `3411bc1`, the first commit with digital
full-speed support. The underlying error already existed in the
first low-speed driver at `908ce59`. I reproduced a false OUT in
a packet with a bad CRC at payload byte offset 2. At `c70517a`
the vulnerable word moved to offset 4. This also reproduces on
`c33b9b5` and `89e4259`.

At device address 44, a digital full-speed SETUP payload ending in
`80 e1 2c d0` contains the complete OUT token. Polling while the second
word arrived let the driver report an empty OUT before it knew the CRC,
even when the packet was corrupt.

On `3411bc1`, all three cases of
`test_usb_full_speed.py::test_only_answer_intact_packets_for_this_device`
passed. They corrupt an empty OUT, send a good all-ones SETUP and read
the request after the traffic stops. They never poll during a payload
that looks like a token.

I replayed the new `test_usb_completion.py::test_token_inside_payload[0-19-mode0]`
on that commit and observed the false OUT at the first event. The
whole-chip test `test_experiment.py::usb_completion_over_spi` also
catches it through SPI. The fix uses IRQ flag 3 to mark completion
after the CRC passes and the real token reaches the FIFO. The host
checks the FIFO again after the flag read in case a word arrived
during that read. `test_last_word_arrives_during_flag_read` covers this
race. This takes two instruction slots recovered in the existing
programs and extra polling reads, with no RTL or cell changes.

All USB results are digital simulations. No pad electrical performance,
physical interoperability or USB compliance is claimed.

### A control transfer that looked like an empty OUT

An eight-byte SETUP request can contain a complete OUT token as
its second word. With a bad CRC on the request and the previous
driver, a host polling over SPI saw an empty OUT followed by the
next good SETUP. The corrected driver delivered only the good SETUP.
A separate test lets the token arrive during the host’s flag read.

This costs IRQ flag 3 at full speed and extra host reads while
a packet is incomplete. I used a wrap and counted one more sync
interval to fit the two flag instructions. The driver still needs
timely service. If another request overtakes a pending one, only
the newest completed request is available. All 515 existing USB
tests passed on 1,852 chip instances and matched Verilog for
15,001,019 clocks. The extra polling changed the length of 55
full-speed tests by 6,094 clocks in total in that first comparison.

The low-speed driver had the same defect. Its first attempted fix
returned only the last token. The existing address change test caught
a missing SETUP when its status OUT was queued too. IRQ flag 5 now
remembers a checked SETUP separately. A test puts a false SETUP
between two OUTs and checks that no SETUP is reported. The fix adds
five slots to the loaded receive program. It leaves the example on
disk unchanged. The 14 new cases used 53,635 clocks. The host
accesses changed the duration of 424 existing cases by
+135,436 clocks in total. Model and RTL agreed on each clock.

The demo’s original transcript and waveform checks both caught the
change in polling time. Running the unchanged demo took 6,844 bit times
instead of 6,841, with 168 host polls in both cases. The first ACK
moved from 3.0 to 3.2 bit times. The range over all replies was still
2.9 to 4.2. I regenerated the transcript and figure and reran both
checks. A new readback test forces stale flags before loading the four
programs. It verifies that both flags clear and checks the instructions
and wrap points on the receiving machines. The program source, the
demo and the original tests are unchanged.

### Longer USB checks

With the two endpoints active I tried every address from 1 to 127,
rotating through all 15 nonzero endpoint numbers. I varied the poll and
register access intervals, packet spacing, pad pair, clock offset and
jitter together. Across 127 simulations and 1,363,898 clocks, the model
and Verilog agreed. This sampled the combinations. It did not exhaust
the cross product. The three SPI rate cases are in
`sw/tests/test_usb_address.py`.

The keyboard exchanged reports with a packet peer while the program
allowed 50 µs per register and 1 ms between polls. The first check
compared 4,629,425 clocks. With 10 ms reset and recovery intervals,
1 ms frames and interrupt polls 10 ms apart, a second check compared
6,509,988 clocks. The latter included 117 start-of-frame packets and
980 replies with 2.50–6.75 bit times of turnaround. The simulated host
sent a separate reset after the first descriptor packet. Both runs
matched on every clock. The register delays in these two checks model
host latency. Separate whole-chip tests exercise the actual SPI pins.

Reproduce the longer checks from `sw/` after `make -C verif/replay`
at the repository root.

```sh
PYTHONPATH=tests:../verif/replay:. python3 -m pytest -q -s -p recorder \
    ../verif/keyboard_latency.py ../verif/usb_frames.py
```

## Unchanged held-out and Pico programs

I checked all 227 tracked files in `verif/replay` and `verif/heldout` against `c33b9b55b` before and after replay. The starting branch carried only the first two rounds. I used a separate copy of the complete replay directories from main with the experiment’s model and RTL. The Pico programs, tests and examples also stayed unchanged.

| Set | Cases | With clocks | Chips | Clocks | RTL differences |
| --- | ---: | ---: | ---: | ---: | ---: |
| Round 1 (8 protocols) | 279 | 279 | 347 | 32,829,794 | 0 |
| Round 2 (8 protocols) | 264 | 264 | 346 | 40,004,627 | 0 |
| Round 3 (23 protocols) | 190 | 181 | 223 | 55,620,948 | 0 |
| All held-out rounds | 733 | 724 | 916 | 128,455,369 | 0 |
| Pico examples, third-party programs and assembly | 100 | 32 | 34 | 63,880 | 0 |
| Extra assembly checks on the third-party tree | 55 | 0 | 0 | 0 | 0 |
| Model programs and Pico host port | 28 | 20 | 92 | 139,821 | 0 |
| 300 stored Pico programs in 15 batches | 15 | 15 | 300 | 252,507 | 0 |

Assembly-only checks do not make a chip. The Pico runner used the saved programs, the model and Verilog. No physical Pico was connected.

Across the three rounds 727 tests passed and six had the same expected failures. Three caliper measurements use a different wire format from the decoder. Three cJTAG checks hit the pinned decoder’s handling of seven selection transitions. All six had identical model and RTL behavior. No tests were skipped. All 728 cases in the two published ledgers matched individually, including chip and clock counts. Enabling `IR_IRMP_40MHZ=1` added five cases to rounds one and two.

## Checks on the release candidate

The combined design passed lint, 15 lockstep tests per storage mode,
46 positive formal jobs, all 58 cases from `make chip` and 2,230 software tests.
This includes six checks of this notebook and 24 cases for
USB packet completion. A second lockstep run on the same RTL
passed 50 seeds of 20,000 cycles per storage mode, with 25 seeds
per mode for linked pipelines. The recorder compared 90,588,066 clocks across 5,323 chips, excluding
43 deliberately different models. The two formal boundary tests produced their
expected counterexamples. The window suite passed 19 positive
checks and rejected the planted store fault. The
host bench caught all seven injected faults. The other mutation checks
also passed. Additional checks
covered the pin contract, collisions, waits, long runs, window accesses,
Ethernet storage and store edges. The differential oracle on the unchanged RTL and instruction model agreed on
100,000 cases and 11,801,645 instructions with seed 1. Its existing exclusions
and corrections still apply.

The pad checks included four proofs, one per machine. Omitting the
second pad used by the line coder caused the proof to fail as intended.
In a separate check of the new drivers, MicroPython sent the same
5,694 SPI transactions as CPython after the model and RTL agreed
for 1,785,623 clocks. I used recorded responses with the Unix port.

The chosen 20.833333 ns layout passed 58 gate-level pin tests
and the structural check of 2,931 latches. ABC compared the routed
netlist with RTL twice, filling undefined bits with zero and then one.
With extracted parasitics and resolved constraints at all three corners
the 40 clock gate enables had at least +4.354 ns setup and +0.378 ns
hold. The worst pulse width slack was +9.911 ns. Compared with the
starting layout, standard cell area changed by -5.62% and wire
by -2.93%. The cells occupy 49.90% of the core (49.20% of the die). See the [area report](https://github.com/Tor1121/mimic/actions/runs/50190708259/job/154787012471) and [the two denominators](architecture.md#6-size-speed-and-the-physical-build).
Detailed routing reported zero DRC errors, antenna violations and
critical disconnected pins. The maximum counts across corners were
0 slew, 0 capacitance and 0 fanout violations.

### Compatibility of old programs

From the repository root, with Yosys and ABC on PATH, use

```sh
previous=$(mktemp -d)
git archive 8a8111e src | tar -x -C "$previous"
python3 verif/equiv/legacy_control.py "$previous/src" src
```

The comparison allows every read, including reads of reserved addresses.
It assumes that writes, including pending writes, leave new settings at
their defaults. Do not write CRC_INIT_A, CRC_INIT_B or any SM_WDT_LIMIT.
Keep CRC_CTRL bits 2 and 10, SM_EXTCTRL bits 31 and 30 and STREAM_TX bit 27
clear. No program order or initial values of other old state are assumed.

For 5,268 free input and state bits, the two FF cores agreed on
20,947 old output and state connections, including the SRAM interface.
All 187 extra state bits reset to zero and stay there under those
writes. The comparison passed with each fill value. With unrestricted
writes, the starting and final cores differed as expected. For changes
to timing and area alone, I also compared adjacent versions with
unrestricted writes.

### Why the old replay job failed

In [verify #507](https://github.com/Tor1121/mimic/actions/runs/49671923355/job/152998047012)
at `89e4259`, the unmodified RTL passed all 35 SPI target tests on 727
chip instances over 542,272 clocks. The next command sets `REPLAY_SIM`
to a deliberately damaged copy and **requires** the run to fail. This
negative control, introduced in `208a111`, changes the watchdog increment
from one to two. It failed 34 cases. I reproduced all 34 first mismatches
at the same clocks. The real RTL has counted by one since `8fd919c`.
Its watchdog proof passed. On the damaged copy the assertion that the
count equals the number of ticks waited failed at `wdt_props.v` line 122.
Neither production implementation needed a change.

The shortest failing case was
`test_miso_is_let_go_while_chip_select_is_high`, 249 clocks. Using the
recorder’s zero-based numbering, the altered counter first differs at
117 (two instead of one). The program counter diverges at 125. After
chip select rises at 219, the next wait starts counting at 225. The
altered counter reaches the 16-tick timeout in eight clocks. At **235**, both
outputs are 0x0008, but the altered RTL has enables 0x00 while the model
and real RTL have 0x08. They release pad 3 at **243**. Clock 527 is from
`test_bytes_both_ways`. The new direct RTL test in
`verif/lockstep/test_watchdog_pin.py` caught release eight clocks early
in the damaged copy with flip-flops and latches. It passed both ways on
the unmodified chip. The target program, driver and tests are unchanged.

I also ran the test from an archive with `verif/replay` absent. Run
`make lockstep COCOTB_TEST_MODULES=test_watchdog_pin` to check just the
pins. For the latch version, export `PDK_CELLS` pointing to the standard
cell Verilog directory and add `STORAGE=latch` to that command.

The two failures in the actual software replay were both due to a missing
`sigrok-cli`. I reproduced the missing executable on the commits that
introduced the calls, `3411bc1` for the stuffed full-speed frame and
`4a78e4d` for the interrupt reports. Installing the decoder made each
original case pass. Only the two affected cases now skip with
the reason `sigrok-cli is not installed`. Separate packet checks still run
and matched Verilog over 52,787 clocks without the decoder. All four
passed with it installed. With the decoder present both entire test
files passed, 57 tests on 1,069 chips and 2,403,328 clocks.
The automatic software job installs sigrok
and also requires the existing decoder suite to run without skips.

An early helper tried to run window and Ethernet pin tests on five
snapshots predating those files. I repeated both with matching test
trees on each RTL version. All five cases passed on each. A noisy-input
test also caught a missing optional endpoint attribute in the host
driver. I fixed the driver and repeated the suite without editing the
original test.

I repeated the replay job locally under Python 3.11 and pytest 8.4.2,
with the simulator in its usual directory and no external decoder.
Pytest passed 2,155 tests and skipped 75. The recorder counted 2,161
calls, including six tests that skipped after entry, 5,242 chip
instances and 88,630,897 clocks. There were no differences. The
separate full suite above has the optional tools and programs installed.

## Starting point and earlier controls

I used `make lockstep` with both flip-flops and `STORAGE=latch`,
`make formal`, `make chip` and the software tests with the Verilator
recorder. I used 20 seeds of 5,000 clocks in each lockstep run,
in addition to the directed tests. Replay compares the pins and host responses on every clock.
As in the original suite, tests that deliberately change the model beyond
the chip's configuration have no corresponding Verilog run.

The first software run had two tool discovery failures. The MicroPython
change is in the table. For the availability check in `check.py`, I put
a local unprivileged `sudo` executable on PATH. I used the cocotb
bundled with the installed simulator to avoid a C library mismatch.

The starting RTL passed eight lockstep cases in each storage mode,
the formal suite and 38 pin tests. With the test environment above,
1,639 software tests passed. The recorder compared 63,588,672 clocks
on 3,636 chip instances and left out 11 deliberately different models.
The routed baseline also passed both netlist equivalence runs
(undefined bits filled with zero and with one), the structural check
of all 2,761 latches and the gate-level identity and reset test.

## Ideas screened out before layout

These were scratch experiments. None changed the branch or supplied a
timing figure. I used synthesis only to choose which candidates to route.

| Idea | Reason to stop |
| --- | --- |
| Reverse pad write priority and pass only the masks between machines | The estimated area saving was under a tenth of one percent. This left the long path through the shifter. |
| Form both ends of the pin window before deciding whether it wraps | More mapped area and the same two 32-bit masks. |
| Get the CRC start mask by negation or compare adjacent residue bits | Shortening the comparison alone still left a deep path to the serial output. Computing the whole start word per bank moved the problem to the other CRC pin. I routed the attempt to compute both flags early. |
| Decode both the instruction and FIFO addresses once | The instruction-only version let me measure that part on its own. It lost too much setup margin to pursue the larger change. |
| Combine the two pin rotations on MOV | Covered 8,192 window pairs in simulation. This needed extra offset logic and it shortened a path that no longer set the limit on the retained design. |
| Move polarity and loopback selection ahead of pad activity detection | The smaller version removed one logic level. The larger one duplicated the masks. Neither addressed the limiting CRC path. |
| Repair again after global antenna insertion | On the parallel CRC trial an 850 µm wire limit inserted 374 buffers on 340 nets. Global routing still reported congestion and missing route estimates. I stopped at the intermediate timing step and used actual loads after routing to select a smaller set of changes. |
| Try more drive strengths on the current worst path | I discarded an estimate that became inconsistent after undoing a size change. Fresh timing graphs gave stable estimates. More than 16 additional changes bought less than 0.5 ns in the estimate, so I used the smaller search for the reroute. |
| Delay every data input with less than 0.1 ns of hold slack | That would involve an SRAM input and clock enables. I limited the change to register data pins below 20 ps and inspected both setup and hold again after routing. |
| Force the shorted net around the upper right SRAM corner | A buffer near the corner worked in a global routing check. The normal electrical repairs and fresh detailed routing already cleared all eight markers. I left the special case out. |

The first 24-bit watchdog trial stopped before extraction with a
disconnected guide. Its replacement and all rejected candidates that
completed extraction are in the measured table. A routing error,
a negative slack or an unfinished flow disqualifies a layout even if
a particular path improved.

## Reproducing the submitted layout

A push runs the existing Tiny Tapeout `gds` workflow. Start with the
whole checkout, including the root plugin loader and `verif/layout`.
The action generates `config_merged.json` in `src/` from the project files.
The `-OpenROAD.DetailedRouting` entry in `src/config.json` inserts
`Project.RepairRouting` immediately **before** the standard detailed
router. The prefix is LibreLane's syntax for inserting a step.

The step makes a temporary route, fills it, extracts the wires and
runs `OpenROAD.STAPostPNR` at all three corners. The libraries, pin
reports, load counts, critical paths and netlist for this build determine
the edits. For each overloaded branch, the step checks that a real load
moved onto the new buffer. It also verifies the original connectivity,
the drive substitutions and the pins on the inserted delays. It returns
the edited database from before fill to Classic. The final router,
extraction, timing and physical checks run on that database. No list
of nets or cells is needed as input. No second command applies repairs.

In the installed environment, this is enough to reproduce the candidate
through post-route timing from a clean checkout.

```bash
bash /workspace/mimic-tools/layout/prepare.sh HEAD
```

To repeat either comparison, use a fresh directory and set `density`
to 47 or 48. The following changes only the generated density.

```bash
set -euo pipefail
repo=/workspace/mimic
tools=/workspace/mimic-tools/layout
density=47
d=$(mktemp -d "$tools/build-XXXXXXXX")
git -C "$repo" archive HEAD | tar -x -C "$d"
cp -a "$tools/tt" "$d/tt"
(
    cd "$d"
    export HOME="$tools/home" PATH="$tools/tt-env/bin:$PATH"
    mkdir -p runs/wokwi
    ./tt/tt_tool.py --create-user-config --pdk ihp-sg13cmos5l
    sed -i "s/\"PL_TARGET_DENSITY_PCT\": 40,/\"PL_TARGET_DENSITY_PCT\": $density,/" src/config_merged.json
    bash "$tools/run.sh" "$d"
)
```

For the local GDS build I ran the same LibreLane command to completion,
omitting the local wrapper’s `--to OpenROAD.STAPostPNR`. I used the
installed image `262e41929dc9`, LibreLane `3.1.0rc1`, PDK `e73adb4`,
four flow jobs and five OpenROAD threads. The GitHub submission is
the build of record. Its `tt_submission` archive contains the commit,
the resolved settings and `stats/metrics.csv`.

In the run directory, `*-project-repairrouting/trial-metrics.json`
records the first route and `repairs.json` lists the choices made
during this build. Read the final measurements from the **outer**
`*-openroad-stapostpnr/state_out.json`. The submission includes the
later checks in `final/metrics.json`. A failed provisional route can
inform the repairs. The final route must independently pass.

Earlier rows use the 25 ns configuration at the named commit.
The upstream configuration change brought in the foundry SRAM outline
from `main`. The timing and area experiments left the macro, its location
and its power connections alone. The separate routing experiments used
`verif/layout/repair.py` with successive options `--strengthen`, `--hold`
and `--follow` before the step was integrated. They explain the selection
policy. Only the in-flow measurements describe the submitted configuration.
