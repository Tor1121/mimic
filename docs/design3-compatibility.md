# Which PIO programs can run unchanged?

The most useful test is a video program with two foreground layers.
On the starting chip a transparent pixel can hide an entire run of
background pixels. With [the new output controls](../experiments/design3/README.md)
the same program words produce the right sequence. The host enables
the fields before writing the usual EXECCTRL words. A loader for a
different bus or pinout still needs porting.

This review uses the [staged tree](../experiments/design3/identity.json).
The input pages are the [ISA](https://github.com/Tor1121/mimic/blob/e25d5a3b407777420b64b6606996e36e449bc5b6/docs/isa.md)
and the [program limits](https://github.com/Tor1121/mimic/blob/e25d5a3b407777420b64b6606996e36e449bc5b6/docs/program-limits.md)
at `e25d5a3`. All line numbers below refer to **those files**. The
experiment branch preserves an older build at its root. See the
[coverage check](../experiments/design3/check_audit.py) for the input
hashes and all 101 program rows. Numbers in the cost column are counts,
storage budgets or engineering estimates unless linked to a measurement.

## Instruction set and registers

The reference is the [RP2040 datasheet](https://datasheets.raspberrypi.com/rp2040/rp2040-datasheet.pdf),
build `3184e62-clean`, 20 February 2025. Section and printed page numbers
matter because PDF viewers count the front matter differently.

| ISA lines | Decision | Cost and boundary |
| --- | --- | --- |
| 105–138 | OUT never splices words. Bits shifted past the end of the 32-bit OSR are zero. Crossing a lower threshold still shifts the remainder of this word before any autopull (§§3.2.3.1–3 pp315–316, §3.5.4.2 p339). | No change. The shift counter saturates at 32. The threshold tests whether to refill. It does not limit the counter as the earlier prose suggests. A driver can pad a field to avoid crossing a word. |
| 144 | Load one shared image with `load_program(words)`, or choose a subset of machines. A wrap or jump still uses the same five-bit PC. | Existing multicast costs one pointer write and one per instruction for the whole group. There are four physical copies, so later writes must use the same mask. The shared 32-word memory has one write and four read ports (§3.2.7 p318). It allows different programs totalling 32 words. Four independent 32-word programs require the extra capacity. |
| 145 | Ordinary GPIO programs can read zeros in place of every virtual input with PIO_COMPAT bit 3. Keep it clear for CRC, IRQ-as-pin, activity and match inputs. In the starting candidate pin 30 is the second registered match, despite the older table. | One global bit and 16 gated upper inputs. At the package 0…7 can change direction. Inputs 8…10 are also SPI, outputs 8…10 may carry host replies and 10 can be IRQ. Output 11 is reserved for MISO. There are 16 input positions, 15 PIO outputs and eight independently releasable lines, short by 14, 15 and 22 respectively against 30 GPIOs. No instruction can supply those pads, pulls, voltage tolerance or bank multiplexers. |
| 146 | MOV PINDIRS and WAIT JMPPIN are additional encodings. IN source 5 reads STATUS here, while §3.4.4 pp324–325 reserves that source. The SDK assembler accepts IN STATUS, 8 as 0x40a8 even in the RP2040 dialect. The C helper marks this source invalid. Use the documented MOV STATUS for portability. | E1 bit 7 inhibits MOV PINDIRS and WAIT JMPPIN. Leaving it clear keeps both extensions. The [isolated comparison](../experiments/design3/measured/#what-the-changes-cost) costs five generic gates per machine for that choice. It leaves IN STATUS alone. |
| 147–152 | The watchdog, divider edge sync, line coder, serial CRC, adjacent FIFO links and direct register reads extend the PIO block. The full RP2040 has DMA requests and a separate DMA CRC sniffer (p95 and Table 146 p118). Ordinary shift, pin and FIFO semantics remain selectable. | Leave the optional controls off. Reading debug registers needs no injected instruction. Relying on an extension when going in the other direction can cost another machine, a host loop or several PIO instructions. |
| 153 | OUT_STICKY, INLINE_OUT_EN and OUT_EN_SEL use bits 17, 18 and 23…19 of EXECCTRL, as in Table 382 p376. Enable with PIO_COMPAT bit 0. | 4 × (7 configuration bits + 32 data bits + valid, SET-map and direction bits), shared mapping, 32-way enables and four global options. The FF-form comparison counts **172 additional state bits** for the whole patch. This count is independent of the final placed area. |
| 154 | Neighbouring IRQ blocks and indexed RX FIFO moves are later-generation features. Section 3.4.9 p330 assigns bits 2…0 and 4. Mimic ignores IRQ index bit 3, uses local flags and adds the machine ID modulo four on a relative access. The observed IRQ index row is 9. C2 skips nonzero PUSH/PULL indices except for PEEK. E1 bit 6 performs the ordinary transfer on all 31 tested values when TX_PEEK is off. | No RP2040 feature is missing here. Exact later-chip support needs actual neighbours, IRQ exchange wiring and indexed access to the receive memory. A local flag or a host queue is only a source-level substitute. |
| 155 | Bit 2 ignores the delay of a host instruction (§3.5.7 pp343–344). A legacy Manchester setup relies on counting it. Bit 2 alone still starts the instruction one clock after the bus write. [D1 or D2 bit 5](../experiments/design3/immediate) also executes on that edge and reads the instruction at PC (Table 385 p378). The measured issue offset rules out this same-edge timing. E1 bit 6 retains the PC readback independently. | One local delay inhibit per machine for bit 2. Immediate issue adds one global bit, four 16-bit selects, host decode and interruption control. It reuses the EXEC latch. No change to page-engine timing. |
| 145, 187–222 | §3.5.6.1 p342 specifies two clocks from SET to IN with synchronizers bypassed and four with them active. Bit 4 on B2, C2, D1, D2 and E1 gives those numbers for zero-delay loopback. The legacy numbers are one and three. | One mode bit, 16 flip-flops and a vector selection. All 144 simulated loopback observations under the two settings passed. The [physical probe](../experiments/design3/pico/README.md#optional-physical-feedback-check) agrees with bit 4 on 72 of 72 rows. |
| 157–185 | IN and MOV source 4 already match the archived zero-source probes. PIO_COMPAT bit 1 makes MOV operation 3 both reverse and invert. X = 21 gives 0x57ffffff. The normal assembler emits neither reserved choice. | Split two operator enables on the existing MOV path. The archived `verif/silicon/pio_reserved-2026-12-13.txt` is the evidence for these specific inputs. The datasheet leaves the fields reserved. No blanket claim about undocumented opcodes. |

### Source and host compatibility

* The [optional SDK loader](../experiments/design3/pico/SDK.md)
  reads assembled words, defaults and symbols. It handles JMP relocation,
  placement, scratch-space reservations and broadcasts without new gates.
  A normal install costs N + 13 logical writes for N words. Supply runtime
  pin assignments and data separately. For 1 + 1/512 the default SDK
  float conversion gives CLKDIV `00010100` and the legacy Python helper
  gives `00010000`. That changes timing by one clock per 256 ticks.
  Use the new binary32 converter or supply the integer and fractional
  fields directly. Both SDK rounding modes matched across 30,220 cases.
* The eight PIO flags remain. The processor has one enabled IRQ output,
  short of the two enable, force and status banks in the RP2040 register
  table on pp378–381. Combine enables, dispatch one INTR snapshot to two
  software masks and keep forced processor events local to that software.
  This costs host service time and can miss short events. Hardware
  independence needs more masks, force bits and a second output pin.
* On an empty PULL NOBLOCK, X transfers to OSR (§3.4.7 p327). Table 370
  p373 names blocking PULL and empty autopull OUT under TXSTALL.
  Legacy RTL and the pinned emulator set TXSTALL on that fallback.
  The [FIFO probe](../experiments/design3/pico/README.md#does-a-nonblocking-pull-set-txstall)
  compares both predictions on five distinguishing rows. A new
  [Pico W capture](../experiments/design3/pico/measured/2026-12-22/pio_txstall-2026-12-22.txt)
  confirms TXSTALL on the empty fallback and zero on the no-PULL
  and data-ready controls. Preserve the existing logic at zero cost.
  The capture settles the flag on the running instruction. It does
  not settle the forced, threshold or concurrent-clear variants.
  Six other flag clears and two protected words differ in the emulator.

### Output arbitration

* OUT supplies a **zero-extended shifted result** (§3.4.5 p326).
  This design selects the inline bit there, before OUT_COUNT and
  rotation. Table 382 specifies the selector but leaves the interaction
  with the width implicit. The capture includes selectors outside the mask. The bit may lie
  outside the output window and remains data if in the visible field. An index outside the instruction's
  bit count reads zero. A left shift by n selects OSR bit
  `(32 − n + index) mod 32` when the index is in range. Right shift
  selects OSR bit `index`. Either shift still consumes n bits on a
  transparent write.
* A zero enable releases that machine's claim on that edge. If another
  machine writes the pin, the highest numbered active writer wins. If
  nobody writes, the existing output latch holds. Ordinary transparency
  never directly turns off an output buffer. The direction latch has
  its own arbitration (§3.5.6, pp340–342).
* Each machine remembers its own last main write ahead of the priority
  merge. This allows an obscured layer to change. The current PINCTRL
  maps the remembered logical value. An overlapping side-set wins
  that clock and is never retained. A stall, delay or divider gap
  preserves the previous write. SM_RESTART clears it (Table 368, p372).
* C2 predicted unconditional SET and MOV. The three MOV PINS rows
  disprove the MOV prediction. With bit 0 and INLINE_OUT_EN set,
  E1 bit 6 extends the inline selector from OUT PINS and OUT PINDIRS
  to MOV PINS, after the MOV transformation. Side-set is
  separate. All 20 direction and side-set interactions agreed with C2.
  With bit 7 clear MOV PINDIRS remains an unconditional extension.
  Bit 7 inhibits that opcode and WAIT JMPPIN for the RP2040 probes.
  The datasheet describes the priority and transparency but leaves parts
  of that interaction implicit. The SDK clears sticky mode around forced
  SET helpers and then restores the map and mode. Our host does the same.
* The new controls operate on physical outputs. Writes to internal CRC
  and page-control pins remain strobes. An automatic Manchester second
  half is a separate strobe. These combinations have no RP2040 counterpart.

### The nine defined corners at ISA lines 187–222

| Case | What to rely on | What it costs to change |
| --- | --- | --- |
| 1 | A full receive FIFO stalls the completing IN. Resample on the successful tick. The repository has a measured changing-input case and a regression test. | Already matches that measurement. Holding the first sample instead would require buffering and would break the regression. |
| 2 | Empty OSR with autopull stalls OUT while the refill happens. The background path runs on other eligible ticks (§3.5.4.2). | No change. A fall-through bypass from the FIFO would change timing. |
| 3 | PULL with autopull leaves a full word alone. It replaces a partly used word. IFEMPTY still tests the threshold. See the archived corner probes A and B. | No hardware change. Preserve these as separate tests because some emulators consume the full word. |
| 4 | Nonblocking PUSH on full drops the word, clears ISR and records RXSTALL. Nonblocking PULL on empty uses X (§§3.4.6–7). | No change. Program blocking transfers when loss is unacceptable. |
| 5 | Concurrent IRQ set and clear resolve to set. All 24 D3E ties measured `001108ff`. The SET and WAIT combinations gave `001108ff` in 12 initially high cases and `00110800` in 12 initially low cases. | Keep the existing priority. All [84 machine rows and 48 host IRQ rows](../experiments/design3/pico/measured/#d3e-counts-and-irq-ties) matched the tested schedule, including 36 machine and 32 host controls. Other relative arrival times remain open. |
| 6 | Ordinary delays start after completion, including a retried operation or untaken branch. OUT/MOV EXEC ignore the parent delay. The child keeps its own. Direct injection is separately selectable. | One optional inhibit as above. Do not apply it to a program's EXEC child. |
| 7 | OUT_COUNT above 32, or SET_COUNT or SIDESET_COUNT above 5, clamp here. The 64 tested OUT_COUNT settings agreed on the observed pins. The Pico W shifted the side-set field at widths 6 and 7. | Validate limits when loading. Keep clipping in E1. Shifting instead would change both the mask and value paths on unsupported settings. |
| 8 | Setting both join bits disables both queues, as specified in §3.5.3 p335. Changing the join mode discards data. Selecting one direction gives a single eight-word FIFO. | No extra storage for normal joining. Avoid the simultaneous setting in portable code. |
| 9 | The extension watchdog takes its vector on a continuing stall after its count expires. | Disable it for the RP2040 behaviour. An unbounded WAIT then stays unbounded. |

### Evidence and outstanding Pico questions

The [board probe and reproduction instructions](../experiments/design3/pico/README.md)
separate model predictions from actual readings. The scripts include a
safety check for the GPIOs and cover both running and stopped machines.
The [single board command](../experiments/design3/pico/BOARD.md)
saves the transcript, board and firmware details, checks 416 observations
and runs 16 timing rounds. Run the [restart and forced NOP
checks](../experiments/design3/pico/TIMING.md) separately.
The [Pico W capture](../experiments/design3/pico/measured/2026-12-22/raw.txt)
has now settled the relative timing. SM0_INSTR released the counter
one clock after IRQ_FORCE in all 16 rounds. Main, C2 and [E1](../experiments/design3/measured)
keep that offset. The same-edge hypothesis in D1 and D2 failed. Of 62
interruption rows, 31 differ from C2 and 18 from D2. Of the four
[interaction rows](../experiments/design3/pico/measured/2026-12-22/pico-2026-12-22-extra.txt)
that distinguish C2 and D2, all four agree with C2. The two-clock and
four-clock feedback predictions agree on 72/72 observations. One and
three clocks miss 12. The restart test resolves only odd parity.

The [third Pico W run](../experiments/design3/pico/measured/2026-12-22/pico-2026-12-22-d3y.txt)
adds 92 observations. E1 matches 72 and C2 matches 53. In the
[six-word program](../experiments/design3/merge/irqwait/shared.pio)
SM1 applies side-set on IRQ WAIT while SM0 writes the same pin and
clears the flag. The Pico and E1 with bit 6 enabled apply side-set
once. Main and C2 repeatedly outvote SM0 until release. **Yes**, an
unattended program using only supported instructions can see this
on either level or direction. A stalled WAIT instruction and an
IRQ WAIT instruction have different side-set behaviour.

All 20 new E1 differences use unsupported side-set counts 6 and 7.
The stored prediction that matches all 92 rows shifts the
`5 − optional` available bits left by `count − 5`, preserving the
low positions. With optional side-set disabled for an instruction the
entire latch stays put. E1 keeps its existing limit of five.

Across [all three files and earlier readings](../experiments/design3/pico/measured),
E1 matches 1,011 of 1,036 rows. Excluding 300 older programs whose raw
printouts are missing leaves 711 of 736. There are 23 discrepancies
at widths over five. Two require a host restart. No tested supported
unattended program shows an E1 difference. Check the
[per-row predictions and readings](../experiments/design3/pico/measured/all.tsv)
for the series, stimulus and conditions. The [interruption rule](../experiments/design3/interruption)
explains why a force can replace a waiting EXEC child while leaving
the normal program's delay intact.

The [full probe record](../experiments/design3/pico/replay.tsv) includes
D1 and D2. Both passed 94 checks on 81 simulated chips, 244,659 replay
clocks each. Adding the SDK
and FIFO probes brings D2 to 102 checks on 85 simulated chips,
247,062 clocks. The [decoder comparison](../experiments/design3/immediate/equivalence.txt)
checks the two implementations with arbitrary state and port values.
These replay totals count simulation only. The independent December 22
TXSTALL capture supplies five rows already included in the table.

The pinned emulator, version 1.4.4, accepts the fields on readback and
does not implement their effect. Its four-word TX queue also cannot
preload the joined-queue test unchanged. Compare supported programs on
the unmodified emulator. Keep the focused disagreements visible.
The repository's broader differential harness separately classifies
later encodings, WAIT on 30/31, conditional PUSH and PULL, background
refill timing, PULL barriers, OUT after stalls, EXEC ordering and
self-executing loops. A classified difference is **not** a passing
cycle comparison.

The captured sticky, remapping, enable, direction, forced delay and
issue-edge cases now have measured values. Open cases include the
exact running restart penalty, the state of a paused IRQ wait if
the flag stays high across re-enable, nested waits, IRQ races beyond
the tested alignments and the general rule for invalid counts or untested reserved
encodings. The two-instruction restart probe cannot distinguish one
lost issue from three. Proofs of the circuit cannot resolve those
remaining questions about the reference chip.

## Program survey

The 101 lines below retain the original classification and separate
earlier fixes from what this experiment adds. A loader or a buffer can
remove a practical limit without changing the instruction set. A
different transceiver, more pins or another simultaneous memory port
requires hardware. A proposal in a cost column has no measured fit unless
a result is explicitly stated.

### Already addressed by the inherited software

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 35 | Earlier | I²C fast mode uses 65 low and 55 high clocks at 48 MHz. Stretching extends the transaction. |
| 36 | Earlier | Standard mode uses 228 low and 252 high clocks. Select the slower profile. |
| 37 | Earlier | I²C setup uses zero level latches, direction changes and external pull-ups. |
| 38 | Earlier | Maple separates level and direction updates with a WAIT. Active highs remain. |
| 39 | Earlier | Wiegand's alternative sends enables on adjacent releasable pads. Provide pull-ups. |
| 138 | Earlier | Concurrent Ethernet uses SRAM receive and an outgoing FCS supplied by the host. A duplex link is required. |
| 139 | Earlier | Burst receive uses the store and hardware restart. Fifteen minimum-size frames at minimum spacing are finite capacity. |
| 140 | Earlier | Lamp commissioning needs a host search over the 24-bit address and real devices that respond correctly. |
| 141 | Earlier | Conditional 1-Wire search costs three machines and an alarm flag. |
| 142 | Earlier | The Classical CAN DLC program accepts all 16 codes. The payload still stops at eight bytes. |
| 143 | Earlier | The 40 MHz I²C timing costs 25 ticks per bit, with zero spare low clocks in fast mode. |
| 144 | Earlier | An I²C register target uses a 256-byte image and auto-incrementing pointer. |
| 145 | Earlier | Two decoder-facing formats cost a different encoding of the same values. |
| 146 | Earlier | The faster 1-Wire command loop accepts a 1 µs recovery interval at the tested phase. |
| 147 | Earlier | The pad analyser uses a registered mask comparison and host bit permutation. |
| 219 | Earlier | Final write NACK detection uses a host check of the last status. |
| 220 | Earlier | The keyboard driver queues 16 changes in host memory. A pulse between polls can still vanish. |
| 221 | Earlier | CAN retries cost host polling and a bounded number of retransmissions. |
| 222 | Earlier | Banked RAM costs one host-selected bank out of 32. Switch only while inactive. |
| 223 | Earlier | Buffered SPI moves 512 bytes each way at 16 clocks per bit. It consumes both store streams. |
| 224 | Earlier | Buffered target I²C covers 24 writes and 24 reads in the cited run. More writes can be acknowledged after space runs out. |
| 225 | Earlier | Passive I²C reserves 1,023 store events. STOP is absent from this record. |
| 226 | Earlier | Two additional Modbus functions require range checks, buffering and a host-side register table. |
| 227 | Earlier | Clause 45 needs an address frame and a data frame. Open drain adds a pull-up and releasable pad. |
| 228 | Earlier | Wiegand 34 needs two 17-bit halves and two parity checks. |

### Slow buses and Ethernet

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 277 | Hardware | Persistent contents require external nonvolatile storage or a persistent host image for reload. |
| 278 | Program | Overdrive needs a second set of 1-Wire slot and reset timings, command-boundary switching and line rise-time tests. |
| 279 | Program | Busy polling needs a read/write output, four reversible data pins and safe direction changes. |
| 280 | Program | Card negotiation and retries need a host procedure-byte parser, divider updates and time reserved for a parity response. |
| 281 | Program | Replace fixed ADB or Joybus replies with command dispatch and preloaded register images. Allow for the shortest turnaround. |
| 282 | Program | Longer pulse and servo sequences need data builders and paced FIFO or store service. Make the footer a parameter. |
| 283 | Program | Use sink enables and a pull-up for memory data. Terminate on deselection and walk the image on erase. |
| 294 | Hardware | **Removed in the two-feature parent** for 48 MHz. The receiver needs its alternate sampling schedule. This experiment demonstrates simultaneous USB and Ethernet traffic on that setting. |
| 295 | Program | A 1,518-byte receive frame needs at least 759 packed halfwords. Our compact sender and independent RX must fit the 1,024-word total. Separate capacities cannot be added. |
| 296 | Program | **Partly removed here.** The [checked receiver](../experiments/design3/overlap/checked_udp.py) checks the destination MAC on pages 9 and 10 before publication. Half-duplex collisions still need carrier monitoring, abort, jam and backoff. |
| 297 | Program | Prequeue the complete transmission or reserve an abort path with a bounded wait and release. A failed queue cannot reconstruct bytes already sent. |
| 298 | Hardware | Two arbitrary full frames contain 3,036 bytes. Even perfectly packed data exceeds SRAM by 988 bytes. Continuous input above the sustained drain rate needs more throughput. |
| 299 | Hardware | Actual reach, line coding tolerances and galvanic isolation depend on the board front end and cable. |

### USB and CAN

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 309 | Program | More low-speed endpoints require another token comparison, data state and descriptor changes. |
| 310 | Program | A full control OUT data stage needs packet staging, duplicate suppression, status sequencing and a request dispatcher. |
| 311 | Program | **Partly removed here.** The [two-chip run](../experiments/design3/bridge) retained DATA0 after a lost ACK, retried it and sent one Ethernet frame. Each extra endpoint needs toggle state and a place to hold the last reply. |
| 312 | Program | **Partly removed here.** Interrupt IN and retry coexist on one programmed endpoint. Two machines handle USB. A 723-clock peripheral register update after configuration trades endpoint zero for endpoint one. Control service during polling would need additional scheduling. |
| 313 | Program | Wait for the status ACK before changing programs. The two-chip run implements that sequence once. Supporting further requests during service would require retaining endpoint zero and buffering token comparisons. |
| 314 | Program | Stage each packet before publication and reserve a queue entry per live request. Drop invalid requests before they can consume a valid one. |
| 315 | Program | Reserve store slots explicitly and bound unrelated traffic. The network receiver in the two-chip run reserves all 1,024 words. There is no competing SPI or arbitrary store traffic during report service. |
| 316 | Program | Full-rate EOP sampling costs a cycle-sensitive loop or another observer. Check both SE0 duration and the terminal J. The dedicated report receiver rejects a substituted K. |
| 317 | Program | **Partly removed here.** The [full-speed startup](../experiments/design3/boot) uses four machines and 1,006 store words. It resets one known device, sends SOFs, verifies both descriptors, assigns an address and selects a configuration. The [two-chip run](../experiments/design3/bridge) continues with seven polls, two new network reports and a retry. A bad startup requires a new setup. No hub, arbitrary descriptor parser or general host scheduler. |
| 318 | Hardware | Supply host power, bias, protection and suitable differential signalling. Digital packet checks cannot certify electrical compliance. |
| 327 | Program | Select a mixed-ID receiver or the existing error profile. Combining every feature needs a new instruction and machine allocation. |
| 328 | Program | A reduced-rate FD trial needs a new parser, phase-dependent timing, payload buffering and FD-specific checksums and stuffing. No line-rate result is claimed. |
| 329 | Hardware | Higher physical rates require adequate transceiver delay, bus length and sample clock margin. |
| 330 | Program | Filter IDs before publication, preserve ACK of good traffic and drain accepted data to the store. The same machines cannot spend those clocks on unrelated work. |
| 331 | Program | Recheck the line just before start, synchronize on edges and budget the sample-to-ACK loop at the chosen baud rate. |
| 332 | Hardware | A 48 MHz tick is 20.83 ns. Exact arbitrary-phase edge placement needs sub-cycle capture or another timing circuit. |
| 333 | Program | Count dominant and delimiter runs, add an overload and passive-transmit state, and budget host counter updates before the next frame. |
| 334 | Program | Mark the end of arbitration explicitly. Keep comparing transmitted and observed bits through the last required EOF bit. |

### Serial targets, debug and capture

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 344 | Program | A faster SPI target needs preloaded first data, pipelining or unrolled final bits. Measure both selection and release at each phase. |
| 345 | Program | Add SWD response states for WAIT, FAULT and recovery plus a store-backed register map. |
| 346 | Hardware | Access to actual CPU state requires a real debug connection. |
| 347 | Program | Retarget the test state machine's TCK mapping and reserve a spare pin or machine for reset. A synchronous observer has finite latency. |
| 348 | Hardware | Actual boundary-scan cells and an asynchronous reset must be wired into the circuit. |
| 349 | Program | Additional compact test-port commands need a selection table, pause handling, rearming and bidirectional turnaround. |
| 350 | Program | Store-backed capture trades sample rate for depth. The inherited 40 MHz example stores 1,024 × 16 bits at 8 MS/s. |
| 351 | Program | Split visible signals across synchronized samplers or alternate sample clocks and reconstruct on the host. This costs machines and FIFO space. Extra physical signals require extra pads or an external multiplexer. |
| 352 | Hardware | Unbounded raw capture, guaranteed sub-clock pulse detection and zero-delay input synchronization all exceed existing resources. |

### Resources and host interface

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 362 | Hardware | A fifth simultaneous machine needs another execution path, register file, instruction store and arbitration input. A 32-word local image still uses five-bit targets. The compact USB endpoint uses two machines at the price of a narrower role. |
| 363 | Program | With [fair order](../experiments/design3/fair) and an idle host, budget 99–100 clocks alone or up to 397 including contention from other machines. The report bridge exploits the time occupied by its header. |
| 364 | Hardware | Four words per direction or eight joined match the reference shape. One extra independent 32-bit entry in each direction for every machine costs at least 256 storage bits plus selection. Use the existing forward links when possible. |
| 365 | Program | Complement, decrement and complement implement an increment. A lookup needs both queues. Match registers, side-set and synchronized helpers save instructions at the cost of fixed routing. |
| 366 | Hardware | The parent adds a second registered match. General arithmetic, a third independent comparison, another scratch register or arbitrary edge capture need more datapath and feedback. A third mask and value alone require 32 bits. |
| 367 | Hardware | The CRC engine can change seeds and polynomials, with only one live accumulation. A second live 32-bit state costs at least 32 bits and update logic. The archived dual design missed setup by 2.95–3.99 ns. Our bridge orders the checks. |
| 368 | Hardware | Simultaneous independent hardware coding policies require a second configuration and routing. Precompute a known frame or synthesize waveform timing on another machine. Stuff bits still consume time. |
| 369 | Hardware | **Partly removed here.** All three output fields, reserved MOV op 3 and forced-delay treatment are selectable. C2 and E1 keep the measured one-clock issue offset. D1 and D2 failed that test. Neighbouring IRQ blocks and indexed RX FIFO reads remain outside the RP2040 target. The board probes above distinguish the cases that the reference leaves open. |
| 370 | Hardware | A faster guaranteed rate requires new placement, extraction and checks at the relevant corners. The target stays 20.833333 ns. |
| 371 | Hardware | Releasing one of the seven dedicated PIO outputs or accepting 5 V takes a new pad cell or external level translation. A program cannot control a pad before reset releases. |
| 372 | Program | Allocate whole pin windows and stop writers before remapping. Sticky mode extends ownership past disable. Clear it or restart the writer first. No interlock prevents bad allocations. |
| 373 | Hardware | SRAM holds 1,024 halfwords and has one port. Initialize before reading. More ports, automatic clearing or byte lanes each require new hardware. |
| 374 | Program | Use a read-modify-write for byte updates, pack two halfwords per wide word and split an empty-looking full ring into two nonempty spans. This costs transfers or a host bookkeeper. |
| 375 | Hardware | Four clocks for lookup, two for addressed writes or narrow TX, one free clock for RX. Reducing native latency or freeing queues simultaneously needs more paths or ports. |
| 376 | Program | Throttle polls and leave bus gaps for the store. Wait for the last FIFO transfer and drain pending lookups before restart. This trades latency for known ownership. |
| 377 | Hardware | At 48 MHz, SPI reads are limited to 6 MHz, filtered writes to 8 MHz and clean writes to 12 MHz. A shorter filtered chip-select gap needs new sampling logic. |
| 378 | Program | Batch writes or use the custom four-line FIFO mode. A fixed-format quad controller may need external glue. |
| 379 | Hardware | Use five chip clocks per half-period for isolated corrupt samples. Stronger guarantees require different filtering or physical conditioning. |

### Held-out cases and electrical boundaries

| Line | Verdict | Cost or remaining condition |
| ---: | --- | --- |
| 391 | Program | Combine an exact stall threshold, a preloaded ROM table, FIFO peek or a repeated constant, and pin separation for the tag reader. Check each budget independently. |
| 392 | Program | Prequeue short answers, spend another machine on status and allow wait states for a lookup where the bus permits. |
| 393 | Hardware | Two active edges per 33 MHz clock alone require 66 MHz. A 320 Mbit/s link and unconstrained asynchronous edges need a faster sampler or separate interface. |
| 394 | Program | Additional infrared envelopes, tag encodings and command reception require timing tables and pulse classification. A nonresponding physical tag also requires a board investigation. |
| 395 | Hardware | The exact audio half-period needs a compatible source such as 24.576 MHz. Fractional division on this clock introduces jitter. |
| 396 | Program | Sustained audio needs a refill budget. Miller and Morse need phase or unit estimation. Longer remote-control words need count and format selection. |
| 397 | Hardware | Simultaneous exposure of a 29-line interface needs more pins. Multiplexing also needs latches and control phases. |
| 398 | Program | The 4 MHz parity-checked RAM profile can add other instructions by paging. Detect BREAK, verify stops and bound a stopped clock with a watchdog. |
| 399 | Program | Existing table playback saves refills. Century, zone, leap and correction events need more table data and a time reference. |
| 400 | Hardware | A five-sample vote at 10 Mbit/s needs at least 50 MS/s. One machine samples at most 48 million times per second. |
| 401 | Program | Count start pulses, dispatch special cases and budget checksum and light-gun responses separately from normal data. |
| 402 | Hardware | Dedicated PIO outputs 8…10 and 12…15 cannot float. Pad 11 outputs MISO. Move a signal to a reversible pad or add external drivers and feedback. |
| 403 | Program | On a pulled-up compatible wire, send lows as direction bits. Include idle and turnaround and measure the rise time. |
| 404 | Hardware | A sink cannot generate the active high required on a pulled-down wire or produce the correct CC line levels by itself. |
| 405 | Program | Where the logic input allows a pull-up, switch the control-side output to direction writes. Recheck inactive levels at the transceiver. |
| 406 | Program | Keep arbitration and immediate responses resident. Page at quiet boundaries or use another machine for role changes. |
| 407 | Program | Dispatch memory commands into separate pages, walk ranges for erase and keep verification state and counters. Real protection and nonvolatility need suitable hardware. |
| 408 | Hardware | Coils, optical transducers, isolation, differential levels, termination, power and voltage conversion belong to the electrical interface. |
