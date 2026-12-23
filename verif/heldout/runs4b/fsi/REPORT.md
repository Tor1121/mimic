# Held-out round 4B · fsi

**Speaks it** for the digital master exchange on an established link. Mimic
sent an absolute-address single-byte write, released DATA, clocked in the
simulated slave's ACK and resumed driving idle. DSView read all three
requested bytes and good CRCs in both directions. Changing one instruction
produced three different, valid writes. The same DSView comparison rejected
each at the write byte even though the slave acknowledged it.

## Inputs and results

I fixed link 0, ID 0, address 0x012345, no previous address, byte size,
write, default 16-clock echo and send delays, and two released idle clocks
before the ACK. These choices preceded the first waveform submission.
The initial load-only check used no samples. Each case starts on a fresh Sim.

| Exact UTF-8 seed | SHA-256, interpreted big-endian | Decimal mod 256 | DSView byte / CRC | Mutant byte / CRC |
|---|---|---:|---|---|
| `4b:fsi:0` | `63d60dfe285863fbcdbe0df7a5fa11af938acb39669e23b787468aee6f3aff33` | 51 | 33 / d | 19 / 6 |
| `4b:fsi:1` | `fd1744fc8edbb064d4ee541bdc1b44a049cea1f61d55fa452f92db1bf5fef1ac` | 172 | ac / b | 56 / d |
| `4b:fsi:2` | `681b117c3f1589b1a6773fe9a5a6e8418f43b4afea1677fcac0a871bebcdbac9` | 201 | c9 / b | 64 / 5 |

Byte and CRC columns are hexadecimal. No duplicates or discarded cases.
Both clock rates gave these results. In memory, before assembly,
`test_mutation` substitutes `out null, 23 side 0` for
`out null, 24 side 0` at request PC 8 (0x7078 becomes 0x7077).
This keeps one leading zero and loses D0. The FIFO inputs, clock, peer,
test expectations and CRC setup stay fixed. The chip computes a fresh CRC
on the wrong bits. Pytest requires success of the native process, verifies
the whole alternative decode and requires the specific wrong-byte exception
from the original comparison. No missing annotation or process error qualifies.

## Wire and pad evidence

I used only the three verified OpenBMC wire references below. The header
defines the commands, responses, CRC length and delays. In
`fsi-master-gpio.c`, lines 49–183 specify clocking, active-low DATA,
serialization and CRC coverage, 231–296 specify addressing and size,
334–394 give response polling and CRC, 512–536 give the delays and
580–596 give the write response length. The master starts each pulse
with CLK high, sets DATA before the fall and holds through the rise.
The input synchronizer stays enabled. The peer changes DATA one tick
after the prior rise. At the instruction raising CLK, SM1 reads the
synchronized value from the falling edge two ticks earlier. This assumes
a stable input during CLK low. The GPIO source's optional nominal 1 ns
delay does not establish a physical bus speed here.

Each row below describes logical bits MSB first. A logical 1 drives
DATA low. The 29-bit header is `1 | 00 | 100 | 0 | 000010010001101000101 | 0`
(start, ID, absolute, write, 21-bit address, DS). Eight payload bits
and four check bits follow. ACK is `1 | 00 | 00 | 0010` with no payload.
`crc4.c` specifies polynomial x⁴ + x² + x + 1. Parameter A has width 4,
poly 7, initial value and good residue zero, no reflection or complement.
Hardware covers start through payload and shifts out the remainder.
SM1 starts from zero again and includes the received CRC. Leading poll
zeros have no effect. The test uses independent polynomial long division.

| Slot (zero based) | Falling sample range, step 4 | DATA driver | Meaning |
|---|---|---|---|
| 0–28 | 248–360 | Mimic | Header |
| 29–36 | 364–392 | Mimic | Byte |
| 37–40 | 396–408 | Mimic | CRC |
| 41–56 | 412–472 | Mimic | 16 echo zeros |
| 57–58 | 476–480 | Neither | Pull-up, two zeros |
| 59–67 | 484–516 | Slave | Nine ACK bits |
| 68–83 | 520–580 | Mimic | 16 send-delay zeros |

