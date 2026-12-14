# SDQ on Mimic

**Claim — Speaks it.** Both ends of the SDQ wire run on the reference
model. The pinned decoder recovered the commands, addresses, payloads
and CRCs for three seeded EPROM reads and three seeded writes into the
RAM buffer. Changing one instruction in the answering program changed
the decoded response. The claim covers SDQ signalling in both directions.
The EPROM programming pulse is outside this demonstration.

The source is [TI BQ2022A, SLUS724F, January 2022](https://www.ti.com/lit/ds/symlink/bq2022a.pdf),
sections 6.5–6.6 and 7.3–7.5. I used CCh for SKIP ROM as specified in
7.5.3.2 and the command table. The alternating bit labels in Figure 7-2
disagree with that value. Bytes go least significant bit first.

## What runs

| Machine | Program | Instructions | Job |
| --- | --- | ---: | --- |
| 0 | sdq_host | 23 | Initialize the bus, exchange a byte and return sampled levels |
| 1 | sdq_command | 32 | Detect reset, answer presence, dispatch ROM and memory commands |
| 1 | sdq_address | 29 | Receive and range-check the address |
| 1 | sdq_select | 25 | Select read bank or write path |
| 1 | sdq_reply | 31 | Return ROM, profile, status or memory and the applicable CRCs |
| 1 | sdq_check | 18 | Return write checksums |
| 1 | sdq_buffer | 21 | Take write data into the store |

Each role takes one machine. The device swaps pages on demand and
needs no host service after setup. Each page has the same watchdog
vector. Polling for a falling edge tolerates indefinite idle. Waiting for
a rise times out after 256 stalled ticks, longer than a data low and
shorter than a reset, and returns to the presence routine. The controller
alone needs neither the store nor the CRC unit.

The device uses 984 of 1,024 store words including page padding.

| Words | Use |
| --- | --- |
| 0–511 | Two command lookup tables indexed by the received byte |
| 512–607, 640–735 | Six program pages |
| 632–639 | Profile, family code and serial number |
| 736–743 | Volatile write buffer, addressed writes counting down |
| 760–767 | Status bytes |
| 768–1023 | Two views of the 128 data bytes, for page and field CRC |

Lookup returns a byte and a continuation address in one word. At a
page boundary the continuation sends the CRC and restarts it for the
next page. The device uses the CRC unit with polynomial 0x31 and a
zero initial value. The controller driver checks it independently with
the reflected polynomial 0x8c. On mismatch it resets and raises an
error so the caller can retry the whole request. Neither PIN_MATCH nor
the four-line host interface is used.

## Timing at 40 MHz

Divider 40 gives 1 µs ticks. The fastest demonstrated rate within a
byte is **14,286 bit/s** rounded (70 µs per bit). Between bytes the
host can leave the wire idle per 7.5.15. One field read also used the
model's SPI host interface at 5 MHz.

| Signal | Demonstrated timing |
| --- | --- |
| Reset | 500 µs low, sample presence 68 µs after release, 530 µs recovery before pushing the result |
| Presence | About 33 µs after release, 160 µs low |
| Write | 6 µs low for one, 62 µs for zero, at least 8 µs recovery within a byte |
| Read | 6 µs strobe, sample at 15 µs, inside the 13–17 µs window |
| Device zero | Starts sinking during the strobe, holds its enable for 48 µs, then releases |

The simulated pull-up joins pads 0 and 1. Both output latches stay
low. Only direction changes drive the bus. The test checks each low
pulse and which end drove it, including reset and presence, which
sigrok reports alike. A reset during a read may overlap the start of a
device zero. The controller maintains the full 500 µs low in that case.

## Judge

From this directory with Python 3.12, pytest, sigrok-cli 0.7.2 and
libsigrokdecode 0.5.3 available, point SIGROKDECODE_DIR at the pinned
decoder tree. The following gets just the SDQ package into a temporary
directory for the judge.

```sh
rev=71f451443029322d57376214c330b518efd84f88
tmp=$(mktemp -d)
curl -fsSL "https://codeload.github.com/sigrokproject/libsigrokdecode/tar.gz/$rev" |
  tar -xz -C "$tmp" --wildcards '*/decoders/sdq/*'
export SIGROKDECODE_DIR="$tmp/libsigrokdecode-$rev/decoders"
python3 -m pytest -q -s test_sdq.py
```

The test passes the full 40 MS/s pad capture through sw/tests/sigrok.py
with `sdq:sdq=0:bitrate=14286` and `sdq=break:byte`. No waveform
synthesis or rescaling is involved. Here is the first field read with
the annotation lines joined.

```text
Break Break Byte: 0xcc Byte: 0xf0 Byte: 0x78 Byte: 0x00 Byte: 0x4d Byte: 0x69 Byte: 0x16 Byte: 0x75 Byte: 0x30 Byte: 0xcb Byte: 0xaa Byte: 0x79 Byte: 0xd8 Byte: 0xaa
```

For seed 0x2022a the six captures gave the following byte annotations
in hex. Each starts with two Breaks and the writes end with two more
for the deliberate reset. The driver checks the header CRC before
transferring data. The test also reads back each staged block directly
from the store.

| Command and address | Header CRC | Payload | Data CRC |
| --- | --- | --- | --- |
| cc f0 78 00 | 4d | 69 16 75 30 cb aa 79 d8 | aa |
| cc f0 79 00 | 89 | c8 24 c3 cb 78 83 01 | e4 |
| cc f0 7a 00 | dc | dd 16 57 31 14 56 | 94 |
| cc 0f 00 00 | 5f | 9d 04 71 97 b8 d0 d9 73 | 63 |
| cc 0f 38 00 | 04 | 5b 1f aa 30 e8 8f e3 b9 | ba |
| cc 0f 78 00 | 9f | d0 95 22 1a 8b d5 bb ed | 67 |

The negative control changes `mov pindirs, !x` to `mov pindirs, x` in
sdq_reply and reassembles. With the same request the judge printed

```text
Break Break Byte: 0xcc Byte: 0x99 Byte: 0x55
Break Break Byte: 0xcc Byte: 0x99 Byte: 0xaa
```

The second line fails the same comparison that accepts the first.
The decoder reports bytes without deciding whether they are correct.
With the same fault, the first field read's header CRC became b2
instead of 4d. The driver rejected it and the decoder saw another
pair of Breaks before any data byte.

Other checks covered READ ROM, both status directions, missing presence
and a page read starting at 005Fh. That read returned ac followed by
CRC 0c, then 32 bytes followed by CRC d3. All 13 SDQ cases passed,
as did the 10 tests in sw/tests/test_heldout_3.py. The SDK pioasm
and Mimic assembler produced identical words for all seven programs.

## Limits

The write methods end with a reset after CRC verification, as allowed
by sections 7.5.6 and 7.5.8. They never issue 5Ah. The answering side
keeps staged bytes in volatile memory for inspection and leaves the
EPROM and status images unchanged. There is no programming, subsequent
write increment sequence or post-program readback. Real programming
requires an external 11.5–12 V supply, switched for at least 2.5 ms,
and pad isolation. The digital model cannot demonstrate that voltage.
Emulating the effect would also require a way to sense the pulse and
logic to apply the one-way bit changes. I found no missing instruction
for the SDQ traffic tested here.

This is a single-drop digital simulation with ideal pull-up and a
common chip clock. I did not test physical rise times, a real part,
or interoperability across the entire timing range.

Elapsed time was about 13 minutes including environment startup,
implementation and verification.
