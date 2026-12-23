# Two oscillators, one report at a time

Run the same pair [offline in your browser](../bench) and choose
new bytes after the controllers stop.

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
python3 -BS cable.py slower | cmp - evidence/slower-5ns/comparison.json
python3 -BS cable.py faster | cmp - evidence/faster-5ns/comparison.json
python3 -B -m pytest -q check_grid.py check_flight.py check_cable.py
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
give no bound on packet failures or silicon setup and hold.

## What changes with 5 ns in each direction?

First rerun both staggered clocks with the new cable model set to
zero delay. The [slower](evidence/slower/repeat.json) and
[faster](evidence/faster/repeat.json) repeats reproduce every byte
of both captures and the serial transactions. Then restart from
reset with 5 ns between chips. Local drive takes effect immediately.
Each chip receives the remote transitions 480,000 ticks later.
An edge exactly at arrival samples the prior value.

| 5 ns each way | USB packets | Turnaround at either end, host clocks | Least control time left, peripheral clocks | Both drivers on, host clocks | Both visible, host clocks |
| --- | ---: | ---: | ---: | ---: | ---: |
| [Slower, first ACK lost](evidence/slower-5ns/comparison.json) | 86 | 12.276–21.397 | 1,670 | 63, 63 | 58, 58 |
| [Faster, ACK intact](evidence/faster-5ns/comparison.json) | 85 | 12.059–21.461 | 1,478 | 62, 63 | 57, 58 |

Both chips can change when a sample moves. Hold the recorded
5 ns drive times fixed and remove the transit time. That alone
changes 239 host and 323 peripheral rising samples in the slower
pair, and 179 and 420 in the faster pair (`fixed_drives`).
Compare the two **actual runs** with feedback (`between_runs`).
Now 2,160 and 2,401 rising samples change in the slower pair,
1,509 and 1,602 in the faster pair. The SPI controllers issue
identical commands at identical times. Seven and four readbacks
change, all snapshots of pins or the third machine's program
counter. Both pairs preserve the packet sequence, Ethernet start
and stop clocks, payloads and frame checksums.

The model uses digital levels, constant transit time and ideal
sampling. These five captures leave metastability, line voltages,
USB jitter, other device descriptors and electrical compliance open.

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
python3 -B run.py "$sim" "$work/slower-5ns" --offset 93 --phase 514937 \
    --delay-ps 5000 --reports ecfe96a539a46629 ec2375e6a0662f49
python3 -B run.py "$sim" "$work/faster-5ns" --offset -77 --phase 1449331 \
    --delay-ps 5000 --no-loss --reports 00017f80ff4bd25a ffffffffffffffff
for name in same slower faster slower-5ns faster-5ns
do
    python3 -BS review.py "$work/$name" --save "$work/$name-checked"
    cmp "$work/$name-checked/timing.json" "evidence/$name/timing.json"
done
```

The build links a new [event loop](clocks.cpp) against the existing
package objects. It resolves both outputs before advancing either
chip at a simultaneous edge. Omit `--reports` to supply your own
two eight-byte values after the controllers have finished.
