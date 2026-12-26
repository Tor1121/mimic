# Held-out round 5 · pulses on one wire

**Registration only.** Eight of 37 families will be drawn. Each writer
gets one task with two directions. Can the chip send three messages that
an outside decoder reads correctly? Can it read three real recordings
that the writer has never seen?

This measures **one kind of signal**, on-off keyed pulses on one wire,
in simulation, without a radio. The recording has already passed through
a receiver. We do no tuning, transmission or test of RF performance.
The pool includes many weather sensors. It cannot tell us how the chip
would fare across arbitrary protocols. Publish **send out of eight** and
**receive out of eight** separately. Never add either to any earlier score.

## The frozen chip

Start every writer and every replay at main commit
`0b691ddd0e9c342b35c45b8a3b0cdff6c3ffa22e`. Check the entire tree
against that commit before and after each delivery. Only additions in
the assigned run directory are allowed. [round5.py](../verif/heldout/round5.py)
also checks these groups using the [round four](../verif/heldout/round4.py)
SHA-256 rule. In basename order hash UTF-8 basename, zero byte, contents
and zero byte for each file.

```
src/ 11 .v and .vh files excluding RM_*                 add7a0d0efbe9383acf696980bf14e5dc9498521ea193e6df8f26d55d0a9f355
sw/mimic/ asm isa model store sim host regs spi (.py)   b9684ab40d2aba817fbcb7150fa8f9d2ffbb133387114d1e5954bd2728222272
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
python3 -m pytest -q "$here/test_round5.py"
```

[pool5.py](../verif/heldout/pool5.py) checks both clean revisions and
rebuilds three tables for byte comparison. To inspect a fresh snapshot,
append `--output "$work/snapshot"` to its invocation. The
[inventory](../verif/heldout/inventory5.tsv) lists every decoder by
protocol number and exact registration symbol, with its first removal
reason or `keep`. The [review](../verif/heldout/review5.tsv) is our
written judgement about use, exposure, layout and family. The script
requires one review row for every decoder reaching that step.

| Step in order | Removed | Left |
| --- | ---: | ---: |
| Judge catalogue, omitting six hidden template slots in 427 numbered slots | 6 | 421 |
| Default enabled | 56 | 365 |
| OOK modulation | 160 | 205 |
| At least three distinct recordings with matching published answers | 85 | 120 |
| Exclude sensitive uses | 35 | 85 |
| Exclude families already tried or reviewed | 9 | 76 |
| Require a written message layout usable without the examples | 6 | 70 |
| Keep the lowest protocol number in each family | 33 | **37** |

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
is fixed before the draw, regardless of content or difficulty.
[records5.tsv](../verif/heldout/records5.tsv) pins both paths and both
SHA-256s for each of these 111 IQ files and the three excluded controls.
Verify both hashes before every use. Even file names can disclose answers.

### Exclusions and family boundaries

* Remove car keys and starters, garage and gate remotes, alarms, motion
  and door sensors, rolling or hopping codes and tyre sensors. Remove
  mixed decoders that include alarms, even for leaks. Conservatively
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
  [DCF77](held-out-2.md) relay and the UART-framed station. These are
  conservative boundaries. Sharing only PPM, PWM, Manchester coding or
  a checksum does not make two message formats one family.
* Require a decoder-specific comment mapping named fields to positions
  or order in a message. Pulse timing, unlabeled samples and field offsets
  available only from a sample or implementation do not qualify. A layout
  can still lack a checksum rule, constant, repeat count or variant. Keep
  those risks. No filter for ease, chip capacity or likely score.
* Use the family column as the fixed partition. Group product lines under
  the primary decoder brand and merge aliases and close formats across
  brands. For example the Rubicson and Nexus layouts share most fields
  and timings, with inFactory, Auriol and Baldr relatives. The WH group
  includes Ecowitt and the overlapping probe. Esperanza, S3318P, Kedsum
  and Vauno describe closely related frames. A retailer selling unrelated
  sensors, or a false decode alone, does not join two lines. The inventory
  gives the retained number for every duplicate.

