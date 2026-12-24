# Full-speed USB and 10 Mbit/s Ethernet at 48 MHz

These programs fit the same chip with no RTL change.
Run from the experiment checkout after [staging the chip](../README.md).
Use the staged chip's Python library with Python 3.10 or newer.
The cycle-model commands need no third-party Python packages.
The optional VCD covers the interval with no host access. Times are in
ps, with each period rounded to 20,834 ps for integer edge times.

```sh
chip="$PWD/../design3-trial"
export PYTHONPATH="$chip/sw"
lab=experiments/design3/overlap
python3 "$lab/demo.py" overlap --vcd /tmp/overlap.vcd
python3 "$lab/evidence.py" -o /tmp/overlap.json
python3 "$lab/demo.py" checked --vcd /tmp/udp.vcd
python3 "$lab/demo.py" filtered --report 000004007fffffc0 --vcd /tmp/return.vcd
```

* **overlap** receives a ping, sends an independent reply to an earlier
  ping and serves a USB interrupt IN, its ACK and a second, empty IN.
  Both transmitters and the Ethernet receiver work at the same time.
  The host loads both replies before the run.
* [**evidence.py**](evidence.py) exports the simultaneous case and
  summaries of the two quiet-peer references and three damage controls.
  It decodes all seven packets from the recorded levels, checks their
  bytes and retains the asynchronous receive edges.
* **checked** replays an ordinary UDP reply from a private host
  interface. The receiving chip checks the changing IP and UDP
  checksums and offers the last eight bytes on USB. It repeats the
  first report after a missed ACK, rejects a damaged datagram even
  with a fresh Ethernet FCS, then delivers a different DATA1.
* **filtered** receives an Ethernet frame carrying eight new bytes.
  It serves them on USB, gets no ACK and repeats the exact packet.
  Another frame while busy cannot displace the pending report. After
  ACK, a frame to a different UDP port gets no delivery. The next
  correct frame produces a different report with the opposite DATA PID.
  Only the Ethernet input contains the report before the first delivery.

The JSON uses zero-based sample intervals, excluding the last clock.
In the waveform the sender changes its outputs at a rising edge and
the peer sees them at the following falling edge, half a clock later.
`rx` retains all asynchronous Ethernet transitions. `usb_dm` and
`usb_dp` show the resolved digital bus. `usb_enable` distinguishes the
chip from its peer. `tx_p`, `tx_n` and `tx_enable` show the other pair.
`irq` and the four program counters are model observations.

In the evidence file, `signals` gives each transition as
`[time_ps, value]`. Time zero is the first falling-edge sample, after
24 quiet clocks. Each value lasts until the following transition.
The low two bits of `usb` are D− and D+ in that order, and those of
`tx` are the positive and negative transmit pads. Bit 2 marks chip
drive on either pair. Both enables and the launch are active high.
`rx` is the sliced asynchronous input. Packet times include USB SYNC
and EOP, or Ethernet preamble through FCS. Packet hex omits USB SYNC
and EOP and the Ethernet preamble, retaining all checksum fields.
Ethernet RX times mark nominal bit boundaries. The corresponding edge
list retains ±5 ns of jitter. The `facts` section gives conservative
body windows in sample clocks for the overlap count.

## What overlaps

| Default independent run | Clock interval or count |
|---|---|
| No host activity | [0, 4344) |
| Receiver body, conservative interior | [333, 2673) |
| Ethernet TX enabled | [24, 4272) |
| USB DATA0 enabled | [553, 951) |
| USB NAK enabled | [1210, 1288) |
| USB drive within both Ethernet bodies | 476 clocks |
| Ethernet RX saved, including correct FCS | 65 bytes |
| Ethernet TX body, excluding FCS | 98 bytes in a 55-word wire image |

This table uses a fresh direct-register load. The six-case package
run below has Ethernet TX [23, 4271) whenever enabled. Both USB
windows are identical. The initial TX wait samples GO on its next
divider tick. The divider continues running between the last CTRL
write and the pulse. The [phase check](check_phase.py) varies that
interval without changing the traffic. The packet checks begin at
the actual enable and still require every following edge on time.

