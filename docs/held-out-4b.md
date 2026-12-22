# Held-out round 4B · five more wire protocols

**Registration only.** Draw four of five from DSView. The candidates
span a programming port, a processor service bus, a serial peripheral
bus, RF front-end control and pulse-coded radio control. Each has a
decoder outside the [pinned sigrok inventory](../verif/heldout/decoders-71f4514.tsv).
The [infrared draw](held-out-4.md) stands alongside this one. Report
the two sets of four separately. Neither can supply a replacement for
the other. No draw or protocol attempt has taken place.

## The chip, frozen

Use the same main commit as the infrared round,
`ae2ad2d47c53db8e519b83241db508e46aecd1e6`. This fixes what writers
can read as well as what programs mean. As in [round three](held-out-3.md),
hash files in basename order, each UTF-8 basename, zero byte, file
contents and zero byte, with SHA-256.

```
src/ all 11 .v and .vh files except names starting RM_    63bd79ec47c674b5bfd6ae36aff11f3fb19dde24020c3a052c523fd2d5053559
sw/mimic/ asm.py isa.py model.py store.py                 cc0e2f8523469bb1dac576c2ddb8805e69779be13d781def7da99a3bd9ce8ba4
```

Check the groups before dispatch and on each submission. Only additions
in the assigned run directory are allowed. No chip change can earn credit.

## The pool

