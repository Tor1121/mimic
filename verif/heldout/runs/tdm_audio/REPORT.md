# Held-out run: `tdm_audio` (TDM audio, Cirrus Logic AN301 Rev. 1)

Started 2026-12-10 15:00:42 UTC (first command). Report written 15:20:17 UTC.

## Verdict: Speaks it

By the definition in `docs/held-out.md`: sigrok's decoder `tdm_audio` (the
judge's build, unmodified, run only, its source not read) reads the pads of
the reference model and reports what the test sent, for three contents
drawn from a seed, and programs made wrong on purpose are not accepted.

What that claim covers, exactly: the chip as the maker of the clocks and
the sender, in the Cirrus format of AN301 (first channel block one SCLK
period after the rising edge of FSYNC), with SCLK at 20 MHz from a 40 MHz
chip clock. Three things a reader should hold against the word "speaks",
all shown below and none hidden:

1. **A continuous stream at AN301's own example rate cannot be fed by the
   host.** The pads do 20 MHz, but the SPI host port carries 5 Mbit/s at
   most (SPI at clk/8), and 8 channels x 32 bits x 48 kHz is 12.288 Mbit/s.
   Unbroken through SPI I showed 4.096 MHz (8 x 32 bits at 16 kHz) and
   3.07 MHz (2 x 32 bits at 48 kHz). Somebody who counts the 48 kHz
   eight-channel stream as the protocol would call this "speaks part of
   it: a lower speed".
2. **The generic format of Figure 2** (first block *with* the rising edge
   of FSYNC) is produced by the same program from its other entry point,
   but the decoder has no setting for it and reads it one bit off. It is
   checked only by a reader I wrote myself in the test, so it is not
   judged and not part of the claim.
3. **The clock edge is my reading, not the specification's.** AN301 (as
   my fetch tool gave me its text; the figures did not come through) does
   not say on which SCLK edge the wires change. The programs change SDATA
   and FSYNC when SCLK falls, to be taken when it rises. sigrok cannot
   judge this: in a capture with one sample a chip clock the wires change
   in the very sample SCLK falls, and with `edge=falling` the decoder
   still read every frame after the first. That SDATA and FSYNC change
   only while SCLK is low and stand from fall to fall is asserted by the
   test itself (`check_shape`).

## What was built

`tdm_audio.pio`, four programs, one machine each (the other three machines
stay free; none of Mimic's additions is used except `SYSCFG.LOOPBACK` in
one test):

| Program | Role | Instructions | Judged by |
| --- | --- | --- | --- |
| `tdm_tx` | chip makes SCLK and FSYNC and sends; FSYNC one SCLK period wide | 7 | sigrok |
| `tdm_tx_wide` | the same, FSYNC high for any H periods (one channel block; half the frame, Figure 5) | 13 | sigrok |
| `tdm_rx` | second role: somebody else sends, the chip listens | 20 | a sender written in the test from AN301 (which sigrok accepts), and the chip's own sender |
| `tdm_tx_slave` | third role: somebody else makes the clocks, the chip sends its blocks (Figure 4, a converter as clock slave) | 11 | sigrok |

