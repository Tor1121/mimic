# Held-out round 4B · iec

**Speaks it** for the specified digital exchange. Mimic as controller sent LISTEN 8
(`28`) and SECOND 1 (`61`) under ATN, released ATN, signalled EOI, sent one
byte, waited for the listener's frame ACK and returned to idle. SRQ stayed
released throughout. The external readings below are hexadecimal.

| UTF-8 seed | Decimal byte | DSView at 40 MHz | DSView at 48 MHz | Wrong PIO at both clocks |
| --- | ---: | --- | --- | --- |
| `4b:iec:0` | 121 | 79 EOI | 79 EOI | 86 EOI |
| `4b:iec:1` | 58 | 3A EOI | 3A EOI | C5 EOI |
| `4b:iec:2` | 154 | 9A EOI | 9A EOI | 65 EOI |

I fixed the primary and secondary addresses before loading the judge. The
payload is the unsigned big-endian SHA-256 digest modulo 256, with no
duplicates in the first three. The address pair follows the data phase of
the SAVE example in §3.3. The channel is assumed open. The test ends at
the idle state of §§4.3 and 5.4. It omits the surrounding file operations
and a subsequent UNLISTEN command.

## Interpretation and first miss

I used only §§1–6 of the specified IEC document. The polarity in §1.2
matters here. My first attempt took “True/1” to mean that a *serial byte*
one also pulled DATA low. I used a direct shift to the output enables
and inverted the listener's DATA input. Both ends agreed locally on
`28 61 79`. DSView read `D7 9E 86` with EOI and neither address label.
That entire miss is retained below.

The working interpretation distinguishes an asserted signal (low, for
ATN, CLK and DATA handshakes) from the binary voltage sampled in a byte
slot (low for 0, high for 1). CLK going from asserted to released in §5.2
is the rising voltage edge. The talker now complements the byte in PIO
before shifting into a low-only driver's enables. The listener samples
the pin directly. This is the interpretation on which the verdict rests.
No inversion, filtering or edge adjustment occurs in the capture path.

## What executed

The unmodified project assembler built both programs. One fresh
`mimic.sim.Sim(spi=True)` per case has four 32-word machines and the
1,024 × 16-bit store. The two ends are separate pin groups with external
jumpers. They share a clock and start command. No inter-machine signal
carries protocol information.

| Machine | Instructions | Pins | Divider at 40 / 48 MHz | FIFO service |
| --- | ---: | --- | --- | --- |
| SM0 controller | 26/32 | DATA 0, CLK 1, ATN 2, SRQ 3 | 400 / 480 | Preload TX with 28, 61 and data, one byte per 32-bit word |
| SM1 listener | 31/32 | DATA 4, CLK 5, ATN 6, SRQ 7 | 200 / 240 | Preload TX with 00006128, read two RX words after idle |
| SM2, SM3 | 0/32 each | none | disabled | none |

Both use unjoined four-entry FIFOs and the normal input synchronizers.
No store allocations, TX/RX streams, addressed store reads or writes,
page loads, CRC, PIN_MATCH, watchdog, line coding, FIFO links or four-line
FIFO transfers. Host register traffic uses ordinary SPI at chip clock / 8
(5 or 6 MHz) in the transaction timing model. From reset, the host loads
the programs, configures and primes both machines and enables them
together. It is silent for 4,400 µs. It then checks IRQ 0 and the RX level
and drains SM1. There is no per-bit or per-byte service during the exchange.

SM0 changes directions only, with reset-low output latches. It waits for
the attention response, listener readiness, the EOI low and release, each
frame ACK and the final release. DATA shifts right, LSB first. In the
negative control the assembler receives `mov osr, osr [2]` in place of
`mov osr, !osr [2]` at SM0 PC 12. Only word `A2EF` changes to `A2E7`.
Inputs, listener, command path and delays stay fixed.

### Opposite role

SM1 acts as the addressed listener in every capture. It acknowledges ATN,
shifts in both command bytes and compares the pair against its own TX
word before proceeding to data reception. It checks for a sustained
released CLK, acknowledges EOI, receives the byte and acknowledges the
frame. Its two RX words were `00006128` and the received byte in bits
31–24, other bits zero. The recovered bytes matched the three correct
values and the three altered ones at both rates. This is a one-shot
listener for this exact sequence. It does not implement arbitrary
command parsing, asynchronous readdressing, bus recovery, a device talker
or TALK turnaround (§6). No role reversal occurs in LISTEN.

