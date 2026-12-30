## Processor ruling method, fixed before opening the programs

Only BRIEF.md lines 48–78 decide this question. Trace information from the chip instruction or table that produces it through every host use and back to the transmitter. Look at actual values even on error paths, including discarded fields. Names, comments, results and sophistication carry no weight. Examples below are illustrative. The final report will precede this unchanged section.

|BRIEF lines and test|Keeps|Breaks|
|---|---|---|
|48–49, little arithmetic, a processor may calculate. This explains permission, with no computing budget in this section.|Multiply payload bytes.|Calculate pulse lengths from edge timestamps.|
|49–50, wires to chip, bytes to processor. Judge the meaning of data, independent of container width.|Two complete bytes in one FIFO word.|Eight consecutive raw pin samples called a byte.|
|52–54, chip alone finds start, end and pauses.|Host clears buffer on a chip start tag and checks declared length at an end tag.|Host infers end by counting empty polls or locates a delimiter in raw symbols.|
|55, chip turns wires into bits and bits into bytes. Require byte boundaries and bit decisions on chip.|An aligned octet in reversed order or with fixed padding between bits.|Host groups successive digit events into bytes or decodes undecided symbols.|
|56, chip measures and decides legality of every duration.|Chip signals an illegal gap, host discards frame.|Host compares a timer value with a limit or combines duration bins to decide validity.|
|57, chip makes every answer transition at the right time.|Host fills a FIFO, chip clocks out symbols.|A host write triggers each successive edge on schedule.|
|59–62, bytes and chip-decided signs. Allow transport status and categorical framing, validity or control decisions.|Read FIFO ready, byte and good-stop flag.|Read a mirrored pin or a run length disguised as status.|
|63, fixed rearrangement or inversion within a byte. A predetermined mapping by byte position counts as fixed, as in the Ridge example.|Reverse bit order and XOR a position mask.|Use measured spacing to choose which bits to invert.|
|64–65, checks, answer calculation and state. Include byte-format checks, speculative computation, packing for chip consumption and semantic message state.|Check byte count and checksum, update a running sum, enqueue formatted reply bytes.|Reconstruct physical framing or track line transitions as “state”.|
|66–67, answer, silence and choice of legal time.|Submit a go token or select a delay for the chip to execute.|Count down to a wire edge on the host.|
|69–70, never receive levels, durations, clock or edge counts, or time-dependent bits. Receipt itself matters. A decided data bit can correlate with a level or width. Ask whether the chip has already assigned its protocol meaning.|Chip classifies a short/long symbol and shifts the bit into a byte.|Send the measured pulse count even if the host ignores it.|
|70–71, never drive or time a wire. Waiting for work and meeting a service deadline are allowed.|Advance simulation while polling an end flag, then authorize the answer.|Insert host sleeps to set pulse widths.|
|71–73, only desk SPI, interrupt and flags 12–15. No pad or PC readback.|Use desk.flag(12) as a chip-decided ready bit.|Read PINS, a PC, simulator internals or the input pipe.|
|73–74, any breach fails regardless of output.|Keep a compliant helper even if a separate functional test fails.|Excuse a forbidden read because every answer matched.|
|76–77, ALONE requires inactivity after setup and the declaration for such programs.|ALONE = True and an empty serve with no background work.|Claim ALONE while polling, or omit the declaration for an idle host.|
|77–78, the extra score is separate and legal help earns full primary credit.|Count a passing helped program once and a passing autonomous one in both.|Reduce credit for permitted arithmetic or give helped code the extra point.|

A missed check by itself is a functional gap. It does not show the processor performed that check. Distinguish that gap from outsourcing and from forbidden receipt. For ambiguous representations (e.g. redundant symbols versus decided signs, or preformatted transmit data versus direct drive), give both readings and a forced ruling. Use UNCLEAR only where the words leave a real choice. A definite violation controls the whole verdict.

For reproducibility take SHA-256 of the ASCII lowercase full hash of this first review commit without a newline. Within each level sort IDs by SHA-256 of that binary digest followed by the two ASCII digits of the ID, ascending, breaking ties by ID. Take the first four.
