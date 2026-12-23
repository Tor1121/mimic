# Independent review of Mimic held-out rounds 4 and 4B

**The evidence supports all eight frozen verdicts.** XMP qualifies for round 4. IEC, MIPI RFFE and FSI qualify for round 4B. No verdict relies on a later diagnostic, an opposite-role success or a judge outage.

| Round | Speaks it | Speaks part of it | Does not fit | Not done |
|---|---:|---:|---:|---:|
| 4 · infrared | 1/4 | 0 | 0 | 3/4 |
| 4B · wire | 3/4 | 0 | 0 | 1/4 |

There were **91 passes, 15 strict infrared comparison failures and no skips** across 106 delivered tests. The continuous replay agreed on 272,136,176 clocks. The original Humax order exposes a recorder lifetime issue, preserved below. The two judgement calls are XMP's documented bracket syntax and IEC's distinction between line assertion and numeric byte bits. PXX1 stopped at an incomplete specification. The separate 30-file experiment recovered Humax at both clocks, with different values on every mutation. It leaves the frozen score intact. The principal provenance gap is the absence of a complete timestamped dispatch and chat record.

All work was read-only with respect to the submissions and registered evidence. The review and new logs were written outside the checkout. Relative links below resolve from the report directory in the workspace or the extracted evidence package.

## Round 4 · Infrared

**1/4 Speaks it, 3/4 Not done.** The three failures have no qualifying subset and give no necessary hardware bound. I counted only complete presses from the delivered tests. Times are approximate writer estimates.