## The draw stays closed

The **only field to fill** is the marked `ROUND` in
[round5.py](../verif/heldout/round5.py). Set it just before merge to a
future [quicknet](../verif/heldout/draw4/quicknet-info.json) round.
Round 1 is Unix second 1692803367, with a three-second period. Pin chain
`52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971`.

**Everything must be on main before that round's scheduled UTC instant
and before its output is published.** Include the number, page, scripts,
brief, review, inventories, adapters and tests. Archive GitHub merge time,
commit, file hashes and a clean comparison to that merge. Freeze all
of them. A late merge, changed registration or earlier exposure found
before dispatch voids the draw. Register anew with a future round.
Wait for a delayed beacon. Never switch rounds, replace a drawn task
or drop a failure.

After publication follow the [signature verification procedure](../verif/heldout/draw4/README.md#beacon-and-signature)
using the registered round and chain. Archive the original response,
client version, verification log and matching verified JSON. Stop unless
the signature verifies. The local script checks time, round, signature
shape and SHA-256 of signature bytes against randomness. It does **not**
authenticate a beacon. Publish verification and the ordered draw before
dispatch.

```sh
python3 "$here/round5.py" round
python3 "$here/round5.py" draw "$verified_response"
python3 "$here/round5.py" task "$verified_response" "$name" "$work"
```

Use each exact symbol as the key, preserving case. Hash the UTF-8 text
of the 64 lowercase randomness hex characters, a literal colon and the
key without a newline. Sort by SHA-256 bytes ascending, ties by key bytes.
Take the first **eight without replacement**. The
[offline tests](../verif/heldout/test_round5.py) rank invented keys only.

## Blind dispatch

The organiser runs the last command once per selected name. It expands
[BRIEF5.md](../verif/heldout/BRIEF5.md) with the frozen base, send field,
range, three seeds and the only device reference allowed. The extractor
takes the specified whole lines inside descriptive comments and a table
of modulation and numeric pulse timings from that exact declaration.
It omits implementation, sample frames, links and test data.
[refs5.tsv](../verif/heldout/refs5.tsv) pins the source file, extracted
comment and timing table separately by SHA-256. Excerpts join with a
blank line. Both blocks use UTF-8 and LF with a final LF.

Give each writer only that prompt and a separate clean, offline export
of the frozen base, with no Git history, network, shared folders or
later files. No decoder source, judge feedback, recordings, answers,
manifests, sibling submissions or hints. The manifests are public, so
isolation depends on this separation. The organiser writes no protocol
program. One fresh chat per family, no time limit, one delivery, no
repairs. Preserve the export hash, prompt hash, start and end times,
tool versions, messages and unmodified delivery, including stops. Keep
restricted inputs and excerpts outside Git. Retain the run under
`verif/heldout/runs5/<name>/` and publish reproducible commands, hashes
and redaction notes.

## Two independent verdicts

Use [pads5.py](../verif/heldout/pads5.py) and [score5.py](../verif/heldout/score5.py).
Use a fresh chip per case. The assembler and model at the base implement
four machines of 32 instructions and the 1,024-word store. The host can
supply logical fields and read results. No host-timed edges, prepared
wire images or software decoding of the pad stream. Fix clocks, setup,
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

Repeat every case with the respective changed PIO program and identical
inputs. The same comparison must fail on all three. A crash, failed
invocation, missing judge, skip or local assertion alone proves nothing.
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
logs privately where necessary. Report all eight rows, both claimed
and final verdicts, discrepancies, timing, instruction and machine use,
store and other features, host service, elapsed time, replay, missing
hardware, skips and failures. No second attempt alters these scores.

## Results

At draft registration the beacon field is blank. No names have been drawn,
no protocol program written and no candidate tried on the chip.
