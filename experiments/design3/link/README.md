# Change eight bytes after both chips are armed

Here are three ways to see two instances of the same 48 MHz chip work
together. Each instance has its **own** USB bus. The programs in
[report](../report) and [overlap](../overlap) also run separately on
one chip. None of the links requires a second clock domain inside a chip.

| Trial | What gets from one instance to the other | What the second USB peer receives |
| --- | --- | --- |
| [Pin to pin](pair.sv) | One wire carrying the driven level of TD+, delayed by 2.5 ns. The receiver's bit 6 is wired to that signal. | The original eight bytes, or only NAKs after damage |
| [Frequency and phase](direct.py) | The transmitter's sampled TD+ levels, resampled independently at both receiver clock edges | The original eight bytes at each of 24 start phases |
| [Network service](checked_linux.py) | Ethernet into a private Linux TAP. A UDP socket replies to the message. A peer puts the kernel's reply on the receiver wire. | Eight **different** bytes, in reverse order with each byte XORed with 0xa5 |

## Try it

In an experiment checkout, after [staging the circuit](../README.md),
use Python 3.11, Icarus 13 or later, the normal test dependencies and
`pioasm` on PATH. Use an empty path for the optional traces.

```sh
lab="$PWD/experiments/design3"
export PYTHONPATH="$trial/sw:$trial/sw/tests:$trial/verif/replay:$lab/report:$lab/overlap:$lab/link:$PWD"
python3 -B "$lab/link/direct.py" - --phase 13 --ppm 100
python3 -B "$lab/link/pair_pins.py" "$trial" 7fc3ff018000a601 bad-7fc3ff018000a601 --traces ./pair
```

A single dash prompts for the eight bytes **after** both programs are
installed. Try `7fc3ff018000a601`. The second transaction with the
`bad-` prefix corrupts one data bit on the wire, leaving the sender's
original FCS. Neither peer can pass the payload to the other through
an SPI write. The [bench](pair_pins.py) checks both USB traces, the
Ethernet preamble, payload and FCS, the wire at every clock and that a
USB reply starts in time. It saves an image of the SPI setup and a
seven-byte sample per clock for 6,448 clocks in each trace. Use
`--latch` or `--gates path/to/routed.nl.v` with PDK_ROOT set for the
cell models. The two instances in the third trial can use different
programs on identical hardware.

```sh
export REPLAY_SIM="$trial/verif/replay/obj_dir/Vreplay_top"
python3 -B -m pytest -q -p recorder "$lab/link/check_direct.py"
unshare --user --map-root-user --net --fork --kill-child --pid --mount-proc \
    python3 -B -m pytest -qs -p recorder "$lab/link/check_checked.py" -k real_reply
```

On a build with fair pages, omit `-k real_reply` to also enable and
read back the policy before programming the receiver. The live socket
test needs Linux with user and network namespaces, `ip`, and access
to `/dev/net/tun`. It declines to run if any interface besides loopback
is already present. It creates a temporary isolated interface, uses
documentation addresses and a static neighbour, and sends nothing
on the machine's normal network. The TAP delivers complete Ethernet
frames without FCS. The sending checker verifies the wire's FCS before
passing a frame to the TAP. On the way back the peer adds preamble and
FCS to the raw kernel bytes. A changing IPv4 identification field and
the checksums are part of the test.

The direct and Linux tests use the **model** to close the feedback
loop with software peers. With `-p recorder` every input including
falling-edge samples goes through the compiled Verilog too. Every
observable pad, enable and read must match. The pin-to-pin test uses
two actual simulated packages in one simulator process. The model
only generates the setup transactions and the USB peer stimuli there.

## What happens when

The sending chip polls USB, receives a report and checks its CRC. A
valid report starts a USB ACK and Ethernet transmission, with about
70 clocks of the two output enables active together. Subsequent
Ethernet transmission continues after the ACK. The simple sender is
a one-shot. The [periodic sender](../report) handles successive reports.
The receiver services USB requests even during Ethernet reception.
An early request gets a NAK. It publishes the data only when the frame
passes its checks. The link-level handshake and a later USB ACK take
separate turns. A Linux service between the chips adds a software
turn of unbounded wall-clock length. Its execution time is excluded
from the chip clocks.

The short [32-instruction receiver](take_udp.pio) assumes the sender's
fixed format and checks the Ethernet FCS. The longer
[checked receiver](../overlap/checked_udp.py) also checks the expected
addresses, ports, lengths, format, IP header checksum and a **nonzero**
UDP checksum. It uses all 32 store pages. A zero checksum is legal
for IPv4 UDP, deliberately outside this profile. Four faults change
the IP checksum, UDP checksum, report data or checksum presence while
retaining a valid Ethernet FCS. A separate fault damages the FCS.

These are digital full-speed transactions at a configured endpoint,
and a sliced Manchester link at 10 Mb/s. Enumeration, line drivers,
magnetics, clock recovery in an analogue front end and an actual
USB cable are outside the test. Independent USB peers may run
synthetic polls close together to exercise specific edges. For a
millisecond frame cadence and a missed ACK see [paced.py](../overlap/paced.py).

## What if two pings are already waiting?

[One Linux run](https://github.com/Tor1121/mimic/actions/runs/51323789488/job/158553391583)
received replies 1, 3, 4 and 5. The job printed neither
packet times at the model's pins nor the order of the seven
background IPv6 frames. It ran the earlier 40 MHz model in
the checkout. The first response took 1,463 ms of wall time
while the kernel asked for a ping every second. Both the
first and second request could have been waiting in the queue.

[The offline test](queued_echo.py) feeds the unchanged line
model one ARP request, five 98-byte IPv4 echo requests and
seven 62-byte IPv6 router solicitations. The first two pings
are ready together when the simulated peer receives the
ARP reply. The control delays just the second ping by 7,680
clocks. Both use the original service cadence of 64 clocks
and a minimum 9.6 µs interframe gap. Times below are in
40 MHz clocks from delivery of the ARP reply.

| Driver | Idle clocks after frame 1 | Start of preamble 2 | Host logs reply 1 | Replies received |
| --- | ---: | ---: | ---: | --- |
| Shared FIFO | 436 | 4,352 | 6,390 | 1, 3, 4, 5 |
| Shared FIFO | 4,148 | 8,064 | 6,390 | All five |
| Store | 436 | 4,352 | 4,116 | All five |
| Store | 4,148 | 8,064 | 4,116 | All five |

The FIFO driver listens again after sending. The store
driver listens again before computing the reply. In both
cases the log is later than the call to listen. The store
driver gets back to receiving in time for this particular
10.9 µs idle gap. Candidate-A and E1 both use it in the
staged Linux program. The four records were identical on
both designs, including 271,964 clocks replayed against the
Verilog per design. The checkout's older driver matched the
two FIFO rows in the model. This is one way the observed
loss can happen. The offline test has no evidence of the
actual frame order in the failed run.

Run from a clean staged tree with `lab` set to the absolute
path of this experiment. The recorder checks both clock edges,
host reads and observable pins. The line checks the reply CRC,
and the peer compares all bytes and checks both IP and ICMP
checksums. The synthetic queue needs no TAP or privileges.

```sh
make -C verif/replay
cd sw
PYTHONPATH=../verif/replay:../verif/linux:. \
  python3 -B -m pytest -q -s -p recorder "$lab/link/queued_echo.py"
```
