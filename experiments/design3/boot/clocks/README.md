# Two oscillators, one report at a time

The [same two packages](../pins) can start at reset and send both
reports when the peripheral clock slowly walks past the host clock.
Both chips run the frozen E1 source. The host runs at 48 MHz.
The offset below applies to **period**, so +93 ppm makes the
peripheral slower. The two SPI controllers follow their own chips.

| Capture | Peripheral period | First falling edge¹ | Host clocks | Peripheral clocks | SPI operations | USB packets | Ethernet sends |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Together](evidence/same/timing.json) | 0 ppm | 0 | 2,181,176 | 2,181,176 | 4,426 | 86 | 2 |
| [Slower](evidence/slower/timing.json) | +93 ppm | 514,937 | 2,181,199 | 2,180,996 | 4,429 | 86 | 2 |
| [Faster](evidence/faster/timing.json) | −77 ppm | 1,449,331 | 2,181,157 | 2,181,325 | 4,430 | 85 | 2 |

¹ Measured from the first host falling edge in millionths of a
host half-cycle. One tick is 1/(96 × 10¹²) seconds. Reset has
already been asserted for twelve rising edges on each chip.

The first two trials hide the ACK for the first fresh USB report
at the peripheral. The host still drives that ACK. The device sends
DATA0 again on the next poll, the host acknowledges the retry, and
Ethernet carries `ecfe96a539a46629` and `ec2375e6a0662f49` once each.
In the third trial the ACK arrives. The next poll gets a NAK. Both
`00017f80ff4bd25a` and `ffffffffffffffff` reach Ethernet once.
That trial changes the data too. The table describes three working
points and cannot isolate the effect of frequency alone.

| Capture | Least time left before a control IN² | Program change² | Time left before network input² | USB turnaround³ | Both drivers on³ | Both visible³ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Together | 2,385 | 31,683 | 5,351 | 13–21 | 63 | 58 |
| Slower | 1,667 | 31,685 | 4,296 | 12.062–20.918 | 62 | 57 |
| Faster | 1,478 | 31,682 | 4,116 | 12.155–20.859 | 62 | 57 |

² Peripheral clocks. The controller publishes 37 words across
nine replies and finishes the last SPI command before the IN.
After configuration it changes the peripheral program. Both
controllers then stay quiet for all three incoming frames.
The first has a bad UDP checksum. Ethernet reception and USB
polling overlap. USB carries each good report on a later poll.

³ Host clocks. Turnaround runs from the final J of end-of-packet
to the first K of the reply. Each new USB report reaches the host
before Ethernet transmission begins. The figures for simultaneous
drive count the Ethernet preamble during the host's USB ACK.
Visibility excludes one initial zero on the network pair and
the last four idle clocks before USB release.

## Read the captures without a simulator

From this directory with Python 3.11 or later,

```sh
python3 -BS review.py evidence/same
python3 -BS review.py evidence/slower
python3 -BS review.py evidence/faster
python3 -B -m pytest -q check_grid.py
```

Each of `host.gz` and `device.gz` expands to six bytes per local
clock. In order these are UI, UO, UIO data and UIO enable immediately
before the rising edge, then UIO input at the preceding falling edge
and at the rising edge itself. [The reader](timing.py) reconstructs
USB drive intervals from each sender's own clock and checks the
levels at every sample on both chips. Edges tied with a change take
the old value. It decodes the controller traffic from the pins,
reconstructs the replies, checks both network directions and
compares the results with the saved receipts. With coincident
clocks, the original data and the same ACK loss it also
[compares every sample](pair_check.py) to the first
[synchronous capture](../pins/evidence/lost).

[The delay calculation](margin.py) asks how much later a peer's
transitions must arrive to change even **one sampled bit** of an
otherwise fixed recording. For each transition it finds the next
strictly later sample. It checks all transitions at the smallest
such delay and one tick below it.

| Capture | At host rising edges, ticks | At peripheral rising edges, ticks | At either host edge, ticks | At either peripheral edge, ticks |
| --- | ---: | ---: | ---: | ---: |
| [Together](evidence/same/margin.json) | 2,000,000 | 2,000,000 | 1,000,000 | 1,000,000 |
| [Slower](evidence/slower/margin.json) | 4,940 | 25,430 | 4,940 | 379 |
| [Faster](evidence/faster/margin.json) | 24,286 | 16,976 | 764 | 153 |

A changed sample can still decode to the same packet. These numbers
give no bound on packet failures or silicon setup and hold. These
runs model digital levels, zero propagation time and ideal sampling.
They leave metastability, line voltages, clock jitter on the USB
pair, other device descriptors and electrical compliance open.

## Repeat from reset

Use the [build instructions](../pins#try-it) through the first
`export PYTHONPATH`. Keep the same shell and add the pins directory.

```sh
export PYTHONPATH="$pins:$PYTHONPATH"
cd "$lab/boot/clocks"
bash build.sh "$work/build" "$work/twowire"
sim="$work/twowire/Vpackage"
python3 -B run.py "$sim" "$work/same" --offset 0 --phase 0 \
    --reports ecfe96a539a46629 ec2375e6a0662f49
python3 -B run.py "$sim" "$work/slower" --offset 93 --phase 514937 \
    --reports ecfe96a539a46629 ec2375e6a0662f49
python3 -B run.py "$sim" "$work/faster" --offset -77 --phase 1449331 \
    --no-loss --reports 00017f80ff4bd25a ffffffffffffffff
for name in same slower faster
do
    python3 -BS review.py "$work/$name" --save "$work/$name-checked"
    cmp "$work/$name-checked/timing.json" "evidence/$name/timing.json"
done
```

The build links a new [event loop](clocks.cpp) against the existing
package objects. It resolves both outputs before advancing either
chip at a simultaneous edge. Omit `--reports` to supply your own
two eight-byte values after the controllers have finished.
