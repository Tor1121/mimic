# Held-out round four · infrared codes with several bits per symbol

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
four in order. Each link opens the exact prompt. All verdicts are pending.

1. [Epson](../verif/heldout/runs4/epson/ORGANISER.md)
2. [Xiaomi](../verif/heldout/runs4/xiaomi/ORGANISER.md)
3. [XMP](../verif/heldout/runs4/xmp/ORGANISER.md)
4. [Humax 4Phase](../verif/heldout/runs4/humax_4phase/ORGANISER.md)

The [draw record](../verif/heldout/draw4/README.md) includes the registration
merge, timestamps, [response](../verif/heldout/draw4/quicknet-35045812.json)
and [signature verification](../verif/heldout/draw4/verification.txt).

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