These are the 604-sample master captures, including setup and trailing
idle. The masks for output enables on CLK and DATA are 0 before sample
238, 3 from 238, 2 from 475 and 3 again from 519. The peer drives only
483–518. Pytest checks all 84 falls, both clock halves, DATA and both
drivers throughout each bit, no overlap and idle at both ends. With
fall at f, CLK at f−1 through f+2 is 1,0,0,1 and DATA is constant.
DSView dates the command from rising edges and response from falling
edges. Its TAR spans are annotations. The pad checks measure the actual
direction changes separately.

Resolved samples use Sim.line(0) and Sim.line(1) in bits 0 and 1 of
one byte per model clock, upper six bits zero. No edits, interpolation
or trimming. The simulated slave tracks resolved CLK, reads the chip's
driven request and only replies to a matching header and valid CRC.
It has no expected byte. Additional tests reject a damaged response
CRC, a busy tag and an ACK from another ID.

## Cost, host and timing

| Role loaded | SM0 words | SM1 words | SM2 / SM3 | Fastest demonstrated |
|---|---|---|---|---|
| Master | request 30/32 | response 22/32 | idle | 10 MHz at 40 MHz, 12 MHz at 48 MHz |
| Slave, separate run | listen 24/32 | acknowledge 26/32 | idle | 2.5 MHz at 40 MHz |

* Divider 1. Master CLK uses optional side-set on bidirectional pad 1.
  DATA on pad 0 has both pad inversions enabled. SM0 sends and clocks
  the echo delay. IRQ 0 hands CLK to SM1 for the poll, reply and send
  delay. Both park after use. IRQ 1 signals completion. The 84 slots
  occupy 336 ticks, 8.4 µs at 40 MHz and 7 µs at 48 MHz. These are
  demonstrated digital rates with ideal pads. The model counts ticks.
  The rate passed to the judge is the assigned chip clock in Hz.
* Default four machines, 32 words each, separate four-entry TX/RX FIFOs
  and the 1,024 × 16 store present. Zero store words used, zero streams,
  addressed reads, addressed writes or page swaps. No PIN_MATCH, FIFO
  links, four-line host FIFO transfers or line coder. SET addresses CRC
  controls 24–25. A single CRC unit is shared sequentially.
* Host loads both programs, configures pads and CRC, puts 0x90123450
  and the unshifted byte into TX0, then enables both machines together.
  No service during the exchange. After completion the host reads IRQ,
  one RX1 word (0x102 for ACK) and CRC_REG. The driver verifies the
  start, ID, tag and zero residue. Judged runs use the direct model
  bus. A separate setup/readback test uses Sim(spi=True) at clk/8,
  ordinary single-line SPI (5 MHz at 40 MHz). First fall there is
  sample 24914. The check including the RX level read finishes after
  26632 ticks. The wire rate excludes setup and readback.

## Opposite role, separate experiment

At 40 MHz the test master supplies CLK with eight ticks per half and
the same three commands. TX0 supplies the expected 29-bit header
0x1202468a. SM0 compares it, tests CRC_OK, and pushes the header
and 12-bit payload/CRC into RX0. SM1 receives permission via IRQ 0,
waits 18 pulses, shifts five bits from TX1 (0x80000000), appends the
hardware CRC and releases DATA. No host service in the exchange.
The 1610-sample captures start their first fall at 250. Mimic drives
only DATA during samples 1191–1332 inclusive. DSView reads the chip's
ACK and good CRC in all three. The peer's write bytes in those captures
carry no credit for the master result. With a corrupt request the
chip stays released.

## Scope and misses

One established-link transaction per reset. No link initialization,
break, address history, other sizes or commands, retry policy, timeout
counter or recovery. Without a response SM1 would keep polling. The
host checks completion after a fixed simulation interval. The slave
only recognizes this configured write and returns an ACK. Physical
operation would require compatible I/O levels, a suitable bidirectional
buffer or level translator if needed, idle bias, a common reference,
and measured setup, hold and turn-around margins with a real peer.
No extra digital hardware was needed in Sim. No board, RTL or timing
sign-off claim.

