# Independent review of the invented protocols

|Level|KEEPS|BREAKS|UNCLEAR|
|---|---:|---:|---:|
|Easy|10|0|0|
|Medium|14|1|1|
|Hard|2|9|3|
|**All**|**26**|**10**|**4**|

These are processor rulings. On a forced decision I would count all four UNCLEAR as BREAKS, giving **26 of 40**, including **11 alone**. The published run outcomes and the processor rulings answer different questions.

## Decisions

Each file link is to the numbered candidate, with lines for the decisive code. The last column cites [the applicable sentence in BRIEF.md](../BRIEF.md#the-rule-for-the-processor). See [Signals.md](Signals.md) for the full path from sheet symbols through instructions, bits, flags, host actions and replies, including the arguments on both sides of each UNCLEAR. The [call index](access.tsv) supplements the source reading.

|ID and file|Verdict|Candidate lines|Reason and rule lines|
|---|---|---|---|
|[01](../programs/01/candidate.py#L325)|KEEPS|21,325–326|ALONE, empty service and no later processor activity (76–78).|
|[02](../programs/02/candidate.py#L481)|KEEPS|26,481–482|ALONE, all post-load work on chip (76–78).|
|[03](../programs/03/candidate.py#L370)|KEEPS|28,370–371|ALONE, no host loop or callback (76–78).|
|[04](../programs/04/candidate.py#L325)|KEEPS|21,325–326|ALONE, run information stays on chip (76–78).|
|[05](../programs/05/candidate.py#L414)|KEEPS|32,414–415|ALONE, service returns immediately (76–78).|
|[06](../programs/06/candidate.py#L470)|KEEPS|25,470–471|ALONE, no host reads or writes after setup (76–78).|
|[07](../programs/07/candidate.py#L360)|KEEPS|27,360–361|ALONE, only chip work after loading (76–78).|
|[08](../programs/08/candidate.py#L483)|KEEPS|25,483–484|ALONE, no later host operation (76–78).|
|[09](../programs/09/candidate.py#L302)|KEEPS|18,302–303|ALONE, empty service with no background work (76–78).|
|[10](../programs/10/candidate.py#L233)|KEEPS|90–128,233–252|Chip packs four lane pairs and marks incomplete closure (55,61–65).|
|[11](../programs/11/candidate.py#L586)|KEEPS|34,586–587|ALONE, leader decisions stay on chip (76–78).|
|[12](../programs/12/candidate.py#L559)|KEEPS|31,559–560|ALONE, no processor work after setup (76–78).|
|[13](../programs/13/candidate.py#L310)|KEEPS|275–297,310–345|Fixed field mapping and chip seal qualification (61–65).|
|[14](../programs/14/candidate.py#L213)|KEEPS|76–102,213–226|Inverted octets, chip vetoes partial end (55,61–65).|
|[15](../programs/15/candidate.py#L299)|KEEPS|67–101,299–324|Inversion and pair reversal within chip bytes (63–65).|
|[16](../programs/16/candidate.py#L321)|KEEPS|140–161,321–340|Chip groups symbols and checks gaps, host inverts (55,63).|
|[17](../programs/17/candidate.py#L319)|KEEPS|63–121,319–343|Chip does the differential decoding (55,61–65).|
|[18](../programs/18/candidate.py#L223)|KEEPS|122–140,223–240|Chip removes lane information and forms bytes (55,61–65).|
|[19](../programs/19/candidate.py#L287)|UNCLEAR|97–100,285–287|Aligned byte, inversion selected by previous data (55,63).|
|[20](../programs/20/candidate.py#L292)|KEEPS|69–149,292–319|Chip resolves lane combinations to inverted octets (55,63).|
|[21](../programs/21/candidate.py#L103)|BREAKS|102–103,112,363–367|An ignored marker carries an independent B sample (69–70).|
|[22](../programs/22/candidate.py#L229)|KEEPS|47–118,229–257|Fixed pair swaps and chip framing signs (61–65).|
|[23](../programs/23/candidate.py#L257)|KEEPS|64–115,257–292|Speculates on a chip sign, commits only on END (54,61–67).|
|[24](../programs/24/candidate.py#L401)|KEEPS|23–140,401–426|Chip composes indices into whole bytes (55,61–65).|
|[25](../programs/25/candidate.py#L258)|KEEPS|22–88,258–282|Inverts bytes and tells chip which delay to use (63–67).|
|[26](../programs/26/candidate.py#L312)|KEEPS|65–100,312–334|Static permutation and pair inversion (63–65).|
|[41](../programs/41/candidate.py#L468)|UNCLEAR|396–407,468–507,532|Complete rank, inversion depends on preceding data (55,63).|
|[42](../programs/42/candidate.py#L500)|BREAKS|500–520,619–632|Processor combines two triple indices to form a byte (55).|
|[43](../programs/43/candidate.py#L388)|BREAKS|388–395,408–411|Processor joins variable pieces and decodes the runs (55).|
|[44](../programs/44/candidate.py#L415)|KEEPS|46–62,298–302,415–446|Chip completes byte before serial transfer, r is a separate check (55,61–65).|
|[45](../programs/45/candidate.py#L450)|BREAKS|268–295,450–471|Reversible pin masks identify leaders and closes in Python (54,69–70).|
|[46](../programs/46/candidate.py#L453)|BREAKS|254–298,447–460|Host matches masks and widths to find a byte (55,69–70).|
|[47](../programs/47/candidate.py#L316)|UNCLEAR|257–259,316,339|Tail correction and previous-byte inversion complete the byte (55,63).|
|[48](../programs/48/candidate.py#L450)|BREAKS|53–89,450–454,468,546–557|Host uses early/late samples to accept widths (56,69–70).|
|[49](../programs/49/candidate.py#L592)|BREAKS|54–86,122–155,584–592|Pad transfers include width counter bits even for illegal delimiters (69–70).|
|[50](../programs/50/candidate.py#L367)|BREAKS|174–193,289,367–376|Host decodes four mask/width pairs (55,69–70).|
|[51](../programs/51/candidate.py#L308)|BREAKS|32–33,272,302–308|Host matches run list, computes heights and assembles byte (55,69–70).|
|[52](../programs/52/candidate.py#L415)|UNCLEAR|354–391,403–420|Decoded name needs data-dependent modular subtraction (55,63).|
|[53](../programs/53/candidate.py#L394)|KEEPS|293–310,394–410|Fixed byte transformation plus separate r check (55,61–65).|
|[54](../programs/54/candidate.py#L523)|BREAKS|293–315,519–525,470–478|Delimiter counter keeps reporting duration beyond legal categories (56,69–70).|

The first review commit `612cb4446113dd803fc65f5592b8637763b83440` contains only the ruling method and sampling rule printed unchanged at the end. I read all 40 files through, including the code that builds tables and machine programs. The eleven ALONE modules do nothing in service. There is no deferred host work. I based the other decisions on the instructions and processor code.

[Short model probes](probes.txt) show three breaches that are easy to miss on valid traffic. A bit outside the data in 21 tracks wire B. In 49 and 54 even illegal delimiters expose different time bins with no distinct command meaning. The prohibition on receiving this information applies even when it is ignored.

The main dividing line is **where a byte first exists**. In 44 the chip already has one before it sends it over narrow pads. In 42 the processor has to construct one from two indices. An aligned transformed octet is harder to judge. On the wider reading, any fixed calculation on those octets is allowed. On the narrower reading, the bits to invert must be fixed independently of earlier data. I apply the latter on a forced vote. This does not penalize ordinary state or checksum work. I found no processor scheduling individual outgoing edges.

## Other findings, in order of concern

### A passing trace is insufficient to establish device behaviour

Both sealed link.py files resolve the two drivers into one level in run(). check() sees only changes of resolved levels. The interface requires a receiver to release all pins. On 04, 18, 21 and 53 a deliberately wrong peer sank a lane from 300 to 600 ns into the first request leader while the requester held it low. **All four passed**, with exactly the control trace and end time. This is a demonstrated gap. I have no evidence those candidates use it.

[Fault trials](faults.tsv) use the actual sealed requester, run, check and answer comparison. Controls starting at both inclusive limits passed. The six faults below failed on all three stateful sheets. Stateless 04 also failed each applicable fault.

|Fault|04|18|21|53|Rejection|
|---|---:|---:|---:|---:|---|
|Flip first payload bit, recompute check|1|1|1|1|answer mismatch|
|Start 1 ns late|1|1|1|1|turn time|
|Start 1 ns early|1|1|1|1|turn time|
|Answer a damaged request|12|11|5|11|expected silence|
|Reset state on each good request|—|2|3|2|answer mismatch|
|Always silent|1|1|1|1|missing answer|

Numbers indicate the first failing request, starting at 1. The test is strict on these faults. It is a finite test of visible traffic. In [all 200 generated runs](vectors.tsv), 12 of 40 requests require silence. Hard runs include six repairs and **only valid receipts** after correct replies. A device that wrongly accepts a damaged receipt can escape detection. For example, 50:365–376 and 53:383–410 apply request edits without a receipt veto. I did not demonstrate a final state error in either one. These coverage limits do not change the processor yardstick.

### The candidate can reach information outside the desk contract

bench.py:27–55 starts a separate interpreter with a small environment. Its normal pipe carries time, resolved changes and wake events. chip.py:91–113,122–145 imports the entire candidate into the same process as the wire adapter, gives it bound methods of the live simulator and keeps output history on the desk. The guard checks bus.read and read_stream after power. It does not confine Python or guard every lower-level transaction. The candidate has access to process streams, phase, simulator objects and files accessible under the same account. The parent command includes the unpacked hidden directory, number, seed, mode and phase (invented.py:167–183). Where process arguments are visible, they can reveal the seed. The seed is not a normal desk input. The subprocess runs separately but shares the account’s access rights.

I found **no use by any of the 40** of those routes, pad or PC register reads, file or seed lookups, or an attempt to substitute for replay. Imports are confined to mimic and itertools. The extra attributes of desk in 42:551–552,647 are its own setup tables. The raw nibble transfer in 52:551–556 reads RX3. The information breaches in the decision table use normal chip outputs. Static inspection does not prove the original sessions had no prior information.

### Verilog agreement has a narrower scope than the headline

verif/replay/recorder.py:62–101, replay.cpp:31–78 and replay_top.v:6–31 replay the model inputs and bus transactions through mimic_core. Each recorded clock compares 16 pad outputs and eight enables. Read data is compared when flagged. This leaves out SPI RTL, status returned by the SPI model, direct interrupt observation, package routing and internal-state equality. The Verilog is driven by a recording of the model's interaction.

There is a concrete consequence. **16 and 49** use desk.interrupt() while leaving SYSCFG.IRQ_PIN_EN clear (16:313,321 and 49:451,611). The desk exposes the enabled interrupt directly (chip.py:93, sw/mimic/model.py:1227–1228). The hardware selects pad 10 instead when routing is off (src/mimic_core.v:376–377, src/tt_um_tor1121_mimic.v:94). The simulated interface allows the call. The test doesn't establish that these hosts would get that signal at the pin.

### The commitment and delivered files match

[GitHub activity](pushes.tsv) shows push **57563267526** of `f778c22d2366d3c9b4caec0343f9a95b318f58b0` to invented/deliveries at **2026-12-30 13:46:47 UTC**, 43 min 13 s before the scheduled draw. Both Git dates are 13:46:44 UTC. The commit includes all 40 hashes and ROUND 35279212. Author and committer dates are settable. The server record independently supports publication time. Neither records private access, private revisions or the precise inputs to the original execution.

[Object and file checks](provenance.txt) match every original ZIP from `da7b5ac62f73450fdf8143b5679c0a673ba4d34d` against that earlier manifest. The name sets and all 120 member contents, including all 40 candidate.py files, match the extracted programs at `2c383b95d8bb319ccb6d1d2023baf60ec0f28909`. There is no change to those files through the ZIP publication. The extracted programs first entered Git after the draw. The earlier commitments bind the same bytes. The review branch did not incorporate the later commit.

### Quicknet and the draw

[Verification](beacon.txt) matched the entire local JSON to the public quicknet response for 35279212. The chain hash recomputed from period, genesis, public key, group hash and beacon ID equals `52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971`. Genesis 1692803367 plus 3 × (round − 1) gives 2026-12-30 14:30:00 UTC. The BLS12-381 short signature verified under the chain key on SHA-256 of the unsigned eight-byte big-endian round, using the RFC 9380 G1 suite. A changed round failed. SHA-256 of the signature matches randomness. This BLS check is absent from invented.py:137–148.

### Comparison to the writers' tree and independent runs

Compared with `f4e61edb44ec9807b6034c5ddb88caeef49ee88e`, **zero differences** in src/, sw/mimic/, verif/replay/, bench.py, chip.py, play.py, pulse.py, BRIEF.md, test_bench.py, test_invented.py, practice/ or rehearsal/. The entire change to invented.py is at 26–27. BASE changed from None to that SHA and ROUND from None to 35279212, with the corresponding comments. Additions under verif/invented/ are deliveries.tsv, drand.json, packages.sha256, results.tsv, four sealed ZIPs (all match writer-tree hashes) and candidate.py, test_candidate.py and REPORT.md under each of the 40 program directories.

[The repeat sample](repeat.tsv) uses SHA-256 digest `13ff6785b75404c1ce776f8fe00b1f6159fba39b1b50d29a0e133ea7776a09a5` from the first commit. The order is 04, 03, 09, 05 then 18, 20, 21, 12 then 50, 49, 42, 53. I ran invented.py score with the original ZIPs and Verilator replay. **All 12 rows matched results.tsv exactly**, including the alone flags. All 60 runs passed, covering 2,400 requests (1,680 replies and 720 required silences). This includes 21, 42, 49 and 50, whose processors break the rule. The reference-device runs in vectors.tsv are a separate check of the draw and checker.

### What the page establishes

[Claims.md](Claims.md) lists the sentences in docs/invented.md that go beyond the evidence and separates historical reports from errors of scope. In particular, a passing run doesn't check processor compliance, the score script doesn't verify the signature, and the old hard deadlines omit payload-dependent offsets. See [Run.md](Run.md) for the reproduction steps.

## What I did not check

I did not rerun the other 28 candidates, the original sessions, practice scores, authors' individual tests, earlier sheet versions, removed hard tasks or the interrupted attempt on 54. I compared the ZIP members including reports but did not use reports as proof or audit all their claims. I did not authenticate the packages actually handed out, independently implement 40 reference decoders, exhaust phases and damaged traffic, prove isolation or test physical hardware. The negative peers exercise the checker. The three additional FIFO and pad experiments use only the model. Neither is part of the Verilog rerun count.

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
