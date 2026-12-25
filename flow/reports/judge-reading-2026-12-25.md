# A judge’s reading of Mimic — 25 December 2026

## Findings in order of impact

1. **contradictory** — docs/tour.md:46–47 says “have no results yet” for the two new rounds. README.md:15–16 reports “1 of 4” and “3 of 4”. I could easily miss the weakest test of generality and wonder which score was final. Give both scores and link the failures separately from the first 39.
2. **unclear** — README.md:49 says “It runs existing Raspberry Pi Pico programs unchanged.” README.md:323 concedes “Some of the 22 have only an instruction comparison” and docs/tour.md:152 specifies protocol tests for selected programs. I cannot award 56 working peripherals or infer support for complete Pico applications. Say PIO instruction streams and separate execution comparisons from protocols exercised at the pins.
3. **unclear** — README.md:50 says “It answers faster than its controller could” and “begins after 3.2”. docs/demo.md:77,95–102 shows 2.9–4.2, one pictured ACK and a chosen forty-bit polling interval. That proves autonomy with this loop, without establishing a best possible controller latency. Quote the range and describe the pictured ACK under the tested polling schedule.
4. **unclear** — docs/tour.md:110–111 says “still works at the [signal limits]” while STATUS.md:288–295 says “can miss a USB request completely” with one clock of skew. I cannot tell which edge variations were combined with the low-speed test. Name the swept variables and point to the separate skew failure.
5. **unclear** — docs/demo.md:30 says “The other end is not ours to bend.” Lines 31–32 describe local peer models, while lines 274–281 distinguish outside decoders, some used on separate signals. I might count six independent end-to-end checks. Call these separately implemented specification models and reserve independent credit for the named checks.
6. **unclear** — docs/demo.md:279 identifies “December 13, earlier linked queues” while README.md:52 links the same 299/300 to December 21. docs/tour.md:236–239 and STATUS.md:277–279 resolve this as two runs, with overlap tested separately in simulation. I had to reconstruct which receiver was on the cable. Put both dates and paths beside the demo result and label overlap as simulation.
7. **contradictory** — STATUS.md:3 says “Last updated: 2026-12-20.” Line 27 reports “On December 21”. I would hesitate to use the page to resolve newer claims. Date the page through its last incorporated observation.
8. **unclear** — STATUS.md:314 says “Everything on real hardware” under “What has not been checked” (312), despite the FPGA and RP2040 evidence at line 27. A skim makes the board results disappear. Specify untested manufactured Mimic silicon and the remaining bench measurements.
9. **opinion** — README.md:285 prints literal “\n\n- [Debugger]” where docs/tour.md:41–44 presents distinct links. The first item looks like damaged generated text. Use actual Markdown line breaks.

## First impression before reading source or earlier reviews

Four SPI-loaded machines turn timed instructions into signals and can change jobs without changing the circuit. Pico PIO compatibility gives them a starting library, while linked queues, local checksum logic and a shared store let them meet deadlines without constant help. The most persuasive test is asking fresh writers to implement unfamiliar protocols on frozen revisions and letting outside software read the simulated wires.

**Three strengths**

- README.md:7–35 keeps unsuccessful blind attempts visible and excludes informed retries.
- docs/demo.md:93–103,197–214 makes autonomy measurable with a deadline and a count of zero host accesses.
- docs/tour.md:229–248 separates the reference Pico, FPGA, model and unmanufactured chip and names electrical gaps.

**Three weaknesses**

- Trial totals compete with obsolete status text. I also cannot add the 39 trials to 64 families or 39 devices (README.md:13,169,224–238). A crosswalk would show overlap.
- Compatibility and response headlines ask me to infer more than the linked comparisons and one trace establish.
- The architecture summary leaves the resource budget hard to reconstruct. README.md:91,354 gives words and pages without width, STATUS.md:255,271 gives hard CRC and clock limits, and docs/tour.md:198–204 omits a store row. I want the simultaneous limits before scoring reuse.

These were my open questions on the four pages alone. I found no claim of operation on manufactured Mimic silicon.