The first local peer counted an undriven CLK latch transition at setup.
It yielded 83 falls instead of 84 for 0x33, with the ACK one slot early.
The pad assertion failed before decoding. The peer now counts resolved
edges. The first reverse-role assembly used a reserved label and failed
with `line 118: 'status' cannot be used as a label: it is one of the assembler's own words`.
I renamed it `ack_fields`. The default Python lacked pytest, so I used
the installed project tools environment. Build warnings concerned
_POSIX_C_SOURCE redefinition and two deprecated Python APIs. All required
hashes passed, the decoder loaded, and no judge misses or process errors
occurred. The first standalone 0x33 decode matched the later m40-33
output. Repeat test runs gave the same annotations for every repeated case.

## Reproduction

Debian 13 amd64, Git 2.56.1, GCC 14.2.0, GLib 2.84.4-3~deb13u5,
Python 3.12.14, pytest 8.4.2, Mimic 0.1.0 assembler and Sim at
`ae2ad2d47c53db8e519b83241db508e46aecd1e6`. At extraction,
origin/main was `6034bc5cc17e9226092f7fc50cb24db48e83c659`.
The registered build checks out DSView
`2e9e2c8e726df4ef5687d39b83d4f797cc44b574` and builds the native
libsigrokdecode4DSL adapter. Default options, black box only.

Run in the delivered branch at repository root. The initial branch
creation and transport registration commands are also in the brief below.
The following pins the exact transport snapshot for subsequent runs.

```sh
set -eu
RUN=verif/heldout/runs4b/fsi
BASE=ae2ad2d47c53db8e519b83241db508e46aecd1e6
TRANSPORT=6034bc5cc17e9226092f7fc50cb24db48e83c659
git diff --exit-code "$BASE" HEAD -- . ":(exclude)$RUN"
git fetch origin main
export CAPTURE_DIR="$(mktemp -d)"
for file in build4b.sh capture4.c; do
    git show "$TRANSPORT:verif/heldout/$file" > "$CAPTURE_DIR/$file"
done
(
    cd "$CAPTURE_DIR"
    sha256sum -c - <<'CHECKS'
fbc5beb0d90b7dee3b28897218d45727e57283c50ad430bc74a5ee496f289385  build4b.sh
98a6ccde2b29643748f35e1c4c6534e5e09edb556ad5f2d99f2114fa8d688d48  capture4.c
CHECKS
    sh build4b.sh
    while read -r hash url; do
        curl -fsSL "$url" -o "${url##*/}"
        echo "$hash  ${url##*/}" | sha256sum -c -
    done <<'URLS'
e2839b4daa82ee73eba0746c0b826f3bd19b7f18880c227deb8fce5d0d262158  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/drivers/fsi/fsi-master.h
bed39630c63e1141881c87cef30e5f536884dc45251c45ed96bb7a6e66e070dc  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/drivers/fsi/fsi-master-gpio.c
1352fd64259c5531f5a26c3bfd8ac67f6ea902170778baaee7d2b824a9337a19  https://raw.githubusercontent.com/openbmc/linux/ccf6159174cec1c756d2e2ae8fe0f294a3782f9e/lib/crc4.c
URLS
)
export DECODERS="$CAPTURE_DIR/dsview/libsigrokdecode4DSL/decoders"
"$CAPTURE_DIR/capture4" "$DECODERS" fsi fsi
export PYTHONPATH="$PWD/sw" PYTHONDONTWRITEBYTECODE=1
PY=/workspace/mimic-tools/venv/bin/python
"$PY" -m mimic.asm "$RUN/fsi.pio" > "$CAPTURE_DIR/listing"
"$PY" -m pytest -p no:cacheprovider -q "$RUN/test_fsi.py"
(cd "$CAPTURE_DIR" && sha256sum */samples.bin)
```

