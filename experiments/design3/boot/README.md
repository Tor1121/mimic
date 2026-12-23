# From USB address zero to a network frame

[Start two full E1 packages over SPI](pins). Both sides start
from reset. The controller on the host side disconnects after the
initial upload. Check all 66 USB packets and the Ethernet frame
from a lossless pin recording.

[Try two E1 simulations on a live wire](direct). Supply eight bytes
after the peripheral is configured. No recorded USB levels drive
the connection. The resulting frame is decoded from the output pins.

A 48 MHz chip starts a known full-speed peripheral and sends its first
eight-byte interrupt report in a UDP datagram. There is **one upload**
and no external register access on that chip after enable. No CPU
looks at a control response for it. The peripheral is a second
simulation running the original USB device example with an external
driver. It chooses its report after the two machines are connected.

The [startup program](startup.pio) uses the same four machines,
line coder, CRC unit and store as [periodic reporting](../report).
No new register or gate is needed for startup. No extra pad is needed.
GPIO2 and GPIO3 are D− and D+. GPIO4 and GPIO5 are the network
transmit pair. The early acknowledgements and the USB data use the
same pair and must take turns. The first Ethernet transmission starts
while the last USB acknowledgement is still being sent.

## Follow the packets

Clock zero in a recording is the first service clock just after the
synchronous enable. Intervals include the first clock and exclude
the end. All numbers below refer to the full schedule.

| Event | Observation at the pins |
| --- | --- |
| Reset | SE0 from clock 4 through 528,002. The test starts with a stable connection. |
| Recovery | First SOF at 576,012. One SOF every 48,000 clocks, starting at frame 0. |
| Read the device descriptor | SETUP at address 0, endpoint 0. DATA1, DATA0, DATA1 with 8, 8 and 2 bytes. Zero-length DATA1 OUT for status. |
| Assign address 11 | SET_ADDRESS at 0. The status IN and its ACK still use the old transaction. |
| Recovery after address change | 138,907 clocks from the end of that ACK to the first SETUP at 11. |
| Read the configuration | GET_DESCRIPTOR at 11. Read 8, 8, 8 and 1 bytes. Check all 25 bytes and complete the status OUT. |
| Enable configuration 1 | SET_CONFIGURATION, IN, zero-length DATA1 and ACK. Status ends at 1,206,039. |
| First normal frame | SOF 14 at 1,248,012. Interrupt IN to address 11, endpoint 1. DATA0 and ACK. |
| Send report | Check the report on USB and again in the Ethernet frame, including every checksum. |

The control transfers, including 14 SOFs, account for 59 packets.
The first normal poll adds another four. All 15 SOFs are measured at
the first K cell. The function uses an eight-byte control endpoint
and a vendor-specific interface with one interrupt IN endpoint. Both
descriptors and the test identifiers are fixtures in [the loader](startup.py).

## Change the report after configuration

| Host observation | [First run](evidence/live/receipt.json) | [Late choice](evidence/late/receipt.json) |
| --- | ---: | ---: |
| Report | `00 01 02 7E FF FF FF AA` | `FF FF FF FF FF FF FF FF` |
| Peripheral queues it | 1,205,346 | 1,206,569 |
| Ethernet starts | 1,248,943 | 1,248,971 |
| ACK ends | 1,249,005 | 1,249,033 |
| Concurrent drive | 62 | 62 |
| Ethernet stops | 1,252,031 | 1,252,059 |
| FCS in transmission order | `A5 79 DA 48` | `94 69 DB D1` |

The second run took its eight bytes from standard input **530 clocks
after** the last configuration ACK. Both host recordings are identical
through clock 1,248,561. They first differ on the input pair in the
first report bit after DATA0. Seven additional stuffed bits cost
28 clocks. The two setups are byte-identical on both sides. Each
run matched 1,258,097 host clocks and 1,255,652 device clocks on the
two-feature build, C2, D2 and E1.

## How it fits

| Unit | During startup | After handoff |
| --- | --- | --- |
| SM0 | Waits for an accepted report | Sends preamble, fixed header and format bytes |
| SM1 | Streams commands to its neighbour, verifies the two input levels and checks the reply | Builds the next SOF, receives the report and checks it |
| SM2 | Drives reset, frame markers and control packets | Sends the interrupt token and ACK, prepares the tail |
| SM3 | Produces the 48,000-clock tick | Shares timing with the Ethernet tail and end pulse |