[Links](links.py) gives machine 0 the Manchester receiver and CRC32.
Machines 1 and 2 implement [the USB endpoint](usb48.pio) without using
the shared coder or CRC. Machine 3 runs [the compact sender](solo.pio).
The USB host addresses one preconfigured endpoint. Two 32-bit comparisons
and a length-specific suffix check the exact differential request,
including stuffing, CRC5, both SE0 samples and the final J. A report
becomes available only after the last queue write. NAK never reads that
queue. After the run the host checks the sampled handshake and decides
whether to supply a new report or the same bytes and PID again.

The sender stores one halfword per two Ethernet wire bytes, including
the preamble and host-computed FCS. Its own IRQ7 edges correct the 2.5
divider twice per ten half-bits. The resulting intervals are 2, 3, 2,
3, 2 clocks repeated. Offset-specific suffixes finish the last group
and end pulse. This needs 31 program words and one machine. The earlier
short sender is still available with `Case(short=True)`.

The SRAM port takes turns. RX starts at word 0 and can use 761 words.
TX ends at word 1023. Up to a 514-byte outgoing body fits without any
overlapping addresses. For larger bodies a common launch interlock
keeps RX from overwriting a word before TX reads it. With two 1,514-byte
bodies [the audit](audit.py) measured all 500 reuses and a minimum gap
of 20,508 clocks. Bypassing the interlock and delaying TX by 24,000
clocks gave a −3,026 gap and broke the packet. This is a measured
schedule with one launch, no arbitrary-delay guarantee. Reload after
such a run. With disjoint buffers `Links.rearm` reuses the previous
frame in a quiet gap after complete readout.

## What takes turns

In the return direction USB can answer NAK during reception and
conversion. USB DATA waits for the complete Ethernet verdict. The
chip then changes the shared CRC unit from Ethernet CRC32 to USB
CRC16. There is room for one pending report, no queue of waiting
Ethernet frames. Send a new report after ACK and the return page
changes. The USB peer in these tests supplies polls and ACKs.

| Host driver | 32-word pages in SRAM | Behaviour |
|---|---:|---|
| [Reverse](reverse.py) | 2 | One delivery, host checks the captured ACK |
| [Repeating](reverse_stream.py) | 7 | Alternates DATA0 and DATA1 on ACK, stops on a missed ACK |
| [Retrying](retry.py) | 9 | Keeps the bytes and PID and retries a missed ACK |
| [Filtered](filtered.py) | 22 or 24 | Also verifies the entire fixed UDP flow and both mirrors |
| [CheckedUDP](checked_udp.py) | 32 | Computes both network checksums on an unmirrored reply |
| [TimedUDP](turnaround.py) | 32 | Same flow, earlier token rearm and a longer ACK window |

All check frame length and FCS. The raw frame has a 60-byte body
with the report in the last eight bytes. The two UDP layouts are
the ones emitted by the [forward path](../report/relay.py). Repeating
and Retrying use `format="raw"`, `"udp"` or `"udp_repeat"`. Only
Filtered checks the full contents of the two UDP formats. It accepts
one fixed header, including both MACs, IPs, ports, format bytes and
checksums. Changing even the IP identification requires reconfiguration.
In the body each 32-bit report word appears followed by its bitwise
complement. The two 16-bit halves of each word and their inverses
make a constant contribution to the UDP checksum. Thus a fixed header
comparison plus both complement checks covers the checksum for every
eight-byte report. The Ethernet FCS still depends on the data.

In Filtered, machine 0 receives and retains the report. Its pushes
feed machine 1 directly. One program page per header word constructs
the expected constant and checks the next 32 bits before the following
word arrives. Two more pages compare complements. Acceptance requires
both an explicit completion flag and no mismatch. Machine 1 then
builds the stuffed NRZI symbols and publishes the seven-word queue
to machine 2. Machine 3 validates USB tokens. Machine 1 checks all
19 ACK symbols while machine 2 keeps the listener out of the handshake.
The two report registers survive conversion until a valid ACK.

Use `Filtered(host, address=44, endpoint=1, format="udp_repeat")` on a
fresh chip. In a quiet gap `status()` reports the next DATA PID, a
published packet, retransmission state and any previously rejected
frame. A report awaiting an ACK can remain pending indefinitely.
Missing or damaged acknowledgements never count as acceptance.
The basic, host-managed endpoints have less protection against a
malformed first handshake symbol and can miss a following prompt poll.

