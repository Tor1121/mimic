# Two chips from reset, no controller during the transfer

Save [the offline bench](bench.html) and open it in a recent
browser. The opening view is a decoded example from the
[5 ns slower-device recording](../clocks/evidence/slower-5ns).
Select poll 21. The host sees DATA0 again, acknowledges it and
sends no second copy on Ethernet.

Select **See six reports** to load the [longer recording](../stream).
Compare USB frames 22, 27 and 28. They carry the same eight bytes.
The toggle changes in frame 27 and the host forwards a second copy.
The ACK does not reach the device. Frame 28 repeats the previous
toggle. This time the host just acknowledges. The two Ethernet
frames have identical checksums.

## Try new bytes

1. Choose either device clock and a one-way USB delay. Select
   **Start both chips**. The page keeps the example available
   while the worker clocks through setup. This can take several
   minutes on a busy machine. A cold start takes about 1.88 million
   clocks on **each** chip.
2. Both startup hashes must agree with the independent recordings
   before the inputs unlock. Enter two different eight-byte hex
   reports. Try `00 FF 47 11 80 42 0F 2A` and
   `FE FB F7 EF DF BF 7F FF`. The first UDP checksum computes to
   zero, which the sender must encode as FFFF. The other packet
   needs USB bit stuffing. Hide the ACK and send both reports.
3. Follow the seven USB polls. Both new reports should leave once
   on Ethernet. Select **A** or **B** and move the cursor. The
   USB data packet has finished before Ethernet starts. The USB
   acknowledgment overlaps the network preamble. Its enable also
   covers a zero at the start of the network transmission and four
   idle clocks at USB release.
4. Select **Choose two more reports**. The first box repeats
   the previous report. Keep it to give the same bytes a new USB
   toggle. A pair must contain two different values. The worker
   pauses between groups and retains both running packages,
   including the relative clock phase. It accepts three pairs per
   cold start. You can hide one ACK across those three pairs.
5. Download the decoded packets or a PCAP of the outbound Ethernet
   frames. You can also save the host and device pins from a live
   run. Each file expands to [six bytes per clock](../clocks).
   PCAP uses nanosecond timestamps at host enable, excluding the
   preamble and trailing Ethernet checksum.

## What the page runs

[Export](export.sh) checks the full staged E1 tree and reads
the top module, including both reset registers and filtered SPI.
[The adapter](package.py) uses the [word compiler](../../live/words.py)
for memory, operators and packed bit selections. It recognizes
5,744 state bits plus a 1,024 × 16 model of the store. Startup uses
two fresh instances with no imports, twelve rising edges of reset,
zeroed store and the existing synchronous reads. The digital
simulation omits pad delay, metastability, analogue waveforms,
physical memory startup and latch transparency.

[The plan](inputs.py) contains the two clock schedules, external
jitter draws, SPI input bytes and startup hashes. No report, recorded USB input, memory
snapshot, program counter or output trace enters either chip during
setup. The worker reconstructs USB half-cycle
by half-cycle with [two independent clocks](clock.js). It compares
all six bytes per clock through configuration to the reference
hashes. It then accepts the report bytes and [constructs the
network signals](signals.js). The first UDP checksum is deliberately
broken by flipping a payload bit before the Ethernet checksum.
Two valid frames follow. The USB fault hides one ACK on the
device side only. [The decoder](decode.js) checks the actual pin
waves, USB bit stuffing,
packet lengths, token and data CRCs, interpacket gaps, toggles,
Ethernet half-bits, end pulse, FCS, IP and UDP checksums and the
two independent reports. The recorded opening view is loaded only
in the user interface.

## Reproduce

Use a fresh output directory. The tested runtime has Python 3.11 or
later, Yosys, Clang 19 with the WebAssembly linker and Node 24.
The browser test also needs Playwright and Chromium.

```sh
# Start in experiments/design3/boot/bench.
work=$(mktemp -d)
python3 -B ../../stage.py --variant e1 "$work/e1"
bash export.sh "$work/e1" "$work/rtl"
bash build.sh "$work/rtl" "$work/model"
model="$work/model/package.wasm"
python3 -BS inputs.py "$work/inputs.json"
node replay.cjs "$model" ../clocks/evidence/slower-5ns
set -- ../clocks/evidence/slower ../clocks/evidence/slower-5ns \
       ../clocks/evidence/faster ../clocks/evidence/faster-5ns evidence/checksum
node signals.cjs "$work/inputs.json" "$@"
node check.cjs "$work/inputs.json" --inspect "$@"
node check.cjs "$work/inputs.json" "$model" "$@"
node check.cjs "$work/inputs.json" "$model" \
    ../clocks/evidence/{slower,faster}{,-5ns} \
    ../stream/evidence/{slower,faster}{,-5ns} evidence/checksum \
    >"$work/nine.json"
cmp "$work/nine.json" evidence/nine.json
python3 -BS page.py "$model" "$work/bench.html"
cmp "$work/bench.html" bench.html
python3 -B browser.py "$work/bench.html" "$work/pictures" --compare evidence/checksum
python3 -B ../stream/web_many.py "$work/bench.html" ../stream/evidence/slower-5ns "$work/long"
```

The [direct control](evidence/direct.json) supplies the recorded
external inputs. [The closed loop](evidence/first.json) supplies
only serial commands, clock settings and the new network stimuli.
Both compare against the complete Verilog recording on both chips.
The [other four cold starts](evidence/other.json) exercise the
remaining three clock and cable settings and the checksum case.
The [combined replay](evidence/nine.json) repeats those five and
adds the four opposite ACK decisions, for 39,261,190 clock samples
across both packages. Each of the nine trials sends two reports.
The [browser checks](evidence/browser-stream.txt) include downloads
from a live run, as does the [three-pair test](../stream/evidence/browser.txt)
with 132 USB packets. Both run offline at widths from 320 to 1,280
pixels. See [the full clock and ACK comparisons](../stream) for
the longer recordings.
[The four decoder controls](evidence/decoder.json) use the recorded
pins directly and do not simulate the chips. They also reject a
damaged USB token, USB data, network preamble or Ethernet end pulse.
The [extra recording](evidence/checksum) uses the faster device
and 5 ns delay with the example bytes above. To regenerate it use
the [clock commands](../clocks#repeat-from-reset) with
`--offset -77 --phase 1449331 --delay-ps 5000 --reports
00ff471180420f2a fefbf7efdfbf7fff` and omit `--no-loss`.