## Pad evidence

The test connects 0↔4, 1↔5, 2↔6, 3↔7. Each net has an ideal pull-up.
At each clock the input callback rejects driven highs, resolves low if
either endpoint enables its driver and presents the resulting levels to
both groups. The low nibble of every `sim.inp` sample is written unchanged
(DATA, CLK, ATN, SRQ from bit 0). It includes SPI setup, payload, peer
activity and final readout. The test aligns post-clock OE observations
to the corresponding next input sample for ownership checks only.
It checks every sample for exclusive drive and every bit window against
the LSB-first value, including all gaps where the controller must release
DATA. Only SM1 sinks DATA during acknowledgements.

Measured sample indices are zero based. Timing is identical across
values and the mutation. Each list follows the order of its event label.

| Event | 40 MHz samples | 48 MHz samples | µs from ATN assertion |
| --- | --- | --- | --- |
| ATN and CLK go low | 22255 | 22255 | 0 |
| Listener responds | 22655 | 22735 | 10 |
| CLK released for each byte | 23855, 75855, 129055 | 24175, 86575, 150415 | 40, 1340, 2670 |
| Listener ready | 24255, 76255, 129455 | 24655, 87055, 150895 | 50, 1350, 2680 |
| CLK low to begin bits | 27455, 79455, 143455 | 28495, 90895, 167695 | 130, 1430, 3030 |
| Eighth valid interval ends | 69055, 121055, 185055 | 78415, 140815, 217615 | 1170, 2470, 4070 |
| Frame ACK | 70255, 122255, 186255 | 79855, 142255, 219055 | 1200, 2500, 4100 |
| ATN released | 127455 | 148495 | 2630 |
| EOI ACK low, released | 138455, 141655 | 161695, 165535 | 2905, 2985 |
| Final CLK release, idle | 191055, 191455 | 224815, 225295 | 4220, 4230 |

The attention response took 10 µs and readiness followed each offer by
10 µs. The commands began 80 µs after readiness. CLK was low for 70 µs
per bit. DATA was set 10 µs into that interval, stable for 60 µs before
the rising edge and held throughout the 60 µs high. SM0 released DATA
10 µs after bit 7 ended. The listener asserted each frame ACK at 30 µs.
The two gaps from ACK to the next offer were 140 and 170 µs. ATN rose
130 µs after the second ACK. The EOI response began 225 µs after
readiness and lasted 80 µs. The talker started bits 45 µs later, 350 µs
from readiness and below the 512 µs empty-stream threshold.

At both chip clocks the fastest demonstrated bit rate was **7,692.31 bit/s**
(130 µs per bit inside a byte). From ATN assertion through idle the
exchange took 4.230 ms, equivalent to 236.41 payload bytes/s excluding
setup and restart. The full captures took 199,616 clocks at 40 MHz
(4.9904 ms) or 234,816 clocks at 48 MHz (4.892 ms). These are single
exchanges, with no continuous throughput or maximum clock claim.

This is digital model evidence. A physical test would need a clocked
Mimic, SPI host, common ground, IEC connector, pull-ups (about 1 kΩ per
§1.2), suitable bidirectional open-collector level translation for the
5 V bus and either the jumpers or an independent peripheral. Rise times,
loading, voltage tolerance, clock error and operation on RTL, silicon
or a real peripheral were not measured. The nominal low interval is at
the 70 µs limit. There is no timing margin claim or timeout recovery
for a missing ACK.

## Reproduction

The parent is `ae2ad2d47c53db8e519b83241db508e46aecd1e6`. I fetched main
and created `heldout4b/iec` at that parent. Only the registered build
script and C transport were extracted from main, then at
`6034bc5cc17e9226092f7fc50cb24db48e83c659`. I read the four requested
project guides at the parent. The assembler, driver library and simulator
come from that tree. DSView was built by the verified script at
`2e9e2c8e726df4ef5687d39b83d4f797cc44b574`. No decoder source was
consulted. The compiler emitted POSIX macro redefinition and deprecated
Python API warnings. Build, load and all capture processes exited 0.

