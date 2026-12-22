# At the pins

Save [mimic.html](mimic.html) and open it in a browser. It is a
self-contained digital logic viewer with the three experiments below.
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
  priority, and two separate [tight worst cases](../fair). The slider
  counts releases. The single extra clock in each worst case comes
  from a store refill. It is absent from the periodic starvation test.

“Evidence, controls and limits” exports the selected pin data, control results
or page releases. The [report setup](../report) runs on the two-feature
circuit as well as C2. The matching file covers 148,268 active clocks,
150,340 including setup and readback. The page traces use C2. The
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
python3 -B -m pytest -q "$lab/viewer/check_decode.py"
```
