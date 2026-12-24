# At the pins

Save [mimic.html](mimic.html) and open it in a browser. It is a
self-contained viewer with eight experiments. Five tabs can run fresh
inputs through the [embedded circuit](../live).
No server, network requests, browser storage or external fonts.

* **Round trip** replays [one configured exchange](../loop) on one
  chip. The first recording uses a live [local UDP service](../loop/kernel_turn.py).
  The simulator pauses while the server reverses and XORs the bytes.
  The simulated 179.833 µs includes a scheduled 510-clock network gap
  and excludes the server's wall time. The other six recordings share
  one setup and use a fixed-format peer. Change the USB report and the request changes. Change the
  Ethernet reply and the return to USB changes. Try a damaged USB CRC,
  a bad UDP checksum inside a good Ethernet frame or a silent endpoint.
  Use **First ACK** to resolve the 78 clocks when the two output pairs
  are enabled. Press Play to follow the exchange in slow motion. Use
  the arrows beside the slider to jump to a start or end, or focus the
  slider and press the cursor keys for individual clocks. Rows show
  complete packets. The USB OUT timestamp is the start of its token.
  The last ACK ends at 181 µs on the clean example. The time from
  first clock to final ACK depends on the response and bit stuffing.
  For an eighth case type your own bytes. **Run circuit** reloads
  an E1 core, drives the pins, checks each response and offers both
  replay and PCAP downloads. The interactive peer is local code.
  It never contacts the socket used to make the first recording.
* **Write PIO** assembles two [editable programs](../live/asm)
  for two copies of the chip. Change a pulse length, remove the
  inversion or force a sticky bit. Watch which clock each end
  samples and which instruction runs. Each quiet run has a
  second run with the host reading the program counters. Compare
  **MOV · E1 option off** with **MOV · enable bit 0**. The report
  goes through only when the second writer releases the line.
* **Teach replies** starts with two blank responders. Edit the
  lessons and queries, then move the commit one clock later.
  The [page experiment](../learn) reads the generated instructions
  back from memory. Choose **Two-chip link** to record a bus
  transaction and send it three times. Change a bit in the
  lesson or only on the wire. Download the sender and receiver
  records, or read the CSV showing the cable and serial outputs.
* **Capture** connects the [digital probes](../scope) of a second
  chip to the USB and Ethernet wires. Check two copies of a report
  after 4,096 samples. Flip one level on TD− to see a valid frame
  with a bad differential pair. Remove the fourth probe and retry
  to see the error go undetected. With three probes you keep 5,120
  samples. Export either replay or the raw memory readout.
* **USB reports** compares two new reports and one repeated report
  over the 2,047 to 0 frame-number wrap. Follow a highlighted USB byte
  into either half of the UDP payload. Select a transmitted byte to
  zoom to its Manchester bits. Use the overview or pan controls, then
  click a clock in the signal plot. Left and right step one clock.
  Hold Shift to step eight. Clocks start after arming the host.
* **Three links** shows an incoming ping, an outgoing reply to an
  earlier ping and a live USB interrupt endpoint. Select a packet to
  inspect its first bits and bytes. Zoom the asynchronous levels or
  move the white cursor. Only the 398 and 78 clocks where the chip
  drives USB inside both Ethernet bodies count toward 476. The
  replies are preloaded before the recording. The three-way test
  deliberately separates concurrency from data dependence.
* **Page loads** compares twelve actual releases with fixed and rotating
  priority. Choose a machine and switch between fresh requests and a
  queued duplicate to see [all eight worst cases](../fair). The slider
  counts releases in the repeating traces. A memory refill takes an
  extra clock in the separate limit traces. For fresh requests from
  machines 0, 1 and 2 this clock elapses before they ask.
  Below the bounds, try a [warning](../alarm) that competes with
  an updating display. Turn fair order and output controls on or off.
  Use the same clock across all four captures. The lower graph shows
  the value that the lower layer writes and the value that reaches
  the display. Try entering a different arrival clock, then export
  the matching binary replay. Its [reader](decode_alarm.py) reconstructs each release
  and checks the observed display against each live input.
