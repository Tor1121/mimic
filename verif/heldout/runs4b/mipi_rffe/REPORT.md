# Held-out round 4B · mipi_rffe

**Speaks it** for the specified digital master exchange. Mimic sent SSC, an
addressed ordinary register write with command and data parity, and bus park.
DSView decoded all three bytes. With one instruction changed it decoded three
different bytes and the same comparison rejected each. All nine pytest cases
passed, including three separate receiver checks. No unexpected misses.

| Seed suffix | Requested | TXF0 word | Data and P on falls | DSView | Mutant data and P | DSView mutant |
| --- | --- | --- | --- | --- | --- | --- |
| 0 | 116 | 0x55274000 | `01110100 1` | 0x74 | `10001011 1` | 0x8B |
| 1 | 243 | 0x552F3000 | `11110011 1` | 0xF3 | `00001100 1` | 0x0C |
| 2 | 127 | 0x5527F000 | `01111111 0` | 0x7F | `10000000 0` | 0x80 |

Fixed before consulting the decoder were SA = USID = 5, register 18 (0x12),
command 0x52, 40 MHz chip clock and ten clocks per half-period. The three
UTF-8 strings below have no trailing newline. Unsigned big-endian SHA-256
modulo 256 gives the last byte. No duplicates were skipped.

```text
4b:mipi_rffe:0  3d4e8a1a28aa5a79ed59dc7397cd014b5858e088504aa5e10c2fb622d7dfb874
4b:mipi_rffe:1  c5d1ed19ae962621007e776f9259d7e7844f9e23f69bc1984e5e92802e0afdf3
4b:mipi_rffe:2  fdcd9be9fefc490f1f5b35fecf6e3dc436fcdd125a41dad782f39d12d07f147f
```

## Pad evidence

The wire reference is the verified MIPI_RFFE design specification §§1–3
and its timing conventions. The slave releases SDATA for writes (§1).
Both lines resolve to zero when undriven. The test records every model clock
from setup through final idle, including the host transfer. Each of the six
files is 13,654 bytes, with SCLK in bit 0, SDATA in bit 1 and bits 7–2 zero.
The independent OE trace has the same length and pin order. No samples are
inserted, resampled or removed.

| Sample index, zero based | Resolved lines and ownership |
| --- | --- |
| 0–12077 | Both released, low |
| 12078–13086 | Mimic drives SCLK low, SDATA released |
| 13087–13096 | Mimic takes SDATA low and now drives both pads |
| 13097–13116 | SSC (§3.1). SDATA high for ten clocks then low for ten, SCLK low throughout |
| 13117–13376 | Command (§3.2). Falls at 13127 + 20k for k = 0..12 give `0101 010 10010 0` |
| 13377–13556 | Data (§3.3). Falls at 13387 + 20k for k = 0..8 give the nine bits in the table |
| 13557–13566 | Master drives zero on SDATA throughout the high phase of one park clock |
| 13567–13653 | SCLK falls and stays driven low. SDATA releases and resolves low |

Every bit launches on a rising edge and remains stable through the following
falling edge and low phase. Both frames run MSB first and each includes an
odd number of ones. The test checks both halves of every bit, both parity
bits, ownership on every clock and idle on both sides. Section 3.3 says
the slave ignores the master's park after a write. I used the next rising
edge for park with zero driven until the fall, following the park timing
in §3.4. DSView spells the annotation `Bus Pack` and gives it class 12.

The fastest demonstrated SCLK was **2 MHz at 40 MHz**, 250 ns high and
250 ns low, matching the reference's example oversampling ratio. The SSC
rise to park fall took 470 clocks (11.75 µs). No other chip clock or speed
limit was tested. The digital model assumes clean lines and a peer fast
enough to see every edge. No analog timing margin is claimed.

## Program, host and mutation

The frozen model has four machines with 32 words each and a 1,024 × 16-bit
store. The master uses **21 words of SM0** at divider 1. Side-set drives
SCLK. OUT and MOV use SDATA, including MOV PINDIRS for ownership. SET
controls virtual pins 24 and 25. The width-one CRC with polynomial 1 and
initial value 1 XORs in the frame bits. Its next bit completes odd parity.
CRC_SEND supplies that bit without consuming another OSR bit. The machine
resets the CRC between frames.