Versions were Git 2.56.1, GCC 14.2.0, GLib 2.84.4-3~deb13u5,
CPython 3.12.14 and pytest 8.4.2 from the supplied virtual environment.
The initial suite passed in 60.43 s. After simplifying the pad checks the
final suite passed in 58.37 s (59.003 s shell elapsed). All 12 binaries,
annotation files and stderr streams matched across runs by SHA-256.
About 6 min 38 s elapsed from receiving the request file through writing
the report, measured by workspace timestamps before publication.

Run from the repository root with this delivery checked out. The commands
pin the fetched transport revision for repeatability.

```sh
set -e
test "$(git rev-parse HEAD^)" = ae2ad2d47c53db8e519b83241db508e46aecd1e6
git fetch origin main
transport=6034bc5cc17e9226092f7fc50cb24db48e83c659
export CAPTURE_DIR="$(mktemp -d /workspace/scratch/iec.XXXXXXXX)"
export PYTHONDONTWRITEBYTECODE=1
for file in build4b.sh capture4.c; do
    git show "$transport:verif/heldout/$file" > "$CAPTURE_DIR/$file"
done
(
    cd "$CAPTURE_DIR"
    sha256sum -c - <<'CHECKS'
fbc5beb0d90b7dee3b28897218d45727e57283c50ad430bc74a5ee496f289385  build4b.sh
98a6ccde2b29643748f35e1c4c6534e5e09edb556ad5f2d99f2114fa8d688d48  capture4.c
CHECKS
    sh build4b.sh
    curl -fsSL 'https://raw.githubusercontent.com/CTalkobt/mmemu/7e39e869478d20490d3cf1f4fb819de892a75bba/doc/iec.md' -o iec.md
    echo '2cc632e8f182929ea060116966f88d453e5c6f94b3dfd6dbb7a5e1520f48e419  iec.md' | sha256sum -c -
)
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
"$CAPTURE_DIR/capture4" "$DECODERS" iec iec
export PYTHONPATH="$PWD/sw"
R=verif/heldout/runs4b/iec
python3 -m mimic.asm "$R/iec.pio"
time /workspace/mimic-tools/venv/bin/python -m pytest -p no:cacheprovider -q -s "$R/test_iec.py"
```

Pytest saves one .bin, .tsv and .stderr in the scratch directory per
case. Each invokes a new process with default options, passing the
actual clock in Hz. It matches all three annotation spans against
readiness and the end of bit 7 on the pads. It checks both command
values and labels, then EOI and the third raw byte. For the mutation,
only the original expected payload comparison may fail. A second
comparison requires the complete, correctly timed reading of the
complement. Peer readback is checked separately.

### Reproduce the two development captures

These used one extra SPI RX level read before readback. The first also
used the earlier PIO polarity and listener input inversion described
above. The following reconstructs both in scratch space. I verified both
regenerated binaries byte for byte against the originals.

```sh
set -e
R=verif/heldout/runs4b/iec
probe=$(mktemp -d "$CAPTURE_DIR/probes.XXXXXXXX")
sed '/zero bit enables/d; /payload only/s/!osr \[2\]/osr/' "$R/iec.pio" > "$probe/iec.pio"
sed '/host.enable_in_sync/i\    host.bus.write(regs.PAD_IN_INV, 1 << 4)' "$R/driver.py" > "$probe/driver.py"
for version in initial pilot; do
    code="$probe"
    if test "$version" = pilot; then code="$R"; fi
    PYTHONPATH="$PWD/sw:$code" python3 - "$probe/$version.bin" <<'PY'
import driver, sys
from mimic.sim import Sim
from pathlib import Path
def pads():
    oe = sim.model.pads_oe
    return (~(oe | oe >> 4) & 15) * 17
sim = Sim(pads=pads, spi=True)
driver.start(sim.host, 40000000, 121)
sim.run(4400 * 40)
print(sim.host.rx_level(1))
print(driver.result(sim.host))
Path(sys.argv[1]).write_bytes(bytes(x & 15 for x in sim.inp))
PY
    sha256sum "$probe/$version.bin"
done
for version in initial pilot; do
    "$CAPTURE_DIR/capture4" "$DECODERS" iec iec 40000000 < "$probe/$version.bin"
done
```

## Judge transcript

Load-only stdout and stderr respectively were

```text
Loaded iec (4 channels)
srd: Destroyed session 1.
```