## Unmirrored application replies

[CheckedUDP](checked_udp.pio) accepts the reply format of the
[local host test](../link/linux_reply.py). The IPv4 ID and the
eight report bytes can all change after setup. The chip verifies
the exact MAC, EtherType, IPv4 fields, UDP ports and lengths, the
ten-byte application marker, the Ethernet FCS and both checksums.
It requires a UDP checksum. This program fills the entire SRAM with
code, including all constants. It retains the retry and PID logic.

The fixed fields have a precomputed one's-complement sum. Subtract
each new byte from the residual, decrement once more on borrow and
rotate the 16-bit residual by eight bits. Two such rotations restore
the original orientation because 256² is 1 modulo 65,535. Start with
the bytes exchanged to apply the correct network-order weights. On
the IPv4 identification use four nibbles instead, each with a
four-bit rotation, to finish before the input FIFO fills. Compare
the resulting residual to the actual header checksum.

For UDP, subtract the received checksum and all eight data bytes.
Exactly four more words can arrive after the checksum word, so the
four-entry FIFO suffices even for the longest loop. A zero residual
is required as well as a nonzero checksum field. For a valid packet
the sums H and L of the high and low bytes across the five variable
16-bit words each lie in 0..1,275, and 256H + L is congruent to
0xd77c modulo 65,535. Only 25 byte-sum pairs fit. The maximum H + L
is 2,379 for H = 1,235 and L = 1,144, reached by an all-ones report.
Each subtraction uses at most 12 + 2 × byte + 1 clocks including the
rotation. The resulting 4,888-clock bound is for those ten loops only.
Reception, page loads, USB encoding and the host poll take more time.

Use `CheckedUDP(host)` on a fresh chip. A request before completion
gets NAK. The long peer test leaves an extra 12,000 clocks before
its final request. Give this profile time to finish processing before
the next frame, even on a bad packet. It supports one local application
flow with checksums, and makes no general UDP service guarantee.

[The timing calculation](READINESS.md) gives a conditional limit of
7,439 clocks from the verdict page request to first publication.
It assumes no competing SRAM clients, at least 117 clocks between
decoded PUSH instructions and one valid frame. With that request by
sample 3,000 the 12,000-clock peer check has 1,561 clocks to spare.

## One interrupt poll per frame

The short traces above use extra polls to exercise transitions. In
[the paced trace](paced.py) a host sends SOF 2046, 2047, 0, 1, 2
and exactly one IN per frame. The two sequences each repeat every
48,000 clocks, with IN 323 clocks after SOF. A valid Ethernet frame
overlaps the initial NAK. A different frame arrives while the device
is sending DATA0 and has no room for another report. With no ACK,
the next poll still gets that same DATA0. Two valid ACKs advance the
endpoint through a fresh DATA1 and back to DATA0. The final poll gets
NAK. In the direct replay record the chip's first K appears 17 clocks
(NAK) or 19 clocks (DATA) after the incoming IN end-of-packet's first
J. Each record applies its input immediately before a rising edge and
checks the output immediately after it. A directly wired second chip
samples that reply one clock later, at 18 or 20. In the other direction
an ACK record offset of 19 means the sending chip would put its output
on the pins at 18, to reach the receiver's next input at 19.

## How much USB timing margin is there?

The five-frame trace above is the interrupt schedule. The minimum-gap
tests below exercise the receiver with extra requests on the bus.
They do not describe the polling interval of an interrupt endpoint.

