# Held-out run, second round: `flexray` (FlexRay Protocol Specification 2.1 Rev. A, chapters 3 and 4)

Started 2026-12-11 22:05:21 UTC (first command). The time of the last
command is at the end.

The specification was read from the address in `specs2.tsv` with the tool
for fetching web pages, in the parts beginning at characters 100,000
(chapter 3), 200,000 (chapter 4) and 400,000 (appendices A and B, for the
constants the two chapters name without their values). The tool gives a
summary of each part and not its text, so section numbers and constants
below are as the summaries gave them; where I use a number the
specification did not give me, I say so. Nothing here is from memory of
the protocol, no other description was used, and the decoder's source was
not read.

## Verdict: Speaks it

By the definition in `docs/held-out.md`: sigrok's decoder `flexray` (the
judge's build, run only) reads the TxD pad of the reference model and
reports the frames the test sent, field for field with both CRCs marked
`(OK)`, for three contents drawn from a seed (three frames each), and
programs made wrong on purpose are not accepted.

What the claim covers: the chip as the sender of one FlexRay channel, TxD
and TxEN, at 10, 5 and 2.5 Mbit/s from a 40 MHz clock; frames of the
static and of the dynamic segment with any header and 0 to 254 bytes of
payload, on channel A or B; the collision avoidance / media access test
symbol. Things a reader should hold against the word "speaks":

1. **The judge is lenient, and the test does not rest on it alone.** I
   gave the decoder waveforms written by hand, and it reported a good
   frame with `Frame end sequence` for a FES of HIGH, HIGH, of LOW, LOW,
   and for no FES at all; it also accepts a BSS of LOW, LOW or HIGH, HIGH,
   and a TSS of 1 or of 20 bits. It takes those bits by their place. It
   does check the order of the header's fields and of the bits, the
   header CRC, the frame CRC with the channel's start value, and that
   frames are apart (two frames 5 bits apart: the second is misread). So
   every test also compares the pads, clock for clock, with the bits of
   the specification's Figures 3-2 and 3-3 written out without the chip
   (`driver.line_bits`, `check_pads`): TxD, TxEN, and the idle time
   between frames. `test_what_the_judge_does_not_see` shows a program
   without the FES's LOW bit that the decoder passes and that comparison
   refuses.
2. **Chapters 3 and 4 are the coding and the frame, not the bus.** When a
   frame may start (slots, macroticks, clock synchronisation, startup,
   the wakeup procedure) is in other chapters and nothing of it is here.
   The host says "send" by starting a stream, over SPI, so that moment
   has the host's jitter; the spacing of what is already queued is exact.
3. **The header CRC comes from the host.** That is what the specification
   says of a sender (4.2.8, 4.5.2: computed beforehand, given by
   configuration). The frame CRC is the chip's.
4. **One CRC unit.** The frame CRC of one channel at a time. A node that
   sends the same frame on channels A and B at once needs two; see "What
   the chip would have needed".
5. **10 Mbit/s is one tick a clock.** The program takes four ticks a bit,
   so 10 Mbit/s needs the divider at 1 and a clock of exactly 40 MHz.

## What was built

`flexray.pio`, two programs; `driver.py`; `test_flexray.py` (42 tests,
27 s).

| Program | Role | Instructions | Machines | Judged by |
| --- | --- | --- | --- | --- |
| `flexray_tx` | sends frames and symbols: TxD, TxEN | 31 of 32 | 1 | sigrok, and the pads against the figures |
| `flexray_rx` | second role: listens on RxD | 23 | 1 | a sender written in the test from the specification (which sigrok reads), and the chip's own sender |

Units used: the CRC unit (both programs), the watchdog (receiver), the
store (both: a stream out for the sender, a stream in for the receiver).
Not used: line coder, edge-following divider, FIFO links, pages, looking
up, the four data lines.

### The sender

A bit is four ticks. The host gives bytes; the program adds everything
else of 3.2.1.1:

- TSS (LOW for gdTSSTransmitter = 3 to 15 bits, the host's number), FSS
  (one bit HIGH), a BSS (HIGH, LOW) before each byte, bytes most
  significant bit first;
- the 24-bit frame CRC from the CRC unit as three more bytes, each with
  its BSS (data bits are one-bit `out pins`, which step the unit; then
  `CRC_SEND` and 24 more);
- FES (LOW, HIGH); for a frame of the dynamic segment the DTS: LOW for the
  host's number of bits (1 to 255), then one bit HIGH;
- TxEN LOW from the first bit of the TSS to the end of the FES or DTS;
- idle for the host's number of bits, 11 (cChannelIdleDelimiter) to 266,
  before the next queued frame's TSS: exactly that many, which the test
  asserts;
- a symbol (3.2.1.2): LOW with TxEN LOW for 2 to 257 bits, the edges of
  TxEN with those of TxD. A TSS and cdCAS = 30 bits is the collision
  avoidance symbol and the media access test symbol, which the decoder
  names. The same path makes a wakeup pattern (LOW, idle, repeated); see
  "Not done".

**The start value of the frame CRC.** FlexRay starts the register from
0xFEDCBA (channel A) or 0xABCDEF (B). The chip's unit starts from all
zeros or all ones. The program therefore shifts 24 bits into the unit
before the frame, with `out null, 1`, which steps the unit and reaches no
pin; the driver computes the 24 bits that take a zero register to the
channel's vector (`crc_seed`: the vector times x^-24 modulo the
polynomial; 0x1624BB for A, 0x67D13F for B). This is not fitted to the
judge: `driver.frame_crc` is the algorithm of 4.5.1 written out, the
driver asserts that the seed leaves the vector under that algorithm, and
the decoder agrees with the result. The seed takes 36 ticks, which fit
in the 11 bits of idle between two frames.