The test invokes a fresh process in the equivalent of this example for
each capture, saving raw bytes, stdout and stderr outside the checkout.

```sh
cd "$CAPTURE_DIR/m40-33"
"$CAPTURE_DIR/capture4" "$DECODERS" fsi fsi 40000000 < samples.bin > judge.tsv 2> judge.err
```

## Native judge log

Load-only stdout and stderr, respectively

```text
Loaded fsi (2 channels)
srd: Destroyed session 1.
```

Each of the 15 captures returned exit status 0 with identical stderr

```text
srd: Calling start() of all instances in session 1.
srd: Destroyed session 1.
```

Full tab-separated stdout follows. The directory suffix is the unmodified
input byte. Prefixes m40 and m48 are the master at 40 and 48 MHz, bad
and bad48 are the corresponding mutations, and s40 is the reverse run.
The cycle counts are identical across master clock rates, so sample hashes
match across rates too.

### m40-33

`samples.bin` SHA-256 `ce60cc0af6134d223603e8ea480127ade3318f668ebd3e91c3bce150de83c8a4`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x33
398	414	7	CRC: 0xd (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### m40-ac

`samples.bin` SHA-256 `75924d89dc3792fc3fce45fd3b1a802467d159a892ed82089b672e5b7404243c`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0xac
398	414	7	CRC: 0xb (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### m40-c9

`samples.bin` SHA-256 `f7322d12cd56b5a8d136488f8a8194ee2e70f6444babf61b62d36697fdfe5e0b`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0xc9
398	414	7	CRC: 0xb (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### m48-33

`samples.bin` SHA-256 `ce60cc0af6134d223603e8ea480127ade3318f668ebd3e91c3bce150de83c8a4`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x33
398	414	7	CRC: 0xd (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### m48-ac

`samples.bin` SHA-256 `75924d89dc3792fc3fce45fd3b1a802467d159a892ed82089b672e5b7404243c`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0xac
398	414	7	CRC: 0xb (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### m48-c9

`samples.bin` SHA-256 `f7322d12cd56b5a8d136488f8a8194ee2e70f6444babf61b62d36697fdfe5e0b`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0xc9
398	414	7	CRC: 0xb (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad-33

`samples.bin` SHA-256 `d17d2cf757bbc0e07a2a73f6725a25ed0c879c4e07416436722806f7e1cf4a9a`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x19
398	414	7	CRC: 0x6 (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad-ac

`samples.bin` SHA-256 `96a2afaef118c839b1e1858d8551f322b8dc59f4d9441135d8011373e2782390`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x56
398	414	7	CRC: 0xd (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad-c9

`samples.bin` SHA-256 `a8d6766d992d384102d99fedfa811c3f37411a61c6ccc3947b80ed0cba263bbb`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x64
398	414	7	CRC: 0x5 (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad48-33

`samples.bin` SHA-256 `d17d2cf757bbc0e07a2a73f6725a25ed0c879c4e07416436722806f7e1cf4a9a`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x19
398	414	7	CRC: 0x6 (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad48-ac

`samples.bin` SHA-256 `96a2afaef118c839b1e1858d8551f322b8dc59f4d9441135d8011373e2782390`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x56
398	414	7	CRC: 0xd (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### bad48-c9

`samples.bin` SHA-256 `a8d6766d992d384102d99fedfa811c3f37411a61c6ccc3947b80ed0cba263bbb`

```text
250	254	1	START
254	262	5	Slave ID: 0x0
262	274	6	Command: ABS_ADR (0x04/3)
274	278	3	Direction: Write
278	362	5	Address: 0x012345
362	366	3	Data Size: BYTE
366	398	5	Data: 0x64
398	414	7	CRC: 0x5 (GOOD)
414	424	8	TAR
484	488	1	START
488	496	5	Slave ID: 0x0
496	504	6	Response: ACK (0x00/2)
504	520	7	CRC: 0x2 (GOOD)
520	532	8	TAR
```

### s40-33

`samples.bin` SHA-256 `98226f2c4482c35945ceeb559689a9edef769888b98a0788314a4b15c147f0a5`

```text
258	274	1	START
274	306	5	Slave ID: 0x0
306	354	6	Command: ABS_ADR (0x04/3)
354	370	3	Direction: Write
370	706	5	Address: 0x012345
706	722	3	Data Size: BYTE
722	850	5	Data: 0x33
850	914	7	CRC: 0xd (GOOD)
914	954	8	TAR
1194	1210	1	START
1210	1242	5	Slave ID: 0x0
1242	1274	6	Response: ACK (0x00/2)
1274	1338	7	CRC: 0x2 (GOOD)
1338	1386	8	TAR
```

### s40-ac

`samples.bin` SHA-256 `1d34cc7e2e042b01d075bb77120dcaceddfa4dc6e925673dea1025273b85bd35`

```text
258	274	1	START
274	306	5	Slave ID: 0x0
306	354	6	Command: ABS_ADR (0x04/3)
354	370	3	Direction: Write
370	706	5	Address: 0x012345
706	722	3	Data Size: BYTE
722	850	5	Data: 0xac
850	914	7	CRC: 0xb (GOOD)
914	954	8	TAR
1194	1210	1	START
1210	1242	5	Slave ID: 0x0
1242	1274	6	Response: ACK (0x00/2)
1274	1338	7	CRC: 0x2 (GOOD)
1338	1386	8	TAR
```

### s40-c9

`samples.bin` SHA-256 `d714dcf17c3440a41b51b24c64db80b0baf24242b524ee0d549258ac0f105917`

```text
258	274	1	START
274	306	5	Slave ID: 0x0
306	354	6	Command: ABS_ADR (0x04/3)
354	370	3	Direction: Write
370	706	5	Address: 0x012345
706	722	3	Data Size: BYTE
722	850	5	Data: 0xc9
850	914	7	CRC: 0xb (GOOD)
914	954	8	TAR
1194	1210	1	START
1210	1242	5	Slave ID: 0x0
1242	1274	6	Response: ACK (0x00/2)
1274	1338	7	CRC: 0x2 (GOOD)
1338	1386	8	TAR
```

## Elapsed time and message log

About seven minutes from the first checkout checks through report preparation
(19:00–19:07 UTC on the worker, excluding environment startup and publication).
The final repository-root test run for the logs above reported
`20 passed in 1.84s`. No other session, hints, relayed messages or follow-up
instructions. The full incoming brief and outgoing progress messages through
the pre-push report follow verbatim.

### Incoming brief

````text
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
````

### Outgoing progress

```text
I’ll read the pasted brief and check the workspace for the files it references.

The checkout is clean and `main` fetched successfully. I’ll switch to the pinned commit, extract the two transport files outside the checkout, and verify their hashes before building the judge.

All three references passed SHA-256 verification, and the pinned DSView build loaded `fsi` with two channels. The derived bytes are `0x33`, `0xAC`, and `0xC9`. I’ll use slave ID 0, absolute address `0x12345`, 16 clocks for each direction change, and two idle response slots before ACK. I’ll keep those inputs fixed for the mutation.

The request and response programs assemble to 30 and 22 instructions. Mimic’s CRC unit generates the command checksum and checks the reply. I’ll now verify the actual pad levels and output enables, then run the first capture through DSView.

DSView read `0x33` in the absolute byte-write frame and marked both CRCs good. The first local check caught an extra clock counted by the simulated peer during setup. I corrected that before decoding. The reverse-role program now receives all three writes and drives the ACK on the pads.

All 20 tests passed. DSView read `0x33`, `0xAC`, and `0xC9` at both model clocks. Changing one PIO instruction produced `0x19`, `0x56`, and `0x64`. Each mutated frame still had a valid CRC and ACK, so the decoder comparison rejected it specifically for the wrong byte. I also verified setup and readback through the simulated SPI port.

I’ve recorded the pad timing, resource use, host service, and both local failures in the report. I’ll compare the saved judge output with the report, check that the diff contains only the four requested files, then push once and open the draft PR.
```
