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

## What if the report misses the poll by one clock?

Open the [offline recording](scope.html). Choose **Last DATA0**,
then press **+** once. Compare both pairs in the second plot.
Choose **Slowest NAK** to see the store conflict.

The last usable IRQ5 write was **1,248,468**. Write on the next
edge and the device answers NAK. It sends no partial report. The
host leaves the network pins idle. The application can miss this
poll **while the host is still driving IN**.

| IRQ5 write | Result for each of the two reports | ACK and Ethernet |
| ---: | --- | --- |
| 1,248,434–1,248,468 | 35 complete DATA0 responses | 62 clocks together |
| 1,248,469–1,248,498 | 30 complete NAK responses | Neither |

The [sweep](edges/edges.json) moves all nine register writes by
one clock per trial. It tests `7fc3ff018000a601` and
`ffffffffffffffff` at each of the 65 edges. The host releases
the USB pair just after edge 1,248,474. Both peers first sample
that release at 1,248,475. All intervals above include both
endpoints. The last usable write comes six clocks before the
host releases the pair. This boundary belongs to this
program, clock phase and token.

For the first report the [internal recording](edges/sm3.txt.gz)
also covers the 115 clocks around each decision. At 1,248,469
machine 3 executes `MOV X, STATUS` at PC 7, reading IRQ5 **before**
that edge's write takes effect. PC 8 branches to 9 with data
or 24 without it. The data path looks up words 1017–1023.
The NAK path reads word 0, which can take longer if the new
report is still being written.

| Take FIFO request | Fetch word 0 | Return to FIFO | NAK turnaround | Trials per report |
| ---: | ---: | ---: | ---: | ---: |
| +7 | +8 | +9 | 10 | 18 |
| +7 | +9 | +10 | 11 | 6 |
| +8 | +9 | +10 | 11 | 1 |
| +7 | +10 | +11 | 12 | 5 |

The first three columns count clocks from the status read. The
[calculation](cause.py) starts with the command times alone.
IRQ_FORCE occupies the shared register bus. A write to STORE_DATA
and its read-ahead occupy the SRAM on successive clocks. They
can overlap a FIFO access. At PC 27 the OUT instruction waits
zero, one or two extra clocks. Only the initial J is longer.
Turnaround counts clocks from the start of the final J of the
IN token to the first K of the reply, sampling both before the
edge. The second report has the same timings at the pins. Its
internal signals were not recorded.

### Reproduce the boundary

The first command alone checks the saved data with Python 3.10+
and no simulator. The rest use the build and seven-case set from
above. The optional internal replay uses Verilator's generated
signal names for this build.

```sh
python3 -B "$pair/records.py"
python3 -B "$pair/window.py" "$work/build/wire" "$work/sweep"
python3 -B "$pair/edges.py" "$work/sweep" "$work/set" | cmp - "$pair/edges/edges.json"
bash "$pair/observe.sh" "$work/e1" "$work/sweep" "$work/inside"
python3 -B "$pair/cause.py" "$work/inside/trace.txt" "$pair/edges/edges.json" | cmp - "$pair/edges/cause.json"
```

The [lossless archive](edges/tails.xz) holds all 260 continuations,
host then device, in [trial order](window.py). The reader compares
the recorded command, input, output and enable bits on every clock.
It accepts the exact good report or the independently decoded
empty answer with at most two more J clocks before SYNC. It checks
the internal signals, then changes 10 internal samples and 15
bus or pin samples to check that the comparisons fail.

[scope.py](scope.py) builds the offline view from the same 260
recordings and the internal trace. Run `python3 -B scope.py` here.
With Playwright and Chromium installed, `python3 -B check_scope.py`
recovers every plotted level from the line coordinates on the
page. The tests include keyboard input, all 130 choices and six
screen widths. Use `--chromium /path/to/chromium` for a system
browser.
