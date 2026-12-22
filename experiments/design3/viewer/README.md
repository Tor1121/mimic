# At the pins

Save [mimic.html](mimic.html) and open it in a browser. It is a
self-contained digital logic viewer with the four experiments below.
No server, network requests, browser storage or external fonts.

* **USB → Ethernet** compares two new reports and one repeated report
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
* **LED panel** shows all 30 scans decoded from [two D2 chips](../panel).
  Pick a poll, hide the lower layer or use the slider. Click any dot
  and use the arrow keys to see the actual shift and latch clocks.
  The two eight-byte rows compare the USB data with the green pixels.
  Watch the recovered bytes stay the same after a repeat, a frame with
  a bad FCS and silence. The switches affect only the presentation.
  Each image is a composite of a whole scan. Shift, latch and enable
  timings come from the [panel decoder](../panel/panel_decode.py).

“Evidence, controls and limits” exports the selected pin data, control results
or page releases. The [report setup](../report) runs on the two-feature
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
The [fourth decoder](decode_panel.py) reads the committed [recording](../panel/pins.json).
See [Watch repeated polls](../panel/README.md#watch-repeated-polls) for
the D2 regeneration steps. The exported panel-pins.json carries the same
content. The three sample streams are zlib-compressed and base64-encoded.

```sh
lab="$PWD/experiments/design3"
work=$(mktemp -d)
python3 -B "$lab/stage.py" --variant c2 "$work/c2"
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
python3 -B -m pytest -q "$lab/viewer/check_decode.py" "$lab/viewer/check_panel.py"
```
