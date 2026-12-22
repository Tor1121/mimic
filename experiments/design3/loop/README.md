# One chip, one USB pair and a return over Ethernet

A configured full-speed peripheral has an interrupt IN endpoint and
an interrupt OUT endpoint at address 11, endpoint number 1. The chip
acts as the USB host on the **same two pins** for both transactions.
It also sends and receives 10 Mbit/s Ethernet at a 48 MHz system clock.
After loading, the only inputs are a trigger and signals on the wires.
All four state machines work on one chip. No additional RTL is needed.

## Try two independent changes

From the experiment checkout, [stage a chip](../README.md) and use
its software. Run with assertions enabled. The command with a dash
prompts for the two eight-byte words **after** programming the chip.
Try `7fc3ff018000a601 abffffffffffffcd`. Change either one.

```sh
trial="$PWD/../design3-trial"
lab="$PWD/experiments/design3/loop"
export PYTHONPATH="$trial/sw:$trial/sw/tests:$PWD"
python3 -B "$lab/turn.py" -
python3 -B "$lab/turn.py" 7fc3ff018000a601 abffffffffffffcd --fault udp
python3 -B "$lab/series.py" --stress
```

The first input affects the Ethernet request. A separate network
peer supplies the second value only after checking that request
on the transmit pins. The chip must send the second value on USB.
The fault example changes a UDP checksum bit and recomputes the
Ethernet FCS. OUT must remain silent.

The [one-shot program](single.py) starts Ethernet during the host's
USB ACK. In the [repeating program](repeatable.py) the links take
turns. A pulse starts each round. `series.py` uses 48,000 clocks
between pulses. `--stress` uses only 12,288 to exercise rearming.
The shortened interval is a stress stimulus. A dash accepts
comma-separated pairs after setup.

## What the wires show

Clock zero is the first high trigger sample after direct setup. All
intervals exclude the right endpoint. Both examples below
refer to the same eight-byte example as above.

| Event | One shot | First repeated round |
| --- | ---: | ---: |
| USB IN enabled | [5,148) | [5,148) |
| Peripheral DATA0 | [162,566) | [162,566) |
| USB ACK enabled | [576,656) | [576,656) |
| Ethernet TX enabled | [578,3748) | [2195,5285) |
| Both output pairs enabled | 78 clocks | 0 clocks |
| Ethernet reply, nominal preamble through FCS | [4258,7023) | [5795,8560) |
| USB OUT enabled | [8018,8161) | [9511,9654) |
| USB DATA0 enabled | [8166,8598) | [9659,10091) |
| Peripheral ACK | [8612,8688) | [10105,10181) |

The first Ethernet preamble bit in the one-shot test is at 579.
The first K of the USB ACK is at 580, 18 clocks after the peripheral
returned to J. Both senders are enabled through clock 655. During
the rest of transmission the CRC unit is free to calculate the live
tail after USB reception. Ethernet reception starts after transmission
ends. The final USB transaction waits for length, FCS, the full header
and both payload checks. The chip sets IRQ1 only on seeing a valid
peripheral ACK. If that ACK is lost the OUT data is visible on the
wire and the host cannot know whether the device accepted it.

The repeated example used three changing transfers, DATA0, DATA1 and
DATA0 on both endpoint directions. The initial images took 2,941
clocks to load and settle. At stress spacing the next images were
ready after 10,854, 10,813 and 10,876 clocks respectively in the
model. Each round had 64 writes, 278 lookups and 21 page changes.
One compiled replay checked 39,808 clocks including three final
register reads on candidate-A, B1, C2 and D2. The same four builds
matched all 146,944 clocks at one millisecond between requests.

## How it fits

| Resource | Single exchange | Repeated exchanges |
| --- | --- | --- |
| SM0 | USB run guard, Ethernet receive, USB CRC16 | Same sequence with changing DATA PID |
| SM1 | USB receiver, reply comparison, USB stuffing and ACK check | Also supplies fixed token words and routes the header onward |
| SM2 | USB host, Ethernet tail encoding | Also passes one received word per request from SM3 |
| SM3 | SE1 guard, transmit Ethernet | Also writes and reads the waveform, then checks the reply header |
| 16-bit store words | 21 pages + 165 waveform = **837** | 21 pages + 256 waveform + 22 expected = **950** |

The coding controls are shared. Only machine 0 has a Manchester
receiver. It reads the sliced signal at GPIO6 with clock tracking.
Its raw input base points to constant zero pins 28 and 29 so that
its unused run counter stays clear. Machine 1 decodes USB NRZI
and removes stuffing. Machine 2 drives raw pairs on GPIO2 (D−)
and GPIO3 (D+), bypassing that coding choice. Machine 3 writes the
Manchester levels directly to GPIO4 and GPIO5. GPIO0 is the request.
Leave other inputs at defined levels.

Both directions use fixed locally administered addresses, IPv4
`192.0.2.1` and `192.0.2.2`, and UDP ports 47000 and 48000.
The response reverses them. The IPv4 ID is zero, with DF set.
Each application payload begins with version 1 and size 8. It ends
with the first four bytes, their bitwise inverse, the second four
bytes, then their inverse. Each pair contributes a fixed sum to UDP.
The nonzero UDP checksum and IPv4 checksum are checked along with
all other fixed fields. The two inverses must also match. The
outgoing Ethernet FCS is computed from the live input.

