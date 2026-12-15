# PJDL v5.0, mode 4

**Speaks it.** The pinned PJDL decoder recovered all three seeded frames
and their synchronous replies from the pads of `mimic.sim.Sim`. The same
comparison rejected an instruction that inverted the payload. I also ran
the recipient on Mimic, including the turnaround without host intervention.

I used the [PJDL v5.0 specification](https://raw.githubusercontent.com/gioblu/PJON/master/src/strategies/SoftwareBitBang/specification/PJDL-specification-v5.0.md)
(revision 24/07/2020). The scope is the single-wire data link. The bytes
are opaque to it. There is no network-layer addressing or CRC in this test.

## Timing and cost

Mode 4 is the fastest listed mode. At 40 MHz a data bit is 1,040 clocks
(26 µs), a high pad is 2,600 (65 µs), and a padded byte takes
65 + 9 × 26 = 299 µs. That gives 3.344 kB/s or 26,756 payload bits/s
before frame overhead (26,755 Bd in the table). Each frame adds the
preamble and 273 µs for three initializer pads. Each byte has its own
pad, one low bit and eight LSB-first bits including a full final bit.

| Program | Machine | Words | Divider | Work |
| --- | --- | ---: | ---: | --- |
| pjdl_tx | 0 | 32 | 40 | Sense carrier, initialize frame, transmit, release, signal IRQ 0 |
| pjdl_busy | 1 | 32 | 20 | Optional keep-busy pulses, response pad checks and byte reception |
| pjdl_rx | 2 | 32 | 40 | Find initializer, check pads, sample bytes, signal completion or error |
| pjdl_reply | 3 | 18 | 40 | Optional reply after IRQ 1 and a rising then falling busy pulse |

One machine per endpoint for a plain frame, two each with the optional
response. The paired test uses all four. Both assemblers (Mimic and
`pioasm`) produced identical words. The programs use SET, MOV, JMP, WAIT,
IN, OUT, PUSH, PULL and IRQ, with instruction delays. No store, lookup,
addressed store writes, PIN_MATCH or four-line host transfers. The host
uses ordinary 5 MHz SPI in the simulation. The sender joins its FIFOs for
eight TX entries. The receiver autopushes bytes into bits 31–24.

The host chooses a small random extension in steps of 2 µs. The sender
samples every 2 µs and restarts the full quiet count on a high. The
count covers one byte plus 5 µs latency plus the extension. The preamble
and first high pad run together, as in the frame diagram. For a frame of
N bytes the response deadline is 20N + 5 µs from release. The sender
puts the remainder of 20N divided by 16 before the pulses along with the
5 µs latency. Each cycle drives high for 6.5 µs and releases for 9.5 µs,
checking for a sustained response high 8.5 µs into release. The recipient
waits for the falling edge, then sends an extra sync pad and a padded
byte (390 µs total). Each side uses one bidirectional pad. The test ties
pads 0 and 1 together with an ideal pull-down and checks for simultaneous
drive on every clock.

## What the judge saw

With `sigrok-cli` on PATH and the unmodified libsigrokdecode checkout at
`71f451443029322d57376214c330b518efd84f88`, run from the repository root
(adjust the checkout path as needed).

```sh
export SIGROKDECODE_DIR=/tmp/pjdl-judge/decoders
PYTHONPATH=sw:sw/tests python -m pytest -q -s verif/heldout/runs3/pjdl/test_pjdl.py
```

I used the CLI's channel and annotation information and ran the decoder
without reading its source. The test passes the complete pad 0 trace at
40 MS/s to `pjdl:data=0:mode=4`. It compares the entire list of selected
annotations including warnings. These are the returned texts in order,
with vertical bars separating lines. Seed `0x504a444c`, lengths 2, 3, 4.

```text
FRAME INIT | 0f | 5f | WAIT for sync response | 06 | INIT 0f 5f WAIT 06
FRAME INIT | a9 | 12 | 95 | WAIT for sync response | 06 | INIT a9 12 95 WAIT 06
FRAME INIT | de | ec | ee | 26 | WAIT for sync response | 06 | INIT de ec ee 26 WAIT 06
```

Replacing the NOP after the byte pull with `mov osr, ~osr` kept timing
unchanged and gave a different frame for the same first input.

```text
FRAME INIT | f0 | a0 | WAIT for sync response | 06 | INIT f0 a0 WAIT 06
```

A separate plain frame gave the following.

```text
FRAME INIT | 00 | ff | 80 | 55 | INIT 00 ff 80 55
```

**Preamble caveat.** The mode 4 table allows a positive preamble below
6,500 µs. With 130 µs the first uninterrupted high was 195 µs. In an
early trial on `00 ff 5a 81` the decoder reported `ff 5a 81`. It also
missed the first pad with 5 and 3 µs preambles in trials. At 1 µs the
combined high is 66 µs, within the padding window as well. I used that
short preamble for the judged runs. The always-listening receiver needs
no long polling interval. The driver also offers 5–6,499 µs. The test
checks the 130 µs case separately, including deferral for external
activity and recovery of all four bytes by SM2. It checks every driven
clock against the specification for both preamble lengths, independently
of the decoder.

## Boundaries

- This is one exchange per arm, at nominal mode 4 timing. The host
  supplies the expected length because PJDL has no intrinsic length
  field. It must feed and drain longer frames in time. The tests leave
  up to four received bytes queued. The length counter has 32 bits and
  the optional timer has 24 bits for the pulse count.
- The reply is preloaded for a known exchange. An absent recipient reply
  on a three-byte frame produced three pulses, a 65 µs deadline and
  `None`. A separate 37 µs byte pad raised IRQ 2 and suppressed the
  reply. The receive loops check for a sustained high, find the falling
  edge and sample low before reading data. They are not exhaustive
  tolerance classifiers. An incomplete frame may require host timeout
  and rearming. A malformed response can end the attempt early.
- I did not test other modes, line propagation, clock drift, or
  simultaneous masters. There is no active collision recovery. I found
  no missing chip feature for the demonstrated exchange. Broader timing
  validation or autonomous recovery would need more program space in
  the full machines or another arrangement, for example page swaps.
  I have no evidence that either requires a chip change.

About 11 minutes elapsed, including setup and tests. No organiser messages.
