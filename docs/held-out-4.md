# Held-out round four · infrared codes with several bits per symbol

**Result: all four work now. On the blind try it was 1 of 4, because we had handed the recordings to the
decoder in the wrong form.** [Details](#second-attempts-not-blind). *This line was added later. What follows is the
registration as it stood before the draw.*

See also [round 4B](held-out-4b.md), a separate draw from DSView covering several types of signal.

**Registration only.** Four fresh chats will each get one infrared code
to transmit on the frozen chip. A future public number chooses four of
five. No draw or attempt has taken place. Freeze this page above
“Results” and all four registration files in `verif/heldout/` at the
deadline below. Append the draw and every outcome under “Results”.

[Round one](held-out.md) and [round two](held-out-2.md) drew eight each.
[Round three](held-out-3.md) used all 23 left after MDIO went into the
examples. Here we change both the list and the judge. The question is
narrower. Can the chip produce a complete remote-control signal when a
symbol can stand for four or sixteen different values? The earlier
rounds already include infrared work. These are new codes within that
medium, so keep the scores separate from the 39 and from the wire and
device counts in [protocols.md](protocols.md).

## The chip, frozen

Every writer starts from `ae2ad2d47c53db8e519b83241db508e46aecd1e6`
on main, before this registration. This also fixes the examples and
earlier runs that the writer can see. The two groups follow round three,
with today's bytes. Sort by basename and feed each basename in UTF-8,
a zero byte, file contents and a zero byte into SHA-256.

```
src/ all 11 .v and .vh files except names starting RM_    63bd79ec47c674b5bfd6ae36aff11f3fb19dde24020c3a052c523fd2d5053559
sw/mimic/ asm.py isa.py model.py store.py                 cc0e2f8523469bb1dac576c2ddb8805e69779be13d781def7da99a3bd9ce8ba4
```

Build settings and the memory macro model are outside the hashes.
Writers may only add files in their own run directory. Verify both
groups before dispatch and again on each submission. A changed chip
cannot earn a pass.

## The pool

The [published IrpTransmogrifier 1.2.14 release](https://repo.maven.apache.org/maven2/org/harctoolbox/IrpTransmogrifier/1.2.14/IrpTransmogrifier-1.2.14-jar-with-dependencies.jar)
contains an external catalogue of remote controls and a decoder for
recordings. Use the jar with dependencies, SHA-256
`bd65fa947bf0698fc0c9eed50ad8ed2e300fae8c8bbbf33e71219956fb2b494e`.
The specification for each name is its exact entry (IRP formula and
documentation) in the jar's `IrpProtocols.xml`, version 2024-12-27,
SHA-256 `9f3903e2111b1e8f56740fd656aa26beda8e7771de35a761a7377f999e8f0221`.
This fixes every specification before the draw without picking a
manual after seeing the name.

[round4.py](../verif/heldout/round4.py) implements the rule. We chose
the scope and sampling unit here. The external catalogue supplies the
entries, symbol tables and decoding rules.

1. Take every XML protocol element once by its exact name (217).
   Count alternatives separated by `|` in the first angle brackets
   after the opening brace group. Drop the 194 entries with binary tables. Keep
   all 16 four-way and seven sixteen-way entries. None of those 23
   has `decodable` set to false, which would disqualify it.
2. Group by that angle-bracket text with whitespace removed, preserving
   order. Count each table once so a string of variants cannot dominate
   the draw. [specs4.tsv](../verif/heldout/specs4.tsv) records all 23,
   using the first name in XML order as the table label.
3. Remove a whole table for prior exposure, including a family match,
   an alias, an unsuccessful run or a second attempt. The two removals
   below leave 17 entries in five tables. For each take the shortest
   name, breaking ties in ascending UTF-8 byte order. The name fixes
   the entire protocol to attempt. No filter for ease, speed or fit.

| Table label | Names in the catalogue | Disposition |
| --- | --- | --- |
| DirecTV_3FG | DirecTV_3FG, DirecTV_P0 through DirecTV_P5 | DirecTV_P0 |
| Epson | Epson | Epson |
| Grundig16 | Grundig16, Grundig16-30 | Exposed |
| Humax 4Phase | Humax 4Phase | Humax 4Phase |
| Nokia | Nokia, Nokia12, Nokia32, Nokia32_endframe | Exposed |
| Velodyne | Velodyne, XMP, XMP-1, XMP-2, XMPff, XMPff-1, XMPff-2 | XMP |
| Xiaomi | Xiaomi | Xiaomi |

### What the chip has seen

The [exclusion file](../verif/heldout/touched4.tsv) refers to the
[non-blind IRMP retry](../verif/heldout/second/ir_irmp/REPORT.md).
The [first attempt](../verif/heldout/runs/ir_irmp/REPORT.md) left
GRUNDIG, NOKIA and RCMM untried. The retry covered the 49-code list,
including all three. Exclude both Grundig entries conservatively by
family even though the earlier GRUNDIG and NOKIA framing differs.
Exclude all four Nokia entries because the XML gives Nokia32 the alias
RCMM32, the very form read on retry. A name-only comparison misses it.

The [project catalogue](protocols.md) already has NEC and RC5.
Those codes and round three's RC6/RC6A and Sony SIRC have binary
tables here. The rest of IRMP, including unread and blocked cases,
adds no further match among the 23. Round two had no infrared row.
Round three's `rc_encode` was PT2262 radio signalling. The Epson
RTC-8564 decoder used for PCF8563 in the device catalogue reads I2C
clock registers. It has no connection to the Epson infrared code here.
The other [second attempts](../verif/heldout/second/README.md),
including the XY2-100 stop, add no match. This audit is limited to
recorded work. If a new exposure is found before dispatch, invalidate
the registration and publish a new one with a future beacon. Never
replace a drawn name. After dispatch disclose any contamination on its
row and keep it in the denominator as **Not done**.

To reproduce from the repository root, download the linked jar outside
the checkout and set `IRP_JAR` to its absolute path. The first command
regenerates the snapshot in memory and checks it and the chip. The
second prints the five eligible names.

```sh
python3 verif/heldout/round4.py verify "$IRP_JAR"
python3 verif/heldout/round4.py
```

```
DirecTV_P0
Epson
Humax 4Phase
XMP
Xiaomi
```

## The draw and when it counts

Use drand quicknet [round 35,045,812](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35045812),
the first round at or after **2026-12-22 12:00:00 UTC**. Round 1 was
at Unix second 1692803367 and the period is three seconds. GitHub must
show this page, rule, snapshot, exclusions and brief on main before
that instant and before any task starts. Otherwise the registration
is void. Set a future time by a new registration, never use an already
known number. If the beacon is delayed, wait for that exact round.

Verify its signed output against the quicknet chain printed by
`round` using a verifying drand client. Archive the response, verification
record, registration merge and timestamps before dispatch. Use the
`randomness` field as 64 lowercase hex characters. Hash the UTF-8 text
of that string, a literal colon and the exact name (including spaces
and case, no newline) with SHA-256. Sort ascending by digest bytes,
breaking ties by name bytes. Take the **first four without replacement**.
Publish the seed and ordered draw. No reserves or redraws.

```sh
python3 verif/heldout/round4.py round
python3 verif/heldout/round4.py draw "$randomness"
python3 verif/heldout/round4.py task "$name"
```

## Who writes the programs, and with what

For each drawn line, paste only the last command's entire output into
a fresh coding chat with its own clean project checkout. It expands
[BRIEF4.md](../verif/heldout/BRIEF4.md) with the exact name, lowercase
directory name with spaces replaced by underscores, base commit and
jar hash. The output includes setup, specification, judge command,
content seed rule, deliverables and scoring. No earlier conversation,
sibling submissions, clock limit, help, repairs or second task.
Record the tool and version where available. Keep each draft as
delivered under `verif/heldout/runs4/<slug>/`. Archive its exact prompt,
any messages verbatim and their times in ORGANISER.md, even for a stop
without a pull request. The organiser writes no program.

## The judge

The unmodified jar's strict decoder must recover the seeded fields
from the model's pad timings at the measured carrier frequency. The
brief fixes the sampling, conversion and command. Require the writer to check
the envelope and modulated pad against the formula too.
A decoder match alone can hide timing errors. The specification and
judge share a database, so agreement cannot validate the catalogue
against a physical remote.

After all four deliveries a separate fresh review task verifies hashes,
reruns each unchanged test, checks pad provenance and seeded contents,
confirms the wrong program loses the expected decode and checks that
removing the judge fails the test. It records failures and skips.
The organiser reads all reports, programs and tests, repeats the checks
and [replays](../verif/replay/README.md) the same tests against Verilog.
Keep those logs. Unresolved mismatches or unverifiable claims cannot
earn credit. Report both the writer's claim and the organiser's verdict
with reasons for differences.

## The four verdicts

Use [the original definitions](held-out.md#the-four-verdicts) with the
new external decoder and the transmitter as the scored role.

| Verdict | Evidence |
| --- | --- |
| **Speaks it** | A complete specified press, repeats and release on the pads for three distinct seeded contents. The judge reads all three correctly and the same comparison rejects a deliberately wrong program. |
| **Speaks part of it** | The same positive and negative evidence for a stated subset. Name the gap and keep the failed full case. One or two good contents cannot qualify. |
| **Does not fit** | Demonstrate a necessary resource or timing bound the frozen chip cannot meet. One oversized program is insufficient. |
| **Not done** | All other outcomes, including inaccessible documents or tools, no delivery and unexplained decoder failure. |

## What will be reported

Publish all four rows and totals out of four. For each give the
commit, verdicts, scope, instructions and machines, fastest rate and
clock, time spent, host and store use, other hardware features, seeded
inputs, decoder output and negative control, replay, messages and what
the chip lacked. Include the receiver trial on that row without changing
the score. The round measures simulation only. Earlier examples are
visible, and isolation of the writer's prior knowledge cannot be proved.

## Results

### Draw · 2026-12-22

Quicknet round **35,045,812** at **12:00:00 UTC** gave the verified seed
`e3f051a2aedb8a66ebdc85d8637f8b77c89869cb24ed161d5ea33eff1cfe1870`.
The [registered draw](../verif/heldout/draw4/round4.txt) selected these
four in order. Each link opens the exact prompt.

1. [Epson](../verif/heldout/runs4/epson/ORGANISER.md)
2. [Xiaomi](../verif/heldout/runs4/xiaomi/ORGANISER.md)
3. [XMP](../verif/heldout/runs4/xmp/ORGANISER.md)
4. [Humax 4Phase](../verif/heldout/runs4/humax_4phase/ORGANISER.md)

The [draw record](../verif/heldout/draw4/README.md) includes the registration
merge, timestamps, [response](../verif/heldout/draw4/quicknet-35045812.json)
and [signature verification](../verif/heldout/draw4/verification.txt).

### Organiser verdicts

**1 of 4 Speaks it · 0 Speaks part of it · 0 Does not fit · 3 Not done.**
The only submission with all three named strict readings and a
successful wrong-program comparison was XMP.
The [independent review](../verif/heldout/draw4/REVIEW.md)
agrees with all eight verdicts. Complete chat records and exact start
times are unavailable, so the writers’ isolation cannot be certified.
The results below score only the deliveries.

Inputs are decimal tuples in [seed order](../verif/heldout/draw4/checks/seeds.tsv).
Each report preserves the writer's measurements and misses. A blank
reading means exit 0, one line feed on stdout and empty stderr.

| Delivery and elapsed time | Writer | Organiser | Complete press and strict result | Receiver, unscored |
| --- | --- | --- | --- | --- |
| [Epson](../verif/heldout/runs4/epson/REPORT.md) · [a5899c2](https://github.com/Tor1121/mimic/pull/173) · ~10 min | Not done | **Not done** | Two holds and release. D/S/OBC/T1/T2/F1/F2 = (211,155,7,0,0,3,0), (246,22,21,2,0,1,2), (140,173,37,1,1,0,1). Blank on all originals and after forcing every data mark to one unit. | Carrier detector and timer recovered all three at both clocks. The controls gave different fields. |
| [Xiaomi](../verif/heldout/runs4/xiaomi/REPORT.md) · [d6fb626](https://github.com/Tor1121/mimic/pull/172) · ~7½ min | Not done | **Not done** | Two 30 ms frames including XOR nibble and final silence. D/F = (235,32), (207,251), (236,90). Blank on originals and after swapping D and F in PIO. | Envelope loopback recovered both frames for all three and both swapped frames per control. |
| [XMP](../verif/heldout/runs4/xmp/REPORT.md) · [f9badb4](https://github.com/Tor1121/mimic/pull/174) · ~15 min | Speaks it | **Speaks it** | Two frames, T = 0 then 8, both check digits per frame and final 80.4 ms gap. Strict grouped readings F/D/S/OEM = (48639,96,92,159), (21731,98,78,51), (11506,89,14,210). Reducing the space-loop delay from 3 to 2 gave only blanks. All flat attempts were blank. | Carrier loopback recovered both frames of all three at both clocks. RX times out before the full final gap, which TX checks independently. |
| [Humax 4Phase](../verif/heldout/runs4/humax_4phase/REPORT.md) · [219a2bd](https://github.com/Tor1121/mimic/pull/171) · ~9 min | Not done | **Not done** | Two 95 ms frames, T = 0 then 1, with complemented low function bit. D/S/F = (20,27,50), (23,62,70), (44,30,106). Blank on originals and after redirecting symbol 11 to 00. | Envelope loopback recovered all three pairs and different data on every control. |

### Timing and resources

Each test used the unmodified assembler and sampled both driven outputs
every model clock. All four used ordinary single-line SPI at chip clock
/ 8 to prepare the press, with no host service during transmission.
Rates exclude setup and rearming. Counts are instructions per machine
out of 32. RX resources are included separately.

| Name | Machines and fastest demonstrated rate | Host, store and hardware |
| --- | --- | --- |
| Epson | SM0/1 TX 28/26, SM2/3 RX 5/12. At 40 and 8 MHz, 38.4 kHz carrier, shortest press 474.433 ms (2.108/s). | Host packs six words into joined TX. Gate input bypasses synchronisation. RX uses watchdog and STREAM_RX into 90 words, read after release. |
| Xiaomi | SM0/1 TX 27/3, SM2 RX 20. At 40 MHz, 35,999–36,000 Hz carrier and 33⅓ frames/s. | Host packs fields, XOR and gap into one FIFO word. IRQ gates the carrier. Two RX words read after release. No store. |
| XMP | SM0 TX 20, SM1 RX 9. At 40 and 4 MHz, 37,992 Hz measured, shortest press 248.586 ms (4.023/s). | Host computes check digits and packs 36 words. Wide STREAM_TX uses 72 halfwords and STREAM_RX 288. Host recovers digits from pulse counts. |
| Humax 4Phase | SM0/1/2 TX 31/2/9, SM3 RX 5. At 40 and 5.6 MHz, 56 kHz nominal and 10.526 frames/s. | Two preloaded words, IRQ gating and instruction dispatch. Host reads four RX words afterwards. No store. |

None used addressed lookup or writes, pages, hardware CRC, PIN_MATCH or
four-line FIFO transfers. No test demonstrated a missing chip feature.
These digital loopbacks say nothing about an optical path, which would
need an emitter driver and a suitable receiver front end.
See the [organiser record](../verif/heldout/draw4/ORGANISER.md) for
full commits, UTC times, available messages and gaps in the chat record.

### Model tests and Verilog replay

The 65 tests had 50 passes, 15 failed strict comparisons and no skips.
With each simulated chip replayed continuously, the model and Verilog
agreed on 269,363,692 clocks. The [check archive](../verif/heldout/draw4/checks/README.md)
contains the full inputs, readings, errors and missing-judge failures.

| Run | Model passed / failed | Continuous replay, chips and clocks |
| --- | --- | --- |
| [Epson](../verif/heldout/draw4/checks/epson/test.txt) | 13 / 6 | [12 · 137,249,348](../verif/heldout/draw4/checks/epson/replay.tsv) |
| [Xiaomi](../verif/heldout/draw4/checks/xiaomi/test.txt) | 7 / 3 | [6 · 14,798,256](../verif/heldout/draw4/checks/xiaomi/replay.tsv) |
| [XMP](../verif/heldout/draw4/checks/xmp/test.txt) | 18 / 0 | [12 · 61,509,368](../verif/heldout/draw4/checks/xmp/replay.tsv) |
| [Humax 4Phase](../verif/heldout/draw4/checks/humax_4phase/model.txt) | 12 / 6 | [12 · 55,806,720](../verif/heldout/draw4/checks/humax_4phase/receiver-first.tsv) |

The [default Humax replay](../verif/heldout/draw4/checks/humax_4phase/replay.tsv)
also failed six receiver checks. The recorder closes the Verilog process
after each test. The next test read the same Python host after the press,
so a reset chip faced a model already signalling DONE. Running the
[receiver first](../verif/heldout/draw4/checks/humax_4phase/receiver-first.txt)
kept setup, transmission and readback together. The same 18 unchanged
tests then agreed with the standalone run. All 12 capture files were
identical in all three runs. The table counts only the continuous replay.

### Where our infrared brief failed

[BRIEF4.md](../verif/heldout/BRIEF4.md) told writers to put the
alternating positive integer durations on one whitespace-separated line.
That invites a flat list. The decoder treats that list as one introduction,
leaving the repeat empty. [Strict mode](../verif/heldout/draw4/checks/decode-options.txt)
requires the introduction and repeat to match exactly. The tool's own
[input description](../verif/heldout/draw4/checks/decode-help.txt)
explains how brackets delimit several raw sequences. We omitted that
instruction. Section boundaries matter even when every duration is right.

**XMP keeps its verdict.** The registered text permits the tool's help
and requires one line with every measured duration in order. It never
requires a line containing only numeric tokens. The writer delivered
both forms and kept every flat miss. The [submitted comparison](../verif/heldout/runs4/xmp/test_xmp.py#L102-L129)
splits after the first longest measured space for both programs, checks
that removing the delimiters recovers all 72 numbers and uses the same
strict command and measured carrier. Neither field values nor expected
frame lengths choose the split. The full signal reaches the judge, and
the pad tests check both frames independently. This evidence was already
in the delivery.

The other three submissions have no named strict positive to lose.
Pad checks and working receivers alone cannot qualify even for partial
credit. No later diagnostic enters these scores.

### Reproduction

To use the registered commands, run `round` from the
repository root and check the chain identifier, round and timestamp.
Use a signature-verifying client configured for that chain and compare
its verified round and randomness with the archived response. Stop on
a mismatch or missing verification. The local script ranks names and
does not authenticate the response.

In the same Bash shell, use `read -r randomness` and paste just the verified
64 lowercase hex characters. Run the registered `draw` command. Use
`IFS= read -r name` and paste one exact output line before `task`.
Repeat for the four selected names. Quotes preserve spaces and case.

### After the round, not scored

**Only Humax 4Phase yielded named readings.** The organiser committed
the [gap rule](../verif/heldout/draw4/bracket-rule.md) in
[`5956684`](https://github.com/Tor1121/mimic/commit/595668486b0c1698a941f656290efc20acae3a68)
and froze both sets of verdicts in
[`97c161d`](https://github.com/Tor1121/mimic/commit/97c161de6d6a7660e58cd81befb01b881d0a0e50)
before the [diagnostic run](../verif/heldout/draw4/after/times.txt).

Take each full flat capture from the unchanged test, including each
writer's wrong-program control. End a sequence **after every measured
space of at least 5,000 µs**, including that space. Put square brackets
around the resulting sequences on one line. No duration, ordering,
carrier frequency, protocol name or decoder option changed. Removing
the delimiters and their separating spaces restored all 30 original
files byte for byte. There was no second split.

| Press and chip clocks | Measured gaps ending sequences, µs | Original | Same inputs, wrong program |
| --- | --- | --- | --- |
| Epson · 40 and 8 MHz | 75,000, 75,000, 250,000 | 6 blank | 6 blank |
| Xiaomi · 40 MHz | Two equal gaps per press, 11,600, 9,280 or 11,020 by seed | 3 blank | 3 blank |
| Humax 4Phase · 40 and 5.6 MHz | 89,960, 89,960 | D/S/F = (20,27,50), (23,62,70), (44,30,106) at both clocks | D/S/F = (20,24,50), (20,2,64), (32,18,10) at both clocks |

All 30 strict invocations exited 0 with empty stderr. Each Humax
original matched its seed and each control lost that match. These
are direct decoder readings. The delivered Humax test still fails
on flat input and its parser expects additional frame metadata.
For Epson and Xiaomi the blanks provide no positive reading to lose.
Both formulas begin with a zero-or-more repeat and have no separate
introduction. A gap identifies a boundary but cannot tell the decoder
that its introduction should be empty. This experiment establishes
only what happened with this one split.

The [per-file record](../verif/heldout/draw4/after/results.tsv) lists
measured Hz, sequence count, exit status and readings. It shows a lone
line feed as `<LF>` and omits the leading tab on named results. The
[raw archive](../verif/heldout/draw4/after/decoder.tar.gz) contains each
bracketed input and both output streams. To repeat, use the matching
file and Hz from the record with the same Java 21 command.

```sh
java -jar "$IRP_JAR" decode --strict --keep-defaulted --protocol "$name" --frequency "$hz" --input "$file"
```

## Second attempts, not blind

The [separate checks](../verif/heldout/second4/README.md) recovered all
three seeded presses each for Epson, Xiaomi and Humax 4Phase. The changed
programs lost every expected reading. The registered score stays **1 of 4**
for infrared and **4 of 8** across the two rounds.
