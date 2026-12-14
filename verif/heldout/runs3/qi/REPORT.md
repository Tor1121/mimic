# Qi, held-out round 3

**Verdict claimed — Speaks it.** The unmodified `qi` decoder at
`71f451443029322d57376214c330b518efd84f88` reads the Power Receiver's
digital load-control waveform. For each of three seeded messages the test
requires the header, every payload byte, the XOR byte, correct start,
parity and stop annotations and `Checksum OK`. Changing one instruction
breaks that comparison. This is the pad-level test in
[the round definition](../../../../docs/held-out-3.md).

I used the supplied [Qi Specification, Communications Physical Layer,
version 1.3, January 2021](https://www.wirelesspowerconsortium.com/media/mxdjdezs/qi-v13-comms-physical.pdf),
sections 2 and 3. The PDF opened directly. I ran the decoder without
reading its source. There were no messages from the organiser.

## Implementation and timing

All runs use `mimic.sim.Sim(spi=True)` at 40 MHz with normal single-line
SPI at 5 MHz. The host fills the store before starting each transmission
and can be silent for the entire packet. The table gives the test wiring.
Each program takes one of four machines. The load tests run the first two
together. The carrier tests run the third separately.

| Program | Machine | Instructions | Pad | Store |
| --- | --- | --- | --- | --- |
| `qi_load` | 0 | 18/32 | 12 out | TX stream, up to 30 words at 0 |
| `qi_listen` | 1 | 18/32 | 0 in | RX stream, 346 words at 640 |
| `qi_fsk` | 2 | 18/32 | 13 out | TX stream, up to 638 words at 0 |

Each machine signals completion on its own relative IRQ. The two senders
share the single TX stream and use it in turn. No page swaps, lookups,
writes by a machine at an address, `PIN_MATCH`, four-line SPI, hardware
CRC or line coder. The host does the length check (Tables 5 and 7),
byte framing and XOR. All 256 header lengths are tested in software,
including the 27-byte maximum.

**Power Receiver sending.** One word gives eleven preamble ones, then one
word per byte with start zero, eight bits low first, odd parity and stop
one. Bit 11 marks the last word. The program toggles ISR and writes it
to the pad at tick 0 of every bit and again at tick 8 for a one. Both
branches and the word boundary take 16 ticks. At divider 1,250 this is
20,000 clocks per bit, **2,000 bit/s**, the nominal and fastest load
rate shown. The output switches off after the entire last stop bit.
The test independently compares the complete edge list, including the
extra edge for odd byte counts in Figure 6.

**Power Transmitter listening.** The bench connects the load pad to the
input with one clock of delay. The listener waits for a boundary, samples
at three quarters of a bit and waits for the next boundary in the direction
implied by the sample. The divider is 625, giving 32 ticks per bit.
The stall watchdog ends the capture after 16 waiting ticks without the
next edge. Each decision goes to the store as one word. The host checks
for at least four preamble ones, all byte frames, length and checksum,
allowing the final switch-off edge. It discards bad captures. Call
`arm()` again for the next packet. This is a single-packet capture,
tested on a clean digital signal without clock drift or noise.

**Power Transmitter answering.** The host selects one of the four
Figure 11 patterns or a contiguous packet with even parity and no
preamble. It differentially encodes each bit into two frequency choices.
The machine makes the actual square wave, counting 256 carrier cycles
for each choice. Between messages it continues at the operating frequency.
Each tick takes five clocks. A period is 50 ticks at 160 kHz or 48 ticks
at 166.667 kHz, a difference of −250 ns (Table 6, positive polarity,
depth 3). The examples average **318.88 bit/s**. The test checks high
and low durations cycle by cycle against ACK, NAK, ND, ATN and a packet
`01 35 34`. Sigrok's Qi input is the demodulated signal in the other
direction, so these checks use the specification directly.

## What the judge printed

The test passes every sample from pad 12 at 40 MHz with
`-P qi:qi=0 -A qi=bytes:packets`. No trimming, resampling or added edges.
For seed `0x513`, each hex byte in the table stands for the four successive
annotations `Start bit`, the byte, `Parity bit`, `Stop bit`.

| Bytes printed | Packet annotation | Checksum |
| --- | --- | --- |
| `01 a4 a5` | `Signal Strength: 164` | `Checksum OK` |
| `03 e9 ea` | `Control Error: -23` | `Checksum OK` |
| `30 40 5e a5 8b` | `Unknown` | `Checksum OK` |

`Control Error` is a decoded message label. An early test incorrectly
treated any label containing “error” as a fault. The comparison now
requires the exact byte and framing sequence and the final checksum
annotation. `Unknown` still came with every byte and a verified checksum.
Message meanings and which requests warrant a response belong to the
separate Communications Protocol document.

**Even length.** In a preliminary trial the decoder printed `20 e9 40`
and nothing for the checksum. Figure 6 shows why the trace is different.
With four bytes the modulator is already off after the middle of the last
stop bit. There is no further edge. The test retains this as an extra
case and checks the full `20 e9 40 89` by the listener and every edge.
The three scored cases above use odd byte counts so the decoder reports
the whole packet, including the checksum. No artificial edge is supplied.

**Negative control.** With the first input unchanged, the test assembles
`set x, 11` in place of `set x, 10`. The machine sends twelve bits per
word, including the end flag. Sigrok printed the following sequence.

```
Start bit   02   Parity bit     Stop error
Start error 90   Parity error   Stop bit
Start bit   29   Parity error   Stop error
End Power Transfer: Reserved
Checksum error
```

The test requires rejection by the same comparison, an explicit checksum
error and rejection by the listener.

## Scope and reproduction

The tested digital paths fit the frozen chip. They require an external
switched load, power stage, coils and demodulator in a physical system.
There is no measurement here of current, voltage, alignment, transition
time or stable amplitude under section 2.1. Mimic would need that analog
front end to do so. The charger-side tests exercise reception and response
generation separately. There is no automatic query handling, charging
session, other FSK depth or polarity, or FSK reception.

From the repository root with Python, pytest and sigrok-cli installed,
point the loader at an unmodified checkout of libsigrokdecode. I used
sigrok-cli 0.7.2 and the libsigrokdecode 0.5.3 runtime. I verified that
it opened the pinned checkout's Qi module.

```sh
judge=/path/to/libsigrokdecode
test "$(git -C "$judge" rev-parse HEAD)" = 71f451443029322d57376214c330b518efd84f88
export SIGROKDECODE_DIR="$judge/decoders"
python3 -m pytest -q -s verif/heldout/runs3/qi/test_qi.py
```

The full run simulates millions of clocks. To run just the three scored
cases and the mutant, add `-k 'sigrok or bad_program'`. The two assemblers
(`mimic.asm` and the Pico SDK's `pioasm`) agreed on all 54 instruction
words and all wrap settings. The ten tests in `sw/tests/test_heldout_3.py`
also passed against base `6051781`.

All 11 Qi tests passed across the individual runs and corrected reruns.
Elapsed time on 2026-12-14 was about 11 minutes from branch checkout
(06:07 UTC) through verification and packaging (06:18 UTC), plus about
three minutes for the workspace to start.
