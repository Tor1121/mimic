# Design experiments on `hw/window`

The starting point was `18d749b`. Each row compares one idea with
the last accepted design. A rejected trial leaves that design unchanged.
Rows that change only software or tests reuse the measured layout on
both sides. I verified that all input files in `src/` were identical.

## How to read the measurements

Each pair goes from before to after. Setup and hold are worst slack in ns,
at 1.08 V and 125 °C (slow) and 1.32 V and −40 °C (fast), respectively.
Positive is slack left over. I treat a change under 0.5 ns as a tie unless
it repeats. Area counts standard cells in µm², excluding the SRAM and fill.
Wire is detailed route length in µm. The last numeric column counts
maximum slew and capacitance violations, respectively. Each is the
largest count at any one corner. The starting layout already has
three slew violations at slow, one at fast and four capacitance
violations at each corner.

The starting cells occupy 52.87% of the core. The least setup slack
is on a path from the CRC bank selector through machine 0 to the
output register for pad 15. The path goes through the pin input
logic of that machine.

I used the installed LibreLane flow through `OpenROAD.STAPostPNR` at 25 ns
with four jobs. The figures come from that step's `state_out.json`, using
the two corner-specific `timing__{setup,hold}__ws` metrics,
`design__instance__area__stdcell` and `route__wirelength`. The clock,
floorplan, margins, pad locations and memory macro stayed fixed. No
timing exceptions were added. The PDK revision was `e73adb4` and the
merged configuration had SHA-256 prefix `718d2e4fc63e`.

I ran the starting revision with the installed preparation script.
For a candidate I copied its `src/` into a fresh archive of the same
starting revision, checked the file hashes and ran the same configuration
generator and unmodified layout script. A retained design can be rerun
with `bash /workspace/mimic-tools/layout/prepare.sh <commit>`.

