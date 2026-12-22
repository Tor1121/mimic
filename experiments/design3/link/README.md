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
