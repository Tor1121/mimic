# Held-out round 4B · pxx1

**Verdict — Not done.** I stopped at reference verification. The four
registered OpenTX files match their hashes, but the required CRC-16 table
is missing from that set. The adapter built and the judge loaded.

## Why the table matters

The scored exchange is one chip-driven normal eight-channel pulse frame
into the module. In `pulses/pxx1.cpp` lines 142–172 the model ID is the
first protected byte. The two CRC bytes precede the closing flag.
`pulses/pxx1.h` lines 39–53 and 164–168 specify a zero start, a byte
update using `crc16tab_1189` and high byte first. The very first update
therefore needs table entry 55, 22 or 62 in the three cases.

* `pulses/pxx1.h:25` includes `crc.h`. Line 48 uses the table and line 52
  only declares an array with a different name.
* `crc.cpp:21–36` includes the same header, lists two table **pointers**
  and uses a selected table. The two arrays defined below are eight-bit
  tables. Neither supplies the PXX1 entries.
* Neither `pulses/pxx.h` nor `pulses/pxx1.cpp` defines the table.
  The set gives no rule for interpreting the suffix `1189` as a polynomial,
  a particular entry or a bit ordering for generating entries. The shift
  direction of the byte update alone does not specify the lookup values.

The run needs an authorized, hash-pinned definition of `crc16tab_1189`
or an equivalent unambiguous table-generation rule. I did not retrieve
the unlisted header, infer a table from its name, consult decoder source
or try candidate CRCs against the judge. I read the four requested Mimic
documents at the frozen base. I did not inspect sibling runs.

## Evidence at the stop

The seed strings are UTF-8 with no newline. The first three unsigned
big-endian SHA-256 digests gave distinct IDs without a retry.

| Input | Digest | ID |
| --- | --- | ---: |
| `4b:pxx1:0` | `9a6e983f34bc79350ad27739b5579b3ccdeaf4459905dcf6018dd3a0410d2a38` | 55 |
| `4b:pxx1:1` | `8db5af73497d308acd040ecf33e53c89e9c0fd585935f2c851ee23db6f26cdfe` | 22 |
| `4b:pxx1:2` | `ceeb2f27da3a792bf939fe461ea5a0af8ceb35515a231b312bd435de99a6873b` | 62 |

No other inputs were exercised. The sole judge invocation was the required
load check without samples or rate. Exit status was 0. Complete stdout follows.

```text
Loaded pxx1 (1 channels)
```

Complete stderr follows.

```text
srd: Destroyed session 1.
```

There were no frame attempts, misses, annotations, pad captures, pytest
runs or PIO mutations. Neither the scored direction nor the opposite
module-receive role was exercised. No program or driver existed at the
stop. No host service, instructions, machines, store words, streams,
addressed reads or writes, pages, CRC hardware, PIN_MATCH or four-line
FIFO transfers were used. No timing assumptions were tested and no rate
was demonstrated at 40 MHz or any other clock. There is no evidence of a
hardware bound or a need for a chip change.

Elapsed time from opening the pasted request through the reference check
was about one minute, excluding environment startup and report delivery.

## Reproduction

Run in a fresh clean Mimic checkout with the branch name available.
The fetched main tip was `6034bc5cc17e9226092f7fc50cb24db48e83c659`.
Only the two transport files came from main. DSView HEAD was
`2e9e2c8e726df4ef5687d39b83d4f797cc44b574` with a clean status.
Git 2.56.1, curl 8.14.1, GNU coreutils 9.7, GCC 14.2.0, Python 3.12.14
and GLib 2.84.4-3~deb13u5 were used. The build verified the fallback
headers (`headers.deb: OK`). Compiler warnings concerned a redefinition
of `_POSIX_C_SOURCE` and deprecated Python APIs `PyEval_InitThreads`
and `Py_SetPythonHome`.

