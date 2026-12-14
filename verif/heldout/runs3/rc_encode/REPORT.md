# rc_encode — PT2262 RF encoder

**Speaks it.** The pinned decoder recovered all twelve symbols and sync in
each of twelve consecutive code words from the model's DOUT pad. Changing
one PIO instruction made every symbol decode as a 1. The test
then rejected all three decoded contents.

## What goes on the wire

I used the [PT2262 data sheet, V3.8, September 2008](https://www.mikrocontroller.net/attachment/599366/HX2262.pdf),
pages 3–6 and 8. In the RF figures, α is one oscillator period. Each
address or data symbol consists of two cycles of 16α. Each cycle starts
high and ends low. The high widths in transmission order are as follows.

| Pin state | First high | Second high | FIFO pair, low bit sent first |
| --- | ---: | ---: | --- |
| 0 | 4α | 4α | 00 |
| 1 | 12α | 12α | 11 |
| f (floating) | 4α | 12α | 10 |

A word starts with A0 and carries 12 symbols. Up to six trailing symbols
can be binary data, highest numbered D pin first and D0 last. Sync adds
4α high and 124α low. A frame consists of four continuous words.
DOUT rests low.

## Program and rate

One state machine (SM0 in the test), **14 of 32 instructions**, one
output (pad 12, `uo[4]`) and optionally an active-low /TE input (pad 2).
The Pico SDK's `pioasm` and `mimic.asm` produced the same 14 words.

One FIFO entry holds a frame's 12 pairs in its low 24 bits. The ISR
retains the entry, Y counts the four words and X times sync. A tick
takes 4α. Side-set drives high for the first tick of a cycle, OUT holds
the selected bit for two ticks, and the branch drives low for the last
tick. The OSR reaches its threshold after 24 cycles. During sync the
machine drives high for one tick, then low for 25 loop ticks, one branch
tick and five ticks to reload and restart. Both wrap paths and the
within-frame replay take those same five ticks when ready.

- `send(address, data)` queues a frame. Input 31 reads zero, so the wait
  always succeeds. The next FIFO entry may start immediately after sync.
- `arm(te, address, data)` sets a fixed code while idle. The alternate
  wrap target reloads it from the ISR. The machine waits for /TE low
  just before the first pulse of each frame. Holding /TE low repeats
  frames without host traffic. Releasing it lets the current frame finish.
  The input passes through the pad synchronizer and is sampled on machine
  ticks, so a pulse entirely between samples can be missed.

The host uses ordinary single-line SPI. No store, lookups, addressed
writes, `PIN_MATCH` or four-line transfers are needed.

The fastest rate tested used **40 MHz / 3,200** for a tick of 80 µs,
equivalent to a 50 kHz oscillator chosen from the range illustrated on
page 6. That gives **1,562.5 address/data symbols/s** during the payload,
10.24 ms per word including sync and 40.96 ms per frame (24.414 frames/s).
The data sheet plots typical frequencies and gives no hard RF maximum.

## Evidence

`random.Random(2262)` supplied the following contents. The last column
groups sigrok's `rc_encode=bits` annotations by word, with each row
appearing four times in order.

| Address | Data | Decoder output per word |
| --- | --- | --- |
| `011f1f101f11` | none | `0 1 1 f 1 f 1 0 1 f 1 1 Sync` |
| `f001011f` | `1110` | `f 0 0 1 0 1 1 f 1 1 1 0 Sync` |
| `10100f` | `100011` | `1 0 1 0 0 f 1 0 0 0 1 1 Sync` |

The test sends three entries through `Sim(spi=True)` and gives the entire
pad recording to sigrok at one sample per chip clock. It compares all
156 annotations. A separate check counts every high and low against the
figures, allowing the last sync low to run into idle. The model runs at
40 MHz and again at 100 kHz with divider 8 for the same wire timing.

At 100 kHz the negative control replaces `out pins, 1` with
`out null, 1`. The machine consumes each bit but leaves the pad high
through both middle ticks. Sigrok prints `1 1 1 1 1 1 1 1 1 1 1 1 Sync`
twelve times. This is a decoded wrong payload, so a failure to run the
decoder could never pass the negative control. A separate pad test at
100 kHz checks idle, two frames on a held /TE and a new frame on a short
press.

This is a one-way encoder protocol with no reply. I did not implement a
PT2272 receiver, the separate PT2262-IR carrier variant or an RF front
end. The host supplies the pin states digitally. A radio would need an
external modulator and transmitter. The RF DOUT waveform needed no chip
change. I tested the reference model only.

## Reproduce

From the repository root with pytest and sigrok-cli (tested with 0.7.2)
on PATH, point the runtime at the unmodified decoder checkout.

```sh
judge=$(mktemp -d)
git -C "$judge" init -q
git -C "$judge" fetch --depth=1 https://github.com/sigrokproject/libsigrokdecode.git 71f451443029322d57376214c330b518efd84f88
git -C "$judge" checkout --detach FETCH_HEAD
export SIGROKDECODE_DIR="$judge/decoders"
python3 -m pytest -q verif/heldout/runs3/rc_encode/test_rc_encode.py
```

The full-rate case records about five million clocks. For a quick check
at the same wire timing, add `-k 'not 40000000'`.

Elapsed time was about seven minutes from checkout through testing and
reporting, plus about two minutes for the cloud environment to start.