How the sender works: a bit is two ticks (`out pins, 1` with SCLK low, a
jump with SCLK high), SCLK and FSYNC are side-set. One bit of every frame
is outside the loop, where X is reloaded from Y and FSYNC is high. Entered
at `aligned` that bit is the first of the frame (Figure 2); entered at
`delayed` the loop comes first, so the bit is the last of the frame and
FSYNC leads the first block by one period (Figures 4 and 5: "the last bit
of the Channel N block is within the FSYNC pulse of the next frame"). The
frame length is not in the program: the host queues it once (frame - 2)
before the blocks, so channels (1 to 8 and more) and block width (16, 24,
32, by the autopull threshold) are settings. Samples go left-justified in
their block, most significant bit first, pad bits zero.

`driver.py`: `TdmTx`, `TdmRx`, `TdmTxSlave` (load, pins, shift direction
and thresholds, frame length, samples to blocks and back, bursts over SPI).

## What the test shows (`test_tdm_audio.py`, 85 tests, all pass)

Run: `cd sw && python3 -m pytest -q ../verif/heldout/runs/tdm_audio/test_tdm_audio.py`
(with the organiser's two environment variables for the judge).

- **Three contents from the seed 20261210**, 8 channels, 32-bit blocks,
  24-bit signed samples, 4 frames each, Cirrus format, divider 1: the
  decoder's 32 lines per content equal what was sent. Also: full-scale and
  one-bit corner samples.
- **Other frames, three contents each**: 4, 6, 2, 1 channels; 16-, 24- and
  32-bit blocks; FSYNC one period, one block and half a frame wide;
  dividers 1, 2, 3.
- **Shape of the wires, without the decoder**: SCLK even and half high;
  SDATA and FSYNC change only while SCLK is low; FSYNC rises every
  channels x block periods and is high as long as set.
- **Wrong on purpose** (the text of `tdm_tx` changed in one place; each is
  rejected, and the unchanged text passes in the same harness):

  | Change | What the decoder printed |
  | --- | --- |
  | no frame pulse | nothing |
  | the bit with FSYNC not shifted | frame 1 right, every later block one bit off |
  | FSYNC stays high | "Channel 9", "Channel 10", ... (one frame without end) |
  | data wire never written | 00000000 everywhere |
  | a frame one bit long | frame 1 right, later blocks one bit off, 31 lines |
  | (setting) least significant bit first | other values |
  | (entry `aligned`) | every block one bit off: see point 2 above |

- **Host away**: with nothing queued the machine waits with SCLK low; the
  decoder still reads every block (stretched, nothing lost, nothing
  invented). A converter that takes its sampling clock from SCLK would
  not like the pause; the program could send zeros instead, I did not
  write that variant.
- **Through the SPI port** (`Sim(spi=True)`, clk/8): unbroken streams at
  4.096 MHz (8 x 32 at exactly 16,000 frames/s, divider 4 + 226/256) and
  at 3.07 MHz (2 x 32 at 47,990 frames/s); and single frames in one piece
  at 20 MHz, queued while the machine is stopped, SCLK standing between
  frames.
- **Receiver**: hears a sender on another clock (SCLK periods of 6, 6.51,
  7.3, 13.02, 40 chip clocks; FSYNC up to 5 clocks early or late; both
  formats; other frame shapes), hears the chip's own sender through the
  internal loopback at f_clk/5 and f_clk/6 while sigrok reads the same
  wires, and is read through SPI at 2.048 MHz with no block lost.
- **Sender on a stranger's clocks**: three contents, sigrok reads the
  stranger's SCLK and FSYNC with the chip's SDATA.

## Fastest rates shown, 40 MHz chip clock

| Role | SCLK | Limit |
| --- | --- | --- |
| Sender, chip's clocks, on the pads | **20 MHz** (2 clocks a bit; 8 x 32 bits = 78,125 frames/s) | the instruction set: a bit needs a clock edge each way |
| the same, unbroken, fed through SPI | 4.096 MHz (by my count 4.2 MHz is this driver's ceiling, 5 Mbit/s the port's) | the host port |
| Near AN301's 12.288 MHz | 12.278 MHz (divider 1 + 161/256), half periods of 25 and 50 ns | 40 MHz is no multiple of an audio clock |
| Receiver | 8 MHz from the chip's own sender, 6.67 MHz from a stranger | 5 ticks at the bit where FSYNC is checked |
| Receiver, read through SPI | 2.048 MHz | host port, RX FIFO of four |
| Sender on a stranger's clocks | 4 MHz (5 MHz still passed when I probed, not in the test) | the bit appears about 4 clocks after SCLK falls |

## What the decoder printed

`sigrok-cli -I binary:numchannels=3:samplerate=40000000 -i pads.bin -P tdm_audio:clock=0:frame=1:data=2:bps=32:channels=8:edge=rising`

Content 0, frame 0 sent (24-bit samples): a7720b 627069 f165fa 704784 296dfe 97f654 065c85 1f67de

```
tdm_audio-1: Channel 1: a7720b00
tdm_audio-1: Channel 2: 62706900
tdm_audio-1: Channel 3: f165fa00
tdm_audio-1: Channel 4: 70478400
tdm_audio-1: Channel 5: 296dfe00
tdm_audio-1: Channel 6: 97f65400
tdm_audio-1: Channel 7: 065c8500
tdm_audio-1: Channel 8: 1f67de00
tdm_audio-1: Channel 1: 5fd4d000
... (32 lines, 4 frames)
```

Content 1 begins `Channel 1: b1c7e400`, `Channel 2: 69204800` (sent b1c7e4,
692048); content 2 `Channel 1: 6ae5d700`, `Channel 2: 90c1b600` (sent
6ae5d7, 90c1b6). The decoder prints whole blocks; the eight zero bits are
the pad. Entered at `aligned`, the same content reads `4ee41600`,
`c4e0d201`, ...: one bit late.

Things I learned about the judge only by running it: it has options for
bits per block, channels and the clock edge, none for the placement of the
first block (it reads the one-period-delayed one); it numbers channels
from each rising edge of FSYNC and does not wrap at `channels`.

## The second role

Tried, both ways round. The receiver (`tdm_rx`) and the sender on foreign
clocks (`tdm_tx_slave`) are above. A receiver puts nothing on the wires
for sigrok to read, so its judge is what it hands the host, compared with
what was sent by (a) a sender written in the test from AN301, whose wires
sigrok accepts in the same test, and (b) the chip's own sender, which
sigrok judges. That is weaker than the sender's evidence: the stranger is
my reading of the note too.

## What I could not do, and what the chip would have needed

- **12.288 Mbit/s kept fed from the host** (or 20). Needs a host port of
  more than 12.3 Mbit/s of payload: SPI at clk/3 instead of clk/8, or a
  wider port. No program supplies that; deeper FIFOs would not either,
  for a stream without end. Inside the chip a receiver could feed a
  sender through `TXLINK` with no host (a format converter); not tried.
- **An exact audio clock.** From 40 MHz, 12.288 MHz comes out as
  12.278 MHz with one chip clock of jitter. The chip would need to be
  clocked at a multiple of the audio rate (24.576 MHz gives 12.288 MHz at
  divider 1, but then SPI is 3.07 Mbit/s), or a clock input for the
  dividers. AN301 gives no tolerance, so I claim nothing about real
  converters, which usually also want a master clock the note leaves out.
- **Receiving at 12.288 MHz**: 3.26 chip clocks a bit; the receive loop
  needs 4 ticks a bit and 5 where it checks FSYNC. A loop of three
  (`wait 0`, `wait 1`, `in`) with no check would take the bit up to two
  clocks after the edge, later than the 1.63 clocks the bit lasts. Needs
  a faster chip clock (about 60 MHz), or a sampling unit as the chip has
  for Manchester.
- **Not written, though I see no obstacle**: zeros instead of a clock
  pause on underrun; FSYNC high for exactly H = 1 with other widths in
  one program (two programs instead); a receiver with an eight-word RX
  FIFO (the frame length would have to come by `SMx_INSTR` instead of the
  TX FIFO); narrow host words (`HOSTW`) for 16-bit blocks; resetting the
  receiver's block count at a frame pulse after a clock glitch (the bit
  position is put right at the next pulse, the autopush count is not).
- **Receiver, delayed format, a stream that stops**: the last block stays
  in the ISR, because the program waits for the FSYNC pulse on that
  block's last bit. A running stream has it.
- **Not on hardware, not on the RTL**: everything here is the reference
  model, one sample a clock; nothing analogue (setup and hold against a
  real converter) is shown.

## Kept rules

Nothing in `src/`, `sw/mimic/model.py`, `isa.py`, `asm.py` was touched
(`sw/tests/test_heldout.py` passes). The decoder was run, never read. The
only description of the protocol used was AN301 at the given address, read
through the fetch tool, which gave a summary with quotations and not the
figures; where I needed a figure (the clock edge) I say so above. No
memory, past conversations or project documents were used.

Finished 15:20:29 UTC (about 20 minutes of the 90, by this computer's clock).
