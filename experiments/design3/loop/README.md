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
The response reverses them. The basic images use IPv4 ID zero and set DF.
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

## One launch for many exchanges

```sh
python3 -B "$lab/series.py" --timer --sim "$sim" \
    --wires "$out/timer.json" --tape "$out/timer.gz"
python3 -B "$lab/check_series.py" "$out/timer.json" "$out/timer.gz"
python3 -B "$lab/series.py" --timer --loss --sim "$sim"
```

With this option, only the first IN needs an external trigger.
Eight instructions in one additional page count 48,000 clocks
after each successful round. The original repeating program uses
950 of 1,024 store words. With this interval it uses **982**.
No SPI or second software request is needed. The two links still
take turns. There is no SOF. The interval between INs depends on
response times and stuffing. To request a fixed one-millisecond
cadence, leave off `--timer` and supply external pulses.

The three example INs began their first K at clocks 8, 58,501
and 116,954. C2 and D2 each matched 167,961 clocks including the
3,007-clock setup and three final reads. The final ACK loss test
added a second pulse after the fault and 48,000 clocks of silence.
After a fault the program requires a reset.

## Test through the package

```sh
PYTHONPATH="$lab:$PYTHONPATH" \
    COCOTB_RESULTS_FILE="$out/package.xml" \
    "$lab/../report/package.sh" "$trial" loop_pins
```

[Both tests](loop_pins.py) use only package pins. They apply a
cold reset, disable the SPI input filter, upload at one SPI bit per
four system clocks and read back at one per eight. The clock period
is rounded to 20,834 ps. During service both Ethernet samples per
clock are driven explicitly and chip select stays inactive. The
first case reuses the exact recorded Linux response with no socket
needed. The other runs three new transfers at stress spacing.

SM3 checks for launch every three clocks, so the observed single
exchange overlap varies with initial phase. Direct setups with
zero, one and two extra idle clocks gave 78, 76 and 77 clocks of
overlap. A one-clock delay after SPI setup aligned the recording
exactly. The C2 compiled two-state package passed that case in
154,978 clocks and three turns in 182,145. All four service traces
match the direct replay digests. This simulator uses a behavioral
array and initialized bits. It cannot check unknown startup states,
pad timing or electrical behavior.

## Inspect limits

```sh
python3 -B "$lab/trip_checks.py" --sim "$sim" \
    --only damage --only timing --only ids --only launch
```

The USB response gap runs from the first J of the chip's EOP to
the peer's first K. The two sampled limits differ because different
programs wait for DATA and ACK. Independent silence traces predict
a last accepted DATA gap of 69 clocks and an ACK gap of 65.
The C2 and D2 input sweeps agreed at 8, 18, 30 and every integer
from 63 through 73. The 70th and 66th clocks respectively were
too late. Both cutoffs are in the 16 to 18 bit-time timeout range
at four clocks per full-speed bit. These long gaps test the host
timeout. A normally responding peripheral answers much earlier.

Thirty rejection cases cover USB reception, the network reply and
the final handshake. In two cases the peer swaps unequal payload
words, preserves both Internet checksums and refreshes Ethernet
FCS. Both were rejected by the complement check. With no network
response the program waits. There is no deadline for the network
peer. The missing-response test establishes silence only through
the capture. The ID comparison covers all 65,536 values in an
arithmetic model. Seven complete IPv4 identifiers including ffff
and b6bb were tested through both RTL builds with correct and
deliberately damaged checksums.

## One launch and three replies from the same Linux socket

One trigger starts the first IN. A single configured chip takes
each input to the same private UDP socket, checks the reply and
sends the new data on USB OUT. The kernel chose different IPv4
identifiers for the three responses. All three used the same
program upload. There were no SPI accesses for 164,900 clocks.

| First IN K | USB report | IPv4 ID | IPv4 checksum | USB OUT data | Final ACK released |
| ---: | --- | --- | --- | --- | ---: |
| 8 | `7fc3ff018000a601` | c078 | f642 | `a403a525a45a66da` | 10,126 |
| 58,447 | `0000000000000000` | ed54 | c966 | `a5a5a5a5a5a5a5a5` | 68,581 |
| 116,903 | `ffffffffffffffff` | 098c | ad2f | `5a5a5a5a5a5a5a5a` | 127,099 |

The two links take turns. The 48,000-clock holdoff produces gaps
of 58,439 and 58,456 clocks between INs once the transactions
themselves are included. While the simulator waits for the socket,
simulated time is stopped. The three replies begin 510, 527 and
544 simulated clocks after TX release. These gaps are test inputs.

[The extra programs](continuation.pio) let SM1 check IPv4 length,
the ID-dependent checksum and the first half of the source address.
It appends a single bit above the ID to mark the end of four
nibbles. SM3 checks the other nine words. SM2 uses the same page
for Ethernet FCS and the timer. The count register is nonzero
when entering the FCS code and zero after OUT. The whole image
uses **1,010 of 1,024 words**, comprising 23 pages, 256 waveform
words and 18 expected halfwords.

Inspect the [recorded exchange](kernel_series.json) locally. The
two staged RTL simulations each matched 167,968 clocks. The earlier
package tests used the fixed repeating image and the one-shot
variable-ID image. This larger image has core replay coverage.

```sh
python3 -B "$lab/check_series.py" "$lab/kernel_series.json"
gzip -dc "$lab/bdb7618704ab130c21bf0be222e28ad0ecb6eb627d1fffb08f1d6483df52fed7.gz" | "$sim"
python3 -B "$lab/series.py" --timer --identifiers ffff,b6bb,0000 --sim "$sim"
```

With the private Linux fixture described above, the following
uses one socket per three-turn run. The second run alters the
last IPv4 checksum before supplying a fresh Ethernet FCS. Both
RTL builds accepted the first two replies, suppressed the third
OUT and stayed silent through an extra trigger. Both runs used
identical setup bytes.

```sh
unshare --user --map-root-user --net --fork --kill-child --pid --mount-proc \
    env PYTHONPATH="$paths" python3 -B "$lab/kernel_series.py" \
    --suite --sim "$sim" --output "$out/kernel-series"
python3 -B "$lab/check_series.py" "$out/kernel-series/clean.json"
python3 -B "$lab/check_series.py" "$out/kernel-series/damaged.json"
```

The [recorded clocks and trace digests](results.json) identify the two
RTL sources and the C2 SPI pin results. Keep the simulator and pin
counts separate. The latter include initialization through the package.
