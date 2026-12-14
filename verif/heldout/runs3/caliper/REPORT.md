# Caliper

**Not done** under the registered rule. Mimic transmits the two positions in
[Chinese Scales](https://shumatech.com/support/chinese_scales.htm), but the
pinned `caliper` decoder reports other distances on all three trials. I
cannot claim even one correctly decoded word across the trials. I found no
chip resource limit.

## What the judge saw

I used `sigrok-cli` 0.7.2 with the unmodified decoders from libsigrokdecode
`71f451443029322d57376214c330b518efd84f88`. I ran the decoder without
reading its source. Each capture starts from reset in `Sim(spi=True)` at
40 MHz. The two channels are the pad levels on CLK (0) and DATA (1), one
sample per clock. The test passes each complete capture directly to
`caliper:clk=0:data=1`. The seed is `0xCA11`. Each pair is absolute first.

| Sent counts | Expected inches (rounded) | Raw falling-edge words (hex) | Caliper annotations |
| --- | --- | --- | --- |
| −86354, −82426 | −4.216504, −4.024707 | FEAEAE, FEBE06 | `-11.95in`, `-15.8785in` |
| −44928, 77255 | −2.193750, 3.772217 | FF5080, 012DC7 | `-20.608in`, `234.39mm` |
| 12226, 20883 | 0.596973, 1.019678 | 002FC2, 005193 | `244.52mm`, `417.66mm` |

A control isolates the disagreement. Send +1 and −1 inch (005000 and
FFB000). The decoder prints `409.6mm` and `-12.288in`. Requesting inches
gives `16.126in` and `-12.288in`. Change only the first word to 00D000
(+2.6 inches) and the default annotations are **identical**. The two pad
captures differ, so a unit conversion of those annotations cannot recover
both positions. The page specifies 20,480 counts per inch for *both*
signed words. I kept that encoding and the measured clock phase.

The test checks the edges, pulse lengths, setup, hold and data itself.
As a cross-check, sigrok's generic SPI decoder sampling on falling edges
reads all six raw words above. Only the named caliper decoder counts for
the verdict.

The negative control reassembles the transmitter with each OUT consuming
two bits on the one-bit pad. It sends 12 clocks per word. The judge gives
only `11.81in` on trial one, which fails the same pair comparison. The
edge count also fails. This shows rejection of the mutant, but the correct
program has no positive judge result to distinguish it from.

## Implementation and limits

* The scale uses one machine, **32/32 instructions**. OUT shifts right,
  with its empty threshold set to 24 and automatic pulls off. X and Y
  hold the latest signed counts. The host loads a delay count and an
  initial pair. At each period boundary STATUS checks for two queued
  words. Either both are taken or the previous pair repeats at the same
  cadence, even with the host silent. The host supplies the positions,
  including any change of zero.
* Figures 4–7 show two LSB-first words. Between bits DATA changes one tick
  after CLK rises. The sampling edge is the fall. The initial, middle and
  final high intervals last 40, 80 and 40 ticks (about 55.56, 111.11 and
  55.56 µs). The fall back to low idle after the final pause carries no
  bit. Within a word the clock takes eight ticks, four high and four low.
* At 40 MHz the divider is 55 + 142/256, giving **90.0014 kHz** nominal
  on the pads (444 or 445 chip clocks per bit). The frame occupies
  536 ticks, with 24 more ticks of overhead and a 16-tick idle loop.
  Totals of 14,400 and 216,000 ticks give 19.9997 ms (fast, about
  **50 readings/s**) and 299.9953 ms (normal). Both rates are autonomous.
* There is no request or reply on this link. I also tried a passive
  readout, **27/32 instructions** on one machine. Its 128 µs watchdog
  finds idle and discards interrupted frames. It samples DATA after each
  fall, taking a third vote if the first two differ. In a separate Sim
  it recovered every pair after truncation, idle and replay with a
  0.8 µs glitch on each bit. It drops a whole reading if the joined RX
  FIFO lacks two slots. It assumes a clean clock and the documented pauses.
* Neither program uses the store, lookup, addressed writes, PIN_MATCH
  or four-line host transfers. Both assemble identically with Mimic and
  pioasm. I tested digital signalling only. Physical connection would
  need level translation for the scale's 1.5–1.7 V signals. Button
  sensing and the display's hold modes are outside this data-output
  implementation. No change to Mimic would resolve the observed mismatch
  between the specified positions and the judge's annotations.

## Replay

From the repository root, with pytest, sigrok-cli and the pinned decoder
tree available, run

```sh
export SIGROKDECODE_DIR=/path/to/libsigrokdecode/decoders
python3 -m pytest -q -s -rx verif/heldout/runs3/caliper/test_caliper.py
```

The three measurement comparisons are strict expected failures limited to
a distance mismatch, with 0.0005 inch tolerance. Use `--runxfail` to see
them as failures. The timing test runs fast mode at 40 MHz and normally
uses a 720 kHz chip clock for the long interval to save simulation time.
Set `CALIPER_40MHZ=1` to run that interval at 40 MHz too.

The run gave 10 passed and 3 xfailed. With `--runxfail` all three
comparisons failed on the distances shown above. A separate long run at
40 MHz measured 11,999,812 clocks between first rises in normal mode.
My initial manual count omitted 143 setup clocks when indexing the
second trace block. I verified that offset from Sim's setup trace.
The included test concatenates the traces before counting.

Elapsed time was about 11 minutes including cloud startup.