There is one shared serial CRC register and only two configurations.
Give one to USB CRC16. To reuse the other for both Ethernet directions,
choose a fixed word and its inverse in the outgoing application marker.
The [setup calculation](single.py) chooses them so that running the
prefix through CRC32 leaves the register at its all-ones initial
state. This keeps the outgoing UDP sum independent of those choices.
The receiver checks the Ethernet frame including FCS in the ordinary
way. The tests decode every frame independently with the standard
library CRC.

The one-shot path streams preloaded waveform words and fills the final
40 words before the reader reaches them. The repeating path instead
writes 63 down to 0, reads 255 down to 0 and checks 11 received header
words against the expected halves at 277 down to 256. A link word
can arrive only after both lookup results have been consumed. Store
addresses and page counts are model observations. Compiled replay
checks all pin levels, enables and register reads.

## Reproduce the pin evidence

Use the staged build of the replay simulator. Repeat `--sim` for
each extra RTL image. Choose new output paths for each run.

```sh
sim="$trial/verif/replay/obj_dir/Vreplay_top"
out="$(mktemp -d)"
python3 -B "$lab/turn.py" --examples --sim "$sim" \
    --wires "$out/wires.json" --tapes "$out/raw"
python3 -B "$lab/check_wires.py" "$out/wires.json" --controls --tapes "$out/raw"
python3 -B "$lab/series.py" --stress --sim "$sim" --wires "$out/series.json"
```

Six examples replayed 74,346 clocks per RTL build on C2 and D2.
They include two independent changes to the data, a bad USB CRC,
a wrong UDP checksum inside a correct Ethernet FCS and a missing
final ACK. Each has identical setup and 10,240 service clocks with
no host accesses. The paired trace stores change rows. Each
`[clock, mid, pads, out, oe, peer]` lasts until the next row. The two
inputs are the falling and rising samples, including the resolved
pair levels. Output and enable precede that rising edge. The last
bit marks the peripheral driving USB. USB packet bytes start at PID.
Ethernet bytes begin at the destination address and include the
FCS. The pin digest covers five bytes per clock in row order,
excluding the clock index. The compressed tapes are standard
16-byte-per-clock replay input.

These digital tests target one configured endpoint pair on an
isolated link. The examples assume one matching answer to each
request. A late valid answer from a different transaction cannot be
distinguished by sequence number. There is no enumeration, SOF,
retransmission after failure, generalized IP routing, link
negotiation or physical compliance test. Use a fresh reset for a
new one-shot exchange or after a failed repeated transfer. Neither
stream establishes USB or Ethernet electrical performance. Never
connect Ethernet cabling directly to logic pins.
See [the attempt log](attempts.md) for the bounds and failures.

## One chip and a Linux UDP socket

[The Linux test](kernel_turn.py) lets a real UDP socket reply to
the chosen report. Its application reverses the eight bytes and
XORs each with 0xa5. The first USB input above produced
`a403a525a45a66da`. Linux supplied IPv4 identification 0x5f4a and
header checksum 0x5771. The entire reply, with a new Ethernet FCS,
was sent to the simulated receive pin unchanged. A second trial
used different USB bytes and ID 0x752b. The replies reached the
same USB pair as OUT transactions. With a changed IP checksum
and recomputed FCS, OUT remained silent.

This one-shot option consumes 901 words, 23 pages and 165 samples.
It [checks](varying.py) each new identification by subtracting its
four nibbles from the fixed-header checksum with end-around borrow.
It retains all other header and application checks. The simulator
pauses for the socket and schedules the first reply bit 510 clocks
after TX release. No real-time kernel response is assumed.

Read the [saved result](kernel.json) and its adjacent compressed
tape without opening any socket. The checker extracts both input
samples, pin drives and three final status reads. The six controls
change individual observations and recalculate their hashes to
exercise the packet decoders.

```sh
python3 -B "$lab/check_wires.py" "$lab/kernel.json" --controls
gzip -dc "$lab/b2a68ca0b1717e27e4f5976ba4689c582e5bb844c570f4480ab40a3d147198a3.gz" | "$sim"
```

A fresh run needs Linux with unprivileged user namespaces,
`ip` and `/dev/net/tun`. Use only a new network namespace.
The fixture requires loopback as its sole initial interface. It
creates a temporary TAP, installs one neighbor and binds the
socket to the TAP. Each trial repeats the request with a damaged
last byte first and checks the kernel dropped that datagram.

```sh
helpers="$(dirname "$lab")"
paths="$PYTHONPATH:$helpers/report:$helpers/overlap:$helpers/link"
unshare --user --map-root-user --net --fork --kill-child --pid --mount-proc \
    env PYTHONPATH="$paths" python3 -B "$lab/kernel_turn.py" \
    --suite --sim "$sim" --output "$out/kernel"
python3 -B "$lab/check_wires.py" "$out/kernel/kernel.json" \
    --tapes "$out/kernel" --controls
```

The kernel chooses fresh identifiers. Exact wire digests may differ.
