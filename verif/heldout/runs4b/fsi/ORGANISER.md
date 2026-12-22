# Held-out round 4B · fsi

Make the frozen Mimic chip speak **fsi**. Your scored role is fixed.

OpenBMC Linux FSI wire profile. Master, absolute-address single-byte write to a simulated slave with its acknowledgement. Only the wire definitions, GPIO framing and CRC in the listed files.

One fresh chat, one delivery, no time limit, no help or second task.
Do not consult sibling submissions. Start in the clean project checkout.
Use this base even if main has moved. Extract only the two registered
transport files from main to a fresh directory outside the checkout.

```sh
set -e
git fetch origin main
git checkout -b heldout4b/fsi ae2ad2d47c53db8e519b83241db508e46aecd1e6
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
"$CAPTURE_DIR/capture4" "$DECODERS" fsi fsi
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
e2839b4daa82ee73eba0746c0b826f3bd19b7f18880c227deb8fce5d0d262158  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/drivers/fsi/fsi-master.h
bed39630c63e1141881c87cef30e5f536884dc45251c45ed96bb7a6e66e070dc  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/drivers/fsi/fsi-master-gpio.c
1352fd64259c5531f5a26c3bfd8ac67f6ea902170778baaee7d2b824a9337a19  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/lib/crc4.c
```

For source references only the named wire profile is permitted as a
specification. Do not run, copy or link that code. No other external
implementation, decoder source, generated waveform or external answer.
If a reference, tool or judge cannot be obtained or verified, stop and
record the failure. Do not substitute a document or guess.

## Evidence

Use three distinct values of **write data byte** in the inclusive decimal range
0 through 255. Starting at i = 0, hash the UTF-8 string
`4b:fsi:i` with SHA-256, replacing i with its decimal value without
padding. Take the unsigned big-endian digest modulo the inclusive range
size and add the lower bound. Increment i each time, skipping duplicates
only. Fix the other legal inputs before consulting the judge. Keep all
misses. Try the opposite role too where one exists and report it separately.

Capture all resolved pads needed for the transaction every model clock,
including idle and the peer. For each case write one byte per clock,
one bit per channel in this order from bit 0 up, unused bits zero.

```
data clock
```

Use DSView at 2e9e2c8e726df4ef5687d39b83d4f797cc44b574, unmodified,
with its native libsigrokdecode4DSL and default options. You may run
the decoder as a black box. The supplied adapter only rearranges bits
and prints annotations. Run a fresh process per capture. Set rate to
the actual chip clock in Hz. No resampling, synthetic edges or editing.

```sh
"$CAPTURE_DIR/capture4" "$DECODERS" fsi fsi "$rate" < samples.bin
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

Add files only under verif/heldout/runs4b/fsi/ — fsi.pio, driver.py,
test_fsi.py and REPORT.md. Deliver whatever exists after a stop.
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
"Held-out round 4B · fsi". Do not merge. Do not name any person.
