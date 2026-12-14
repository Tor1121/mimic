# DSI · held-out round 3

**Claim — Speaks it.** The pinned sigrok decoder read the three dim commands
from pad 4 at the specified rate. After a one-instruction fault, the
pad still toggled and sigrok decoded no commands. The ballast receiver agreed on both runs.

The source for the wire format was the supplied [Tridonic DSI specification,
version 2.0, 20 July 2001](https://www.mikrocontroller.net/attachment/19515/DSI_Spezifikation_V20_d_.pdf),
especially the two transition drawings on page 5. I ran the decoder without
reading its source.

## What fits

| Program | Instructions | Machines | Job |
| --- | ---: | ---: | --- |
| `dsi_tx` | 8 | 1 | Controller, from a byte to the forward line |
| `dsi_rx` | 21 | 1 | Ballast, from the forward line to a byte |
| `dsi_feedback` | 10 | 1 | Optional ballast status, from a request input to a sink control |

The controller needs only the first machine. The main test runs TX and RX
together. The feedback test runs separately. All three programs matched the
Pico SDK's `pioasm` word for word. No store, page swap, lookup, addressed
write, `PIN_MATCH` or four-line host transfer was needed. Each forward
machine joins its FIFOs for eight entries and uses one byte per FIFO word
over ordinary SPI. The host supplies the dim code unchanged. Narrow writes
replicate the byte, so D7 is already at the top of the left-shifting OSR.

## Forward timing at 40 MHz

Sections 3.1 and 4.1–4.2 give **1,200 transmission bits/s** (cells),
**600 information bits/s** during data. This is the fastest command rate
tested. One cell takes four TX ticks at divider 8333 + 85/256, about
833.333 µs. On a low idle line, the high start cell takes three ticks of
`set` and the first `out`. For each bit, MSB first, two `mov` instructions
drive its value then its inverse. Thus a 1 falls and a 0 rises. The jump
tests the eight-bit pull threshold. A final `nop` takes the place of the
next iteration's `out` so the last half has its full width.

The two instructions at the top keep the line low for at least 41 ticks.
Sixteen are four stop cells, completing a 21-cell, 17.5 ms frame. The
remaining 25 give 5.208 ms of settling, above the 5 ms minimum even with
a full queue. Starts are then 109 ticks apart, about 22.708 ms or 44.04
commands/s. An empty queue only extends idle. The host can repeat a level
for the refresh recommended in §5.4.1.

## Evidence

`random.Random(1200).sample(range(256), 3)` gave 157, 163, 50.
`Sim(spi=True)` recorded the whole pad trace at 40 MHz, one sample per
clock. With `-P dsi:dsi=0:polarity=active-high -A dsi=raw-vals` the
repository's sigrok helper returned

```text
['Startbit: 0', 'Data: 9D', 'Startbit: 0', 'Data: A3', 'Startbit: 0', 'Data: 32']
```

The comparison uses all raw data bytes in order. Despite the decoder's
`Startbit: 0` label, §4.2 specifically calls for one **high**, uncoded
start cell. The test checks the full edge list against that construction,
including the low stops and inter-frame gaps, within two chip clocks.
There is no inversion or editing of the capture. A separate sweep decoded
all 256 values at the same wire rate using a 48 kHz model clock.

For the negative control the test reassembles `out x, 2` in place of
`out x, 1`. The loop exhausts eight bits in four iterations. The decoder
returned `[]` and RX delivered no byte.

## Ballast and limits

RX samples the start, then takes the first half of each bit at tick 23
from the preceding midpoint (initially the start edge), with 16 ticks
per cell. Waiting for the opposite level restores timing on each bit.
A watchdog aborts the frame if the change never comes. RX checks for low through the stop
region before pushing. At a 96 kHz model clock an independent source sent
six values at nominal and ±10% cell durations. RX rejected a short start,
both equal-half pairs and a high in each stop position, then recovered.
RX can miss glitches between samples and does not independently enforce
the settling time. Drain its FIFO at least once every eight frames.
A full FIFO drops the next byte on `push noblock`.

The return channel (§§3.2 and 5.3) signals lamp status electrically.
I tested the ballast sink control on pad 5, including withdrawal of the
request on pad 4. The 600 µs and 850 µs periods and steady indication ran
at 40 MHz. The 500 ms period ran at a 4,096 Hz model clock. Pulses use
equal halves as drawn. The request means lamp OK for PCA Excel on DC and
fault for the other modes. The decoder judges only the forward commands.

These tests cover digital pads. They do not exercise real lamps, dimming
ramps or analogue fault detection. A physical installation needs an
isolated bus interface for the 10–15 V high, low below 6.5 V and controlled
edges. Feedback also needs a 5 V sensing interval, external gating of the
sink to that interval, current limiting and current or voltage sensing.
No change to Mimic was needed for the digital timing.

## Reproduce

From the repository root with Python, pytest and `sigrok-cli` installed,
using a fresh temporary checkout for the decoder package, run

```sh
judge=$(mktemp -d)
git clone --quiet --no-checkout https://github.com/sigrokproject/libsigrokdecode.git "$judge"
git -C "$judge" checkout --quiet --detach 71f451443029322d57376214c330b518efd84f88
export SIGROKDECODE_DIR="$judge/decoders"
python3 -m pytest -q -s verif/heldout/runs3/dsi/test_dsi.py
```

Elapsed time was about 8 minutes from checkout through verification and
reporting, plus about 2½ minutes waiting for the environment to start.
