# Choose a USB report after configuration

At **48 MHz**, two E1 simulations drove the same USB pair. After USB
configuration, we gave the peripheral eight new bytes. The other chip
received the report, acknowledged it and sent those bytes inside a UDP
frame. **Only the ACK and the start of Ethernet overlap** in this program,
for 62 clocks. The Ethernet preamble starts after the data is checked.

| Report or control | IRQ5 published | Response | Ethernet starts | Ethernet ends | FCS on wire |
| --- | ---: | --- | ---: | ---: | --- |
| `ffffffffffffffff` | 1,206,599 | DATA0, ACK | 1,248,971 | 1,252,059 | `9469dbd1` |
| `0000000000000000` | 1,206,599 | DATA0, ACK | 1,248,927 | 1,252,015 | `dbe4d302` |
| `0001027effffffaa` | 1,206,599 | DATA0, ACK | 1,248,943 | 1,252,031 | `a579da48` |
| `7fc3ff018000a601` | 1,225,600 | DATA0, ACK | 1,248,931 | 1,252,019 | `6bb4f47f` |
| Same bytes, wrong CRC | 1,225,600 | DATA0, no ACK | — | — | — |
| Nothing queued | — | NAK | — | — | — |
| Same bytes queued after the poll | 1,252,599 | NAK | — | — | — |

Clocks start immediately after the USB host is enabled. Intervals
exclude the end clock. Every good transfer completed 63 packets including
startup. Each Ethernet transmission occupied 3,088 clocks. The all-ones
report needed 11 more stuffed bits than the zero report, delaying the
network launch by 44 clocks. A dash means that the chip never enabled
the network pins in the 1,255,000-clock observation.

## Try another eight bytes

Use a Linux checkout with the staging dependencies, Verilator with
process cloning support and a C++17 compiler. Start at the repository
root. Give the peripheral 16 hex digits when prompted. The simulator
stops both clocks while waiting.

```sh
set -eu
lab="$PWD/experiments/design3"
pair="$lab/boot/direct"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant e1 "$work/e1"
make -C "$work/e1/verif/replay"
bash "$pair/build.sh" "$work/e1" "$work/build"
python3 -B "$pair/run.py" "$work/build/wire" "$work/mine"
python3 -B "$pair/audit.py" "$work/mine"
```

The `frame` field is the decoded Ethernet frame from destination
address through FCS. The eight report bytes are split into two groups
of four. Each group is followed by its bitwise complement. This keeps the
UDP checksum constant. The Ethernet CRC covers the actual data.

For the [manual run](fresh/receipt.json), I entered
`6d696d69632d3438` after configuration. Reassembling bytes 52–55
and 60–63 of the Ethernet frame gives `mimic-48`. The frame started
at clock 1,248,923 and its FCS was `e6a4f289` in transmission order.

## Where the bytes come from

* The [startup driver](commands.py) extracts six bytes per clock
  from the [late-choice program](../evidence/late). They encode bus
  flags, a register address and data.
  It retains values for checking reads. It never supplies a recorded
  USB sample to either core. On a released pair the pull-up keeps D+ high.
* The [simulator](wire.cpp) steps two instances of the compiled RTL.
  Both sample the resolved output levels from the previous edge.
  Driving against the peer fails the run. The host receives no
  further register traffic after its initial upload. The other chip
  uses a fixed register driver for the known control exchanges.
* The final configuration ACK ends at 1,206,039. After another 530
  clocks the pair waits for the data. The peripheral writes a store
  pointer, seven words including a new CRC16, then IRQ5 to make the
  packet available. All nine commands take 31 clocks. It makes no
  more register accesses in the trial. Each choice starts from the
  same configured state. These are independent trials of one poll.
* The [independent reader](audit.py) checks both tapes and every
  later register operation. It checks the USB tokens, descriptors,
  data and timing, then Manchester samples, both Internet checksums,
  the report bytes and Ethernet FCS. The mixed and all-ones runs
  also reproduced their entire earlier host recordings exactly.
  The [receipt](receipt.json) retains the complete frames.

The two simulated cores use flip-flop storage and one ideal clock
phase, with direct register access. These are finite digital tests
of the [specified device](../README.md). They do not exercise pad
delays, an electrical transceiver, discovery of arbitrary devices
or continuous input from a physical peripheral.

## Check the saved observations

The [seven saved trials](evidence) and the [typed report](fresh)
start at 1,206,569. Each continuation is
48,431 clocks per chip. Both preceding records matched the
[earlier capture](../evidence/late) byte for byte. The reader reuses
those exact bytes and checks both hashes. Run it with Python 3
and assertions enabled, or regenerate the whole seven-case set
with the build above.

```sh
python3 -B "$pair/reopen.py" --controls
python3 -B "$pair/run.py" "$work/build/wire" "$work/set" --suite
python3 -B "$pair/audit.py" "$work/set" | cmp - "$pair/receipt.json"
```
