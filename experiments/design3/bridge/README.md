# A network report through USB from address zero

[Run from cold reset with two package models](../boot/pins). In
that run, all programming and control service use filtered SPI.
The host moves the final status IN earlier to leave time for the
program change, keeping a 48,000-clock interval between SOFs.

Open [the packet timeline](timeline.html) locally. Expand the startup
table for all 59 control-phase packets, then follow frames 14–20.
The page is self-contained. Its footer identifies the two original
uncompressed traces by SHA-256.

Two simulated chips share one full-speed USB pair. The USB host
runs the [existing cold start](../boot) from reset, reads both
descriptors at endpoint zero, assigns address 11 and selects
configuration 1. The peripheral initially runs the original USB
device example and its control driver. After the status ACK the
driver changes the peripheral's four resident programs through its
ordinary register interface. Neither chip is reset at the switch.

In the [paired E1 replay](#switch-programs-through-filtered-spi)
the USB link is resolved between two running RTL instances. The
peripheral uses its ordinary filtered SPI port to change programs.
Both reports go through, with **190 µs to spare** before the first
scheduled Ethernet reception. Startup still needs an external
control driver on the register interface.

The next phase exercises the [checked receiver](../overlap/checked_udp.py)
with [short-turnaround USB](../overlap/turnaround.py) on one side
and [periodic polling](../report/repeat.py) on the other. Supply the
eight-byte reports to the network peer **after** the programs are
running. No report value is written to a chip. The stimulus first
damages one payload bit without updating the UDP checksum. It
recalculates the Ethernet FCS, then sends two valid frames with new
IP identifiers. The optional wire fault masks the host's first
report ACK at the peripheral. A valid repeat should get another
ACK without a second copy going to the network.

## Follow two reports

In [the full C2 run](c2.json) the network peer drew
`ecfe96a539a46629` and `ec2375e6a0662f49` after the direct program
change. The first 59 USB packets cover reset recovery, SOFs and
control transfers. The last configuration ACK ended at clock
1,206,014. The peripheral driver stopped servicing endpoint zero
at 1,207,000. Both programs were ready by 1,207,723. Seven further
polls, one per millisecond, used another 24 USB packets. Both
C2 and E1 matched all 1,545,712 host and 1,545,189 peripheral
clocks in the same recordings, including initial setup and
the three final reads. The direct replay runs one chip at a
time. The two recordings came from a live pair of cycle models.

| Frame | USB reply | Network traffic |
| ---: | --- | --- |
| 14 | NAK | Bad UDP checksum, good FCS. Reception spans the poll. |
| 15 | NAK | Nothing published. |
| 16 | NAK | First valid reception spans the poll. |
| 17 | DATA0 | First Ethernet send starts during ACK. Hide this ACK from the peripheral. |
| 18 | Same DATA0 | ACK again. No Ethernet send. |
| 19 | DATA1 | The second valid reception has finished. Another send starts during ACK. |
| 20 | NAK | No pending report. |

Each input is 64 bytes from MAC addresses through FCS, plus eight
bytes of preamble and delimiter. Each outgoing frame has 72 bytes
through FCS plus the eight leading bytes. The incoming UDP payload
is 18 bytes with eight variable bytes. The outgoing payload is 26
bytes with the report as two little-endian words, each followed
by its bitwise complement. Changes to address, length or format
require different code or tables. This schedule allows verification
and retransmission of one report before the next accepted frame.
It does not measure back-to-back receive throughput.

The host uses four machines and 1,006 of its 1,024 store halfwords.
The peripheral uses four machines and all 1,024 halfwords. Its
resident images at the change occupy 119 of 128 instruction words.
Endpoint zero and the interrupt function **take turns**. The
original control driver used 95,122 direct reads and 3,402 writes
between clock zero and handoff. Neither program services endpoint
zero, address changes or competing store clients during forwarding.

### Which clocks overlap

The first USB ACK drive interval is [1,392,905, 1,392,982).
Ethernet drive is [1,392,919, 1,396,007). Their intersection is
**63 clocks** or 1.3125 µs. For the second report the corresponding
intervals are [1,488,901, 1,488,978) and [1,488,915, 1,492,003).
Both counts include the initial zero clock of the Ethernet driver
and four driven J clocks at USB release. USB DATA finishes before
the Ethernet frame carrying those bytes begins.

For a comparison with a passive recorder, count only the first
USB ACK K through the final SE0 clock, intersected with the Ethernet
frame starting at the first preamble bit. The ACK occupies 72 such
clocks. Here the first ACK K is at 1,392,906 and the preamble starts
at 1,392,920, so **58 clocks** are visible. Both fresh polls give
the same answer in this run.

| Program | First preamble relative to first ACK K | Simultaneous enables | Visible overlap |
| --- | ---: | ---: | ---: |
| This periodic host, both reports above | +14 | 63 | 58 |
| [Passive capture of a one-shot sender](../scope) | +6 | Unobserved | 66 |
| [One-shot USB and network round trip](../loop) | −1 | 78 | 72 |

Those programs launch the preamble at different instructions.
The round trip enables USB four clocks before K, and Ethernet
two clocks before K. The passive recorder sees levels only.
The [repeating host](../report#what-overlaps) can also vary its
launch by a few clocks with traffic and phase.

## Reproduce

Use the staged source tree and `Vreplay_top` built by the
[experiment instructions](../README.md). With Python 3.11 or newer,
start at the repository root. Set `chip` to the absolute path of
the staged tree and `run` to a new directory.

```sh
lab="$PWD/experiments/design3"
export PYTHONPATH="$chip/sw:$chip/sw/tests:$lab/boot:$lab/report:$lab/overlap:$PWD"
sim="$chip/verif/replay/obj_dir/Vreplay_top"
python3 -B "$lab/bridge/bridge.py" "$run" --sim "$sim"
```

At the prompt enter two strings of 16 hex digits separated by a
space. The clock does not advance while waiting. To draw two new
reports from the system after arming, use `--random`. For a repeatable
run matching [the saved receipt](c2.json), add
`--reports ecfe96a539a46629 ec2375e6a0662f49`. Include
another `--sim` to check the same two recordings on a second build.
Use `--no-loss` to deliver the initial ACK normally.
For a short diagnostic use `--quick`. It deliberately reduces reset
and the frame interval to 8,192 clocks. Use the full interval for
the serial switch below.

The [reader](audit_bridge.py) and [timeline](timeline.py) work
without a model, assembler or simulator. Both require the two
original recordings. Use the same mode flags as for acquisition.
Run [the damage tests](damage.py) on an ACK-loss capture.

```sh
python3 -B "$lab/bridge/audit_bridge.py" "$run/host.bin.gz" "$run/device.bin.gz"
python3 -B "$lab/bridge/timeline.py" "$run/host.bin.gz" "$run/device.bin.gz" "$run/timeline.html"
python3 -B "$lab/bridge/damage.py" "$run/host.bin.gz" "$run/device.bin.gz"
```

For the saved run, [the generator](timeline.py) read the two
captures behind [c2.json](c2.json). The files contain the same
reports and failed ACK. To check a reproduction, compare the
receipt and HTML bytes. Optionally exercise the checked-in page
with Playwright for Python and a local Chromium executable.

```sh
cmp "$run/receipt.json" "$lab/bridge/c2.json"
cmp "$run/timeline.html" "$lab/bridge/timeline.html"
python3 -B "$lab/bridge/browser.py" --chromium "$(command -v chromium)"
```

For a second direct replay of the same two recordings on another
staged build, set `other` to that build's root. This is the E1
cross-check used on the original C2 capture.

```bash
set -euo pipefail
replay="$other/verif/replay/obj_dir/Vreplay_top"
gzip -dc "$run/host.bin.gz" | "$replay" | grep -Fx '1545712 clocks identical'
gzip -dc "$run/device.bin.gz" | "$replay" | grep -Fx '1545189 clocks identical'
```

## Switch programs through filtered SPI

[The E1 receipt](e1-spi.json) covers **1,542,615 shared clocks**
after setup. Both chips ran at 48 MHz against the same input frames
and the same suppressed ACK as in the direct run. The host recording
stayed unchanged. From clock 1,238,681, after the switch, every byte
of the remaining 303,934 peripheral clocks also stayed unchanged.
The two successful sends still overlapped USB ACK for 63 clocks each.
Regenerating the [packet timeline](timeline.html) from the revised
capture changed just the program-switch completion clock and the
peripheral digest. The linked page retains the original direct run.

| Handoff | Register writes | Reads | SPI transactions | Clocks | Time at 48 MHz |
| --- | ---: | ---: | ---: | ---: | ---: |
| Direct reference | 276 | 5 | — | 723 | 15.06 µs |
| Separate SPI commands, calculated | 276 | 5 | 281 | 59,832 | 1,246.50 µs |
| Filtered SPI on two E1 instances, simulated | 193 | 4 | 82 | 31,681 | 660.02 µs |

The serial change ran from clock 1,207,000 to 1,238,681. It left
**9,131 clocks** before the scheduled network input at 1,247,812.
The four instruction bursts carried 25, 32, 32 and 30 words.
The SPI port supplied all 128 expected MISO data bits. The
calculated and tested SPI sequences both include two bit times of
deselection per transaction and a final 24-clock guard. The tested
one also includes a single initial alignment clock. The saving over
the separate-command estimate is 28,151 clocks or 586.48 µs.

The direct switch includes 276 writes, 119 of which are 16-bit
instruction words. The rest and all five reads are 32-bit words.
One separate command per operation costs **56,416 clocks** at six
chip clocks per write bit and eight per read bit, before chip-select
gaps. Only **40,812 clocks** separate the end of control service
and the first scheduled network input. The short direct trace is
useful as a reference, but simply spacing out those writes would
miss that deadline.

[The alternate controller](switch.py) stops the idle machines,
checks their state and clears pending interrupts. The new loader
already initializes every machine and both sides of every queue.
Omit the earlier initialization at default settings. Use one
continuous SPI command per program memory with the original
`SpiBus` framing, filtered writes at 8 MHz and reads at 6 MHz.
Read back completion of endpoint zero, the stopped enable mask
and the selected receive clock. Each CSn-high gap lasts two SPI
bit times. Align the enable with the earlier six-clock waiting
loop using at most five leading clocks, then keep a 24-clock
guard after the final gap.

For the saved comparison, obtain the direct capture above with
the two listed reports and the first ACK hidden. Set `chip` to the
absolute path to the staged E1 tree. The direct capture here came
from C2. Use fresh paths for `build` and `serial` and keep the
terminal log for the checks below.

```bash
set -euo pipefail
b="$lab/bridge"
export PYTHONPATH="$chip/sw:$chip/sw/tests:$lab/boot:$lab/report:$lab/overlap:$PWD"
bash "$b/build_switch.sh" "$chip" "$build"
python3 -B "$b/switch.py" --case "$run" --out "$serial" --sim "$build/Vswitch_top" | tee "$serial.log"
python3 -B "$b/audit_switch.py" "$run" "$serial"
python3 -B "$b/timeline.py" "$run/host.bin.gz" "$serial/device.bin.gz" "$serial/timeline.html"
```

For the specific pair in [the direct receipt](c2.json), use the
[record checker](record.py) in the same directory where the command
was issued. It reopens all three raw traces and the pin file. It
also checks the build's source list, both clean and damaged port
controls, the recorded test totals and every byte of the comparison.
The optional [negative tests](check_record.py) alter local copies of
the evidence. Neither command recompiles or simulates the RTL.

```sh
python3 -B "$b/record.py" "$chip" "$build" "$run" "$serial" "$serial.log" >"$serial/receipt.json"
python3 -B "$b/check_record.py" "$chip" "$build" "$serial" "$serial.log"
cmp "$serial/receipt.json" "$b/e1-spi.json"
```

The idle-port controls also verify the filter and checker. A
one-clock CSn spike left the response unchanged. A changed MOSI
bit and a missing SCK pulse each failed at clock 249. Deliberately
changing a single MISO expectation failed at clock 328. The offline
checks rejected eight transcript edits, three changes to source
coverage and ten pin or register edits.

C2 separately matched all **1,545,189 clocks** of the revised
peripheral trace at the register bus and pads. Its unchanged host trace
already passed in the direct run. C2's replay takes SPI register
operations as inputs. The E1 pair above additionally generates the
register operations from SPI pins and resolves the live USB pair.
To repeat the C2 check, set `c2` to the staged C2 tree.

```bash
set -euo pipefail
gzip -dc "$serial/device.bin.gz" | "$c2/verif/replay/obj_dir/Vreplay_top" | grep -Fx '1545189 clocks identical'
```

The [test top](switch_top.v) wires the unmodified SPI port to
the unmodified core. It uses the same instruction-memory model
as the direct replay. The [driver](switch.cpp) instantiates it
twice. Each initial register upload runs to completion. During
the common interval, resolve D− and D+ from both RTL outputs
before advancing either chip. Compare both inputs and outputs on
every clock. Only the selected ACK is masked, and only for one
receiver. Connect the peripheral's serial port from the start
of the switch through the end of forwarding. The USB host's
register input remains disconnected from the test driver from
enable onwards. Only the three final peripheral reads return to
the direct interface.

The serial pin file has one byte per chip clock. Bits 0, 1 and
2 drive SCK, CSn and MOSI. Bit 3 asks the test to sample MISO,
with the expected data bit in bit 4. Chip status during the
command byte is ignored. Read data must agree on the SPI pin
and the internal register bus. Every register strobe and
write word must match the separate tape. The RTL generates
these strobes and data itself. The [offline reader](audit_switch.py)
decodes the pin file and checks the unchanged host recording and
the byte-identical start and end of the peripheral recording.
It relies on a separate successful RTL run to establish that the
actual port produced those results.

## Measurement boundary

* GPIO2 and GPIO3 carry D− and D+. GPIO6 of the peripheral takes
  the sliced Manchester input on both edges. GPIO4 and GPIO5 of
  the USB host transmit the new frame. The two USB transmitters
  must take turns. The receiving Ethernet pair and USB use
  different pins. So do the outgoing frame and the host ACK.
* Clock zero follows host enable. The recordings include both
  setups. Clocks, intervals and packet gaps use the levels present
  **before** advancing either chip. Each interval excludes its end.
  The USB turnaround is from the first J at the end of SE0 to the
  next first K. This does not include analog delays.
* Setup uses all 32 pages on the peripheral. They are loaded
  before the USB session. Endpoint zero runs entirely in resident
  instructions. The program change replaces endpoint zero with
  a dedicated interrupt IN endpoint. The peripheral needs external
  software during enumeration and the switch. The first replay
  uses the register bus behind SPI throughout. The additional test
  includes the SPI port at handoff only. Neither establishes that
  an external controller can service enumeration over SPI or that
  the electrical interfaces meet specifications.
* During forwarding neither side may use that bus. After the last
  poll the peripheral driver reads the interrupt flags, queue
  levels and page status once each. A recording with an extra
  register transaction in service fails. The peer must leave time
  for verification and rearming between accepted network frames.
  This is one fixed USB function and one IPv4 and UDP flow.

See [the trial log](attempts.md) for the current state of verification.