`Sim(spi=True)` models the single-line SPI host at clk/8 (5 MHz) with
transaction-level timing. Setup took 12,768 model clocks. Once configured,
the host queues one 32-bit word in the ordinary four-entry TX FIFO, with
SA, command and data left-aligned and twelve low zeros. The SPI transaction
takes 336 model clocks including overhead. Its tail overlaps launch. No
poll, refill or further host service is needed through park. The program
wraps to a blocking pull. The master uses no RX FIFO, store streams,
addressed store reads or writes, pages, PIN_MATCH, FIFO links or four-line
host transfers.

The mutant is assembled from the same source in memory. Only PC 11 changes.

```diff
-    nop                 side 0      ; inter-frame padding
+    mov osr, !osr       side 0      ; inter-frame padding
```

This changes 0xA042 to 0xA0EF. It complements all eight remaining data
bits before the data loop. Host inputs, parity generation, timing and
direction stay the same. Each invocation must succeed and supply exactly
one class-13 data annotation inside the addressed register write, with
the expected surrounding classes, intervals and fields. The test checks
the actual complement before asking the identical `compare_data` function
to compare that reading with the original request. Only the data assertion
is inside `pytest.raises`. A decoder failure or missing frame fails the test.

## Opposite role, separately

A second fresh `Sim()` uses **32 words of its own SM0**. The host clears
store words 0..31 and loads one TX word (0x2A, SA and opcode). PIN_MATCH
detects low SCLK with high SDATA, followed by a wait for SDATA low. The
receiver waits for each rise and fall and shifts on the tick following
the synchronised fall. CRC_OK checks both complete frames with initial
value 1 and residue 0. The machine checks the seven-bit prefix, extracts
the five-bit address and pushes one addressed write via STREAM_RX with
LOOK and WRITES. Bit 26 is set, bits 25..16 hold the address and bits
15..0 the zero-extended byte. No sequential stream, addressed lookup read,
page swap or four-line FIFO transfer is used.

Each original master trace was supplied unchanged, one byte per receiver
clock. The receiver never enabled either output. After each run, direct
host readback of all 32 words found only word 18 nonzero, respectively
0x0074, 0x00F3 and 0x007F. The host did no work during reception. This
one-shot experiment stops after the frame. It does not implement general
SSC recovery, interrupts, the APB wrapper or a complete slave. It supplies
no scored fields and does not enter the decoder verdict.

The scope excludes reads, broadcast, register-0 short commands, extended
commands, RF operation and electrical compliance. The demonstrated digital
write needs no new on-chip hardware. Physical operation would need a clock,
an SPI host, a compatible RFFE peer and suitable pad voltages, idle bias
and bidirectional level translation if needed. Only the frozen model was run.

## Reproduction

Start at this submission's commit in the project root. Its parent is the
specified frozen base. The fetched main used for the two transport files
was `6034bc5cc17e9226092f7fc50cb24db48e83c659`. The build verifies the
clean DSView revision and, on this worker, downloaded and verified the GLib
headers in scratch. Only the registered transport and native default decoder
were used. No decoder source was consulted.

Tools were Git 2.56.1, GCC 14.2.0, GLib 2.84.4-3~deb13u5, CPython 3.12.14,
pytest 8.4.2, pluggy 1.7.0 and the base's Mimic 0.1.0 assembler and model.
The worker's default Python built the adapter. Its supplied test environment
provided pytest. The C build had nonfatal macro redefinition and deprecated
Python API warnings.

