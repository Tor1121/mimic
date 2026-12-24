# From two reset pins to an Ethernet frame

Two copies of the frozen E1 package share a USB pair at 48 MHz.
Both start at reset. All software accesses go through the ordinary
filtered SPI pins, including clearing SRAM, uploading instructions
and servicing endpoint zero. An offline reader checks both
directions of every SPI transaction against the waveform.

For separate oscillators, [read both clocks](../clocks). The
peripheral drifts more than 200 clocks behind the host in one
recording. Both new reports still reach Ethernet once.

The **USB host** gets one upload. Its four machines issue the bus
reset, check the two known descriptors, set address 11, select
configuration 1, poll endpoint 1 and send UDP reports. The SPI
controller on this side makes no more requests after synchronous
enable. The **USB peripheral** has its own external controller.
It handles USB enumeration using the existing control driver.
The hardware handles USB handshakes on both sides.

## Send the data only through the network

In [the lost ACK run](evidence/lost/receipt.json), the peripheral
controller first loads all 32 SRAM pages through SPI. Endpoint
zero runs from resident instructions. Only after USB configuration
does the controller stop the four machines on this side and load
119 instructions for the network receiver and interrupt endpoint.
The SRAM contents stay in place. Neither chip is reset during
the switch.

The USB control driver completes the last reply 2,385 clocks
before its IN. Selecting the shorter wait for that IN changes just
word 164 of the host's schedule. Its final status ACK ends at
1,353,257. The peripheral controller starts the change at
1,354,778, waits three clocks for phase, then makes 82 transactions
(193 words written and four read), finishing with 24 quiet clocks.
The resulting switch sequence matches the [earlier filtered SPI
experiment](../../bridge/e1-spi.json) after allowing for the
initial phase. This leaves **5,351 clocks** (111.48 µs) before
the first input window. Both controllers remain silent.

| USB frame | Response | Ethernet pins |
| ---: | --- | --- |
| 17 | NAK | Receive a damaged UDP packet with good FCS during the poll |
| 18 | NAK | No send |
| 19 | NAK | Receive the first good report during the poll |
| 20 | DATA0 | Send `ecfe96a539a46629` once |
| 21 | DATA0 repeated | No send |
| 22 | DATA1 | The second input has finished. Send `ec2375e6a0662f49` once |
| 23 | NAK | No pending report |

The peripheral sees idle J in place of the first report ACK from
1,536,905 to 1,536,982. The host's pins still drive the ACK. The
peripheral offers the same bytes and toggle number on the next
poll. The host acknowledges the retry without forwarding it
again. The two new ACKs each overlap an Ethernet send by **63
clocks** with both outputs enabled. A passive recorder can see
58 of those clocks, excluding the first zero on the Ethernet
driver and four clocks of J before the USB pins release.
The peripheral receives Ethernet during USB polls, then
hands each complete report to USB on a later poll. On the host,
the report must arrive over USB before its Ethernet send starts.

The recording includes 4,426 SPI commands, 2,181,176 clocks and
86 USB packets. The network peer supplied the reports only after
both controllers left. The reader checks all 1,024 preloaded
halfwords, three input frames including 2,714 transitions, both
edges of each receiver clock, every USB packet, both output frames
and the absence of a send for the repeat. Different IP identifiers
and checksums distinguish the damaged packet and its good replacement.

For [an intact cable](evidence/intact/receipt.json) the driver also
waited 96 more clocks (2 µs) before every control service poll.
The two inputs were `00017f80ff4bd25a` and `ffffffffffffffff`.
The second exercised eleven USB stuffed bits. Frame 21 returned a
NAK. Both reports still reached Ethernet once. The narrowest control
margin was 1,869 clocks, with 4,307 clocks free after the switch.
These two trials demonstrate operation at two service intervals.
They do not establish the maximum tolerable interval.

## Try it

Start at the repository root with the [staging tools](../..),
Verilator, a C++17 compiler and Python 3.11. The recorded run used
Verilator 5.049 and Python 3.11.6.

```sh
set -eu
root=$PWD
lab="$root/experiments/design3"
pins="$lab/boot/pins"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant e1 "$work/e1"
bash "$pins/build.sh" "$work/e1" "$work/build"
export PYTHONPATH="$work/e1/sw:$work/e1/sw/tests:$lab/boot:$lab/report:$lab/overlap:$lab/bridge:$root:$root/experiments/design2/startup"
sim="$work/build/Vpackage"
python3 -B "$pins/driver.py" "$sim" "$work/report"
python3 -BS "$pins/read_pair.py" "$work/report"
python3 -BS "$pins/service.py" "$work/report"
```

