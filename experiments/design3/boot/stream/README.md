# Identical bytes, different USB transactions

Keep both packages on their original clocks. Let a report cross
Ethernet, then USB, then Ethernet again. Send the same value in
the next transaction with the opposite DATA toggle. The host
should send another Ethernet frame. If a lost USB acknowledgment
causes a genuine retry, the toggle stays the same and the host
should suppress the duplicate.

## What changed on the wires

The [bench](../bench/bench.html) can run three groups of seven
polls after one cold start. Each group begins with a bad UDP
checksum inside an Ethernet frame with a good FCS. Then two
valid reports arrive. A USB acknowledgment can be hidden from
the device once during a run. The host still drives the ACK.

The clock period offset applies to the device. The nominal host
frequency is 48 MHz. One USB frame lasts 48,000 host clocks. After
the first group, each new group adds 336,000 host clocks. The
device clock keeps its phase, so it need not add the same number.
Each new report comes from a fresh network input. No SPI command
is issued during these groups. The user can wait to choose the
next pair while the simulator pauses between clock events.

| Device period | USB delay each way | Host clocks | Device clocks | Hidden ACK in frame | USB packets | Network frames sent |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [+93 ppm](evidence/slower-5ns/continuous.json) | 5 ns | 2,853,199 | 2,852,934 | 27 | 132 | 6 |
| [−77 ppm](evidence/faster/continuous.json) | 0 ns | 2,853,157 | 2,853,376 | 20 | 132 | 6 |

The bench's two compiled packages reproduced both full pin
recordings bit for bit. See the [slower](evidence/slower-5ns/wasm.json)
and [faster](evidence/faster/wasm.json) results. The slower run
also passed [in the browser](evidence/browser.txt), including
every downloaded frame and both compressed traces.

Open the bench and select **See six reports**. In the first
recording, USB frames 22, 27 and 28 all carry
`ec2375e6a0662f49`. Check them one after the other.

| USB frame | Device data | ACK at device | New Ethernet transmission |
| ---: | --- | --- | --- |
| 22 | DATA1 | Received | Starts at 2,127,502 |
| 27 | DATA0 | Lost | Starts at 2,367,502 |
| 28 | DATA0 | Received | None |

The two network frames have the same FCS bytes, `7f 93 f7 cf`.
Frames 29 and 34 each forward eight zero bytes. An Ethernet
transmission lasts 3,088 host clocks. In this recording it
overlaps USB ACK drive for 63 clocks on the first two sends
and 62 on each remaining send. In the second recording all six
overlaps last 62 clocks. One initial Ethernet zero and four
final USB idle clocks leave 58 or 57 clocks of simultaneous
signalling. USB has already carried the entire data packet
before the Ethernet preamble starts.

## Change just the ACK

Each row below compares the same two external reports and the
same clock settings. The clock pairs have different input data.
Within a row, both controllers issue the same commands and see the
same readback. The device first sees a difference on the earliest
sample after the hidden ACK's K transition arrives. The host sees
no difference until the next poll. Across each pair, every pin
outside the USB pair is unchanged throughout the capture.

| Peripheral period | One-way USB delay | First changed device sample | First changed host sample | Ethernet enable overlap with ACK, clocks | Control |
| --- | ---: | ---: | ---: | ---: | --- |
| +93 ppm | 0 ns | 2,031,302 ↑ | 2,079,075 ↑ | 62, 62 | [pair](evidence/slower/ack.json) |
| +93 ppm | 5 ns | 2,031,304 ↓ | 2,079,075 ↑ | 63, 63 | [pair](evidence/slower-5ns/ack.json) |
| −77 ppm | 0 ns | 2,031,609 ↑ | 2,079,033 ↑ | 62, 62 | [pair](evidence/faster/ack.json) |
| −77 ppm | 5 ns | 2,031,609 ↑ | 2,079,033 ↑ | 62, 63 | [pair](evidence/faster-5ns/ack.json) |

Clocks are local to each chip and start from zero. The falling
sample precedes the rising sample within a clock. Each comparison
covers the first seven polls. Keeping the ACK gives 85 packets,
erasing it gives 86. The `source` digest in each pair covers the
uncompressed serial command and readback record.

[The reader](ack_cases.py) reopens both recordings in full, checks
the fault interval against the first report's actual ACK, and
compares both the accepted network frames and the exact drive
intervals and checksums at the host. The delay-zero reference
uses the repeat with the same cable model. Its pin streams and
SPI commands match the original run byte for byte.

## Repeat the experiment

First build the [two-clock simulator](../clocks#repeat-from-reset)
and set `sim`, `work`, `lab` and `PYTHONPATH` as there. Use an empty output path for each run.

```sh
cd "$lab/boot/stream"
python3 -B run_many.py "$sim" "$work/long" --offset 93 --phase 514937 \
    --delay-ps 5000 --lose-in 2 --reports \
    ecfe96a539a46629 ec2375e6a0662f49 \
    ec2375e6a0662f49 0000000000000000 \
    0000000000000000 ffffffffffffffff
python3 -BS ../clocks/review.py "$work/long" --save "$work/verified"
python3 -BS read_many.py "$work/verified" --extra "$work/long"
python3 -BS read_many.py "$work/verified"
python3 -B -m pytest -q check_*.py
```

The second recording uses `--offset -77 --phase 1449331 --delay-ps 0
--lose-in 1` and the following six inputs in order.

```text
00017f80ff4bd25a ffffffffffffffff
ffffffffffffffff 0123456789abcdef
0123456789abcdef 00ff471180420f2a
```

Omit `--reports` to choose each pair after the preceding group
finishes. The first capture uses the ordinary [two-chip driver](../clocks).
The remaining two groups use the same process and the same instances.
The first `host.gz` and `device.gz` contain every sample up to the
first boundary. Append the decompressed `extra-host.gz` or
`extra-device.gz` to get each complete record. The full-stream
reader checks continuity at both boundaries, every received USB
level on both half-clock grids and every transaction. The first two
files alone still work with the original single-group reader.

Use the [bench build](../bench#reproduce) for `model` and
`inputs.json`. The second command below starts both compiled
packages, supplies only SPI and network stimulus and compares
every byte on both sides of each boundary.

```sh
node continuous.cjs "$work/inputs.json" --inspect "$work/verified"
node continuous.cjs "$work/inputs.json" "$model" "$work/verified"
python3 -B web_many.py ../bench/bench.html "$work/verified" "$work/browser"
```

To reopen all four pairs without running a simulator, start in
this directory. The additional one-group captures use the same
settings as their [counterparts](../clocks) with just the first
ACK choice reversed. All captures use the queueing cable model.

```sh
for n in slower slower-5ns faster faster-5ns
do
    python3 -BS ack_cases.py "$n" | cmp - "evidence/$n/ack.json"
done
python3 -BS read_many.py evidence/slower-5ns
python3 -BS read_many.py evidence/faster
node worker_test.cjs ../bench/bench.html
```

No result here measures pad voltages, metastability or tolerance
to an arbitrary USB clock, cable or network waveform. The upstream
network input is already sliced. There is a single pending report
at the device. This does not test an unbounded stream or a queue
of independent clients.