Every capture printed these same two lines to stderr.

```text
srd: Calling start() of all instances in session 1.
srd: Destroyed session 1.
```

Below are all distinct invocations by capture, with identical suite
repetitions shown once. Each header gives the stem, sample count and
binary SHA-256. Vertical bars enclose each verbatim stdout line so single
spaces in the final field are visible. Tabs are literal, each line ends
in LF. The scratch TSV files omit the bars.

```text
initial 200080 c51a3a162e45f37c40a6c4e8752f88adb6f41faa8035c12027ac9ffb5a7dd676
|24383	68783	0	D7|
|24383	68783	1	 |
|24383	68783	2	 |
|75983	120383	0	9E|
|75983	120383	1	 |
|75983	120383	2	 |
|128783	183583	0	86|
|128783	183583	1	 |
|128783	183583	2	EOI|

pilot 199952 0f97c1171f3d87ee5ece1b89365b18c930ec5478b7ec04a8575ef2ae9e52e1ee
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	79|
|129455	185055	1	y|
|129455	185055	2	EOI|

40000000-79-correct 199616 07ead22219ccd91e088fb7327fcd626cf16f642bc12a39f59f16d3db615ed413
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	79|
|129455	185055	1	y|
|129455	185055	2	EOI|

48000000-79-correct 234816 6725d9f18d169ba8a6606fca3a6e0648862cd9444d5ea459ef36f5d3b374d908
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	79|
|150895	217615	1	y|
|150895	217615	2	EOI|

40000000-3A-correct 199616 5fe4021fa215b8da6f208711ec8112b78b72e7267c8b52de13636f6c3d937f80
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	3A|
|129455	185055	1	:|
|129455	185055	2	EOI|

48000000-3A-correct 234816 e2fbc9f4156d674e1e8c8d337cc7f4cd910c9ef55fc5abe84fc7d9dface67f61
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	3A|
|150895	217615	1	:|
|150895	217615	2	EOI|

40000000-9A-correct 199616 450307e89364949181f1af9147484f5601f594161c475da2bd37831760772695
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	9A|
|129455	185055	1	 |
|129455	185055	2	EOI|

48000000-9A-correct 234816 3d76f2ea0d07bb9e0acbde0ea078d396489d2fcb5b3359dce79ac1f49cc90912
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	9A|
|150895	217615	1	 |
|150895	217615	2	EOI|

40000000-79-wrong 199616 0ca2946d77e584b0a63bcc4189d52dcf7b4eb1129ae3a74eeb2159e70d56c1ba
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	86|
|129455	185055	1	 |
|129455	185055	2	EOI|

48000000-79-wrong 234816 605a97df4f080f578bd858b5790d5027c8546babfa9f48d4386031da42df0e7a
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	86|
|150895	217615	1	 |
|150895	217615	2	EOI|

40000000-3A-wrong 199616 2f2ecac4adbd8212502b4a1a14c2347305d8226c794a1369155ee992c61d97ce
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	C5|
|129455	185055	1	 |
|129455	185055	2	EOI|

48000000-3A-wrong 234816 27973cfb359b22483ca0a7b0b51eb3a702cd90c0baa1b4e41d1200c6fa3f5bdb
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	C5|
|150895	217615	1	 |
|150895	217615	2	EOI|

40000000-9A-wrong 199616 c4dc092b893a3d20e995193ffd58d7031e63eb03bfbf8d42b26fea396c8cbc43
|24255	69055	0	28|
|24255	69055	1	L8|
|24255	69055	2	 |
|76255	121055	0	61|
|76255	121055	1	R1|
|76255	121055	2	 |
|129455	185055	0	65|
|129455	185055	1	e|
|129455	185055	2	EOI|

48000000-9A-wrong 234816 5bfad119f455179e5ae897b4445db61a8889c11dadcca5328fbfc3bfd21b1a61
|24655	78415	0	28|
|24655	78415	1	L8|
|24655	78415	2	 |
|87055	140815	0	61|
|87055	140815	1	R1|
|87055	140815	2	 |
|150895	217615	0	65|
|150895	217615	1	e|
|150895	217615	2	EOI|

```

## Message log

<details>
<summary>Original request, verbatim</summary>

````text
# Held-out round 4B · iec