* **LED panel** shows all 30 scans decoded from [two D2 chips](../panel).
  Pick a poll, hide the lower layer or use the slider. Click any dot
  and use the arrow keys to see the actual shift and latch clocks.
  The two eight-byte rows compare the USB data with the green pixels.
  Watch the recovered bytes stay the same after a repeat, a frame with
  a bad FCS and silence. The switches affect only the presentation.
  Each image is a composite of a whole scan. Shift, latch and enable
  timings come from the [panel decoder](../panel/panel_decode.py).

“Evidence, controls and limits” exports the selected pin data, control results
or page releases. The round trip uses the same program on the two-feature
chip, B1, C2 and D2. Each one matched all 74,346 replay clocks, including
the load, 61,440 service clocks and the final status reads. The service
intervals have no host traffic. The added [socket recording](../loop/kernel.json)
uses two additional verifier pages. It matched all four for 12,523
more clocks each. The `exchanges.json` download includes the six fixed
examples in their original order followed by this live peer example. The [report setup](../report) runs on the two-feature
circuit as well as C2. The matching file covers 148,268 active clocks,
150,340 including setup and readback. The page periods use C2 and the eight bounds use D2. The
[decoder](decode.py) checks the samples without importing any part of
the chip software or either packet generator. It rejects a wrong
toggle, report, checksum, overlap or number of transmissions. These
are digital simulations. They say nothing about a physical connector,
line interface, clock tolerance or a particular peripheral.

## Rebuild

Start at the experiment checkout. Use Python 3.11 or later. The first
command uses the [staged C2 tree](../README.md) in a fresh directory
and the Verilog tools on PATH. The inline test uses the original
replay recorder. For a viewer-only rebuild without a simulator, use
the exported wires.json and three-links.json as inputs to build.py.
The [panel decoder](decode_panel.py) reads the committed [recording](../panel/pins.json).
See [Watch repeated polls](../panel/README.md#watch-repeated-polls) for
the D2 regeneration steps. The exported panel-pins.json carries the same
content. The sample streams are zlib-compressed and base64-encoded.
[Roundtrip.json](roundtrip.json) contains the raw six tapes, including
the program loads. The [independent decoder](decode_turn.py) reconstructs
USB and both Ethernet directions from those records. The command below
builds a clean simulator and compares every tape. To check another
source, substitute its variant and staged directory. Use `a` for the
[starting tree](../../design2/candidate_a).

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant c2 "$work/c2"
python3 -B "$lab/viewer/replay_turn.py" c2 "$work/c2" --socket
make -C "$work/c2/verif/replay"
(
  cd "$work/c2/sw"
  D3_WIRE_TRACE="$work/wires.json" REPLAY_LOG="$work/wires.tsv" \
    PYTHONPATH=../verif/replay:.:tests:"$lab/report" \
    python3 -B -m pytest -q -p recorder "$lab/report/wires.py"
)
PYTHONPATH="$work/c2/sw" python3 -B -S "$lab/overlap/evidence.py" -o "$work/three-links.json"
python3 -B "$lab/viewer/build.py" "$work/wires.json" "$work/three-links.json" "$work/mimic.html"
cmp "$work/mimic.html" "$lab/viewer/mimic.html"
python3 -B -m pytest -q "$lab/viewer"/check_*.py
```


To regenerate the six underlying recordings, use two distinct staged
RTL simulators. Both must match. Start with the variables above.

```sh
python3 -B "$lab/stage.py" --variant d2 "$work/d2"
make -C "$work/d2/verif/replay"
PYTHONPATH="$work/c2/sw:$work/c2/sw/tests:$PWD" python3 -B "$lab/loop/turn.py" --examples \
  --sim "$work/c2/verif/replay/obj_dir/Vreplay_top" \
  --sim "$work/d2/verif/replay/obj_dir/Vreplay_top" \
  --wires "$work/turn.json" --tapes "$work/raw"
python3 -B "$lab/viewer/decode_turn.py" "$work/turn.json" "$work/raw" "$work/roundtrip.json"
cmp "$work/roundtrip.json" "$lab/viewer/roundtrip.json"
```