| Idea and purpose | Slow setup (ns) | Fast hold (ns) | Cells (µm²) | Wire (µm) | Slew/cap | Cost and limits |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Resolve the MicroPython executable before isolating the replay process. The installed interpreter lives outside the test's restricted PATH. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Test only. Keeps the traffic and assertions intact. No board attached. |
| Move CRC start masks off the bank-select path. Form each bank's prefix OR in five steps before selecting a result. | +0.5058 → -0.1157 | +0.0898 → +0.1980 | 638,712 → 636,718 | 3,083,934 → 3,092,578 | 3/4 → 17/5 | Rejected. The new slowest path from input 5 to pad 7 output enable missed the clock by 0.116 ns. Setup lost 0.622 ns despite saving 1,994 µm². Two sets of prefix logic. No extra cycle or state. No power measurement. |
| Keep history before a logic analyser trigger. `StoreAnalyser.arm(levels, after=…)` records 1,024 × 16 bits at 8 MS/s at 40 MHz. The old queue kept at most 38 words, all after the trigger. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, 16 instructions, PIN_MATCH and the whole store. A stall reports a gap. Pulses between samples can be missed. No analogue timing test. |
| Receive and arbitrate 11- and 29-bit CAN on the same wire with `CanNode(..., mixed=True)`. The first packing took five receive words. Sending a count and a PUSH or NOP across the link made every frame fit four. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | All four machines and IRQ 3. Drain between long frames. Checked 1 Mbit/s including arbitration, stuffing and bad CRCs. No error frames, nonzero-length remote requests or real transceiver. |
| Stop acknowledging dropped I²C writes. `I2CTarget(..., stretch=True)` holds SCL when the fifth byte arrives or a read needs data. Waiting until the FIFO operation missed a short address ACK, so hold on an address match too. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Same three machines. The controller must wait and the host must service the queue. Tested 11-byte writes and delayed reads. No timeout recovery for a host that never returns. |
| Let a 1-Wire master discover the device. `OneWireDevice(..., search=True)` handles SEARCH ROM and READ ROM. An extra tick before the first read missed a 1 µs pulse, so check for low immediately after the rise. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | Three machines and flags 4–6. Found three codes on one modelled wire including a shared 32-bit prefix. No analogue rise times, overdrive mode or device-specific commands. |
| Run a JTAG target with IDCODE and BYPASS. A store lookup selects the next TAP state and one of five actions. Two simulated chips exchanged scans at 1 MHz and the independent walk covered all 32 transitions. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, its 32 instructions, both FIFOs and 256 store words. Keep the host idle during scans. No boundary scan, debug operations or physical chain. |
| Give an I²C target 256 writable bytes via `I2CMemory`. A lookup or addressed write handles each byte at 400 kHz without the host. The first version returned the right bytes bit-reversed, fixed by shifting the low byte up before sending. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | All four machines, flags 2–7 and 256 store words. Checked a 35-byte write across the wrap, repeated START and NACK. Volatile contents. No EEPROM programming times or physical bus. |
| Answer the held-out Z80 processor with a writable 32-byte RAM. Start the lookup at /MREQ and discard the reply on a write or refresh. Read data took nine clocks, down from eleven for the ROM. This allowed fetches at 5 MHz instead of 4 MHz. | +0.5058 → +0.5058 | +0.0898 → +0.0898 | 638,712 → 638,712 | 3,083,934 → 3,083,934 | 3/4 → 3/4 | One machine, 30 instructions and 32 store words. The first poll was two ticks early and driving after the data was ready missed a fetch. Tuned to the held-out bus. The previous byte is driven briefly. No full address bus or electrical timing test. |
| Take one-bit OUT directly from the appropriate end of OSR for the coder and CRC. This bypasses a path through the shifter shared with IN. | +0.5058 → -0.9618 | +0.0898 → +0.2700 | 638,712 → 646,409 | 3,083,934 → 3,130,193 | 3/4 → 13/1 | Rejected. The path from CRC bank select through machine 0 to pad 10 still set the limit. Two endpoints missed setup, the worst by 0.962 ns. Area grew 1.2% and one net exceeded the fanout limit. Adds an endpoint selector per machine. No extra cycle or register. No switching-power estimate. |
| Share each FIFO word's write enable across 32 flops using a library clock gate. This removes the feedback muxes without changing FIFO contents, even on flush. | +0.5058 → +0.3864 | +0.0898 → +0.0282 | 638,712 → 594,588 | 3,083,934 → 3,156,760 | 3/4 → 26/1 | Cell area fell 6.91%. Wiring grew 2.36% and one net exceeded the fanout limit. The 32 gate enables had at least +6.979 ns setup and +0.169 ns hold over all three corners. No power or silicon clock measurements. |
| Accept arbitrary CRC start words per bank via `crc_config(..., init=…)`. FlexRay at 10 Mbit/s takes 27 instructions instead of 31 and drops three FIFO words per frame. | +0.3864 → +1.2787 | +0.0282 → +0.0444 | 594,588 → 592,454 | 3,156,760 → 3,057,622 | 26/1 → 13/1 | 66 configuration bits. Two fanout violations. The 0.89 ns setup gain is from a single route. One CRC engine remains shared. Static and dynamic frames through 254 bytes, no simultaneous channels. |
| Reject pad choices that would leave an open-drain bus stuck. The new I²C, 1-Wire and CAN modes now check they can release their drive pads before changing any machine. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | The checks apply to the opt-in modes only. Invalid assignments raise ValueError before any bus access. No electrical contention test. |
| Make the held-out SDA 2506-5 memory writable with no host service. One machine keeps the command across a page swap. It programs each bit as old AND incoming, including when a write follows an erase without a new command. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Two full pages, PIN_MATCH and 128 more store words for the image. The 100-clock swap fits before PHI can rise. Volatile. Also repeated erase and write at 10 ms each, with 1,629,278 clocks across both chips. No partial reads, total erase or physical test. |
| Give IN and OUT independent rotators. This removes a timing path from the CRC status pins through an input operation and on to an output operation. Those operations never execute together. | +1.2787 → +3.8006 | +0.0444 → +0.1573 | 592,454 → 608,136 | 3,057,622 → 3,195,244 | 13/1 → 19/6 | Rejected. Timing reached extraction, then the flow failed with 31 shorts and three spacing errors. Fifteen reports named the SRAM instance. The apparent 2.52 ns gain is unusable. Cells grew 2.65% and wire 4.50%. One extra rotator per machine with a shared shift amount. No state, instruction or timing exception added. No switching-power measurement. |
| Generate a DCF77 time signal without refilling the store after 102 minutes. One machine walks six calendar indices, using the CRC unit for parity. The other times the marks. Checked table transitions over all 36,525 dates and leap-day, February and year changes on the wire. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Eight pages plus indices and tables in words 0–703. Two machines, IRQs 4–7 and exclusive store access. Fixed standard time, years 2000–2099, no leap seconds or drift correction. 105 minutes at a scaled 640 Hz and a 4,000,000-clock first mark at 40 MHz passed replay. See `verif/dcf77_duration.py`. |
| Read and write 1,024 bytes with `PdiRam` at 4 MHz on a 40 MHz chip. The held-out target read at 3.33 MHz. Moving the opcode check to the receiving machine freed a tick before driving the start bit. Rejected bad parity in every byte position. | +1.2787 → +1.2787 | +0.0444 → +0.0444 | 592,454 → 592,454 | 3,057,622 → 3,057,622 | 13/1 → 13/1 | Two full programs, CRC, IRQs 4–5 and the store. LDS and STS only with two address bytes, one data byte and ten address bits implemented. Checks parity, assumes valid stops. No BREAK, stopped-clock recovery or physical timing margin test. |
| Stream 32-bit FIFO entries from pairs of 16-bit store words via `store_write` and `stream_tx` with `wide=True`. A 17-bit Z80 cycle now fits. 512 cycles ran without host service at 20 MHz. Widening the PDI reply count to 20 bits also allowed one 512-byte answer at 10 MHz, up from 15 bytes. | +1.2787 → +1.4800 | +0.0444 → +0.0618 | 592,454 → 597,270 | 3,057,622 → 3,055,533 | 13/1 → 18/1 | 17 flops and two memory reads per entry. At most 512 entries. Cell area grew 0.81%. One fanout violation. Both slack changes are within the noise. No extra pads or full Z80 bus. The original 16-bit mode keeps its RUN timing. |
| Decode the program counter once per machine. Each of the 16 instruction bits selects the same word by masking a column and ORing the result. This replaces four banks of 32-to-1 multiplexers. | +1.4800 → +0.4207 | +0.0618 → +0.0092 | 597,270 → 591,462 | 3,055,533 → 3,170,459 | 18/1 → 10/0 | Rejected. The clean route saved 5,808 µm² (0.97%) and cleared the capacitance and fanout violations. It also added 114,926 µm of wire (3.76%) and lost 1.059 ns of setup margin. The worst path started at input 5. Fast hold met the constraint by 9 ps. The instruction latches and their writes stay unchanged. The selected row now drives 16 gates. No new state, timing exception or change to the SRAM. No power estimate. |
| Set a stall timeout of 1 to 16,777,216 ticks with `set_watchdog_ticks(vector, ticks)`. The AM230x responder rejected 999 µs and accepted 1,000 µs at 40 MHz. | +1.4800 → +0.1961 | +0.0618 → +0.1676 | 597,270 → 603,101 | 3,055,533 → 3,024,781 | 18/1 → 17/3 | 100 configuration bits. Counts stalled machine ticks. The first 24-bit comparison hit a disconnected route guide (DRT-0218) before extraction. Two parallel 12-bit comparisons routed cleanly. Added 5,831 µm² and lost 1.284 ns of setup. The worst path still runs from CRC bank select to a pad. One fanout violation. At the full 24-bit limit one machine timed out and the other saw its input on the last tick and continued. See `verif/watchdog_duration.py`. No sensor or analogue pulse test. |
| Repeat a comparison without consuming the source word. With `set_tx_peek()`, `pull peek` copies the TX head into OSR. The AUD responder used two machines instead of three over 109 addresses at 20 MHz. | +0.1961 → +0.8362 | +0.1676 → +0.1557 | 603,101 → 603,538 | 3,024,781 → 2,991,666 | 17/3 → 5/1 | One enable bit per machine. Added 437 µm². The 0.640 ns setup gain is from one route. Holds a FIFO entry until a consuming pull. Normal autopull still applies. No physical debug interface tested. |
| First try at a second complete match on JMP X!=Y, so a second USB endpoint can have its own IN token. | +0.8362 → -1.0714 | +0.1557 → +0.0240 | 603,538 → 612,717 | 2,991,666 → 3,102,635 | 5/1 → 11/2 | Rejected. The route was clean but setup fell 1.908 ns and missed the clock by 1.071 ns. The extra 60 configuration bits and compare logic cost 9,179 µm² and 110,969 µm of wire. The failing path ran from CRC bank select to output enable on pad 5. No power or physical USB check. |
| Place an outgoing OSR field with the pin rotator. Mask the departing bits and add the shift count to the pin base on left shifts. Rotating by 8 and 16 first lets synthesis trim the later stages to the 16 pads. A one-bit coder takes the departing bit directly. This keeps the IN shifter off the pin write path without a fourth rotator. | +0.8362 → +2.5189 | +0.1557 → +0.1616 | 603,538 → 605,449 | 2,991,666 → 3,096,023 | 5/1 → 21/6 | An extra mask and base selection per machine. The shift and pin counts remain independent. Setup improved 1.683 ns. The path from CRC bank select to pad 5 is still the longest. Added 1,911 µm² and 104,357 µm of wire. One fanout violation. No new state, timing exception or power measurement. |
| Try the second USB endpoint after shortening the OUT path. This keeps all 32 bits of both token comparisons, including the check bits. | +2.5189 → -0.9367 | +0.1616 → +0.0494 | 605,449 → 613,095 | 3,096,023 → 3,283,707 | 21/6 → 2/5 | Rejected. Antenna repairs finished cleanly, but wiring grew 6.06% and the design missed the clock by 0.937 ns. Slow setup fell by 3.456 ns. The two failing paths started at CRC bank selection and ended at pads 1 and 12. Two nets exceeded the fanout limit. No physical USB test. |
| Share one data input between X and Y. A decrement and a write are mutually exclusive. Gate the addressed scratch register once for the whole word. | +2.5189 → +4.4060 | +0.1616 → +0.1971 | 605,449 → 602,535 | 3,096,023 → 2,996,350 | 21/6 → 8/2 | Eight additional clock gates. Saved 2,914 µm² and 99,673 µm of wire. Slow setup improved by 1.887 ns. With the extracted wiring it had +0.239 ns at 48 MHz, +0.025 ns at 48.5 and −0.186 ns at 49. Little margin and six fanout violations. No change to registers or cycles. No measured power. |
| Compute both virtual CRC pins per bank before selection. Compare each residue directly to the start pattern on the first enabled clock, bypassing the full polynomial prefix. | +4.4060 → +2.1980 | +0.1971 → -0.0160 | 602,535 → 609,947 | 2,996,350 → 3,295,840 | 8/2 → 18/11 | Rejected. The worst path moved from CRC bank selection to input 1, yet setup lost 2.208 ns. Four register paths missed fast hold, the worst by 16 ps. Added 7,412 µm² and 299,490 µm of wire. Routing and antennas were clean. Parallel checks of residue and initial bit. Adds combinational logic, no state or ticks. No power measurement. |
| Bring the experiment onto the current main build (`c33b9b55`). Keep the foundry outline during routing. Only the three upstream checks use their temporary view. Preserve both sets of programs and test them together. | +4.4060 → +4.4060 | +0.1971 → +0.1971 | 602,535 → 602,535 | 2,996,350 → 2,996,350 | 8/2 → 8/2 | Integration only. No RTL, memory or constraint change. The updated build replaces the starting configuration in the following rows. No new GDS or silicon check. |

## Scope of verification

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

The physical check ends at extracted timing. It does not cover final
GDS checks, packaged silicon or interoperability with a physical device.