Make the frozen Mimic chip speak **iec**. Your scored role is fixed.

Commodore IEC serial bus reference, sections 1–6. Controller as talker, address a listener and transfer a byte with end indication and acknowledgement. Keep unused SRQ released.

One fresh chat, one delivery, no time limit, no help or second task.
Do not consult sibling submissions. Start in the clean project checkout.
Use this base even if main has moved. Extract only the two registered
transport files from main to a fresh directory outside the checkout.

```sh
set -e
git fetch origin main
git checkout -b heldout4b/iec ae2ad2d47c53db8e519b83241db508e46aecd1e6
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
"$CAPTURE_DIR/capture4" "$DECODERS" iec iec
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
2cc632e8f182929ea060116966f88d453e5c6f94b3dfd6dbb7a5e1520f48e419  https://raw.githubusercontent.com/CTalkobt/mmemu/7e39e869478d20490d3cf1f4fb819de892a75bba/doc/iec.md
```

For source references only the named wire profile is permitted as a
specification. Do not run, copy or link that code. No other external
implementation, decoder source, generated waveform or external answer.
If a reference, tool or judge cannot be obtained or verified, stop and
record the failure. Do not substitute a document or guess.

## Evidence

Use three distinct values of **data byte** in the inclusive decimal range
0 through 255. Starting at i = 0, hash the UTF-8 string
`4b:iec:i` with SHA-256, replacing i with its decimal value without
padding. Take the unsigned big-endian digest modulo the inclusive range
size and add the lower bound. Increment i each time, skipping duplicates
only. Fix the other legal inputs before consulting the judge. Keep all
misses. Try the opposite role too where one exists and report it separately.

Capture all resolved pads needed for the transaction every model clock,
including idle and the peer. For each case write one byte per clock,
one bit per channel in this order from bit 0 up, unused bits zero.

```
data clk atn srq
```

Use DSView at 2e9e2c8e726df4ef5687d39b83d4f797cc44b574, unmodified,
with its native libsigrokdecode4DSL and default options. You may run
the decoder as a black box. The supplied adapter only rearranges bits
and prints annotations. Run a fresh process per capture. Set rate to
the actual chip clock in Hz. No resampling, synthetic edges or editing.

```sh
"$CAPTURE_DIR/capture4" "$DECODERS" iec iec "$rate" < samples.bin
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

Add files only under verif/heldout/runs4b/iec/ — iec.pio, driver.py,
test_iec.py and REPORT.md. Deliver whatever exists after a stop.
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
"Held-out round 4B · iec". Do not merge. Do not name any person.
````

</details>

<details>
<summary>Progress messages before delivery, verbatim</summary>

```text
I’ll read the pasted request and check the workspace for the files it refers to. I’m using the Cloud runtime skill for the workspace setup.

The checkout is on the requested commit. Both transport files and the IEC reference passed their SHA-256 checks, and the judge built successfully. I fixed the cases at device 8, secondary channel 1, with data bytes 121, 58, and 154. I’ll also test Mimic as the addressed listener.

I’ve read the four project guides and sections 1–6 of the IEC reference. I’ll run the talker and listener on separate state machines and pad groups. That lets the tests check which side pulled DATA low for each bit and acknowledgement, with both roles running on the frozen model.

The first capture exposed a polarity issue. With DATA pulled low for a one, DSView read `D7 9E 86` instead of `28 61 79`, though it recognized EOI. I’ll retain that miss and change the PIO so serial byte bits use the voltage level while control signals and acknowledgements stay active-low.

The corrected capture decoded as `L8`, `R1`, and `79` with EOI. The listener also returned `79` through its RX FIFO. I’m running all three inputs at 40 and 48 MHz, then repeating them with one payload instruction changed to check that the decoder rejects the wrong bytes.

All 12 cases passed. With unchanged inputs, the mutant preserved both commands and EOI, and DSView read `86`, `C5`, and `65`. The same comparison rejected each wrong payload. I’m rerunning the suite and comparing capture hashes before I prepare the report and draft PR.

The rerun passed all 12 cases, and every capture and decoder output matched the first run byte for byte. I also reproduced the initial polarity miss. The exchange took 4.230 ms at both clocks, with a 70 µs CLK-low interval at the reference limit. I’ll document that timing constraint and check the four-file diff before pushing.
```

</details>