**The store** carries the frame: one 16-bit word for the byte count,
three for the seed, one for the TSS, one for each byte, one for the DTS,
one for the idle time (a frame of 254 payload bytes is 266 words; the
store holds 1,024, so a queue is at most that long). A stream out of the
store feeds the machine's TX FIFO. A byte leaves every 40 clocks; a host
that looks at the FIFO before each byte needs 672 clocks a byte
(`docs/tutorial.md`), so through the host port alone this does not go.
(A host writing blind at a quarter of the clock moves a byte in 32
clocks and would have to pace itself to the chip's 40 exactly; the four
data lines would give it room. I tried neither.)
`test_over_spi_at_the_real_clock` has the host behind the SPI port: it
fills the store, starts the stream, and the frames leave without a
stretched bit.

### What the decoder printed

Content 0 of the seed (frame ID 1145, cycle 41, 32 payload bytes), rows
`fields` and `warnings`:

```
Transmission start sequence | FSS | Reserved bit: 0 | Payload preamble indicator: 0 |
Null frame indicator: data frame | Sync frame indicator: 0 | Startup frame indicator: 0 |
Frame ID: 1145 | Payload length: 16 | Header CRC: 0x7D6 (OK) | Cycle: 41 |
Data byte 0: 0xc5 | Data byte 1: 0x6c | ... | Data byte 31: 0xbd |
Frame CRC: 0xE96EC5 (OK) | Frame end sequence | Channel idle delimiter
```

For a dynamic frame `Dynamic trailing sequence` follows `Frame end
sequence`; for the symbol it prints `Collision avoidance symbol`. No
warnings in any accepted run.

Tests of the sender, all with the decoder and the pad comparison:

- three contents from the seed, three frames each, 10 Mbit/s, channel A,
  11 bits apart;
- channels A and B, 10 / 5 / 2.5 Mbit/s, TSS of 3, 4, 6, 9, 11 and 15
  bits, DTS of 1, 7 and 255 bits, idle of 11, 12, 40 and 266 bits;
- a null frame, and the longest frame (127 words of payload, 2,628 bits);
- through the SPI port;
- symbols between frames (the frame after a symbol has the right CRC).

Wrong on purpose, and what the decoder said (first line that differs):

| What is wrong | The decoder |
| --- | --- |
| The CRC register starts from zero (no seed) | `Frame CRC: 0xA5EF7D (bad)` |
| The CRC bytes without their BSS | `Frame CRC: 0xB11235 (bad)` |
| Bytes least significant bit first | `Reserved bit: 1`, and the rest wrong |
| No BSS before a byte | `Collision avoidance symbol` in place of the frame |
| The BSS LOW, HIGH | the same |
| No FSS | the same |
| A bit of five ticks | wrong fields from the sixth line on, 11 lines for 46 |
| Seven bits to a byte | `Frame ID: 454` for 453, and the rest wrong |
| A right frame read as the other channel | `Frame CRC: ... (bad)` |
| A wrong header CRC from the host | `Header CRC: ... (bad)` |
| No LOW bit in the FES | **accepted** (point 1 above); refused by the pad comparison |

### Fastest rate, for a 40 MHz clock

10 Mbit/s, sending and receiving. It is the highest rate FlexRay has, and
with these programs it is also the chip's limit: four ticks a bit, a tick
a clock.

A first version of the sender took two ticks a bit and ran at two clocks
a bit (20 Mbit/s at 40 MHz, or 10 Mbit/s from 20 MHz; the decoder read
it, told the samples were 20 MHz apart). Its seed then took 24 bits of
idle before every frame, so two queued frames could not be closer than
about 37 bits. I gave that up for the present one, whose frames can be 11
bits apart, the specification's minimum. The two-tick version is not in
the delivery and no test here shows it.

## The second role: receiving

Tried, and it works within the limits below. `flexray_rx` waits for a LOW
(the TSS) and the HIGH after it (the FSS), and then for every byte takes
the falling edge inside the BSS as the point bits are counted from (3.2.3
gives that edge the same job), strobes each of the eight bits between
its middle and three quarters, and looks at the bit after the byte: HIGH
is the next BSS, LOW is the FES. Every bit goes through the CRC unit,
seeded as in the sender, so at the FES `CRC_OK` says whether the frame
CRC was right. Each byte goes to the RX FIFO and by a stream into the
store; after a frame come the word 0xFFFF and a word of the pins with
`CRC_OK` in it. The host reads the store, splits it at the marks, and
checks the header CRC (and, to compare, the frame CRC). The watchdog (16
ticks: four bits with no falling edge) ends a frame that stops in the
middle, and sends the machine back to idle after a LOW that was no frame
(a symbol, a long DTS).