Enter 16 hex digits after the peripheral has accepted its address
and configuration. The simulation pauses while waiting. To repeat
the [recorded trial](evidence/report/receipt.json), add
`--report ad7e7f0080ff5ac3` to the driver command. Use a fresh
output folder each time.

For the bridge, run the following in the same shell. Omit
`--reports` and the two values to choose both reports after
the switch. Use `--no-loss` to keep the first ACK intact.

```sh
python3 -B "$pins/cold_bridge.py" "$sim" "$work/lost" --reports ecfe96a539a46629 ec2375e6a0662f49
python3 -BS "$pins/read_bridge.py" "$work/lost"
python3 -B "$pins/cold_bridge.py" "$sim" "$work/intact" --poll-gap 96 --no-loss \
    --reports 00017f80ff4bd25a ffffffffffffffff
python3 -BS "$pins/read_bridge.py" "$work/intact"
```

## One report supplied over SPI

The recorded run covers 1,706,494 clocks after reset release.
The two controllers issued 4,388 commands, 148 on the host and
4,240 on the peripheral. Read commands cost eight clocks per bit.
Write commands cost six. Both include two further bit times with
select high. The driver ignores MISO on fast writes.

The [new host loop](pace.pio) uses 28 instructions on page 13.
Each command selects a wait before starting the transaction.
Splitting the second descriptor across two frames makes room for
endpoint-zero service. All 176 pairs between halfwords 480 and
831 are used. The host compares the same standard requests and
descriptor bytes as the [original startup](..).

Clocks in this table count from the first service edge, 307,484
clocks after release. The end of an interval is exclusive.

| Event | Clock or interval |
| --- | ---: |
| USB SE0 | 4–528,003 |
| First SOF, then every 48,000 clocks | 576,012 |
| First GET_DESCRIPTOR | 1,056,376 |
| SET_ADDRESS | 1,104,276 |
| GET_DESCRIPTOR at address 11 | 1,248,275 |
| SET_CONFIGURATION | 1,344,276 |
| Status ACK ends | 1,361,478 |
| Choose the report | 1,364,166 |
| Last peripheral SPI transaction complete | 1,366,448 |
| SOF 17 | 1,392,012 |
| DATA0 first K | 1,392,498 |
| Ethernet enabled | 1,392,935–1,396,023 |
| USB ACK ends | 1,392,997 |

The last 62 clocks of ACK drive coincide with Ethernet drive,
of which 57 are visible at a passive recorder.
The DATA0 reception finishes before transmission starts.
The reader checks all 66 USB packets, the recovered report and
its complement, both network checksums and the Ethernet FCS
(`05 35 95 89` on the wire).

[Publication times](evidence/report/service.json) count to the
end of the last SPI command, including the select gap. The
tightest control margin is 5,214 clocks (108.625 µs). The reader
rebuilds all 37 FIFO words for the nine control replies using the
actual USB data, its packet identifier and the address of the next
IN. It checks that the word count is published only after the
last write. The record includes the original host setup traffic
and the peripheral's SETUP reads.

## Verify without a simulator

```sh
cd experiments/design3/boot/pins
python3 -BS archive.py evidence/report
python3 -BS check_service.py evidence/report
python3 -BS controls.py evidence/report
python3 -BS archive.py evidence/lost
python3 -BS controls.py evidence/lost
python3 -BS archive.py evidence/intact
python3 -BS controls.py evidence/intact
```

`pins.gz` expands to nine bytes per clock, immediately before
the rising edge. The first three are host UI, peripheral UI and
resolved USB levels on GPIO2–3. Next come UO, UIO out and UIO
enable for the host, then the same three for the peripheral.
`access.json.gz` records the controller's start clock, side,
clocks per bit, MOSI and sampled MISO. The decoder reconstructs
each from the pin columns, including clock phase and select
timing. `archive.py` can also save a fresh run with
`--save NEW_DIRECTORY`.

The bridge also records `inputs.gz` from the end of the program
change. Each pair of bytes holds the peripheral UIO input on
the falling edge then the rising edge, including the sliced signal
on GPIO6 and the actual USB levels after any missing ACK. The
stimulus uses separate Ethernet transitions with frequency offset
and jitter. The base recording always retains the host's view.

This is a digital simulation with ideal common clocks, an already
attached device, idle J bias, ideal wiring and the package's SRAM
model. It covers one known endpoint and descriptor set. The SPI
controller can start the next command immediately after its
programmed gap. A real controller must meet those deadlines.
These runs do not measure analogue levels, cable delay, clock
tolerance, electrical compliance, fabricated SRAM or routed timing.