| Original delivery | Writer | Independent | Organiser | Evidence supports it? |
|---|---|---|---|---|
| [Epson, a5899c2](https://github.com/Tor1121/mimic/commit/a5899c22b7278f690e59b9200bade6684861bf95) · #173 · 10m | Not done | Not done | Not done | Yes, both programs blank |
| [Xiaomi, d6fb626](https://github.com/Tor1121/mimic/commit/d6fb62651c2a4b2be866a77c89fc610514fb9600) · #172 · 7½m | Not done | Not done | Not done | Yes, both programs blank |
| [XMP, f9badb4](https://github.com/Tor1121/mimic/commit/f9badb44844fadafc1ad5f3b7f284db5366e5f52) · #174 · 15m | Speaks it | Speaks it | Speaks it | Yes, with documented sequence delimiters |
| [Humax 4Phase, 219a2bd](https://github.com/Tor1121/mimic/commit/219a2bdac09b2f1101c374de507c21df0b39e026) · #171 · 9m | Not done | Not done | Not done | Yes, both programs blank |

### What reached the judge

The four test suites use the chip's dedicated outputs. Pads 12 and 13 are envelope and carrier respectively, reversed for XMP. Pad 14 signals completion. Sim records the output on every model clock including setup. The tests measure from the first mark up to the leading edge of DONE, preserving the final dark interval. Epson consumes blocks before clearing their traces. Humax copies the three pad bits before clearing. Xiaomi slices the two recorded waves at those physical boundaries. XMP discards only pre-press idle and the completed state, then groups consecutive joint levels. No expected timing supplies a gap. No test drives the transmitting pad, repairs a sample or selects a successful fragment. The earlier single-frame diagnostics disclosed in reports are outside the evidence counted here.

The tests compare envelope and modulated carrier against the formula separately from Java. My recheck inverted the integer runs to inspect both frames and, for Epson, the ending. The integer conversion rounds nearest with half up. Measured frequency uses chip Hz times the number of within-mark rise intervals divided by the clocks they span. I recomputed the integer argument per capture. XMP's checked seven periods per mark span 737 ticks at 4 MHz, scaled by ten at 40 MHz. Other tests print the actual counts and spans. The retained files are the generated judge inputs and streams. The full in-memory per-clock IR arrays are transient in the unchanged tests.

All **54** delivered input files were independently judged at their own measured frequency with Java 21. Each invocation exited 0 with empty stderr. A blank below means exactly one LF on stdout. A blank original provides no positive reading whose loss could establish a successful control. The tests used ordinary SPI at chip clock/8 for setup, without mid-press service. No IR case used hardware CRC, PIN_MATCH, addressed PIO store access, pages or four-line FIFO.

### Epson

Decimal (D, S, OBC, T1, T2, F1, F2) inputs were **(211,155,7,0,0,3,0)**, **(246,22,21,2,0,1,2)** and **(140,173,37,1,1,0,1)**. At 40 and 8 MHz I found 90 alternating runs. Two holds precede one release. The 577 µs unit, 4/1 leader, low dibit first order D, T1, OBC, T2, S, two-bit complemented F1 and F2 at release, and 75/75/250 ms final spaces match the IRP. Original envelope errors are zero clocks. The phase-reset 38.4 kHz carrier is gated at each mark with at most half a clock of edge rounding. The shortest press is 474.433 ms, about 2.108 presses/s before rearming.

SM0/1 use 28/26 instructions. The oscillator reads the internally looped envelope with synchronization bypassed on that input. The host precomputes symbol length flags and six joined-TX words. PC 26 sets Y to zero instead of copying X, shortening two-unit data marks while keeping spaces and inputs. **Six originals and six changes were blank**. The six failures are external comparisons. **Other role** — SM2/3 use 5/12 instructions, carrier detection, a watchdog and 90 RX-stream halfwords. The host recovered all original tuples and different tuples on all faults. Its final silence observation is a timeout.

### Xiaomi

Decimal (D,F) inputs were **(235,32)**, **(207,251)** and **(236,90)**. At 40 MHz the two 30 ms extents contain 48 runs. Each starts with 1,000/580 µs. The ten MSB-first dibits use a 580 µs mark and 2–5 units of 290 µs low. XOR of the four nibbles gives 7, 7 and 13. Both extents, including the trailer and measured residual gap, have zero error. There are 534 carrier pulses and 510 measured periods of 1,111 or 1,112 clocks. This demonstrates 33⅓ frames/s during a press.

SM0/1 use 27/3 instructions. The host packs D, F, XOR and the gap count into one FIFO word. Six shifts replace one instruction, expanding SM0 to 32 and exchanging D and F. The program-derived wrap top moves from 21 to 26, which explains the change to EXECCTRL and longer setup. Payload, checksum and total gap budget remain unchanged. **Three originals and three controls were blank**. The local swap is insufficient evidence of external rejection. **Other role** — The 20-instruction SM2 samples the looped-back envelope, and the host checks the XOR. Both frames yielded the original pair or the reversed pair as appropriate. This assumes demodulated input. No store is used.

### XMP and the input wording

Decimal (F,D,S,OEM) inputs were **(48639,96,92,159)**, **(21731,98,78,51)** and **(11506,89,14,210)**. I accept the bracketed results under the registration. The brief requires positive integer microseconds alternating on one whitespace-separated line, the full signal, measured frequency and the exact strict command. It does not say “numbers only” or require a single undivided sequence. The pinned [description](meta/help) explicitly permits enclosing individual raw sequences in brackets, and [strict help](meta/options) requires exact intro and repeat matching. Brackets convey the boundary to the parser. They change the interpretation of the same samples, so the distinction matters. A digits-only interpretation would leave XMP without a qualifying reading, but would add a restriction the brief never states.

At both 4 and 40 MHz, every original and control has 72 numbers. The test chooses the **first maximum measured space** before checking the split index. This is duration 36 for all 12 presses. Stripping the four delimiter tokens and restoring single spaces recovers the complete flat line byte for byte. The two equal longest gaps are 80,400 µs on originals and 60,300.5 µs (60,301 rounded) on faults. Neither payload nor expected frame size selects the split. Each original half-frame has eight MSB-first digits plus trailer. I checked both zero-mod-16 sums, split S, fixed 0xF digit, OEM and D, toggle 0 then 8, 16-bit F, the exceptional 1,449 µs digit 5, 210 µs marks, 13,800 µs midpoint and final spaces. Original timing matched exactly. The measured carrier was 37,991.859 Hz, passed as 37,992. The fastest complete press was 248.586 ms, about 4.023/s before rearming.

All **12 flat** calls were blank. The **six grouped originals** each returned exactly one XMP line with all four correct fields, including OEM. The **six grouped mutations** returned only LF. The changed TX instruction at PC 15 cuts a delay from 3 to 2, changing spaces from 4G to 3G+2 ticks at 4 MHz without changing any of the 36 wide command words. Loss occurs at the strict external comparison. See [all readings and split checks](xmp/read.log). This rule came with the original submission and is separate from the later fixed-gap experiment.

SM0 uses 20 instructions and 72 streamed TX halfwords. **Other role** — SM1 uses nine instructions and streams 288 carrier-low counts to store at 128–415. The host reconstructs both frames, validates checks and recovers all three inputs at both clocks. Its roughly 32.768 ms timeout cannot independently measure the entire tail.

### Humax 4Phase

Decimal (D,S,F) inputs were **(20,27,50)**, **(23,62,70)** and **(44,30,106)**. At 40 and 5.6 MHz the envelope has two 95 ms extents. Each contains 48 cells of 105 µs followed by 89,960 µs silence. I checked the leader, four dibit patterns, MSB-first D6, S6, T2, F7 and complemented low F bit. T goes 0 then 1. The frame rate is 10.526/s. Original envelope errors are zero clocks. The gated free-running carrier has 714/716-clock periods at 40 MHz or exactly 100 clocks at 5.6 MHz. The worst period error at 40 MHz is 1.7143 clocks.

SM0/1/2 use 31/2/9 instructions for symbol dispatch, oscillator and paired gating. The host loads two words. Redirecting PC 3 maps data dibit 11 to 00 while preserving the fall-through leader. **Six originals and six controls were blank**. The nonblank parser branch remains unexercised. **Other role** — SM3 uses five instructions, two 24-bit pushes per frame and no store. Envelope loopback recovered both frames, including different tuples for the faults. It does not time the final silence. The replay-lifetime issue below is independent of these blank readings.

## Round 4B · Digital wire exchanges

**3/4 Speaks it, 1/4 Not done.** No partial verdict or hardware exclusion. Byte values below are hexadecimal, except PXX1 model IDs. Each row links to the original delivery. Elapsed times are the writers' estimates.

| Original delivery | Writer | Independent | Organiser | Evidence supports it? |
|---|---|---|---|---|
| [iec, 5bf4e0d](https://github.com/Tor1121/mimic/commit/5bf4e0df2a59e3e59b9f0b59358b0123a85a55dd) · branch · 6m 38s | Speaks it | Speaks it | Speaks it | Yes, under the serial-bit interpretation below |
| [mipi_rffe, 228c2da](https://github.com/Tor1121/mimic/commit/228c2dad47139f53c1a5f4682694218042730512) · #170 · 5m | Speaks it | Speaks it | Speaks it | Yes, through bus park |
| [fsi, 677c306](https://github.com/Tor1121/mimic/commit/677c306b538c40cc2617e8b6ed0570c3dbe01751) · branch · 7m | Speaks it | Speaks it | Speaks it | Yes, on an established link |
| [pxx1, ce27700](https://github.com/Tor1121/mimic/commit/ce27700ffe04baca9058a6170aae5b75a55d6f3e) · #169 · 1m | Not done | Not done | Not done | Yes, incomplete wire reference |

I independently ran the adapter on **33 complete binary captures**. The 15 scored originals, 15 mutations and three reverse-role FSI exchanges reproduced both output streams byte for byte. I compared the binary hashes and verbatim readings to the writers' reports, matched the archived files, and checked the data against edges from the binaries. The [wire log](meta/wires.log) records the calls, ACKs, parity, CRC fields and readings. The registered adapter transposes one byte per sampled clock into channel planes. It supplies no protocol values. All unused bits were zero. No scored 4B program required store streams, addressed access, pages, PIN_MATCH or four-line FIFO service.

### iec

The first three bytes were **79 3A 9A**. At both 40 and 48 MHz, DSView bound raw 28 and 61 to LISTEN 8 and SECOND 1 under ATN, followed by the seeded byte with EOI. All six controls read **86 C5 65** in the same final frame. Controller PC 12 removes the payload complement before shifting to open-collector output enables. The tests require the original payload assertion to reject that reading and the same comparison to accept the complement, with both command frames and EOI intact.

The supplied reference calls asserted lines true/1 (§1.2). It does not explicitly map the numeric bit to an assertion in a byte slot. Section 5.2 also uses inconsistent edge terminology but describes CLK going from asserted to released. I accept low-true handshakes with byte bits sampled LSB-first at the rising voltage edge, high = 1. This reconciles that transition with the mandatory decoder's command labels. The report retains the opposite-polarity development miss D7 9E 86. I did not recreate that earlier program. No inversion occurs in the delivered capture path.

The controller and listener run on separate pads of one chip, with ideal pull-ups and low-only drivers. The low four bits of every pre-edge `sim.inp` sample cover setup, transaction and readout. Only the ownership check delays the output-enable trace by one tick. Tests exclude overlapping DATA drive, keep SRQ released, and check every bit and ACK. I confirmed 199,616 and 234,816 samples. Attention response takes 10 µs, non-EOI starts follow ready by 80 µs, and the EOI response begins after 225 µs and lasts 80 µs. CLK low is at the 70 µs limit, with 60 µs setup and 60 µs valid. ACK follows each byte by 30 µs. The full exchange is 4.230 ms at either clock, about 7,692 bit/s within a byte.

SM0 uses 26 instructions and SM1 uses 31. SPI at clock/8 loads the three talker words and listener command pair. No service occurs during the 4.4 ms run. No hardware CRC or store is used. **Other role** — The listener gates reception on the command pair, acknowledges EOI and the frame, and returns 6128 and the actual byte, including the changed bytes. This covers one open channel and one final byte, with no TALK turnaround, file operation or recovery claim.

### mipi_rffe

At 40 MHz the three writes to slave 5, register 12 were **74 F3 7F**. Master PC 11 replaces the inter-frame NOP with OSR inversion. The same queued words gave **8B 0C 80**. The test first requires a valid register write, the exact class and interval sequence and class 13 data alternatives. Only the comparison of the read byte against the request is caught as a rejection. All six streams included class 12 BP (printed “Bus Pack”).

I checked both resolved lines and the separate OE files, 13,654 samples each. SSC rises at 13,097 with SCLK low. Falling edges give MSB-first 0101, 010, 10010, parity 0, then eight data bits and parity 1, 1, 0 respectively. Both frames have odd parity, including on the mutations. Zero is driven for park and DATA is released on the fall at 13,567. The pinned subset says the write peer ignores park. Ten chip ticks per half-cycle yield 2 MHz, 470 clocks or 11.75 µs from SSC to release.

SM0 uses 21 instructions and a one-bit CRC initialized to one for odd parity. Single-line 5 MHz SPI takes 12,768 setup clocks plus one 336-clock FIFO write whose tail overlaps launch. No refill or other host intervention follows. **Other role** — A separate 32-instruction SM0 receives the original trace unchanged, stays high impedance, and uses PIN_MATCH, CRC and an addressed store write. Only word 18 of 32 changes to the received value. No general slave or RF behavior is established.

### fsi

At 40 and 48 MHz the slave-0 absolute byte write to 0x012345 carried **33 AC C9**, with CRC nibbles D B B. Request PC 8 discards 23 bits instead of 24, sending **19 56 64** with fresh, valid CRCs 6 D 5. The identical DSView comparison locates the request data at its own edge span, accepts the shifted byte and fails specifically at the original write byte. A good ACK alone cannot satisfy it.

The captured bytes are the resolved DATA and CLK levels over all 604 clocks. I read active-low DATA at the 84 falling edges, four clocks apart. The 41-bit request contains start, 2-bit ID, opcode 100, write 0, 21-bit address, byte DS 0, eight data bits and CRC-4. The remainder including start and CRC under polynomial 0b10111 is zero. I checked 16 echo slots, two released slots, the nine-bit ACK with CRC 2 and 16 send-delay slots. The peer checks the observed header and CRC and has no expected payload. Ownership checks exclude simultaneous driving. The 336 active ticks give 10 and 12 MHz, respectively.

SM0/1 use 30/22 instructions and a shared width-four CRC. The direct host preloads the header and unshifted byte, then reads status, reply and residue after completion. There is also a separate 5 MHz SPI test, three invalid-reply checks and no store use. **Other role** — The separate 24/26-instruction slave accepts the three peer writes at 2.5 MHz on a 40 MHz chip and drives only the ACK. Its three 1,610-sample DSView records are separate. A corrupt command elicits no drive. Link initialization, retries and absent-response timeout handling remain outside this exchange.

### pxx1

The three model IDs are **55, 22, 62** decimal. Native load succeeded with one channel. In the four verified files, `pxx1.cpp:142–168` resets the CRC, emits sync, and protects the model ID first. `pxx1.h:39–53,164–168` starts at zero, indexes `crc16tab_1189` at line 48 and sends the resulting CRC high byte first. The initial lookup already requires entry 55, 22 or 62. The differently named declaration at line 52 supplies no entries. `crc.cpp:21–36` lists the second and only other occurrence at line 25 as a pointer. Its concrete arrays are eight-bit tables. Neither `pxx.h` nor `pxx1.cpp` supplies the missing definition.

The byte update says how to use an entry. It does not define any entry or a generation convention for the numeric suffix. The included header is outside the permitted set. I neither fetched it nor inferred a table. The [symbol audit](meta/pxx1-wire.txt) supports the stop. There was no program, opposite-role experiment, pin trace, judge transaction, control, test, missing-judge probe, replay or measured rate. This reflects the registered source set and says nothing about chip capacity.

## Test outcomes and Verilog replay

Each model run and each recorder run used a new pytest process per delivery, from the repository root with fresh output paths. I used pytest 8.4.2, PyPy 7.3.19 (Python 3.11.11) for IR, CPython 3.12.14 for wire tests and the registered native CPython 3.12 runtime for DSView. The IR test interpreter differs from the CPython reported by the Xiaomi and XMP writers. The Java judge, inputs and required commands were unchanged. I built the existing replay target with Verilator 5.049 devel. No edits to submissions, recorder, model or RTL were required.

The counts below separate assertion outcomes from hardware comparisons. Pass/fail applies to both standalone and continuous runs. The replay links give one line per test. There were **zero skips, zero excluded models and zero continuous Verilog differences**. PXX1 had no test to skip.

| Delivery | Model pass/fail | Replay nodes | Chips | Clocks | Absent judge | Empty decoder directory |
|---|---:|---:|---:|---:|---|---|
| [Epson](epson/model/log) | 13/6 | [19](epson/replay/nodes.tsv) | 12 | 137,249,348 | [Error](epson/absent/log) | — |
| [Xiaomi](xiaomi/model/log) | 7/3 | [10](xiaomi/replay/nodes.tsv) | 6 | 14,798,256 | [Error](xiaomi/absent/log) | — |
| [XMP](xmp/model/log) | 18/0 | [18](xmp/replay/nodes.tsv) | 12 | 61,509,368 | [Error](xmp/absent/log) | — |
| [Humax](humax_4phase/model/log) | 12/6 | [18](humax_4phase/continuous/nodes.tsv) | 12 | 55,806,720 | [Error](humax_4phase/absent/log) | — |
| **Round 4** | **50/15** | **65** | **42** | **269,363,692** | 4 errors | — |
| [iec](iec/model/log) | 12/0 | [12](iec/replay/nodes.tsv) | 12 | 2,606,592 | [Fail](iec/absent/log) | [Fail](iec/empty/log) |
| [mipi_rffe](mipi_rffe/model/log) | 9/0 | [9](mipi_rffe/replay/nodes.tsv) | 9 | 123,696 | [Fail](mipi_rffe/absent/log) | [Fail](mipi_rffe/empty/log) |
| [fsi](fsi/model/log) | 20/0 | [20](fsi/replay/nodes.tsv) | 20 | 42,196 | [Fail](fsi/absent/log) | [Fail](fsi/empty/log) |
| pxx1 | — | 0 | 0 | 0 | — | — |
| **Round 4B** | **41/0** | **41** | **41** | **2,772,484** | 3 failures | 3 failures |
| **Combined execution** | **91/15** | **106** | **83** | **272,136,176** | **7 probes** | **3 probes** |

I selected a positive comparison in each runnable delivery, using the first case or stopping after the first failure. With a nonexistent jar the IR fixtures errored at file access. With the adapter absent the three wire comparisons failed on the missing executable. With the working adapter retained and DECODERS pointing to an empty directory, each native load failed and pytest reported a nonzero subprocess. All ten probes returned pytest status 1. None count as controls. A genuine control needs a successful process, a correct original and loss of that reading for the same input.

### Why the original Humax run differs

The [default log](humax_4phase/replay/log) and [node table](humax_4phase/replay/nodes.tsv) show 6 passes and 12 failures, 24 simulator instances and 55,806,720 recorded model clocks. Six are the same judge failures. Each of the other six is a receiver readback node, with two fresh RTL processes and 3,360 recorded clocks per pair. The first reported difference is always **clock 0, RTL 0x0000 versus model 0x4000**, the asserted DONE output. These processes exit at the mismatch. The recorder counts attempted model clocks, so their entire readback cannot be called matched.

In `test_humax_4phase.py:166–194` the module-scoped fixture retains hosts for both programs. The pad test runs first. In `verif/replay/recorder.py:123–146` the hook closes and forgets each RTL process at the end of a test call. Reading a surviving host then pairs a post-press Python model with a new reset RTL instance. This explains all six extra failures. The default aggregate is [106 nodes, 95 RTL instances](meta/default.tsv) with six differing nodes. It has the same count of model clocks.

I explicitly selected `test_receiver`, `test_pads`, then `test_judge` in one [unchanged pytest run](humax_4phase/continuous/log). Readback now occurred before teardown. The 40 MHz pairs saw 16,182,400 clocks each and the 5.6 MHz pairs 2,419,840 each. The remaining assertions took no more model steps. The same 18 nodes yielded 12 passes and six judge failures, all 12 capture files unchanged. Other deliveries either finish their host activity within the first node or consume saved data later. I counted each chip once in the [continuous aggregate](meta/continuous.tsv). This checks external outputs, enables and host reads at the core interface. It does not establish internal-state identity, physical timing, optical range or interoperability with real devices.

## After the round, not scored

**The single precommitted diagnostic rule reproduced all 30 reported outcomes. Only Humax produced named readings.** It changes no delivery verdict.

The [Git chain](meta/history.log) runs from the archive at 19:20:16 UTC on December 22 to `5956684` at 19:20:30, which added only the gap rule, then `97c161d` at 19:40:19 freezing the verdicts, then `2c5a122` at 19:41:57 appending the unscored section and three evidence files. The archived time record names `97c161d` and places the diagnostic at 19:40:35–19:40:57. This establishes the Git order and consistency of the timestamps. Git cannot rule out unrecorded invocations.

I used only the fresh, byte-matched flat test files. I closed a group immediately after every even-numbered duration of at least 5,000 µs, keeping the entire space. I closed any remaining group at EOF and placed all groups on one line. Removing the delimiters and their separating spaces restored all 30 files exactly. No alternative split was tried. I compared all 30 grouped files, all 60 raw output streams and every row of the results table with the pinned archive. The [per-file ledger](meta/after.tsv) records the frequency numerator factors and denominator, integer argument, cuts, file hashes and escaped stdout. Every invocation used the same command with the exact protocol and that capture's measured frequency.

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol "$name" --frequency "$hz" --input "$file"
```

The frequencies below are in seed order. A pair gives original/control Hz. All 30 processes returned 0 with no stderr, ambiguity or additional reading.

| Protocol and chip MHz | Measured gaps used, µs | Hz pairs for i = 0, 1, 2 | Result |
|---|---|---|---|
| [Epson](epson/diagnostic.log) 40 | 75,000 / 75,000 / 250,000 | 38400/38400, 38400/38400, 38400/38400 | 3 blank / 3 blank |
| Epson 8 | same | 38400/38402, 38401/38402, 38401/38402 | 3 blank / 3 blank |
| [Xiaomi](xiaomi/diagnostic.log) 40 | twice 11,600, 9,280 or 11,020 by seed | 36000/36000, 35999/35999, 35999/36000 | 3 blank / 3 blank |
| [Humax 4Phase](humax_4phase/diagnostic.log) 40 | 89,960 / 89,960 | 55999/56001, 56002/56000, 56000/55999 | 3 correct / 3 different |
| Humax 4Phase 5.6 | same | 56000/56000, 56000/56000, 56000/56000 | 3 correct / 3 different |

At both clocks Humax returned (D,S,F) **(20,27,50), (23,62,70), (44,30,106)** and on the faults **(20,24,50), (20,2,64), (32,18,10)**. The actual named lines start with a tab and end in LF. They contain no `beg`, `end` or `reps` metadata, which the submitted Humax parser requires on nonempty lines. The experiment establishes the direct readings only. The original test supplied flat input and still fails. Epson and Xiaomi have repeat-only starts with empty introductions. This one split did not deliver a positive result for either, and their blank controls still establish no loss of a reading.

## Chain of evidence

I worked in a clean, detached checkout of `Tor1121/mimic` at `2c5a1223f7412c109cdc0ca823323f6461c44231`, the fetched `heldout/round4-draw` tip. I used the registrations, briefs, original submissions, pinned sources and independent measurements to assess the cases. I then checked against the result pages and archived evidence. The requested replay README itself discloses aggregate counts and the Humax issue, so this was a fresh reproduction with those facts visible. I did not contact writers, use prior chats or inspect decoder implementations.

### Registration and draw

* GitHub records #9 merged at 2026-12-09 05:31:30 UTC, #138 at December 19 04:52:05 UTC, and #153 at December 20 03:41:34 UTC. All are ancestors of the fetched main tip `6034bc5`. Both registrations came in #138, head `98cfb5e`, merge `7fa7aafc94d5c38daa1d4583ac8f4a63f77adbc7`. Git's committer time is one second earlier than the GitHub event. The #153 guidance was below the freeze line. Neither it nor the draw or later results changed any byte through the Results headings (10,476 and 10,412 bytes). All 13 registered held-out files and the #9 sigrok inventory match. The entire held-out subtree was unchanged from #138 to the main tip used for the draw.
* The fresh quicknet response was byte-identical to the archived 209 bytes. Chain `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971` gives 1692803367 + 3 × (35045812 − 1) = 2026-12-22 12:00:00 UTC. I checked the release archive digest for dee 0.0.21, used a fresh configuration and ran its verifying client in JSON and long modes. Both succeeded on that chain and round. The signed output, public key, scheme and verified JSON agree. SHA-256 of the signature bytes gives the seed `e3f051a2aedb8a66ebdc85d8637f8b77c89869cb24ed161d5ea33eff1cfe1870`. The signature check is separate from that digest check.
* Both registered inventory checks passed. The XML has 194 binary, 16 four-way and seven sixteen-way entries. The 23 nonbinary entries form seven tables. Excluding Grundig and Nokia leaves five. DSView counts were 150 → 86 logic → 78 after utility/example exclusions → 19 outside the earlier 131 → five after the 14 exclusions. I independently ranked the exact keys by SHA-256 of lowercase seed text, colon and key without a newline. The ordered pools were **Epson, Xiaomi, XMP, Humax 4Phase**, then DirecTV_P0, and **iec, mipi_rffe, fsi, pxx1**, then c2. Both scripts and both published draws agree. The fifth names stayed out.
* The frozen base is `ae2ad2d47c53db8e519b83241db508e46aecd1e6`. All eight regenerated prompt byte strings, including their final newlines, agree with the prompt commit `3be6fb8`, the hash manifest and the per-run ORGANISER files. The 4B reports also include all four exact prompts. The draw commit at 18:45:38 UTC precedes the delivery commits at 19:00:35–19:12:28. The six GitHub drafts target main and match their fetched heads and named branch tips. The other two writers delivered branches only, a departure from the requested draft workflow. Their exact commits are available. No scoring rule disqualifies a branch with a verifiable delivery.
* All eight original commits have the required single parent. Each diff contains only additions in its assigned directory, four files each except PXX1's report. All 29 files match the original blobs, archive `95f7187` and review checkout. The prompt predates each archive addition. I recomputed both SHA-256 groups in basename order with NULs after each name and contents, at the base, registration, main, draw, archive, review tip and all eight heads. All matched the following values.

| Group | SHA-256 |
|---|---|
| 11 Verilog files excluding RM_ names | `63bd79ec47c674b5bfd6ae36aff11f3fb19dde24020c3a052c523fd2d5053559` |
| asm.py, isa.py, model.py, store.py | `cc0e2f8523469bb1dac576c2ddb8805e69779be13d781def7da99a3bd9ce8ba4` |

The archive paths let the tests run unchanged in the requested checkout. The full RTL tree, Sim, host, SPI, register definitions and recorder also match the writers' base. I found no recorded prior attempt at a selected wire definition. The earlier Epson RTC is an I²C device. Commodore GCR concerns disk encoding. Parallel IEEE-488 differs from serial IEC, MIPI DSI differs from RFFE, and the earlier radio and UART work did not use PXX1. The IRMP retry supports the Grundig, Nokia and RCMM exclusions.

**Limits of provenance.** Git timestamps establish an ordering of commits. They cannot establish exact dispatch or push times, the number of pushes, private messages, when a writer first consulted a decoder, or isolation of earlier knowledge. The archive lacks complete chat transcripts, individual message times and chat model versions. Epson has no separate chat log. The other three IR reports deny follow-up help. The 4B reports record progress through preparation. The six draft records showed zero conversation and review comments. I found no affirmative contamination evidence. I cannot certify the unobserved parts of dispatch or the claimed elapsed times.

### Tools and independent checks

I obtained the release jar from the registered Maven URL, extracted the exact XML member for metadata and parameter ranges and used the four named entries. The Java 21.0.13 CLI identified 1.2.14 and database 2024-12-27. The jar and XML hashes were `bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e` and `9f3903e2111b1e8f56740fd656aa26beda8e7771de35a761a7377f999e8f0221`. No renderer or external signal source was used.

I matched the two transport files to the registration and prompt hashes, built the unmodified adapter with the registered script, and verified clean DSView `2e9e2c8e726df4ef5687d39b83d4f797cc44b574`. The checked GLib headers passed. The native runtime linked CPython 3.12 and GLib. Build warnings about POSIX macros and deprecated APIs did not prevent loading all four modules. The registered scanner read declarations for the inventory. All decoder calls used default options in fresh processes with the actual Hz. All nine selected wire files matched their individual registered URL and digest. Only FSI and PXX1 used the sender-source exception, for wire definitions only.

I read the delivered programs, drivers, tests and reports and reassembled both variants. I regenerated all 60 individual field hashes from the pinned ranges. The first three distinct inputs were counters 0, 1 and 2 in every case, including XMP's defaultable OEM. I checked the whole path from the driver to the sampled pads, capture file and matching frame. In a separate setup check I observed public bus writes on fresh Sim instances with CPython's monitoring API, using the original drivers and delivered mutations. That check stopped at setup and supplied no scoring evidence. All 36 pairs agreed on payload writes. The only difference outside instruction data was Xiaomi's wrap address. For all seven programs, the test's expected values are used in assertions or peer behavior, never substituted for measured samples.

See [Git history and archive modes](meta/history.log), [provenance and hashes](meta/audit.log), [signature verification](meta/verify.log), [tool versions](meta/versions), [native build](meta/build), [inputs](meta/inputs.json), [assembled instructions](meta/resources), [host writes](meta/setup) and [exposure checks](meta/exposure).

## Evidence guide

* [Comparison with the organiser archives](meta/comparison.log) checks every saved input and wire output, the per-node replay tables, hashes, seed values, and probe statuses. [IR transcript comparison](meta/transcripts.log) uses the archived tar for original whitespace. [The diagnostic ledger](meta/after.tsv) includes full precision as period counts and clocks, rounded Hz arguments, cuts, exact escaped readings and file hashes.
* Each delivery directory contains `model/log`, `replay/log`, `replay/nodes.tsv`, and `absent/log`. Each run also has its pytest exit status. The wire deliveries have `empty/log`. Humax has the extra `continuous/` run. The model and replay directories preserve independent captures under `tmp/` for IR and `cap/` for wire, including native stderr, annotations and available OE files.
* Independent reads are in `reread/` under each runnable name. For IR, [Epson](epson/read.log), [Xiaomi](xiaomi/read.log), [XMP](xmp/read.log) and [Humax](humax_4phase/read.log) include exact commands, frequencies, output and checks. `frequency.json` rows contain the input path, chip Hz, counter, mutation flag, period count, period clocks and judge Hz. For the separate experiment, `split/` holds only diagnostic files and `after/` holds invocation records and raw output.
* [Run wrapper](run.sh), [registration audit](audit.py), [host audit](host_inputs.py), [resource check](resources.py), [wire reread](wires.py), [IR reread](infrared.py) and [fixed diagnostic](diagnostic.py) are review utilities. Paths refer to this workspace. The package excludes tool binaries, third-party source trees and the original checkout. The original [registration pages](https://github.com/Tor1121/mimic/tree/7fa7aafc94d5c38daa1d4583ac8f4a63f77adbc7/docs) and [reviewed archive](https://github.com/Tor1121/mimic/tree/2c5a1223f7412c109cdc0ca823323f6461c44231/verif/heldout) remain at their pinned revisions.