Shown (`test_rx_*`): three contents from the seed from a sender written
in the test, back to back with a TSS of 3 bits and 11 bits of idle;
channels A and B; 10 / 5 / 2.5 Mbit/s; DTS of 1, 9 and 60 bits; the
chip's own sender heard by a second chip, with the longest frame; a
sender whose bit is 2 % short or 3.75 % long (measured range: 2.5 % short
to 5.5 % long, at all three rates and four phases of the clock; I did
not read the specification's own figure for the clocks' tolerance); one
bit turned over gives `CRC_OK` = 0 for that frame and 1 for its
neighbours; a frame of the other channel is marked bad; a symbol gives
nothing; a cut frame ends and is marked bad. Wrong on purpose: without
the seed the chip's verdict is "bad" for a good frame; with the strobe
in the first quarter of the bit a sender 2.5 % slow is not heard.

sigrok is not the judge of this role (it reads lines, it does not send).

What the receiver does not do of 3.2:

- **No majority voting** (3.2.2: a vote over five samples, eight samples
  to a bit). At 10 Mbit/s the chip has four clocks to a bit and a machine
  takes one sample of each bit, so a glitch at the strobe is a wrong bit,
  caught only by the CRC. At 5 and 2.5 Mbit/s there are 8 and 16 clocks
  to a bit, but a program still has no way to vote.
- **It does not count eleven HIGH bits** before listening again (3.2.4).
  It is ready about 12.75 bits after the end of a FES (the seed takes
  that long). Measured: a frame that follows at 11 bits is heard if its
  TSS is 2 bits or more; a TSS cut to 1 bit (which the specification's
  receiver accepts) is heard after 12 bits of idle or more.
- The levels of the FSS and of the BSS's first bit are not checked beyond
  "HIGH before the falling edge"; a TSS longer than allowed is not
  flagged; the header CRC, the payload length against the bytes that
  came, and the other acceptance checks are the host's.
- **While it listens it holds the CRC unit**, so a sender on the same
  chip cannot make a frame CRC. The driver's `stop()` gives it back; a
  node would switch per slot. Not shown.
- The stream into the store stops at its end address; the host restarts
  it, and what arrives in between waits in a FIFO of four words.
- RxD must be one of the input pads 9 to 15, so that `CRC_OK` falls into
  the 16 bits the store keeps of a word.

## Not done

- **The wakeup pattern is not judged.** The sender makes "LOW for n bits
  with TxEN, idle for m bits, k times" exactly (`send_wakeup`, tested
  against the pads with 15 and 45 bits, numbers of mine). I did not read
  the ranges of gdWakeupSymbolTxLow and gdWakeupSymbolTxIdle, the summary
  I got could not say what follows the last symbol, and the decoder knows
  no wakeup symbol (it calls a LOW of 15 bits a collision avoidance
  symbol). So: built, not claimed.
- **TxD while TxEN is HIGH** is HIGH here. The part I read does not say
  what it should be.
- **A DTS longer than 255 bits**, or idle longer than 266 bits inside a
  queue: the counts are bytes. Longer idle is the host not having queued
  the next frame.
- Sender and receiver on one chip at once; two channels at once (below).
- Receiving on the same pad as sending (a bidirectional pad and a real
  bus driver): not tried.

## What the chip would have needed

- **A start value for the CRC unit that can be written**, like its
  polynomial. FlexRay's is neither zeros nor ones. The seed is a way
  round it and it works, but it costs 3 words of the store with every
  frame, 6 instructions in each program, and in the receiver 12 bits of
  time after every frame, which is why it cannot accept a 1-bit TSS at
  the shortest spacing.
- **A second CRC unit**, or one for each machine. A FlexRay node has two
  channels with different start values and may send the same frame on
  both at once, and hear one while sending on the other. With one unit
  the second channel's frame CRC has to come from the host as three more
  data bytes (a variant of the sender without `CRC_SEND`; simple, not
  written), and then it is not the chip's.
- **For a receiver by the book: eight samples a bit and a vote over
  five.** At 10 Mbit/s that is a sample clock of 80 MHz, twice the chip's
  clock. No program can supply it: an instruction takes one clock and
  reads the pad once.
- Nothing more was missing for the sender: 31 of 32 instructions, one
  machine, the CRC unit and the store.

## How to run

```
export SIGROKDECODE_DIR=/tmp/sigrok_src/lsd/decoders LD_LIBRARY_PATH=/tmp/sigrok_judge
cd sw && python3 -m pytest -q ../verif/heldout/runs2/flexray/test_flexray.py     # 42 passed
```

`src/`, `model.py`, `store.py`, `isa.py` and `asm.py` are untouched
(`sw/tests/test_heldout_2.py` passes); only this directory was added.

Last command: Fri Dec 11 22:35:54 UTC 2026.