[USB 2.0](https://www.usb.org/document-library/usb-20-specification)
§§7.1.18.1 and 7.1.19.1 measure from the **start** of the final J,
when SE0 ends, to the next K. The transmitter drives J for one bit,
then releases the pair. That bit counts toward the two-bit minimum.
At nominal full speed a bit is four 48 MHz clocks. A host starts
its ACK within 7.5 bits. A device waiting for a response allows
16 to 18 bits for arrival including propagation.

Use `TimedUDP(host)` on a fresh chip to exercise the longer window.
It uses the same 32 SRAM pages as `CheckedUDP`, a different 32-word
program on machine 2, one more resident instruction on machine 3
(30 total) and a 67-clock watchdog on machine 1. There is no
hardware change. The 7,439-clock calculation above specifically
uses the original 36-clock watchdog allowance. For the longer
watchdog, adding the full 31-clock difference gives a conservative
7,470 clocks under the same assumptions.

| Direct timing case | CheckedUDP, default | TimedUDP, optional |
| --- | --- | --- |
| First listen after a NAK's J | Input sample 10 | Input sample 7 |
| IN launched at 8.04 clocks, +500 ppm | Missed | Correct NAK |
| IN at sample 9, nominal rate | NAK one clock later | Normal NAK |
| Wrong address | Silent | Silent |
| Correct ACK arriving at 8 or 30 | Accepted | Accepted |
| Correct ACK arriving at 64 or 65 | Retry | Accepted |
| ACK arriving at 69 or 69.001, wrong PID or silence | Retry | Retry |

Before a new IN the optional matcher loads both comparison words
while machine 2 drives. It then waits for release. On DATA, machine
2 watches D− through input sample 69. If it sees K, it protects the
ACK from being mistaken for the next IN. After silence the matcher
resumes at input sample 73. An IN launched at 72.04 clocks reached
it at 73 and got a NAK during conversion. The last ACK start machine
1 can take is at sample 65 through 68, depending on its watchdog
phase. Direct arrival at 66 through 68 is phase-dependent. The
default window ends at 34 through 37. Offsets 64 and above model
arrival delay or deliberate late traffic, outside the local host's
30-clock transmission window.

[The arithmetic](usb_margins.py) uses an exact 48 MHz receiver, a
source within ±500 ppm, each edge displaced by at most 0.1 clock
from that source, and a continuous SE0 of 160–175 ns. The first
observed K can lag its transition by up to one sample. Opposite
edge offsets can move any subsequent transition by 0.2 clock
relative to K. Relative to that first observed K, the optional
matcher samples symbols 0–15 one clock into each nominal bit,
the rest at two clocks, and the final J at one. The ACK checker
uses two clocks except for its two SE0 samples at one.

The longest IN has 34 symbols before EOP. Its final J sample is
at 145. Even at the slow source limit the latest start of J is
`34 × 4,000,000 / 999,500 + 8.4 + 0.2`, leaving over 0.3319 clock
(6.9 ns). The opposite edge of the narrowest SE0 leaves over
0.4120 clock. The ACK samples have over 0.7679 clock on either
side. These are **digital sampling margins** for a correctly
acquired packet, separate from silicon setup and hold. They assume
the normal number of differential symbols and a clean pair. Hub
dribble, shortened SE0 at a far receiver, arbitrary malformed
traffic, metastability and electrical compliance are outside the
calculation.

## Short checks on a staged chip

Start at the repository root with the replay simulator built at
`$chip/verif/replay/obj_dir/Vreplay_top`. Set `chip` to the desired
staged root including its matching `sw` directory. The C2 runs used
its default register settings.

```sh
chip="$PWD/../design3-trial"
lab="$PWD/experiments/design3/overlap"
export PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
python3 -B "$lab/paced.py"
python3 -B "$lab/paced.py" --ack-gap 18
python3 -B "$lab/paced.py" --ack-gap 19
python3 -B "$lab/turnaround_check.py" --only paced
python3 -B "$lab/turnaround_check.py" --only nak
python3 -B "$lab/sweep.py" --quick
python3 -B "$lab/udp_sweep.py" --quick
```

| C2 independent RTL trial | Result | Clocks including setup |
|---|---|---:|
| SOF wrap with ACK at 17, 18, 19 clocks | Five polls, two acknowledgements per run | 247,000 each |
| Token fields | Five configurations, correct response and NAK | 8,618 |
| Ethernet TX | Six lengths including 1,514 bytes | 79,836 |
| Live UDP checksums | Eight DATA, thirteen NAK | 272,704 |

The request stream at 17 clocks has SHA-256
`799e8610144698ba3cb1b09da3c06f3bef2544be8660b7971e675593ed8eae85`.
The 21 UDP trials match the starting chip's replay record digest
`dd0d5db1e7dba7209842a32579c222a48cfc582fde24f286a83a2fb8c0f261fb`.
These digests cover input, enable, expected output and reads in the
replay format. The simulator must independently match each clock.

Run `python3 -B "$lab/turnaround_check.py"` for all direct timing
cases on the chosen staged RTL. The selectors `--only edges`,
`--only nak`, `--only ack`, `--only cut` and `--only paced` isolate
each set. The NAK set deliberately requires a reply from the original
program at the missed gap and checks the failure at replay clock
6,644. The [notebook](attempts.md) records the matching and failing
traces separately.

On both C2 and D2 the combined timing run matched **861,684 clocks**
per simulator, excluding the deliberate failure. At ACK offset 19
both images served the same five interrupt polls in 240,726 clocks
without host access. Including setup and the final reads, the
default used 247,000 clocks and the optional image used 247,005.
The logs from C2 and D2 matched byte for byte.

## Full checks

Use a Python environment with pytest and the repository tools on PATH.
The [ping check](check_ping.py) compares all 1,455 request and reply
lengths byte for byte with the original test and board code.

```sh
chip="$PWD/../design3-trial"
lab="$PWD/experiments/design3/overlap"
export PYTHONPATH="$lab:$PWD:$chip/sw:$chip/sw/tests:$chip/verif/replay"
python3 "$lab/check_assemble.py" pioasm
make -C "$chip/verif/replay"
export REPLAY_SIM="$chip/verif/replay/obj_dir/Vreplay_top"
python3 -m pytest -qx -p recorder "$lab"/check_*.py
python3 "$lab/paced.py"
python3 "$lab/sweep.py" --quick
python3 "$lab/udp_sweep.py" --quick
python3 "$lab/sweep.py"
python3 "$lab/udp_sweep.py"
```

The recorder checks outputs, enables and reads against RTL on every
clock. [The independent sweep](sweep.py) instead writes expected pads
directly to the RTL simulator, using five clocks per host command.
It covers all 2,048 bit-field combinations and 1,455 Ethernet body
lengths in separate runs. [The UDP sweep](udp_sweep.py) uses the
same direct harness to check valid reports and all 480 single-bit
body mutations with regenerated Ethernet FCS. Pin tests use the
actual SPI pins. Start a fresh shell with the simulator's Python and
cocotb for the package commands below.

```sh
chip="$PWD/../design3-trial"
OVERLAP_FAST=1 COCOTB_RESULTS_FILE="$PWD/overlap-package.xml" \
  experiments/design3/report/package.sh "$chip" \
  overlap_pins,reverse_pins,retry_pins,filtered_pins
OVERLAP_FAST=1 COCOTB_RESULTS_FILE="$PWD/udp-package.xml" \
  experiments/design3/report/package.sh "$chip" udp_pins,overlap_pins
```

The first command passed these four tests on the starting chip's
two-state RTL package. The times include serial programming and reads.

| Package test | Silent clocks | Simulated time (ns) |
|---|---:|---:|
| Six modes, one reset and load | 26,064 over six windows | 3,165,044.19 |
| One-shot Ethernet to USB | 5,900 | 972,307.36 |
| Retry, three reports | 32,400 | 2,091,926.52 |
| Five valid-FCS rejections and three deliveries | 56,000 | 3,924,651.83 |

The second command passed both tests on the C2 two-state RTL package.
The 55,900-clock UDP trace took 4,634,591.22 ns. It returned
`f56434d729f1b7e4` as DATA0 twice after a missed ACK, rejected a
changed UDP payload inside a good Ethernet FCS, and delivered
`ffffffffffffffff` as DATA1. The six simultaneous checks took
3,165,044.20 ns, including 26,064 silent clocks. All six JSON
records matched the starting package byte for byte, including the
hashes of both chip outputs and the received frame.

The package runs use a cold SRAM clear at startup. The optional
fast setup disables host filtering on clean digital inputs and uses
four clocks per write bit. Reads and CTRL still use eight. Remove
`OVERLAP_FAST` for eight throughout. The USB and Ethernet clocks,
traffic and checks are unchanged. The package simulator is two-state.
See [the notebook](attempts.md) for attempts, failures and coverage.

This is a digital interface test. Pads 2 and 3 are D− and D+, 4 and
5 are the Ethernet transmit pair, 6 is sliced receive and 7 is the
independent launch. No USB enumeration, clock recovery for arbitrary
USB traffic, link negotiation, electrical compliance or physical
cable test is claimed. The independent mode assumes separate transmit
and receive paths. These demonstrations use different loaded images.
