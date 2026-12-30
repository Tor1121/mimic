# Held-out round 5 · pulses on one wire

**Works now: send 31 of 31, receive 31 of 31. On the blind try: send 26 of 31,
receive 15 of 31.** The chip is the same. The later tries were not blind, and their
facts were partly measured from the same recordings. [Details](#results). What follows
is the registration as it stood before the first program.

**Registration.** The first plan was to draw eight families.
On December 29, 2026, before any draw and before anyone wrote a chip
program for this round, we changed the plan to try **all 31 qualifying families**.
All 31 have complete descriptions and passed the send proof.
Trying every family removes the chance that a particularly easy or
hard sample of eight determines the result. There is no draw.

We will publish **send, out of 31** and **receive, out of 31** whatever
the results, listing every miss in each direction. Never add the two
counts together or add either to an earlier round. **No family may be
dropped once the first writer starts.**

The organiser, who will not be a writer, completed the
descriptions from the pinned decoder implementations. Sending tests
whether the chip can be programmed from a **complete description**.
The chip must send three seeded messages that the outside judge reads.
Receiving still tests three **real recordings unseen by any writer**.
The organiser’s scripts matched the recordings to their published answers.
The synthetic send proofs are separate from those recordings and from
the later chip trials.

This measures **one kind of signal**, on-off keyed pulses on one wire,
in simulation, without a radio. The recording has already passed through
a receiver. We do no tuning, transmission or test of RF performance.
This narrow pool cannot tell us how the chip would fare across arbitrary
protocols. These devices are sold, and a public program reads them, so an AI
writer **may remember some of them from its training**. The
forty invented protocols of the other round cannot be remembered.

## The frozen chip

Start every writer and replay at main commit
`2e17f740fb854a58653172cb1c84a499c2916902` (`BASE`), before registration.
Both digests below matched a clean Git export of this commit. Keep
registration material outside the export. Check the entire tree
against that commit before and after each delivery. Only additions in
the assigned run directory are allowed. [round5.py](../verif/heldout/round5.py)
also checks these groups using the [round four](../verif/heldout/round4.py)
SHA-256 rule. In basename order hash UTF-8 basename, zero byte, contents
and zero byte for each file.

```
src/ 11 .v and .vh files excluding RM_*                 14705ab33bd88694b02739877dd476438d594cfe2fdd7e30cc876bfa4410af0a
sw/mimic/ asm isa model store sim host regs spi (.py)   6cabc0505c56f8bf4cb40ae5141e174fab0a73c17cf4c9b97f5e034da60b38c7
```

## Rebuild the pool

Use unmodified [rtl_433](https://github.com/merbanan/rtl_433/tree/1b6212f572062397ee0ee0f64eec0309db594db3)
at `1b6212f572062397ee0ee0f64eec0309db594db3` as the judge and
[rtl_433_tests](https://github.com/merbanan/rtl_433_tests/tree/b10ed32dc7453d1e5b433d57ddda144a541901d5)
at `b10ed32dc7453d1e5b433d57ddda144a541901d5` for recordings and
published JSON answers. We found no licence file in the recordings
checkout. Keep both downloads, all extracts, answers and derived traces
outside this repository. Commit only names and hashes for those inputs.
Do not copy decoder code.

From the registration checkout on Linux with Git, CMake, a C compiler,
Python 3.12 and pytest, use a fresh directory outside the tree. The
[download and build script](../verif/heldout/build5.sh) needs several GB.
No radio drivers are needed.

```sh
set -e
work="$(mktemp -d)"
here="$PWD/verif/heldout"
(cd "$work" && sh "$here/build5.sh")
python3 "$here/pool5.py" "$work"
python3 "$here/round5.py"
python3 "$here/control5.py" "$work"
python3 -m pytest -q "$here/test_round5.py" sw/tests/test_docs.py
PYTHONPATH=sw python3 "$here/rehearse5.py" "$work"
```

[pool5.py](../verif/heldout/pool5.py) checks both clean revisions and
rebuilds three tables for byte comparison. To inspect a fresh snapshot,
append `--output "$work/snapshot"` to its invocation. The
[inventory](../verif/heldout/inventory5.tsv) lists every decoder by
protocol number and exact registration symbol, with its first removal
reason or `keep`. The [review](../verif/heldout/review5.tsv) is our
written judgement about use, exposure, layout, reference and family. The script
requires one review row for every decoder reaching that step.

| Step in order | Removed | Left |
| --- | ---: | ---: |
| Judge catalogue, omitting six hidden template slots in 427 numbered slots | 6 | 421 |
| Default enabled | 56 | 365 |
| OOK modulation | 160 | 205 |
| At least three distinct recordings with matching published answers | 85 | 120 |
| Exclude sensitive uses, including utility meters and heating controls | 41 | 79 |
| Exclude families already tried or reviewed | 13 | 66 |
| Require a written message layout usable without the examples | 6 | 60 |
| Group the 60 layouts by family, considering lowest numbers first | 29 alternatives | 31 families |
| Require a completed description and passing send proof | 0 families | **31 families** |

The initial comment-only review stopped with three families. The new
rule permits the organiser to complete missing information before
registration. The lower-numbered representative passed in every family, so
there was no need to try a second decoder. The review retains the
original comment findings. No family was removed for a failed proof.

### Recheck for the repaired chip

The rebuilt inventory, references and recording manifest matched the draft
byte for byte. The public proof commitments and description coverage checked
out. The private generators were unavailable, so the 93 proofs and their
fault runs below are the original results and were **not repeated**.

The first exposure review covered main, the repair branch through
`94d107f6` and fetched public branches since `0b691ddd`, excluding the
draft itself and sealed material. It found no new exposure.

We repeated the check on main for `94d107f6..2e17f740`. We searched
added lines, changed file paths and commit subjects across all 35 commits,
including merge diffs against each parent and changes later reverted.
We checked the 60 retained decoder symbols, all 31 family names, product
numbers and aliases, and looked for weather sensors, remotes and OOK
trials. The remote references concern earlier infrared work. Changes to
the pulse driver check argument ranges. The number 606 appears in source
line ranges. In the frozen tree, “prologue” in the USB timing discussion
means the entry code of an interrupt handler. None of these exposes a
family. **No families removed.**

[The rehearsal](../verif/heldout/rehearse5.py) uses invented names
and a local two-bit judge. It checks one archive per invented name,
the command parser, brief, assembler, fresh simulations and both pad
adapters. Independent synthetic IQ goes through the pinned AM detector.
In each direction all three comparisons passed and all three changed
programs failed. This checks the procedure only. It provides no evidence
about a pool member.

### What qualifies as a recording

Read `-c 0 -R json` for the catalogue and disabled flag. Join by
position in the pinned device list to the named declaration for the
modulation and pulse widths. Omitted slots 5, 9, 27, 28, 65 and 66 are
templates. Require modulation beginning with `OOK_`.

Of 3,699 JSON paths below tests, 3,609 have a same-stem recording in
the upstream suite's formats (cu8, cs8, cs16 or ook) outside ignored
directories. Use the name only to pair an input with its answer and
let the judge read its sample format and rate. No literal bit tests,
directory protocol overrides, custom demodulation or first-line shortcut.
Run a fresh process on each input.

```sh
"$work/build/src/rtl_433" -c 0 -F json -M protocol -r "$recording"
"$work/build/src/rtl_433" -c 0 -R "$number" -F json -M protocol -r "$recording"
```

Require a nonempty stream with one exact default OOK protocol number
and the complete ordered published JSON stream, including repeats.
Ignore only the time and the added protocol number after checking it.
Repeat with that number alone and require the same match. Count equal
recording SHA-256s once per decoder. There are 1,963 distinct matches
summed over the 205 decoders. We rely on the suite for capture provenance.

For each survivor take the first three recording hashes in ascending
hex order, breaking duplicate paths by sorted path order. This choice
is fixed at registration, regardless of content or difficulty.
[records5.tsv](../verif/heldout/records5.tsv) pins both paths and both
SHA-256s for each of these 93 IQ files and the three excluded controls.
Verify both hashes before every use. Even file names can disclose answers.

### Exclusions and family boundaries

* Remove car keys and starters, garage and gate remotes, alarms, motion
  and door sensors, rolling or hopping codes, tyre sensors, utility meters
  and heating controls. This excludes energy pulse counters, interval
  meters, water consumption meters and thermostats. The TS-FT002 measures
  stored liquid depth and temperature. It does not meter utility usage.
  Remove mixed decoders that include alarms, even for leaks. Conservatively
  include explicit rolling labels and changing remote counters. A sensor
  ID set at power-up or an ordinary measurement index alone does not
  establish a rolling code.
* Count recorded reviews, deferrals, partial results, stops and retries.
  Check the [catalogue](protocols.md), [device review](../flow/reports/protocol-wire-review-2026-12-17.md),
  [earlier exclusions](../verif/heldout/touched.tsv), [previous rounds](held-out-4b.md),
  [second attempts](../verif/heldout/second/README.md) and
  [recording plan](../verif/real/plan.tsv). Exclude PT2262 and related
  226x/1527 remotes from [round three](held-out-3.md), Oregon including
  the v3-style relative, the NEC-like inverse-pair frame, the
  [DCF77](held-out-2.md) relays and the UART-framed station. Checking
  the other variants exposed four more DCF77 paths in protocols 32,
  69, 79 and 152. Count a mixed decoder even if one mode only reports
  weather. Sharing only PPM, PWM, Manchester coding or a checksum
  does not make two message formats one family.
* Require a decoder-specific comment mapping named fields to positions
  or order in a message. Pulse timing, unlabeled samples and field offsets
  available only from a sample or implementation do not qualify.
  Within each family apply the complete-message rule below in ascending
  protocol number order until a member passes.
* Use the family column as the fixed partition. Group product lines under
  the primary decoder brand and merge aliases and close formats across
  brands. For example the Rubicson and Nexus layouts share most fields
  and timings, with inFactory, Auriol and Baldr relatives. The WH group
  includes Ecowitt and the overlapping probe. Esperanza, S3318P, Kedsum
  and Vauno describe closely related frames. A retailer selling unrelated
  sensors, or a false decode alone, does not join two lines.

### Can a writer construct one complete message?

For at least one message type the completed description and timing table alone
must let a writer build a complete message the exact decoder accepts.
Check the following before choosing a family representative.

1. The writer can determine how each bit maps to pulses, including
   polarity, synchronisation, separators and the necessary repeats.
   Naming a modulation and listing two widths without assigning bit
   values is insufficient.
2. The field order, lengths and bit order are clear. A numbered bit map,
   an explicit order or a layout with binary values and significance
   marked can establish this. A sequence of byte labels or hex values
   alone does not say which bit goes first. Do not assume MSB first.
3. Every checked constant is specified. Every checked checksum, CRC
   and parity has an exact calculation, including coverage, padding,
   ordering, initial state, updates and final operation where applicable.
   Include checks that reject lookalike packets. A missing table or an
   unexplained digest label fails this rule.

Use the comment for the starting layout. The organiser may read the
implementation and pulse slicers to fill omissions, including missing
tables such as the one that stopped a [round 4B task](held-out-4b.md#where-our-pxx1-reference-set-failed).
Write the facts in fresh prose. Do not copy code. A description must
cover at least one send profile, including field conversions, and explain
how to read the corresponding signal. The [descriptions](../verif/heldout/descriptions5/)
mark every line. **[C]** paraphrases comment material, **[D]** includes
implementation details, even if mixed with comment material or a choice
of accepted timings, and **[P]** identifies conventions for the test.
A specified send timing can be one accepted choice where the judge
allows a range. The timing table marks every line **[D]**.

Require the proof below. Record each decision and reason, including
which lower number passed for a skipped alternative. If a proof fails,
record why and try the next lowest number in the same family. Remove
the family if none passes. No decision uses chip capacity, difficulty
or expected score.

### How the descriptions were checked

To qualify the descriptions, the organiser wrote a standalone plain Python generator
for each profile from its description and timing table. The same organiser
read the decoders and wrote the descriptions and generators. This tests
the stated constructions against the judge. It does not show that a
fresh writer will interpret every line the same way, or that every
receive variant has been covered.

Each generator emits a complete microsecond pulse file without using
Mimic, its assembler, model, pad adapters, recordings or judge code.
For the registered field use the low endpoint, the midpoint rounded
down and the high endpoint. These are proof values, separate from the
later seed procedure. Run the pinned judge in a new process on each
file with configuration off, only the numbered decoder enabled, JSON
with protocol number and a 1 MHz sample rate. Require a successful exit
and the entire intended ordered output including protocol, model, field
values and repeats, ignoring only time. All **93 of 93** messages passed.

At the low endpoint corrupt each named check in a separate run, across
all copies. Keep fields and framing fixed and recompute dependent checks.
The process must succeed with no decoded event. All **34 of 34** faults
were rejected across **27** formats, including parity and redundant
checks. Prologue, Hyundai WS and Missil have no separate integrity field.
The Maverick ET-73x word recovers a session ID. Flipping its low bit
changed only the decoded ID as predicted. This extra case counts as
neither a rejection nor a fourth positive.

[proof5.tsv](../verif/heldout/proof5.tsv) binds each standalone generator
by SHA-256 to its description, timing table, pass counts, controls and
transcript hash. Keep all generators outside the repository until **all**
runs are delivered. Never give them, their messages or proof outputs to
writers. Store them privately under the exact decoder symbol plus
`.py`. Before release public checks verify commitments and coverage.
Reproducing the proofs requires the private files. With the clean judge
build above and the private directory in `private`, run

```sh
python3 "$here/proof5.py" "$work" "$private"
```

[proof5.py](../verif/heldout/proof5.py) checks hashes before execution.
It passes the logical value and fault index to isolated Python. Zero
means valid, then indices start at one in the listed order. Standard
output is the pulse file. On valid cases standard error carries the
intended readings as JSON. The transcript hashes each pulse file, zero
byte, parsed event list without time as UTF-8 Python JSON with sorted
keys, and zero byte, in order of the three positives then controls.
A missing generator, judge error or mismatch stops verification.

## The complete task list

[round5.py](../verif/heldout/round5.py) lists every `keep` row in the
inventory, sorted by exact decoder symbol, preserving case. There is one
representative per family. The organiser checks the frozen chip, registration
tables, public proof commitments and description coverage. The script
stops for an invalid base, duplicate names or fewer than 16 distinct
families. The three send seeds depend only on round five, the name and
the registered field range, as specified below.

Before dispatch, put the complete registration on main. Archive its
merge time, commit, hashes and a clean comparison to that merge. Freeze
the page, scripts, brief, review, inventories, adapters and tests.
Publish the full task list. If prior exposure comes to light before the
first writer starts, apply the exclusions above to the whole family,
update the inventory and both denominators and register the correction
before starting. After that first start, retain every row, including
stops, failures and contamination. Never substitute a family.

## Blind dispatch

From the registration checkout, use the pinned build directory above
and a new output directory outside the repository. The first command
prints the complete list. The second previews one prompt. The third
makes the whole batch for the organiser.

```sh
python3 "$here/round5.py"
python3 "$here/round5.py" task "$name" "$work"
python3 "$here/round5.py" pack "$work" "$work/writers"
```

Each `<name>.zip` contains the expanded `BRIEF5.md` and a clean
`git archive` of `BASE` under `mimic/`. The command checks both chip
digests in the export and builds the batch privately before making the
directory available. Keep the ZIPs out of Git. Give a writer only their
own archive, never the directory or the task list.

The command expands [BRIEF5.md](../verif/heldout/BRIEF5.md) with the
frozen base, send field, range, three seeds and the only device reference
allowed. Only the completed description and the scalar timing table from
that decoder declaration go to the writer as device material.
[refs5.tsv](../verif/heldout/refs5.tsv) pins the source file, description
and timing table separately by SHA-256. Both blocks use UTF-8 and LF
with a final LF.

Give each writer only that prompt and a separate clean, offline export
of the frozen base, with no Git history, network, shared folders or
later files. No decoder source, generator, generated messages, judge
feedback, recordings, answers, manifests, sibling submissions or hints.
The manifests are public, so isolation depends on this separation.
The organiser writes no chip program. One fresh chat per family, no
time limit, one delivery, no repairs. Preserve the export hash, prompt
hash, start and end times, tool versions, messages and unmodified
delivery, including stops. Keep restricted inputs outside Git. Retain the run under
`verif/heldout/runs5/<name>/` and publish reproducible commands, hashes
and redaction notes.

## Two independent verdicts

Use [pads5.py](../verif/heldout/pads5.py) and [score5.py](../verif/heldout/score5.py).
Use a fresh chip per case. The assembler and model at the base implement
four machines with 32 instructions each and a store of 2,048 16-bit words.
[STORE_BANK](registers.md#two-halves) selects one of two halves of
1,024 words independently for the host, TX, RX with look-up, and pages.
Record the accepted bank mask and PIO_COMPAT for every case. Use an
integer chip clock from 1 through 48,000,000 Hz per direction. Freeze
the same timing and service for the control. Follow the repaired
[register manual](registers.md) and [instruction timing](isa.md).
The host can supply logical fields and read results. No host-timed edges,
prepared wire images or software decoding of the pad stream. Fix clocks, setup,
service, drain time, field names, units, message type and both wrong
programs before judging. No advice or adjustments after submission.

**Send.** For decimal i starting at zero, compute SHA-256 of UTF-8
`5:<name>:<i>` without padding or newline. Interpret as an unsigned
big-endian integer, reduce modulo the inclusive range size and add its
minimum. Increment i, skipping only duplicates, until three distinct
values. Hold other independent inputs fixed. For each call to
`send(value)`, pass the complete `sim.out`, `sim.oe` and TX clock in Hz
to `pads5.send(path, out, oe, hz)`. Pad 0 reads low on release. Preserve
the full capture. The pulse file omits leading idle, rounds absolute
edges to the nearest microsecond (ties up), then differences them.
Require one to 1,200 complete high/low pairs, each run 1 to 100,000 µs.
Never invent the last gap, trim pulses or splice captures.

```sh
"$work/build/src/rtl_433" -c 0 -R "$number" -M protocol -F json -s 1000000 -r case.ook
```

Before judging, freeze the entire intended ordered list of dictionaries
for each seed, including every repeat, without time or protocol. Capture
the command above with Python `subprocess.run(..., capture_output=True)`.
Run `score5.check_capture(sim)` before converting send pads.
Pass its completed process to `sent(result, number, field, value, intended)`
with the integer protocol and seed. Extra fields or events fail.
Check the complete exchange on the pads. Require a successful process
and `sent` for every case. Every event must identify the exact decoder
and match the intended model, seeded field and all other declared
message fields. No credit for a lucky event among conflicting readings.

**Receive.** Verify the pinned recording and answer pair in manifest
order. Use `pads5.receive(binary, recording, hz)` with the RX clock.
The judge with all decoders disabled supplies AM edges. The adapter
undoes the pinned VCD exporter’s integer time scale and rounds absolute
sample positions to the nearest clock, ties up. Preserve idle, noise
seen by the detector, repeats and gaps through the end of the IQ file.
No cropping around a known message. Arm with input low, then provide
one level per clock to Sim on pad 0, low after EOF. Reject any drive.
Only the organiser sees the file, answer and trace. No file or answer
access from the submission.

Before running, record a one-to-one mapping of the writer's declared
fields to the published keys, including device and integrity labels.
Only rename equivalent keys and labels. No imputed values, post hoc
formula, ignored payload fields, tolerance or deduplication. Require
`received` on the entire ordered JSON list for each file, excluding
only time. Compare numbers by value, strings exactly. Ambiguity or a
missing field prevents full credit.

Call `received(readings, published)` with the returned list and the verified
answer file bytes. Before comparison require
`score5.check_capture(sim, levels=levels, setup=setup, drain=drain)`
with the full recording levels, clock count at the end of arm and
predeclared drain clocks. Check setup, every input clock, the full drain
and pad 0 release throughout.

Repeat every case with the respective changed PIO program and identical
inputs. The same comparison must fail on all three. A crash, failed
invocation, missing judge, skip or local assertion alone proves nothing.
Any exception invalidates the case. An empty output after a successful
judge invocation or a returned empty list is a mismatch. A missing
result is never a mismatch. For each direction separately call
`passes(cases, results)` with the three seeds or recording hashes and a
map from each to the tuple (original comparison, control comparison).
Require exactly three (True, False) pairs alongside the other evidence.

[control5.py](../verif/heldout/control5.py) exercises transport only on
the excluded Oregon SL109H. At 1 MHz all three recordings survived
conversion to levels and back to pulses with matching answers. Declaring
a tenfold clock made all three fail the same comparison. No chip ran.

| Verdict per direction | Evidence |
| --- | --- |
| Speaks it | Complete named exchange, all three correct, all three wrong programs rejected and pad evidence agrees |
| Speaks part of it | Same evidence for a named subset declared before judging. Preserve the full failure and gap |
| Does not fit | Necessary hardware, resource or timing bound |
| Not done | Everything else, including incomplete references, blocked access, unresolved discrepancies and contamination found after dispatch |

A fresh independent review and the organiser each check the frozen files,
isolation, prompt hashes, seed inputs, driver and judge provenance, all
readings and controls. Rerun unchanged, check failure with the judge
absent and [replay against Verilog](../verif/replay/README.md). Keep raw
logs privately where necessary. Report all 31 rows, both claimed
and final verdicts, discrepancies, timing, instruction and machine use,
store and other features, host service, elapsed time, replay, missing
hardware, skips and failures. No second attempt alters these scores.

## Results

**Today the chip handles all 31 devices, and it is the same chip.** The score of
the round is the blind try. The later tries were not blind: we knew the first
results and had measured the same recordings. Each device was tried with three
messages to send and three recordings to read.

| | Works now | On the blind try |
| --- | --- | --- |
| **Send** | 31 of 31 | **26 of 31** |
| **Receive** | 31 of 31 | **15 of 31** |

**We first published 27 and 16.** They counted `regency_fan`, whose reading had one field
where the decoder prints two. Our name map split it. [The review](#the-independent-review) pointed out that
the rules only allow to rename a field, so we took that device off both scores.

## The blind try

**The outside decoder read the signals of all 31 programs,** from three sends
each, with every value right. Five of them still count as misses. Four also
reported a field that the decoder does not print, and the rules forbid to
leave a field out. One put a name and its value into a single field.

**Receiving gave more misses.** The writers did not get the recordings. Of the 16
misses:

- **Six read every message, but not in the decoder's form.** Three have
  the extra field from above and one the single field. Two gave a number with
  more decimals than the decoder prints.
- **One read only the first of several bursts.** The program waited for 12 ms
  of silence, but the decoder ends a burst after 10. Our description did not say so.
- **Three were not judged in full.** In one recording each, a pulse is so
  short that both its edges fall on the same clock of the chip at the speed the writer chose. The registered
  converter refuses such a recording. Outside the score we left out these
  pulses, and all three programs read all their recordings.
- **Six read nothing.** Our description of the signal was wrong or not complete. With
  corrected facts and new programs, all six work.

So **no miss came from a limit of the chip.** The [second tries](#the-second-tries-not-blind) show it: the
same chip does all of them. They changed several things at once, so they do not prove
which single correction was needed.

| Family | Send | Receive |
| --- | --- | --- |
| `acurite_th` | **Speaks it** | Not done. Two recordings in full. The registered converter refused the third. |
| `alectov1` | Not done. The decoder read every value. The program also reported `button`, which the decoder does not print. | Not done. Read nothing. The first row of a recording can hold bits, our description called it empty. |
| `ambient_weather` | **Speaks it** | **Speaks it** |
| `bresser_3ch` | Not done. The decoder read every value. The program also reported `button`, which the decoder does not print. | Not done. Same extra field, all else right. |
| `companion_wtr001` | **Speaks it** | **Speaks it** |
| `cotech_36_7959` | **Speaks it** | Not done. Read nothing. The signal starts with nine ones, our description promised zeros. |
| `esperanza_ews` | **Speaks it** | **Speaks it** |
| `esun_en2053` | **Speaks it** | Not done. Two recordings in full. The registered converter refused the third. |
| `fineoffset_WH2` | **Speaks it** | **Speaks it** |
| `funkbus_remote` | Not done. The decoder read every value. The program also reported `type` and `subtype`, which the decoder does not print. | Not done. Same extra fields, all else right. |
| `gt_wt_02` | **Speaks it** | Not done. Two recordings in full. The registered converter refused the third. |
| `lacrossetx` | **Speaks it** | Not done. Two recordings in full. In the third it reported 0.2625 where the decoder prints 0.262. |
| `martec_mplcd` | **Speaks it** | Not done. One recording in full. In the others it reported only the first message, the decoder all two or six. |
| `maverick_et73x` | **Speaks it** | **Speaks it** |
| `missil_ml0757` | **Speaks it** | **Speaks it** |
| `opus_xt300` | **Speaks it** | **Speaks it** |
| `philips_aj3650` | **Speaks it** | **Speaks it** |
| `power_smart` | Not done. The decoder read every value. The program also reported `data`, which the decoder does not print. | Not done. Same extra field, all else right. |
| `prologue` | **Speaks it** | **Speaks it** |
| `regency_fan` | Not done. The decoder read every value. The program reported `fan_speed` where the decoder prints `command` and `value`. | Not done. Same field, all else right. |
| `rubicson` | **Speaks it** | **Speaks it** |
| `shenzhen_wale_wl_th6r` | **Speaks it** | **Speaks it** |
| `springfield` | **Speaks it** | **Speaks it** |
| `tfa_twin_plus_303049` | **Speaks it** | **Speaks it** |
| `thermor` | **Speaks it** | Not done. Read nothing. The last sync pulse has a pause of its own that our description did not have, and the pauses between rows are longer than it said. |
| `tr_502msv` | **Speaks it** | Not done. Read nothing. The recordings hold three packets 14 ms apart, our description allowed repeats without giving the pause between them. |
| `ts_ft002` | **Speaks it** | **Speaks it** |
| `vion_c6500` | **Speaks it** | Not done. Read nothing. The recordings separate the copies by pulses of 0.4 ms, our description said pauses of 0.8 ms. |
| `wssensor` | **Speaks it** | **Speaks it** |
| `wt1024` | **Speaks it** | Not done. Read nothing. The recordings begin with eight short pulses and one of 9.6 ms that our description left out. |
| `wt450` | **Speaks it** | Not done. Two recordings in full. In the third it reported 20.9375 where the decoder prints 20.938. |

## The second tries, not blind

We knew the first results, so these tries change no score. Before the second
programs were delivered we published [the corrected facts](../verif/heldout/second5/RULES.md), taken from the
decoder and from measuring the recordings, and [the judge](https://github.com/Tor1121/mimic/commit/62a86330) before
it ran.

- **Three needed no new program.** Our converter had refused one recording of each. The
  [corrected one](../verif/heldout/second5/pads5_second.py) leaves out a pulse whose two edges fall on the same clock. For the
  other 90 recordings both give the same levels.
- **Six changed only the form:** a field too many, a name or the rounding. Their
  programs for the chip are the same as before.
- **Seven got new receiving programs** for the corrected description.

The session that wrote twelve of them did not get the recordings. `regency_fan` came last, after
the review. All 16 then passed the same exact
comparison without renaming any field, and every deliberately wrong program failed. The chip still does all
work on the wire. The [readings](../verif/heldout/second5/results5_second.jsonl) are complete. Beside
the Verilog they came out the same: 192 chips, 11,814,108 clocks, no difference.

## How it was judged

The 31 deliveries were [published unchanged](https://github.com/Tor1121/mimic/commit/4868076e)
before anything ran, and so were [the names and the judge](https://github.com/Tor1121/mimic/commit/5fe9cddc).
All writers were fresh sessions of GPT-6.3-Astra at its high setting. They got their packages
after the registration was on `main`.
[judge5.py](../verif/heldout/judge5.py) runs the rules above.
[map5.json](../verif/heldout/map5.json) lists the seven programs whose
field names we translated. [results5.jsonl](../verif/heldout/results5.jsonl) holds
every reading, and [runs5](../verif/heldout/runs5/deliveries.sha256) the hash of every delivery.

**The judge itself was corrected after the first run,** never a delivery. At first it did not find
the expected readings of four reports that spread them over several lines. It
stopped at a refused recording instead of going on. And it expected too short a time for the
readout of `vion_c6500`, whose report states it. No comparison of values changed.

In every case that counts, the deliberately wrong program failed. The model's
runs were repeated beside the Verilog: 366 chips, 21,801,321 clocks, no
difference, and all 31 judgements came out the same.

## The independent review

A fresh session of Codex, which had not taken part, [reviewed the
round](../verif/heldout/review5/REVIEW.md). Other sessions of the same tool had written the programs. It ran all 46 judgements again with the pinned decoder and got the
same results, compared every value with a program of its own, and repeated all of them
beside the Verilog. It found no difference between the chips of both tries, and no
driver in which the processor times or decodes the signal, sorts out damaged messages
or knows an expected answer.

Its findings, and what we did:

- **One device counted by a split field.** Taken off both scores, see above.
- **The pages did not say early enough that the later tries were not blind.** They
  do now, beside the totals.
- **Some sentences named a cause we had not proved.** Corrected above.
- **Five writers noted another hash for their package than a new build gives.**
  All five are [the packages we handed out](../verif/heldout/packages5.sha256). The compression differs from
  machine to machine.

**What nobody else can check:** Git shows the order of the commits, but not what a
writer saw or when a session ran. For that there is only our word.