The loader streams 167 32-bit entries from word 480. Each transmit
command uses its low half for an executable instruction and its
high half for the remaining count and packet length. A separate
entry holds up to 14 pairs of expected input bits and a count.
SM1 samples both pins every four clocks. It reverses the expected
bits in one instruction and compares chunks, including the token or
data PID and transmitted CRC. It checks both SE0 symbols and the J
symbol. A zero count reuses the remaining bits for the next command.
For the first recovery frames the reset page can send a complete
SOF from a single raw word. This saves room for both descriptors.

The frame programs on pages 1–12 and the 192-word waveform lookup
at 832 use 576 halfwords. Pages 0, 13 and 14 add 96. The script
takes 334. Total **1,006 of 1,024 halfwords**. The first command is
preloaded in the OSR. The original resident paths remain available
for timer service and Ethernet transmission.

## Run a fresh pair

Start in the experiment checkout, with the [staging tools](../README.md)
and Verilator available. The output directories must be new.

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant e1 "$work/chip"
make -C "$work/chip/verif/replay"
sim="$work/chip/verif/replay/obj_dir/Vreplay_top"
export PYTHONPATH="$work/chip/sw:$work/chip/sw/tests:$lab/report"
python3 -B "$lab/boot/coupled.py" "$work/live" --delay 1200 --sim "$sim"
```

Type 16 hex digits on request. Simulation waits without advancing
a clock. For an unattended run add `--report ffffffffffffffff`.
Alternatively omit the delay and pass `--report 0001027effffffaa`.
Include another `--sim` for each additional circuit that must match.
The device driver executes ordinary register transactions while
responding to control transfers. Those transactions cost clocks
and appear in the device tape. The two circuits share only their
resolved USB levels. A conflicting pair of enables fails immediately.

The [independent reader](examine.py) needs only Python and the
[packet utilities](../viewer/decode.py), with no chip model, assembler
or protocol generator. It compares each input to both circuits'
preceding outputs, then checks SYNC, each cell, stuffing, PIDs,
CRC5 and CRC16, toggles, descriptors, addressing, gaps and SOF timing.
It checks preamble, Manchester transitions at the sample points, MAC
addresses, the two Internet checksums, the report and Ethernet FCS.

```sh
python3 -B "$lab/boot/examine.py" "$work/live/host.bin.gz" "$work/live/device.bin.gz" \
    --report ffffffffffffffff --packets
```

## Limitations

This is a host for a **specified** device and a known configuration.
It has no hub discovery, descriptor parser for other devices, power
switch, connection debounce or generic USB stack. It expects the
configured endpoint and startup answers within the fixed schedule.
A mismatch or missing reply stops startup. A new setup is required
after that fault. The steady service has its own retry rules.
The connection starts stable with D+ high. Both models run at the
same clock frequency. Digital sampling does not establish line-level
signalling, oscillator margin or compliance on a physical bus.
The peripheral firmware has a fast register interface in the fixture.
The network receiver is a digital line decoder. Neither an external
device over a cable nor the analog network interface was tested here.

## Check the startup failures

The [short schedule](evidence/fast) deliberately compresses the waiting
times. It exercises the same four control transfers in 39,768 clocks,
including the first interrupt report. This version does **not** meet
the real reset, recovery or frame intervals. Use the long runs for
timing. The short one makes it practical to damage individual packets.

The [104 negative cases](evidence/faults.json) each preserve the prefix
of a good exchange, change or omit one peripheral reply and leave the
bus idle afterwards. Changes include a wrong byte with a recomputed
valid CRC, missing stuffing, wrong PID and damage to the end of a
packet. E1, C2 and D2 stopped driving, did not start Ethernet and
returned IRQ 0x42 in all 104 cases. The 42,807 clocks per case include
programming and the status read. These finite tests do not establish
fault coverage for arbitrary devices or disturbances.

Run the following after building the replay simulator above.

```sh
cd "$lab/boot"
python3 -B damage.py evidence/fast/host.bin.gz evidence/fast/device.bin.gz \
    "$sim" "$work/faults.json"
cmp "$work/faults.json" evidence/faults.json
python3 -B -m pytest -q check_boot.py
```
