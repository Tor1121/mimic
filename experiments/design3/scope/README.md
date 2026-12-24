# A whole exchange on three or four probes

Open [the offline viewer](../viewer/mimic.html) and select **Capture**.
Two instances of E1 run on a common digital 48 MHz clock. One requests
an eight-byte USB report and sends it as UDP. The other records the
wires in its own store and stops by itself. Change a byte and both
captures change. Try a one-clock error on TD−, first with four probes,
then with three.

| Recorder | Depth | Time | Resources | One wrong TD− level | Both levels reversed for one bit |
| --- | ---: | ---: | --- | --- | --- |
| [Three probes](record.pio) | 5,120 | 106⅔ µs | 3 machines | invisible | fails FCS |
| [Four probes](quad.pio) | 4,096 | 85⅓ µs | 4 machines, 5 jumpers | fails differential check | fails FCS |

The two modes share no data path with the transmitting chip other
than the probed wires. Both use existing instructions and storage.
In the [four-wire recording](both.raw), the ACK spans sample indices
1,251–1,322 and the frame starts with its preamble at 1,257. That
gives **66 clocks of visible overlap** through the final SE0. The
frame continues past the ACK. DATA reception and the frame carrying
that same report take turns. A calculation including driven idle J
at the end of ACK measures a different interval.

## Three probes

One chip can now capture 5,120 consecutive input samples at 48 MHz
(106⅔ µs), including the time before a trigger. It costs the store,
one queue link, flags 0–2 and three machines. No gates or new options.
The designs all run [the same program](record.pio). Use a reset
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

## Four probes

Wire D−, D+, TD+ and TD− to recorder GPIO0–3. Use the normal input
path with both new sample timing controls off. Return recorder outputs
4–8 to recorder GPIO11–15 respectively (`ui_in[3:7]` in ascending
order of pin number). Do not drive these five inputs from another
source. The outputs are four bidirectional pads configured as outputs
and one dedicated output. In the digital fixture the registered
output is available on the following input edge. Arm on a fresh
reset with [`quad.arm(host)`](quad.py), leave the bus idle, wait at
least 5,160 clocks and start the exchange. After the frame, allow
at least 96 idle clocks before `quad.read(host)`. A quiet cable
that never sees a high at a poll leaves the recorder armed.

* SM0 samples four pins every clock and pushes a halfword every
  fourth clock. SM1 pulls that word, snapshots an address, shifts
  in 16 bits and checks for a stop. This costs exactly four clocks
  including across the ring boundary. Each of the 16,384 bits in
  the store holds one sample bit.
* SM2 drives the low address over the five return wires. It puts
  `i+1` modulo 32 on the pads at clock `4i+2`, counting from the
  first enabled instruction. SM1 reads address 1 at clock 6. SM3
  changes one IRQ bit every 128 clocks for the five high address
  bits. The bank sequence is cyclic Gray code, including 31 → 0.
  IRQ5 stays high as the addressed-write control. No extra writer
  instruction is needed at rollover.
* SM2 polls TD+ at clocks 4, 8, …, skipping clock 124 of every
  128 to reload the counter. Once it has seen high it needs 16
  consecutive low polls. Call the last poll clock t. SM2 raises
  IRQ6 at t+3. The writer completes its last data word at t+3,
  the store writes at t+5, Y receives the next address at t+6
  and IRQ7 marks completion at t+7. The first excluded pad sample
  is t−2. The writer then discards incoming words. Read the complete
  store and invert the Gray encoding starting at the saved cursor.

[All Manchester phases](phases.py) include every possible 576-bit
frame and every offset of the polls. At each bit boundary it suffices
to keep the longest trailing low run, since either next bit is
possible independently. The [bounds](evidence/phases.json) are three
low polls for three probes and eleven for four. The 16-poll detector
cannot expire within such a frame. A five-clock polling alternative
can miss highs for 553 polls. After the end pulse the two recordings
retain 23–34 and 60–67 more samples respectively. These numbers assume
the generator's half-bit timing and a common clock.

## Reproduce the two-package run

Run in this directory with an absolute path to the staged C2 or D2
tree, a fresh work directory and Verilator. The [package harness](wires.cc)
clocks two independent, unmodified tops. All commands, including
program load, start, readback, and all 1,024 halfwords, go through
the SPI pins. The checker separately compares each returned sample
with its predicted position on the cable, including idle history.

```sh
export PYTHONPATH="$chip/sw"
bash build.sh "$chip" "$work/packages"
sim="$work/packages/obj_dir/wires"
python3 -B pair.py "$sim" "$work/three" | cmp - pair.json
python3 -B four.py "$sim" "$work/four" | cmp - four.json
python3 -B test_decoder.py
python3 -B phases.py | cmp - evidence/phases.json
python3 -B decode.py both.raw
```

Each [three-probe](pair.json) or [four-probe](four.json) run spans
365,403 clocks. Setup takes 80,176 clocks. Both buses are idle during
the 17,123-clock holdoff and 4,032 exchange clocks. The two cursors
are 10 and 20 with 1,729 and 679 samples of history before the
start pulse. The fixture models resolved digital levels, with idle
USB pulled to J and inactive TD± low. It cannot establish analog
levels, propagation margins, drift, pad drive or wire contention.

The [decoder checks](test_decoder.py) also forge USB errors, repair
the Ethernet FCS while keeping an invalid inner packet, then repair
both checksums on a different valid report. This last case must fail
only at comparison with USB. Raw captures are [three probes](one.raw),
[four probes](both.raw), [TD− error](negative.raw) and [a full
Manchester bit reversed](coherent.raw). Each byte stores one clock
in ascending pin order with D− in bit zero.

## Proof and independent replays

The three-probe [induction](acquire.sv) checks the sampler and writer
with both queues and the store. For four probes [one proof](address.sv)
checks address and stop generation, and [another](stream.sv) checks
the data path, queues, cursor and actual store controller with the
address supplied at its read phase. These are local clock-by-clock
invariants on programmed machines. The input return schedule, initial
configuration and resolved wires at the proof boundary are assumptions
checked separately in the package experiment. SRAM cell physics and
the USB peer are outside the induction. Each full run requires reachable
witnesses and must catch the inserted program changes.

```sh
python3 -B prove.py "$chip" "$work/acquire"
python3 -B prove_four.py "$chip" address "$work/address"
python3 -B prove_four.py "$chip" stream "$work/stream"
# For each, compare proof.json with the matching receipt in evidence/.
```

The viewer uses public register transactions in place of SPI at
setup and readout and runs the two full replay cores through every
intervening edge. The [checker](check_live.cjs) compares memory
readouts with the package files and replays both chips independently
on native E1 and C2. The [result](evidence/live.json) covers 16
captures, 825,820 clocks per native simulator, and 14 negative
controls. The [offline browser check](browser.py) also verifies the
downloaded stimuli and responses.

```sh
e1="$work/e1/verif/replay/obj_dir/Vreplay_top"
c2="$work/c2/verif/replay/obj_dir/Vreplay_top"
PYTHONPATH="$work/e1/sw" python3 -B upload.py "$e1" "$c2" | cmp - setup.json
node check_live.cjs "$e1" "$c2" | cmp - evidence/live.json
python3 -B browser.py --chromium /usr/bin/chromium --sim "$e1" --sim "$c2"
```