```sh
set -e
git fetch origin main
git checkout -b heldout4b/pxx1 ae2ad2d47c53db8e519b83241db508e46aecd1e6
export CAPTURE_DIR="$(mktemp -d)"
for file in build4b.sh capture4.c; do
    git show "origin/main:verif/heldout/$file" > "$CAPTURE_DIR/$file"
done
(
    cd "$CAPTURE_DIR"
    sha256sum -c - <<'CHECKS'
fbc5beb0d90b7dee3b28897218d45727e57283c50ad430bc74a5ee496f289385  build4b.sh
98a6ccde2b29643748f35e1c4c6534e5e09edb556ad5f2d99f2114fa8d688d48  capture4.c
CHECKS
    sh build4b.sh
)
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
"$CAPTURE_DIR/capture4" "$DECODERS" pxx1 pxx1

cat docs/start-here.md docs/tutorial.md docs/isa.md docs/registers.md
git -C "$CAPTURE_DIR/dsview" rev-parse HEAD
git -C "$CAPTURE_DIR/dsview" status --porcelain

refs="$(mktemp -d)"
cd "$refs"
cat > manifest <<'URLS'
154c7097a8541533a4805ecf63b5c09d1fd40c57fd61fdc9e4d911cd405ae2e1  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx.h
4a6b543b2893abea586af8928bfb15c121facbcd81106a656d4318b49c832bed  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx1.h
f1b5c03e91c61055268827bce2ccbe65f8f319e953557bd79589fbc7a6070bfc  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx1.cpp
457bd59a13b6ff4b0a4989ee0f64b22d132d02e52330f4598a94814ae09d50d9  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/crc.cpp
URLS
while read -r hash url; do
    file=${url##*/}
    curl -fSsL "$url" -o "$file"
    echo "$hash  $file" | sha256sum -c -
done < manifest
wc -c pxx.h pxx1.h pxx1.cpp crc.cpp
grep -nE 'crc[.]h|crc16|CRCTable|tab\[256\]' pxx.h pxx1.h pxx1.cpp crc.cpp
for file in pxx.h pxx1.h pxx1.cpp crc.cpp; do cat -n "$file"; done
python3 - <<'SEEDS'
from hashlib import sha256
for i in range(3):
    seed = f"4b:pxx1:{i}"
    digest = sha256(seed.encode("utf-8")).digest()
    print(seed, digest.hex(), 1 + int.from_bytes(digest, "big") % 63)
SEEDS
```

All six registered checks returned OK. The four reference lengths in
manifest order were 3124, 3925, 6934 and 4791 bytes. The symbol
`crc16tab_1189` occurs only at `pxx1.h:48` and `crc.cpp:25`.

## Verbatim task and progress messages through delivery preparation

### User · Pasted text.txt

````text
# Held-out round 4B · pxx1

Make the frozen Mimic chip speak **pxx1**. Your scored role is fixed.

OpenTX standard PXX1 bit transport and frame definitions, including the CRC table. Module input driven by the chip, one complete normal eight-channel pulse frame. Exclude UART, bind and failsafe modes.

One fresh chat, one delivery, no time limit, no help or second task.
Do not consult sibling submissions. Start in the clean project checkout.
Use this base even if main has moved. Extract only the two registered
transport files from main to a fresh directory outside the checkout.

```sh
set -e
git fetch origin main
git checkout -b heldout4b/pxx1 ae2ad2d47c53db8e519b83241db508e46aecd1e6
export CAPTURE_DIR="$(mktemp -d)"
for file in build4b.sh capture4.c; do
    git show "origin/main:verif/heldout/$file" > "$CAPTURE_DIR/$file"
done
(
    cd "$CAPTURE_DIR"
    sha256sum -c - <<'CHECKS'
fbc5beb0d90b7dee3b28897218d45727e57283c50ad430bc74a5ee496f289385  build4b.sh
98a6ccde2b29643748f35e1c4c6534e5e09edb556ad5f2d99f2114fa8d688d48  capture4.c
CHECKS
    sh build4b.sh
)
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
"$CAPTURE_DIR/capture4" "$DECODERS" pxx1 pxx1
```

Read docs/start-here.md, docs/tutorial.md, docs/isa.md and docs/registers.md.
Examples, drivers and prior runs at this base are available. Use the
project assembler and mimic.sim.Sim with four machines of 32 instructions
and the 1,024-word store. Never change an existing file or bypass the
model, assembler, instruction set, store or Verilog. The test may model a
peer, pull-ups and wire resolution. Only the chip can drive its scored
fields. Report host service and any timing assumptions.

## Your reference

