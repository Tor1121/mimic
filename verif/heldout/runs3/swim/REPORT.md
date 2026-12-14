# SWIM | held-out round 3

**Speaks it** under the registered decoder test. Mimic as the tool sent
WOTF, received ROTF replies and sent SRST. The pinned decoder recovered
all three seeded writes and reads at both speeds, including every
address, count, byte and acknowledgment. The faulty program sent a
different command and failed the content check. A second Mimic also
answered as a limited target.

I used [UM0470 Rev 4, August 2016](https://www.st.com/resource/en/user_manual/um0470-stm8-swim-communication-protocol-and-debug-module-stmicroelectronics.pdf),
sections 2 and 3, especially figures 5–9 and tables 1 and 3. The tests
use the reference model at 40 MHz. The run took about 14 minutes including
setup, reading, building the judge, implementation and verification.

## Tool

One machine, with the host reloading it between phases. Each image fits
the 32-word memory.

| Image | Words | Function |
| --- | ---: | --- |
| swim_entry | 31 | Entry, wait for sync, separate entry point for releasing NRST and waiting for option loading |
| swim_reset | 8 | 128 clocks low, wait for target sync and leave the line high |
| swim | 32 | Send commands and parameters, sample ACKs, receive and acknowledge data |

The output latches stay zero. Only the directions change on SWIM and
NRST (pads 0 and 1 with pull-ups). At entry the tool holds reset, sends
16 µs low, four 1 kHz cycles and four 2 kHz cycles. It waits for the
target's low sync pulse to end, writes A0 to SWIM_CSR at 007F80, releases
reset and waits at least 1 ms. The 8 MHz case tests this whole path.
The 10 MHz case starts ACTIVE. Both exercise communication reset and
resynchronization. The driver provides a SWIM_DM / NO_ACCESS check for
the caller, reads HSIT before enabling HS, and changes the program's
delays only between transactions.

| SWIM clock | Divider | Low speed, 22 ticks | High speed, 10 ticks |
| --- | ---: | ---: | ---: |
| 8 MHz (§3.2 after option loading) | 5 | 363.6 kbit/s | 800 kbit/s |
| 10 MHz (table 3 timing example) | 4 | 454.5 kbit/s | **1 Mbit/s** |

These are rates within a frame. The host waits for each outgoing frame's
reply, so inter-frame gaps depend on SPI. At the fastest setting a bit
takes 40 chip clocks. The machine pulls down for two ticks, shifts an
inverted bit into the direction for six ticks, then releases for two.
Low speed extends the middle to 18 ticks. The receiver synchronizes on
each falling edge and samples four or eight ticks later respectively.
The independent test peer measures widths and edge spacing and checks
header, bit order, parity and pull-down ownership.

The driver packs the host header, MSB-first value and XOR parity. It
retries a NACKed frame up to 16 attempts. On the last ROTF address byte
it arms the RX stream to capture the ACK and up to 255 target frames in
store words 0–255. Each target header goes into the captured word, then
the CRC unit with polynomial x + 1 checks the eight data bits and parity.
On bad parity the machine sends a long low NACK, discards the frame and
retries without advancing the byte count. Only accepted frames reach the
store. The driver checks their headers before returning bytes.

## Evidence

The judge was the unmodified swim decoder from libsigrokdecode
`71f451443029322d57376214c330b518efd84f88`. I ran it via sigrok-cli 0.7.2
with the library from that commit and also with the packaged 0.5.3 library.
Raw binary input supplied the samplerate too late for this decoder. The
test first uses sigrok-cli to save a native .sr session with the 40 MHz
rate, then decodes it. The samples are bit 0 of Sim.inp, the resolved
wire shared by the two open-drain endpoints, one sample per chip clock.

Seed 470 gave these results in both directions.

| Address | Count | Bytes |
| --- | ---: | --- |
| 0a90d8 | 1 | b9 |
| 5898d9 | 4 | a3 90 99 2e |
| 21cf9e | 9 | a5 95 16 84 6c 13 31 e6 ca |

Selected output, with the instance prefix removed and successive
annotations separated by a vertical bar.

```
synchronization frame | enter sequence | synchronization frame
ack | write on-the-fly | ack | byte count 0x01 | ack | ack | ack | address 0x007f80 | ack | 0xa0
synchronization frame | synchronization frame
...
ack | write on-the-fly | ack | byte count 0x04 | ack | ack | ack | address 0x5898d9
ack | 0xa3 | ack | 0x90 | ack | 0x99 | ack | 0x2e
ack | read on-the-fly | ack | byte count 0x04 | ack | ack | ack | address 0x5898d9
ack | 0xa3 | ack | 0x90 | ack | 0x99 | ack | 0x2e
...
ack | system reset
```

The decoder calls both long lows around a communication reset
`synchronization frame`. The peer independently checks the tool's
128-clock low. A separate test writes and reads all 255 bytes from 00
through FE. With Sim(spi=True) the peer refused the first write byte
once and corrupted one read parity bit. The decoder printed two
`nack` annotations and the read returned A5 5A.

For the negative control, replacing the tool's `out pindirs, 1` with
`out null, 1` leaves all bits long. The same WOTF command request now
produces `ack | system reset` instead of `ack | write on-the-fly`.
Parity alone would accept the all-zero command.

## Answering role and limits

In the two-chip test both ends are Mimic simulations already in ACTIVE
high speed at 1 Mbit/s. The target uses three machines. `swim_listen`
(19 words) checks parity, acknowledges and passes frames by FIFO link
to `swim_route` (32 words). The latter counts fields, logs the request
through the RX stream into store words 0–259 and hands reads to
`swim_answer` (15 words). Its TX stream takes host-prepared replies
from word 512 onward. The host queues the data just logged for each
write, and the test verifies the full read request, returned bytes and
SRST log. Sigrok sees the same three transfers on the shared wire.

Neither role uses page swapping, lookup, addressed program writes,
PIN_MATCH or four-line SPI. The store is used for sequential buffering.
The target host must service one transaction at a time and supply the
right number of reply bytes. The target omits activation, clock changes,
an autonomous memory map and actual processor reset. The tool assumes
a known nominal clock and an idle link for each new command. It does
not calibrate from sync or exercise competing initiators or cancellation.
The peer models a sparse address space, with no claim about installed
RAM at the test addresses. No analog rise time, pad current or real
MCU was tested. A board needs suitable pull-ups and compatible pad
levels (§3.9). I found no missing chip feature for the tested protocol
and no evidence that the untested cases require new hardware.

## Reproduce

With pytest and sigrok-cli on PATH, set SIGROKDECODE_DIR to the
`decoders` directory of the pinned checkout. From the repository root
run

```sh
python3 -m pytest -q verif/heldout/runs3/swim/test_swim.py
```

I also compared all six assembled programs, labels, side-set settings
and wrap points with the SDK's pioasm using the repository's assembler
comparison, and ran sw/tests/test_heldout_3.py.
