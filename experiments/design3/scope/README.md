# A whole exchange on three probes

One chip can now capture 5,120 consecutive input samples at 48 MHz
(106⅔ µs), including the time before a trigger. It costs the store,
one queue link, flags 0–2 and three machines. No gates or new options.
The four designs all run [the same program](record.pio). Use a reset
chip. Begin the exchange at least 5,160 clocks after enabling it.
Keep the bus idle until the recorder has finished.

```python
from capture import arm, read
arm(host, "quiet", base=0)
# The external peer starts after priming. Leave time for an idle
# interval after the burst before asking for any data.
samples = read(host)     # chronological, three low bits per byte
```

For the [one-report relay](../report), probe D−, D+ and the
positive digital Ethernet output on successive inputs. Resolve
undriven Ethernet low and USB idle to J. The first two samples after
enable have already entered the synchronizers. SM2 ignores the first
lap. After seeing a high on the last probe it restarts a timeout every
time a two-clock poll sees high. Ethernet high intervals on this
generator last at least two clocks. Sixteen consecutive low polls
fire the trigger. A missing frame never triggers. Read after at least
64 clocks of Ethernet idle. This probe does not verify the other
Ethernet wire, direction, contention, electrical levels or independent
clock drift. The [decoder](decode.py) expects one complete exchange
from this transmitter on a common clock.

For arbitrary signals use `arm(host, "rising")`. After the holdoff
supply low then high on the last probe. A delay before the stop
request keeps the edge itself in the trace. Allow 32 clocks before
readout. The trigger can occur anywhere in a group of ten. Locate
the edge on the trace instead of assuming a fixed index.

## Where all the bits fit

SM0 does one three-bit IN per clock. Every tenth sample pushes
30 bits, oldest first at bits 29–27. SM1 consumes the whole group
through the link. To make a write it puts the complement of Y in
the input register and shifts in 16 bits of the output register.
This simultaneously selects addressed write (bit 26), the word
address (bits 25–16) and data. With Y counting down from 1,023
to zero the address counts up. The even word holds the younger
five samples. Shifting right **15** bits gives the older five
for the odd word. One duplicated bit checks the split.

There are nine writer instructions per group, ten on rollover.
IRQ0 stops the writer only between groups. Y then identifies the
oldest pair. SM1 raises IRQ1 and keeps discarding input so that
parking cannot fake an overflow. The [driver](capture.py) checks
the flags, drains the last write, checks for stalls, reads Y
and then reads all 1,024 halfwords. It rejects incomplete captures.

## Replay against a built circuit

Use the staged chip's software and its unchanged replay executable.
No simulated receiver is needed to generate expected answers. The
[stress record](replay.json) is the same for each circuit.

```sh
make -C "$chip/verif/replay"
PYTHONPATH="$chip/sw" python3 -B replay.py "$chip/verif/replay/obj_dir/Vreplay_top" | cmp - replay.json
python3 -B decode.py capture.raw
```

The input to the last command is exactly `bytes(samples)`. The decoder
has no dependency on the sender. It checks NRZI, stuffing, the three
USB packet IDs and both USB CRCs. It separately checks every captured
Manchester clock, the end pulse, FCS, IPv4 and UDP checksums, and the
two copies encoded in the payload. Only then does it compare USB and
network bytes. Times are half-open intervals in the saved recording.
The simultaneous count is the intersection of ACK through the end
of SE0 with the frame starting at the first preamble bit.