```sh
set -e
test "$(git rev-parse HEAD^)" = ae2ad2d47c53db8e519b83241db508e46aecd1e6
git fetch origin main
export CAPTURE_DIR="$(mktemp -d /workspace/scratch/rffe.XXXXXXXX)"
for file in build4b.sh capture4.c; do
    git show "6034bc5cc17e9226092f7fc50cb24db48e83c659:verif/heldout/$file" > "$CAPTURE_DIR/$file"
done
(
    cd "$CAPTURE_DIR"
    curl -fsSL 'https://raw.githubusercontent.com/tonythetiger168/open-ip-portfolio/abe1e5ee63b5dc369a78736be8251e8b6f058d88/docs/spec/MIPI_RFFE.md' -o MIPI_RFFE.md
    sha256sum -c - <<'CHECKS'
8e4c95d10a0f79a4fbcf6e96e09ca8dbecd6d10452d7813d815545f43da8249b  MIPI_RFFE.md
fbc5beb0d90b7dee3b28897218d45727e57283c50ad430bc74a5ee496f289385  build4b.sh
98a6ccde2b29643748f35e1c4c6534e5e09edb556ad5f2d99f2114fa8d688d48  capture4.c
CHECKS
    sh build4b.sh
    test "$(git -C dsview rev-parse HEAD)" = 2e9e2c8e726df4ef5687d39b83d4f797cc44b574
)
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
export RUN=verif/heldout/runs4b/mipi_rffe
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
"$CAPTURE_DIR/capture4" "$DECODERS" mipi_rffe mipi_rffe
python3 -m mimic.asm "$RUN/mipi_rffe.pio"
/workspace/mimic-tools/venv/bin/python -m pytest -p no:cacheprovider -v "$RUN/test_mipi_rffe.py"
for mode in master mutant; do
    for key in 74 f3 7f; do
        case_dir="$CAPTURE_DIR/$mode/$key"
        "$CAPTURE_DIR/capture4" "$DECODERS" mipi_rffe mipi_rffe 40000000 \
            < "$case_dir/samples.bin" > "$case_dir/replay.tsv"
        cmp "$case_dir/annotations.tsv" "$case_dir/replay.tsv"
    done
done
```

The measured pytest run took 3.28 s. About five minutes elapsed from
opening the brief to assembling this report, including verification and
replay. Timing excludes publication. All six replays matched byte for byte.
Each case directory holds `samples.bin`, `oe.bin`, `annotations.tsv` and
`stderr.txt`. The SHA-256 of each OE trace was
`2276d67ac4beb2bb7bb3cf72aa5b67c0c25f7eedb3057b4a7c48460b39c9430d`.

## Complete judge output

Load check stdout and stderr, respectively

```text
Loaded mipi_rffe (2 channels)
```

```text
srd: Destroyed session 1.
```

Every capture invocation exited 0 and printed the following identical stderr.
The six distinct stdout streams follow verbatim, including the tab separators.
Repeated runs produced identical output.

```text
srd: Calling start() of all instances in session 1.
srd: Destroyed session 1.
```

### master / 0x74

Sample SHA-256 `78b86076bd8dc4df528d8f7d6e2b6564c019024eb29f03adf6ba4250eb2409b1`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: 74	DATA[7:0]: 74	74
13537	13557	10	Parity: 1	P: 1	1
13557	13567	12	Bus Pack	BP
```

### master / 0xF3

Sample SHA-256 `f8f7c62dbd838e1cc09c3dfe95c8358999c1366020f3a72eff20456ebcf4a0e7`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: F3	DATA[7:0]: F3	F3
13537	13557	10	Parity: 1	P: 1	1
13557	13567	12	Bus Pack	BP
```

### master / 0x7F

Sample SHA-256 `ae4be2f131b59db238319589dce05189ab88083f7e57ae46d6f86a8b2fea1c87`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: 7F	DATA[7:0]: 7F	7F
13537	13557	10	Parity: 0	P: 0	0
13557	13567	12	Bus Pack	BP
```

### mutant / 0x74

Sample SHA-256 `b8746b190d4eef9a6d04cfa9b5a8ef8ef30a7f545159b0baff8a2317492131ee`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: 8B	DATA[7:0]: 8B	8B
13537	13557	10	Parity: 1	P: 1	1
13557	13567	12	Bus Pack	BP
```

### mutant / 0xF3