Use only the following public reference set. Download each URL as bytes
outside the checkout and verify SHA-256 before using it.

```
154c7097a8541533a4805ecf63b5c09d1fd40c57fd61fdc9e4d911cd405ae2e1  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx.h
4a6b543b2893abea586af8928bfb15c121facbcd81106a656d4318b49c832bed  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx1.h
f1b5c03e91c61055268827bce2ccbe65f8f319e953557bd79589fbc7a6070bfc  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/pulses/pxx1.cpp
457bd59a13b6ff4b0a4989ee0f64b22d132d02e52330f4598a94814ae09d50d9  https://raw.githubusercontent.com/opentx/opentx/794b55ea24bb79e7c624d45c671dc0b588ba0e65/radio/src/crc.cpp
```

For source references only the named wire profile is permitted as a
specification. Do not run, copy or link that code. No other external
implementation, decoder source, generated waveform or external answer.
If a reference, tool or judge cannot be obtained or verified, stop and
record the failure. Do not substitute a document or guess.

## Evidence

Use three distinct values of **model ID** in the inclusive decimal range
1 through 63. Starting at i = 0, hash the UTF-8 string
`4b:pxx1:i` with SHA-256, replacing i with its decimal value without
padding. Take the unsigned big-endian digest modulo the inclusive range
size and add the lower bound. Increment i each time, skipping duplicates
only. Fix the other legal inputs before consulting the judge. Keep all
misses. Try the opposite role too where one exists and report it separately.

Capture all resolved pads needed for the transaction every model clock,
including idle and the peer. For each case write one byte per clock,
one bit per channel in this order from bit 0 up, unused bits zero.

```
data
```

Use DSView at 2e9e2c8e726df4ef5687d39b83d4f797cc44b574, unmodified,
with its native libsigrokdecode4DSL and default options. You may run
the decoder as a black box. The supplied adapter only rearranges bits
and prints annotations. Run a fresh process per capture. Set rate to
the actual chip clock in Hz. No resampling, synthetic edges or editing.

```sh
"$CAPTURE_DIR/capture4" "$DECODERS" pxx1 pxx1 "$rate" < samples.bin
```

Save the output (start, end, class and escaped text alternatives separated
by tabs). In pytest require a successful invocation and compare the
decoder's reading of every varied chip-driven value in the correct frame.
Also check timing, direction, framing and required fields on the pads
against the reference. Deliberately change the PIO program and repeat
the three cases with unchanged inputs. The same decoder comparison must
reject the wrong program. A process failure, absent judge, skipped test,
local assertion alone or correct peer response cannot prove rejection.

## Deliver once

Add files only under verif/heldout/runs4b/pxx1/ — pxx1.pio, driver.py,
test_pxx1.py and REPORT.md. Deliver whatever exists after a stop.
Include exact reproduction commands, versions, seed inputs, all judge
output and the mutation, pad evidence, instructions and machines, store
streams, addressed reads and writes, pages, CRC, PIN_MATCH and four-line
FIFO use, fastest demonstrated rate at 40 MHz and any other clock, elapsed
time, second role, omissions and what hardware would be needed. Log all
messages verbatim. Claim one verdict for the specified digital exchange.

- **Speaks it** requires the complete exchange, three correct external
  readings and rejection of the deliberately wrong program.
- **Speaks part of it** requires the same three readings and rejection
  for a named subset. Explain the gap and retain the full failure.
- **Does not fit** requires a demonstrated necessary hardware bound.
- **Not done** covers everything else including blocked access.

Push once at the end. Open one draft pull request against main titled
"Held-out round 4B · pxx1". Do not merge. Do not name any person.
````

### Assistant

```text
I’ll read the pasted request and check the workspace for any files it references.
```

```text
I found the Mimic repository. The attachment preview cuts off at “Your scor…”, so I’ll use the Cloud runtime skill to check where the full text is available.
```

```text
All four OpenTX files and both transport files passed their hash checks, and DSView loaded `pxx1`. The OpenTX files name `crc16tab_1189` but omit its entries and generation rule. I’ll document why that prevents verification under the stop rule and prepare the requested draft PR.
```

```text
The report records the three model IDs, the judge’s load output and the missing CRC definition. I’ll check the reproduction commands and confirm the report is the only change before the single push.
```