[DSView's decoder catalogue](https://github.com/DreamSourceLab/DSView/tree/2e9e2c8e726df4ef5687d39b83d4f797cc44b574/libsigrokdecode4DSL/decoders)
belongs to an external logic analyser project. It shares much of its
history with sigrok. Count only the extra wire protocols. We chose
this catalogue and the family boundaries here. No choice depends on
clock rate, number of pins, manual availability or expected success.

[round4b.py](../verif/heldout/round4b.py) reads the declarations in
each immediate subdirectory's pd.py without executing it. The
[snapshot](../verif/heldout/dsview-2e9e2c8.tsv) records directory,
decoder ID, inputs and tags at `2e9e2c8e726df4ef5687d39b83d4f797cc44b574`.
Use directory names as keys throughout, including in the draw.

| Step | Left |
| --- | ---: |
| All DSView decoders | 150 |
| Require the sole input to be logic levels | 86 |
| Drop the seven tagged Util and the example template | 78 |
| Subtract every directory in the full 131-entry sigrok snapshot at `71f451443029322d57376214c330b518efd84f88`, even where the input changed, as for DMX512 | 19 |
| Remove prior exposures, aliases and previously considered families below | 5 |

### What has already been seen

The [exclusion file](../verif/heldout/touched4b.tsv) accounts for all
14 removals. Changing role, bus width, speed or decoder spelling cannot
buy a second entry. We exclude reviewed and deferred families as well
as working ones. These are conservative exclusions, not claims that
the chip has run every variant.

| Removed directories | Evidence |
| --- | --- |
| `0-i2c`, `1-i2c`, `0-spi`, `1-spi`, `0-uart`, `1-uart` | Duplicate instances of three buses already in [the catalogue](protocols.md) and [the original exclusions](../verif/heldout/touched.tsv) |
| `gpib` | Parallel IEEE-488 in [round two](held-out-2.md) |
| `cjtag-oscan0` | Despite the directory name the ID is `cjtag_oscan1`. See [round three](held-out-3.md) and the [OScan1 retry](../verif/heldout/second/cjtag/REPORT.md) |
| `st7789` | The ST7789 display example was already the reason to drop ST7735 in [round one](held-out.md) |
| `can-fd`, `qspi`, `smart qspi` | CAN and SPI including flash are established families. These exclusions cover variants even where FD or quad operation remains untried |
| `eth_an` | [Ethernet link pulses](architecture.md) already run. Fast link pulse negotiation is a distinct extension within that family |
| `mipi_dsi` | MIPI DSI was already [reviewed and deferred](protocols.md#wire-trials-on-december-17). The third round's `dsi` was a lamp ballast |

Check all earlier rows including partial results, document stops and
[second attempts](../verif/heldout/second/README.md). In particular,
Commodore IEC uses a serial handshake, distinct from the parallel
IEEE-488 trial despite the IEC name. PXX1 is the pulse link to a
radio module. Neither the existing UART S.BUS nor the PT2262 remote
trial sends that format. The audit covers recorded work only.

```
c2
fsi
iec
mipi_rffe
pxx1
```

## Specifications and the judge

The [profiles](../verif/heldout/profiles4b.tsv) fix the digital
transaction, direction, channel order and field to vary. Every
[reference](../verif/heldout/specs4b.tsv) is pinned by URL, revision
and file SHA-256. These limits apply even if more is delivered.

| Name | Scored transaction | Reference and limitation |
| --- | --- | --- |
| c2 | Address Write, varying the address byte | Silicon Labs C2 Interface specification |
| fsi | Master absolute-address byte write with acknowledgement, varying data | OpenBMC Linux FSI master wire definitions, GPIO framing and CRC |
| iec | Talker addresses listener and sends a final acknowledged byte, varying data | Commodore IEC Serial Bus Protocol Reference, a secondary account |
| mipi_rffe | Master writes a register through bus park, varying data | Published design specification for a subset of RFFE |
| pxx1 | Transmitter sends a normal eight-channel pulse frame, varying model ID | OpenTX standard PXX1 frame and bit transport definitions and CRC table |

Two profiles use published sender code as a wire reference, following
the [device review](../flow/reports/protocol-wire-review-2026-12-17.md).
This relaxes round three's reading rule for FSI and PXX1 only. The
listed files may be read for wire definitions only. No external code
may supply the test's signal, expected answers or program. No writer
may read a decoder implementation. Disclose these two profiles in
comparisons with document-only runs.

The judge is the unmodified DSView decoder in the matching directory
at the catalogue commit, loaded by that commit's libsigrokdecode4DSL
with default options. The ID for `c2` is `C2`. All other IDs match
their directories. [build4b.sh](../verif/heldout/build4b.sh) builds
that runtime with [capture4.c](../verif/heldout/capture4.c). The
adapter transposes one byte per model clock into DSView channel buffers
and prints time spans, classes and annotation text. It has no protocol
rules or verdicts. Keep the entire resolved capture and raw output.
The writer's checks against the reference supplement the outside reading.

To audit from the registration checkout on a Linux worker with a C
compiler, Python 3.12 development files and GLib, use a fresh directory.
The build script includes a checked header download for Debian 13 amd64.

```sh
work="$(mktemp -d)"
cp verif/heldout/build4b.sh verif/heldout/capture4.c "$work"
(cd "$work" && sh build4b.sh)
python3 verif/heldout/round4b.py verify "$work/dsview"
python3 verif/heldout/round4b.py
```

## The draw and when it counts

Use the same future [drand quicknet round 35,045,812](https://api.drand.sh/52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971/public/35045812)
as the infrared draw, **2026-12-22 12:00:00 UTC**. The two pools
have disjoint keys. This page, both scripts, both inventories, the
exclusions, profiles, references, brief and capture tools must be on
main before that instant and before any task starts. Freeze everything
above “Results” and those files. Archive GitHub merge times and hashes.
If late or a prior exposure emerges before dispatch, void this draw
and register again with a future number. Wait for a delayed beacon.
Never switch rounds, replace a drawn name or drop a failure.

Verify that exact round and signature with a verifying client on the
printed chain. Publish the response, verification record and ordered
draw before dispatch. For each key hash the UTF-8 text of the 64
lowercase hex characters of `randomness`, a literal colon and the
directory name with no newline. Order by ascending SHA-256 bytes,
breaking ties by name bytes. Take the first **four without replacement**.

```sh
python3 verif/heldout/round4b.py round
python3 verif/heldout/round4b.py draw "$randomness"
python3 verif/heldout/round4b.py task "$name"
```

## Who writes the programs, and with what

Paste only the complete output of the last command for each drawn name
into a separate fresh coding chat with a clean project checkout. It
expands [the brief](../verif/heldout/BRIEF4b.md) with the exact base,
checksums, references, role, seed rule and judge command. Earlier work
at the base is visible. No sibling submissions, time limit, coaching,
repairs or second task. One draft per delivery. Keep each run as
delivered under `verif/heldout/runs4b/<name>/` and archive the prompt,
times, tool version and all messages verbatim in ORGANISER.md, even
for a stop with no delivery. The organiser writes no program.

## The four verdicts

Use the [original definitions](held-out.md#the-four-verdicts) for the
registered exchange. The second role is tried and reported on the
same row without changing the score.

| Verdict | Evidence |
| --- | --- |
| **Speaks it** | Complete exchange on the model pads. DSView recovers all three distinct seeded values driven by the chip. The same comparison rejects a deliberately wrong program. The pin checks agree with the reference |
| **Speaks part of it** | The same three comparisons and negative control for a named subset. Keep the full failure and identify the gap |
| **Does not fit** | A necessary timing, resource or mechanism bound rules out the exchange on this chip |
| **Not done** | Everything else, including access failures, absent delivery, contamination discovered after dispatch or an unresolved discrepancy |

## What will be reported

After delivery a separate fresh review task verifies commits, references,
decoder provenance, pad captures, seed values and negative controls,
reruns each unchanged test and confirms it fails without the judge.
The organiser reads each submission, repeats the checks and
[replays](../verif/replay/README.md) against Verilog. Preserve logs,
including skips and failures. Publish all four rows and totals out of
four, with claimed and final verdicts, reasons, instructions, machines,
store and hardware features, host timing, fastest rate and clock,
second role, elapsed time, messages, raw readings, mutation, replay
and missing hardware. These trials measure selected digital exchanges
in simulation. They cannot establish whole-device interoperability.

## Results

### Draw · 2026-12-22

Quicknet round **35,045,812** at **12:00:00 UTC** gave the verified seed
`e3f051a2aedb8a66ebdc85d8637f8b77c89869cb24ed161d5ea33eff1cfe1870`.
The [registered draw](../verif/heldout/draw4/round4b.txt) selected these
four in order. Each link opens the exact prompt. All verdicts are pending.

1. [iec](../verif/heldout/runs4b/iec/ORGANISER.md)
2. [mipi_rffe](../verif/heldout/runs4b/mipi_rffe/ORGANISER.md)
3. [fsi](../verif/heldout/runs4b/fsi/ORGANISER.md)
4. [pxx1](../verif/heldout/runs4b/pxx1/ORGANISER.md)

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

For a capture byte `0x05` (binary `00000101`), channels 0 and 2 are
high and the other six are low for one model clock. [The adapter](../verif/heldout/capture4.c#L53-L65)
packs successive samples of each channel together. Only the decoder
can say whether they form a valid message.