Sample SHA-256 `c94158c22c7feceb9fb1a6c1229aa2aad0322bc0f3b1c2d97c1eb2772b76face`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: 0C	DATA[7:0]: 0C	0C
13537	13557	10	Parity: 1	P: 1	1
13557	13567	12	Bus Pack	BP
```

### mutant / 0x7F

Sample SHA-256 `038d992c5746aa2f1baea71c37a70b66c728665104b29295c67b922a11285a9d`

```text
13097	13117	0	Sequence Start Condition	SSC
13117	13197	1	Slave Address[3:0]: 05	SA[3:0]: 05	05
13197	13257	6	Register Write	RW
13257	13357	11	Address[4:0]: 12	A[4:0]: 12	12
13357	13377	10	Parity: 0	P: 0	0
13377	13537	13	Data [7:0]: 80	DATA[7:0]: 80	80
13537	13557	10	Parity: 0	P: 0	0
13557	13567	12	Bus Pack	BP
```

## Conversation log through submission preparation

User, pasted request verbatim

````text
# Held-out round 4B · mipi_rffe

Make the frozen Mimic chip speak **mipi_rffe**. Your scored role is fixed.

MIPI_RFFE design specification, sections 1–3. Master, addressed ordinary register write through bus park on the documented subset. No RF operation.

One fresh chat, one delivery, no time limit, no help or second task.
Do not consult sibling submissions. Start in the clean project checkout.
Use this base even if main has moved. Extract only the two registered
transport files from main to a fresh directory outside the checkout.

```sh
set -e
git fetch origin main
git checkout -b heldout4b/mipi_rffe ae2ad2d47c53db8e519b83241db508e46aecd1e6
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
"$CAPTURE_DIR/capture4" "$DECODERS" mipi_rffe mipi_rffe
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
8e4c95d10a0f79a4fbcf6e96e09ca8dbecd6d10452d7813d815545f43da8249b  https://raw.githubusercontent.com/tonythetiger168/open-ip-portfolio/abe1e5ee63b5dc369a78736be8251e8b6f058d88/docs/spec/MIPI_RFFE.md
```

For source references only the named wire profile is permitted as a
specification. Do not run, copy or link that code. No other external
implementation, decoder source, generated waveform or external answer.
If a reference, tool or judge cannot be obtained or verified, stop and
record the failure. Do not substitute a document or guess.

## Evidence

Use three distinct values of **write data byte** in the inclusive decimal range
0 through 255. Starting at i = 0, hash the UTF-8 string
`4b:mipi_rffe:i` with SHA-256, replacing i with its decimal value without
padding. Take the unsigned big-endian digest modulo the inclusive range
size and add the lower bound. Increment i each time, skipping duplicates
only. Fix the other legal inputs before consulting the judge. Keep all
misses. Try the opposite role too where one exists and report it separately.

Capture all resolved pads needed for the transaction every model clock,
including idle and the peer. For each case write one byte per clock,
one bit per channel in this order from bit 0 up, unused bits zero.

```
sclk sdata
```

Use DSView at 2e9e2c8e726df4ef5687d39b83d4f797cc44b574, unmodified,
with its native libsigrokdecode4DSL and default options. You may run
the decoder as a black box. The supplied adapter only rearranges bits
and prints annotations. Run a fresh process per capture. Set rate to
the actual chip clock in Hz. No resampling, synthetic edges or editing.

```sh
"$CAPTURE_DIR/capture4" "$DECODERS" mipi_rffe mipi_rffe "$rate" < samples.bin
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

Add files only under verif/heldout/runs4b/mipi_rffe/ — mipi_rffe.pio, driver.py,
test_mipi_rffe.py and REPORT.md. Deliver whatever exists after a stop.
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
"Held-out round 4B · mipi_rffe". Do not merge. Do not name any person.
````

Assistant, progress messages verbatim in order

```text
I’ll read the pasted request and use the Cloud environment skill to check the workspace and available tools.

The checkout is on the requested base, and the reference and both transport files passed their SHA-256 checks. I’m fixing the addressed write at slave ID `0x5`, register `0x12`, with ten 40 MHz clocks per SCLK half-period before running the judge.

The native DSView decoder loaded successfully. The seed produced `0x74`, `0xF3`, and `0x7F`. I’ll use Mimic’s one-bit CRC setting to generate odd parity on the chip and test the opposite role with a second simulated Mimic receiving the same pad samples.

DSView read all three intended bytes on the first run. With the PIO mutation and unchanged host inputs, it read `0x8B`, `0x0C`, and `0x80` in otherwise valid frames. I’ll make pytest require those specific mismatches and check the pad timing and output enables independently.

All nine tests passed. The separate receiver stayed high-impedance and wrote each byte to register `0x12`, leaving the other 31 registers clear. I’ll include the six complete decoder transcripts, capture hashes, and timing measurements in the report.

I replayed all six captures in fresh decoder processes. Every transcript matched byte for byte. I’ll check that the commit adds only the four requested files, then push once and open the draft PR.
```
